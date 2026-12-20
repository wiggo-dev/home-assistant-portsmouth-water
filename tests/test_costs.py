"""Regression checks for cost extraction, standing charge toggle, and hourly statistics."""
from datetime import datetime, timezone
import importlib.util
from pathlib import Path
import unittest

SOURCE = Path(__file__).parents[1] / "custom_components/portsmouth_water/data.py"
spec = importlib.util.spec_from_file_location("water_data", SOURCE)
data = importlib.util.module_from_spec(spec)
spec.loader.exec_module(data)


class CostAndHourlyTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)
        self.daily_nodes = [
            {
                "source": "Amphio",
                "startAt": "2026-12-17T00:00:00+00:00",
                "endAt": "2026-12-18T00:00:00+00:00",
                "value": "0.348",
                "unit": "m3",
                "metaData": {
                    "extras": [{"label": "LEAK", "value": "false"}],
                    "statistics": [
                        {
                            "type": "STANDING_CHARGE_COST",
                            "costInclTax": {"estimatedAmount": "11.6191", "costCurrency": "GBP"},
                        },
                        {
                            "type": "CONSUMPTION_COST",
                            "costInclTax": {"estimatedAmount": "41.0048", "costCurrency": "GBP"},
                        },
                    ],
                },
            },
            {
                "source": "Amphio",
                "startAt": "2026-12-18T00:00:00+00:00",
                "endAt": "2026-12-19T00:00:00+00:00",
                "value": "0.329",
                "unit": "m3",
                "metaData": {
                    "extras": [{"label": "LEAK", "value": "true"}],
                    "statistics": [
                        {
                            "type": "STANDING_CHARGE_COST",
                            "costInclTax": {"estimatedAmount": "11.6191", "costCurrency": "GBP"},
                        },
                        {
                            "type": "CONSUMPTION_COST",
                            "costInclTax": {"estimatedAmount": "38.7661", "costCurrency": "GBP"},
                        },
                    ],
                },
            },
        ]

    def test_daily_costs_convert_pence_to_gbp(self):
        normalized = data.normalize(self.daily_nodes, now=self.now)
        self.assertEqual(len(normalized), 2)
        rows = [normalized[k] for k in sorted(normalized, key=int)]
        self.assertEqual(rows[0]["standing_cost"], "0.116191")
        self.assertEqual(rows[0]["consumption_cost"], "0.410048")
        self.assertEqual(rows[0]["total_cost"], "0.526239")
        self.assertEqual(rows[0]["currency"], "GBP")
        self.assertFalse(rows[0]["leak"])
        self.assertTrue(rows[1]["leak"])

    def test_cumulative_cost_with_and_without_standing_charge(self):
        normalized = data.normalize(self.daily_nodes, now=self.now)
        with_standing = data.cumulative_cost(normalized, include_standing=True)
        without_standing = data.cumulative_cost(normalized, include_standing=False)

        self.assertEqual(len(with_standing), 3)
        self.assertEqual(with_standing[0]["sum"], 0.0)
        self.assertAlmostEqual(with_standing[1]["state"], 0.526239, places=6)
        self.assertAlmostEqual(with_standing[2]["sum"], 0.526239 + 0.503852, places=6)

        self.assertAlmostEqual(without_standing[1]["state"], 0.410048, places=6)
        self.assertAlmostEqual(without_standing[2]["sum"], 0.410048 + 0.387661, places=6)

    def test_legacy_history_without_costs_is_skipped_gracefully(self):
        legacy = {
            "1": {"start": "2026-12-16T00:00:00+00:00", "end": "2026-12-17T00:00:00+00:00", "value": "0.200"},
        }
        legacy.update(data.normalize(self.daily_nodes[:1], now=self.now))
        stats = data.cumulative_cost(legacy, include_standing=True)
        self.assertEqual(len(stats), 2)
        self.assertAlmostEqual(stats[1]["sum"], 0.526239, places=6)

    def test_hourly_normalization_and_cumulative_cost(self):
        hourly_nodes = [
            {
                "source": "Amphio",
                "startAt": "2026-12-19T07:00:00+00:00",
                "endAt": "2026-12-19T08:00:00+00:00",
                "value": "0.152",
                "unit": "m3",
                "metaData": {
                    "extras": [],
                    "statistics": [
                        {"type": "STANDING_CHARGE_COST", "costInclTax": {"estimatedAmount": "0.4841", "costCurrency": "GBP"}},
                        {"type": "CONSUMPTION_COST", "costInclTax": {"estimatedAmount": "17.9102", "costCurrency": "GBP"}},
                    ],
                },
            },
            {
                "source": "Amphio",
                "startAt": "2026-12-19T08:00:00+00:00",
                "endAt": "2026-12-19T09:00:00+00:00",
                "value": "0.100",
                "unit": "m3",
                "metaData": {
                    "extras": [],
                    "statistics": [
                        {"type": "STANDING_CHARGE_COST", "costInclTax": {"estimatedAmount": "0.4841", "costCurrency": "GBP"}},
                        {"type": "CONSUMPTION_COST", "costInclTax": {"estimatedAmount": "11.7830", "costCurrency": "GBP"}},
                    ],
                },
            },
        ]
        normalized = data.normalize(hourly_nodes, hourly=True, now=self.now)
        self.assertEqual(len(normalized), 2)
        usage_stats = data.cumulative(normalized, "L")
        cost_stats = data.cumulative_cost(normalized, include_standing=True)
        self.assertEqual(usage_stats[1]["start"], datetime(2026, 12, 19, 7, 0, tzinfo=timezone.utc))
        self.assertEqual(usage_stats[1]["state"], 152.0)
        self.assertEqual(usage_stats[2]["sum"], 252.0)
        self.assertAlmostEqual(cost_stats[1]["state"], 0.183943, places=6)
        self.assertAlmostEqual(cost_stats[2]["sum"], 0.183943 + 0.122671, places=6)

    def test_negative_cost_rejected(self):
        bad = [
            {
                "source": "Amphio",
                "startAt": "2026-12-17T00:00:00+00:00",
                "endAt": "2026-12-18T00:00:00+00:00",
                "value": "0.100",
                "unit": "m3",
                "metaData": {
                    "statistics": [
                        {"type": "CONSUMPTION_COST", "costInclTax": {"estimatedAmount": "-5.0", "costCurrency": "GBP"}}
                    ]
                },
            }
        ]
        with self.assertRaises(ValueError):
            data.normalize(bad, now=self.now)


if __name__ == "__main__":
    unittest.main()
