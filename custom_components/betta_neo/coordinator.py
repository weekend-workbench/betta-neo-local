"""One shared, serialized poll for every entity."""

import logging
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import DOMAIN
from .lan import AuthenticationError, BettaGateway, GatewayError
from .schedule import decode_schedules

_LOGGER = logging.getLogger(__name__)

DEFAULT_DRIVE_LIMIT = 15.0
# A held turn ends if the card's keep-alive stops arriving (lost release).
TURN_WATCHDOG = 1.5
# Leave remote mode once nothing has moved for this long.
REMOTE_IDLE_EXIT = 10.0


class BettaCoordinator(DataUpdateCoordinator[dict[str, object]]):
    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, client: BettaGateway):
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(seconds=30),
            always_update=False,
        )
        self.client = client
        self.drive_limit = DEFAULT_DRIVE_LIMIT
        self.turning: str | None = None
        self._turn_sending = False
        self._timers: dict[str, object] = {}

    async def _async_update_data(self) -> dict[str, object]:
        try:
            return await self.client.status()
        except AuthenticationError as err:
            raise ConfigEntryAuthFailed(
                "Gateway authentication failed; check the local key"
            ) from err
        except GatewayError as err:
            raise UpdateFailed("Unable to read the Betta gateway") from err

    async def async_set_dp(self, dp: str, value: object) -> None:
        try:
            data = await self.client.set_dp(dp, value)
        except GatewayError as err:
            await self.async_request_refresh()
            raise HomeAssistantError(
                "The gateway did not confirm the requested control"
            ) from err
        self.async_set_updated_data(data)

    @property
    def driving(self) -> str:
        return {"forward_ok": "forward", "backward_ok": "backward"}.get(
            (self.data or {}).get("127"), "stop"
        )

    def _timer(self, name: str, delay: float | None = None, action=None) -> None:
        """Cancel a named timer and optionally re-arm it."""
        if cancel := self._timers.pop(name, None):
            cancel()
        if action is not None:

            @callback
            def fire(_now):
                self._timers.pop(name, None)
                self.config_entry.async_create_background_task(
                    self.hass, action(), f"{DOMAIN}_{name}"
                )

            self._timers[name] = async_call_later(self.hass, delay, fire)

    def _arm_idle_exit(self) -> None:
        if self.turning is None and self.driving == "stop":
            self._timer("idle", REMOTE_IDLE_EXIT, self._idle_exit)

    async def _idle_exit(self) -> None:
        if self.turning is not None or self.driving != "stop":
            return
        try:
            self.async_set_updated_data(await self.client.remote_exit())
        except GatewayError:
            _LOGGER.warning("Could not leave remote mode after remote control")

    async def async_drive(self, direction: str) -> None:
        self._timer("idle")
        self._timer("drive")
        try:
            data = await self.client.remote_drive(direction)
        except GatewayError as err:
            await self.async_request_refresh()
            raise HomeAssistantError(
                "Remote drive failed; verify the skimmer is stopped"
            ) from err
        self.async_set_updated_data(data)
        if direction == "stop":
            self._arm_idle_exit()
        elif self.drive_limit > 0:
            self._timer("drive", self.drive_limit, self._drive_timeout)

    async def _drive_timeout(self) -> None:
        _LOGGER.info("Drive time limit reached; sending Stop")
        try:
            await self.async_drive("stop")
        except HomeAssistantError:
            _LOGGER.error("Drive time limit reached but Stop was not confirmed")

    async def async_turn(self, direction: str, *, resend: bool = True) -> None:
        """Press, keep-alive, or release (direction "stop") a held turn."""
        if direction == "stop":
            await self._release_turn()
            return
        self._timer("idle")
        self._timer("turn", TURN_WATCHDOG, self._release_turn)
        if self._turn_sending or (direction == self.turning and not resend):
            return
        self.turning = direction
        self._turn_sending = True
        try:
            data = await self.client.remote_turn(direction)
        except GatewayError as err:
            self._timer("turn")
            self.turning = None
            await self.async_request_refresh()
            raise HomeAssistantError("The gateway did not confirm the turn") from err
        finally:
            self._turn_sending = False
        self.async_set_updated_data(data)

    async def _release_turn(self) -> None:
        self._timer("turn")
        if self.turning is None:
            return
        self.turning = None
        try:
            self.async_set_updated_data(await self.client.remote_turn("stop"))
        except GatewayError:
            _LOGGER.warning("Turn release (DP130 stop) was not confirmed")
            self.async_update_listeners()
        self._arm_idle_exit()

    async def async_shutdown(self) -> None:
        for name in list(self._timers):
            self._timer(name)
        await super().async_shutdown()

    async def async_stop(self) -> None:
        for name in list(self._timers):
            self._timer(name)
        self.turning = None
        try:
            data = await self.client.stop()
        except GatewayError as err:
            await self.async_request_refresh()
            raise HomeAssistantError("The gateway did not confirm Stop") from err
        self.async_set_updated_data(data)

    @property
    def first_schedule(self):
        try:
            schedules = decode_schedules(self.data.get("120"))
            return schedules[0] if schedules else None
        except ValueError:
            return None

    async def async_update_schedule(self, **changes) -> None:
        try:
            data = await self.client.update_first_schedule(**changes)
        except (GatewayError, ValueError) as err:
            await self.async_request_refresh()
            raise HomeAssistantError(str(err)) from err
        self.async_set_updated_data(data)
