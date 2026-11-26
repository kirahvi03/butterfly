from dataclasses import replace
import unittest

from butterfly.model import Config, ROUTES, experiment, simulate
from butterfly.seed import EDGES


class ModelTests(unittest.TestCase):
    def test_paired_null_policy_has_exactly_zero_effect(self):
        result = experiment(Config(population=120, shift_minutes=0, repetitions=3))
        self.assertTrue(all(m["delta"] == 0 for m in result["summary"].values()))
        self.assertEqual(result["baseline"], result["scenario"])

    def test_reproducibility_and_seed_effect(self):
        config = Config(population=120)
        first = simulate(config, 11)
        self.assertEqual(first, simulate(config, 11))
        self.assertNotEqual(first, simulate(config, 12))

    def test_population_and_group_conservation(self):
        for count in (0, 1, 55, 300):
            result = simulate(Config(population=count), 42)
            self.assertEqual(count, result["metrics"]["served"])
            self.assertEqual(count, sum(g["count"] for g in result["groups"]))
            self.assertEqual(count, sum(c["count"] for c in result["canteens"]))
            self.assertEqual(count, result["timeline"][-1]["completed"])
            self.assertEqual(count, sum(t["arrivals"] for t in result["timeline"]))
            self.assertEqual(0, result["timeline"][-1]["queue"])
            self.assertGreaterEqual(result["metrics"]["mean_wait"], 0)

    def test_drains_after_fixed_display_horizon(self):
        result = simulate(Config(population=500, west_windows=1, east_windows=1, service_seconds=120), 9)
        self.assertGreater(result["metrics"]["after_14_count"], 0)
        self.assertEqual(500, result["timeline"][-1]["completed"])
        self.assertGreater(result["timeline"][-1]["minute"], 180)

    def test_no_effect_when_no_students_are_affected(self):
        config = Config(population=100, affected_percent=0, shift_minutes=45)
        self.assertEqual(simulate(config, 7), simulate(replace(config, shift_minutes=0), 7))

    def test_accessible_routes_never_use_stair_edge(self):
        stairs = {frozenset((e["a"], e["b"])) for e in EDGES if not e["accessible"]}
        for _, path in ROUTES[True].values():
            self.assertFalse(any(frozenset(pair) in stairs for pair in zip(path, path[1:])))
        self.assertGreater(ROUTES[True]["T2", "C1"][0], ROUTES[False]["T2", "C1"][0])

    def test_reject_invalid_parameters(self):
        for payload in ({"seed": True}, {"population": -1}, {"west_windows": 0},
                        {"walking_speed": float('nan')}, {"repetitions": 2},
                        {"population": 2.5}, {"unknown": 1}, {"queue_weight": float('inf')}):
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                Config.parse(payload)


if __name__ == '__main__':
    unittest.main()
