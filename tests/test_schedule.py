"""Schedule fields from controlled observations; test fixtures are synthetic."""

import pytest

from custom_components.betta_neo.lan import _same_value
from custom_components.betta_neo.schedule import (
    Schedule,
    decode_schedules,
    encode_schedules,
)
from tests.test_lan import gateway


def test_exact_codec_fields_and_multiple_entries():
    schedules = (Schedule(540, 600, True), Schedule(900, 901, False))
    assert encode_schedules(schedules) == "02021c0258010384038500"
    assert decode_schedules(encode_schedules(schedules)) == schedules
    assert _same_value("120", "01021C025801", "01021c025801")


@pytest.mark.parametrize(
    "value",
    [
        None,
        "",
        "zz",
        "01",
        "01021c025802",
        "01021c02580100",
        "01 021c025801",
        "010300025801",
    ],
)
def test_unsupported_timer_data_is_never_overwritten(value):
    with pytest.raises(ValueError):
        decode_schedules(value)


@pytest.mark.asyncio
async def test_edit_preserves_other_entries_and_checks_concurrent_changes():
    async with gateway() as (client, state, seen, _):
        entries = (Schedule(540, 600, True), Schedule(900, 901, False))
        state["120"] = encode_schedules(entries)
        result = await client.update_first_schedule(end=601)
        decoded = decode_schedules(result["120"])
        assert decoded[0] == Schedule(540, 601, True) and decoded[1] == entries[1]
        before_count = seen.count(13)
        from custom_components.betta_neo.lan import GatewayError

        with pytest.raises(GatewayError):
            await client._set_dp(
                "120", encode_schedules(entries), expected_timer="changed-elsewhere"
            )
        assert seen.count(13) == before_count
