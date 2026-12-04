"""Offline regression tests using the real Hybrid selector and poll coroutine bodies."""

import ast
import asyncio
import importlib.util
import runpy
import sys
import unittest
from pathlib import Path
from types import ModuleType, SimpleNamespace

ROOT = Path(__file__).parents[1] / "custom_components/solis_modbus"
PREFIX = "_solis_hybrid_offline"
for name, path in ((PREFIX, ROOT), (PREFIX + ".data", ROOT / "data")):
    package = ModuleType(name)
    package.__path__ = [str(path)]
    sys.modules[name] = package


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


const = load(PREFIX + ".const", ROOT / "const.py")
enums = load(PREFIX + ".data.enums", ROOT / "data/enums.py")
policy = load(PREFIX + ".hybrid_polling", ROOT / "hybrid_polling.py")
PollSpeed = enums.PollSpeed
catalog = runpy.run_path(str(Path(__file__).with_name("test_pv_energy_profile.py")))
GROUPS = []
for original in catalog["GROUPS"]:
    group = {key: value for key, value in original.items() if key != "definition"}
    group["poll_speed"] = getattr(PollSpeed, original["poll_speed"])
    group["entities"] = [
        {key: ast.literal_eval(value) for key, value in catalog["fields"](entity).items() if key in ("name", "register")}
        for entity in original["definition"].get("entities", ast.List(elts=[])).elts
    ]
    GROUPS.append(group)


def group_at(start):
    return next(group for group in GROUPS if group["register_start"] == start)


def finish(coroutine):
    try:
        while True:
            coroutine.send(None)
    except StopIteration:
        return


class HybridPollingTests(unittest.TestCase):
    def test_default_and_explicit_empty_selections(self):
        entry = SimpleNamespace(data={}, options={})
        self.assertEqual(policy.get_hybrid_slow_groups(entry), ["33029"])
        entry.data = {const.CONF_HYBRID_SLOW_GROUPS: ["33161"]}
        entry.options = {const.CONF_HYBRID_SLOW_GROUPS: []}
        self.assertEqual(policy.get_hybrid_slow_groups(entry), [])

    def test_named_options_are_read_only_and_exclude_clock_identity_and_core_fast(self):
        options = policy.hybrid_slow_group_options(GROUPS)
        self.assertIn("PV Total Energy Generation", options["33029"])
        self.assertIn("33161", options)
        self.assertIn("33580", options)
        self.assertTrue(all(int(key) < 40000 for key in options))
        for key in ("33000", "35000", "33022", "33049", "33126"):
            self.assertNotIn(key, options)

    def test_only_chosen_background_groups_are_included(self):
        selected = [policy.hybrid_group_definition(group, ["33029", "33161"]) for group in GROUPS]
        selected = [group for group in selected if group is not None]
        self.assertEqual({group["register_start"] for group in selected}, {33000, 35000, 33049, 33126, 33029, 33161})
        self.assertEqual({group["register_start"] for group in selected if group["poll_speed"] == PollSpeed.FAST}, {33049, 33126})
        self.assertEqual({group["register_start"] for group in selected if group["poll_speed"] == PollSpeed.SLOW}, {33029, 33161})

    def test_selected_fast_definition_is_demoted_without_mutating_other_entries(self):
        original = group_at(33251)
        slow = policy.hybrid_group_definition(original, ["33251"])
        self.assertEqual(slow["poll_speed"], PollSpeed.SLOW)
        self.assertEqual(original["poll_speed"], PollSpeed.FAST)
        self.assertIsNot(slow, original)
        self.assertIsNone(policy.hybrid_group_definition(original, []))

    def test_fast_opt_ins_override_slow_selection_without_duplicate_reads(self):
        battery = group_at(33132)
        self.assertEqual(policy.hybrid_group_definition(battery, ["33132"])["poll_speed"], PollSpeed.SLOW)
        self.assertEqual(policy.hybrid_group_definition(battery, ["33132"], True)["poll_speed"], PollSpeed.FAST)
        smart = group_at(34391)
        self.assertEqual(policy.hybrid_group_definition(smart, ["34391"], False, True)["poll_speed"], PollSpeed.FAST)

    def test_holding_and_clock_registers_cannot_be_selected_even_with_stale_options(self):
        for start in (33022, 43110, 44400):
            self.assertIsNone(policy.hybrid_group_definition({"register_start": start}, [str(start)]))

    def _poller(self):
        tree = ast.parse((ROOT / "data_retrieval.py").read_text(encoding="utf-8"))
        cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "DataRetrieval")
        methods = [node for node in cls.body if isinstance(node, ast.AsyncFunctionDef) and node.name in ("modbus_update_fast", "modbus_update_slow")]
        scope = {"PollSpeed": PollSpeed, "asyncio": asyncio, "notify_register_update": lambda *args: None}
        exec(compile(ast.Module(body=methods, type_ignores=[]), "data_retrieval.py", "exec"), scope)
        calls = []

        async def capture(groups, speed):
            calls.append((speed, [group.start_register for group in groups]))

        groups = [
            SimpleNamespace(start_register=start, poll_speed=speed)
            for start, speed in ((33029, PollSpeed.SLOW), (33161, PollSpeed.SLOW), (33049, PollSpeed.FAST))
        ]
        controller = SimpleNamespace(sensor_groups=groups, _hybrid_polling=True, last_modbus_success=None)
        instance = SimpleNamespace(controller=controller, hass=None, get_modbus_updates=capture, _can_poll=lambda: True)
        return scope, instance, calls

    def test_background_pass_yields_between_blocks_for_fast_reads_and_skips_overlap(self):
        scope, instance, calls = self._poller()
        background = scope["modbus_update_slow"](instance)
        background.send(None)
        self.assertEqual(calls, [(PollSpeed.SLOW, [33029])])
        finish(scope["modbus_update_slow"](instance))
        self.assertEqual(len(calls), 1)
        finish(scope["modbus_update_fast"](instance))
        finish(background)
        self.assertEqual(calls, [(PollSpeed.SLOW, [33029]), (PollSpeed.FAST, [33049]), (PollSpeed.SLOW, [33161])])
        self.assertFalse(instance._hybrid_slow_running)

    def test_cancellation_releases_background_pass_guard(self):
        scope, instance, _ = self._poller()
        background = scope["modbus_update_slow"](instance)
        background.send(None)
        with self.assertRaises(asyncio.CancelledError):
            background.throw(asyncio.CancelledError())
        self.assertFalse(instance._hybrid_slow_running)


if __name__ == "__main__":
    unittest.main()
