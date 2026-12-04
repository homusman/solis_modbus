"""Offline checks of actual profile definitions and fast/slow routing, without an inverter."""

import ast
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).parents[1] / "custom_components/solis_modbus"
CATALOG = ast.parse((ROOT / "sensor_data/hybrid_sensors.py").read_text(encoding="utf-8"))
GROUP_LIST = next(n.value for n in CATALOG.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "hybrid_sensors" for t in n.targets))


def fields(node):
    return {ast.literal_eval(k): v for k, v in zip(node.keys, node.values)}


GROUPS = []
for node in GROUP_LIST.elts:
    raw = fields(node)
    group = {key: ast.literal_eval(raw[key]) for key in ("register_start", "extreme", "essential", "extreme_battery", "extreme_smart_port") if key in raw}
    group["poll_speed"] = raw["poll_speed"].attr if "poll_speed" in raw else ("SLOW" if group["register_start"] >= 40000 else "NORMAL")
    group["definition"] = raw
    GROUPS.append(group)

namespace = {}
for node in ast.parse((ROOT / "const.py").read_text(encoding="utf-8")).body:
    if isinstance(node, ast.Assign):
        try:
            value = ast.literal_eval(node.value)
        except (ValueError, TypeError):
            continue
        for target in node.targets:
            if isinstance(target, ast.Name):
                namespace[target.id] = value
helper = next(
    n for n in ast.parse((ROOT / "helpers.py").read_text(encoding="utf-8")).body if isinstance(n, ast.FunctionDef) and n.name == "group_in_poll_profile"
)
exec(compile(ast.Module(body=[helper], type_ignores=[]), "helpers.py", "exec"), namespace)
selected = namespace["group_in_poll_profile"]


class PvEnergyProfileTests(unittest.TestCase):
    def test_pv_counter_is_selected_but_remains_slow(self):
        group = next(g for g in GROUPS if g["register_start"] == 33029)
        self.assertTrue(selected(group, "extreme"))
        self.assertEqual(group["poll_speed"], "SLOW")
        entities = [fields(n) for n in group["definition"]["entities"].elts]
        energy = next(e for e in entities if ast.literal_eval(e["unique"]) == "solis_modbus_inverter_pv_total_generation")
        self.assertEqual(ast.literal_eval(energy["register"]), ["33029", "33030"])
        self.assertEqual(energy["data_type"].attr, "U32")
        self.assertEqual(energy["state_class"].attr, "TOTAL_INCREASING")
        self.assertEqual(energy["unit_of_measurement"].attr, "KILO_WATT_HOUR")

    def test_fast_frame_set_is_unchanged_with_each_opt_in(self):
        for battery in (False, True):
            for smart in (False, True):
                expected = {33049, 33126} | ({33132} if battery else set()) | ({34391} if smart else set())
                actual = {g["register_start"] for g in GROUPS if selected(g, "extreme", battery, smart) and g["poll_speed"] == "FAST"}
                self.assertEqual(actual, expected)

    def test_counter_remains_in_full_and_essential(self):
        group = next(g for g in GROUPS if g["register_start"] == 33029)
        self.assertTrue(selected(group, "full"))
        self.assertTrue(selected(group, "essential"))

    def test_actual_poller_routes_counter_only_to_slow_updates(self):
        tree = ast.parse((ROOT / "data_retrieval.py").read_text(encoding="utf-8"))
        cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "DataRetrieval")
        methods = [n for n in cls.body if isinstance(n, ast.AsyncFunctionDef) and n.name in ("modbus_update_fast", "modbus_update_slow")]
        scope = {"PollSpeed": SimpleNamespace(FAST="FAST", SLOW="SLOW"), "notify_register_update": lambda *args: None}
        exec(compile(ast.Module(body=methods, type_ignores=[]), "data_retrieval.py", "exec"), scope)
        calls = {}

        async def capture(groups, speed):
            calls[speed] = {g.start_register for g in groups}

        controller = SimpleNamespace(
            sensor_groups=[SimpleNamespace(start_register=g["register_start"], poll_speed=g["poll_speed"]) for g in GROUPS if selected(g, "extreme")],
            last_modbus_success=None,
        )
        instance = SimpleNamespace(controller=controller, hass=None, get_modbus_updates=capture)

        async def run():
            await scope["modbus_update_fast"](instance)
            await scope["modbus_update_slow"](instance)

        with self.assertRaises(StopIteration):
            run().send(None)
        self.assertEqual(calls["FAST"], {33049, 33126})
        self.assertIn(33029, calls["SLOW"])


if __name__ == "__main__":
    unittest.main()
