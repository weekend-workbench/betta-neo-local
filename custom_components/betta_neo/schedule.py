"""DP 120 codec confirmed by controlled app edit/toggle/add/delete observations.

Hex text: count u8, then count * (start u16 BE, end u16 BE, enabled u8).
Times are whole minutes after midnight. Same-day windows are the supported subset.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Schedule:
    start: int
    end: int
    enabled: bool

    def __post_init__(self):
        if (
            type(self.start) is not int
            or type(self.end) is not int
            or not 0 <= self.start < self.end < 1440
            or type(self.enabled) is not bool
        ):
            raise ValueError("Use a same-day, whole-minute window with end after start")


def decode_schedules(value: object) -> tuple[Schedule, ...]:
    if not isinstance(value, str) or len(value) > 255 or len(value) % 2:
        raise ValueError("Unsupported timer string")
    # bytes.fromhex accepts whitespace; the observed device format does not use it.
    if not value or any(c not in "0123456789abcdefABCDEF" for c in value):
        raise ValueError("Unsupported timer string")
    data = bytes.fromhex(value)
    if len(data) != 1 + data[0] * 5:
        raise ValueError("Unsupported timer count or record length")
    result = []
    for i in range(data[0]):
        record = data[1 + i * 5 : 6 + i * 5]
        if record[4] not in (0, 1):
            raise ValueError("Unsupported timer enabled flag")
        result.append(
            Schedule(
                int.from_bytes(record[:2], "big"),
                int.from_bytes(record[2:4], "big"),
                bool(record[4]),
            )
        )
    return tuple(result)


def encode_schedules(schedules: tuple[Schedule, ...]) -> str:
    if len(schedules) > 25:
        raise ValueError("Timer exceeds schema string length")
    raw = bytes([len(schedules)])
    for s in schedules:
        raw += (
            s.start.to_bytes(2, "big") + s.end.to_bytes(2, "big") + bytes([s.enabled])
        )
    return raw.hex()
