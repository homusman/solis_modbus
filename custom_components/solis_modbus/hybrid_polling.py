"""Mixed-rate telemetry selection; never expands the writable register map."""

from .const import CONF_HYBRID_SLOW_GROUPS, DEFAULT_HYBRID_SLOW_GROUPS
from .data.enums import PollSpeed


def hybrid_slow_group_options(groups: list[dict]) -> dict[str, str]:
    """Name supported input-register blocks, excluding identity, clock and core live data."""
    options = {}
    for group in groups:
        start = group["register_start"]
        if start >= 40000 or start == 33022 or group.get("poll_speed") == PollSpeed.ONCE:
            continue
        if group.get("extreme") and group.get("poll_speed") == PollSpeed.FAST:
            continue
        entities = group.get("entities", [])
        registers = [int(r) for entity in entities for r in entity.get("register", []) if str(r).isdigit()]
        end = max([start, *registers])
        label = " / ".join(entity.get("name", "") for entity in entities[:2]) or "Telemetry"
        options[str(start)] = f"{label} ({start}–{end})"
    return options


def get_hybrid_slow_groups(entry) -> list[str]:
    """Options override entry data; an explicit empty selection means no background reads."""
    config = {**entry.data, **entry.options}
    selected = config.get(CONF_HYBRID_SLOW_GROUPS, DEFAULT_HYBRID_SLOW_GROUPS)
    if not isinstance(selected, (list, tuple)):
        return list(DEFAULT_HYBRID_SLOW_GROUPS)
    return list(dict.fromkeys(str(value) for value in selected))


def hybrid_group_definition(group: dict, slow_groups: list[str], include_battery: bool = False, include_smart_port: bool = False) -> dict | None:
    """Keep identity once, core/opt-in live groups fast, and selected extra groups slow."""
    start = group["register_start"]
    if start >= 40000 or start == 33022:
        return None
    speed = group.get("poll_speed", PollSpeed.NORMAL)
    if speed == PollSpeed.ONCE:
        return dict(group) if group.get("extreme", False) else None
    fast = speed == PollSpeed.FAST and (
        group.get("extreme", False)
        or (include_battery and group.get("extreme_battery", False))
        or (include_smart_port and group.get("extreme_smart_port", False))
    )
    if fast:
        return dict(group)
    if str(start) not in slow_groups:
        return None
    # Copy instead of modifying the shared catalog used by other inverter entries.
    return {**group, "poll_speed": PollSpeed.SLOW}
