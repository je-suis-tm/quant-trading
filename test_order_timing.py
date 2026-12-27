"""Offline regressions for order timing and sizing."""
import runpy
import unittest
from pathlib import Path
from unittest.mock import patch

import matplotlib.pyplot as plt
import pandas as pd


def script(name):
    return runpy.run_path(str(Path(__file__).with_name(name + " backtest.py")))


class OrderTests(unittest.TestCase):
    def test_shooting_star_waits_for_confirmation(self):
        star = script("Shooting Star")
        candles = pd.DataFrame({
            "Open":  [110, 111, 103, 102, 98, 55],
            "High":  [111, 112, 108, 104, 99, 900],
            "Low":   [99, 100, 102, 98, 89, 50],
            "Close": [100, 101, 102, 99, 90, 89],
        }, index=pd.date_range("2024-01-01", periods=6))

        def signals(frame):
            return star["signal_generation"](frame, star["shooting_star"])["signals"]

        result = signals(candles)
        self.assertEqual(result.tolist(), [0, 0, 0, -1, 1, 0])
        for end in range(1, len(candles)):
            pd.testing.assert_series_equal(signals(candles.iloc[:end]), result.iloc[:end])

        # Without a stop, the last open position expires after two more bars.
        timed = star["signal_generation"](
            candles, star["shooting_star"], holding_period=2, stop_threshold=1
        )
        self.assertEqual(timed.positions.tolist(), [0, 0, 0, -1, -1, 0])

    @patch.object(plt, "show")
    def test_pair_sizes_are_fixed_until_exit(self, show):
        portfolio = script("Pair trading")["portfolio"]
        data = pd.DataFrame({
            "asset1": [100, 110, 120, 200, 500],
            "asset2": [50, 45, 40, 80, 600],
            "positions1": [1, 0, -1, -1, 1],
            "positions2": [-1, 0, 1, 1, -1],
            "z": 0, "z upper limit": 1, "z lower limit": -1,
        })
        self.addCleanup(plt.close, "all")
        early = portfolio(data.iloc[:3].copy())
        full = portfolio(data.copy())
        pd.testing.assert_frame_equal(early, full.iloc[:3])
        self.assertEqual(full.holdings1.tolist(), [20000, 22000, 0, -20000, 0])
        self.assertEqual(full.holdings2.tolist(), [-20000, -18000, 0, 20000, 0])
        self.assertEqual(full.cash1.iloc[2], 24000)
        self.assertEqual(full.cash2.iloc[2], 24000)

        # A direct reversal closes the old quantity and opens the new one
        # at the current price, even when there is no intervening flat bar.
        data["positions1"] = [float("nan"), 1, -2, 0, 1]
        data["positions2"] = -data["positions1"]
        reversal = portfolio(data)
        self.assertEqual(reversal.holdings1.tolist(), [0, 19910, -19920, -33200, 0])
        self.assertEqual(reversal.cash1.iloc[2], 20000 - 181 * 110 + 347 * 120)
