"""Offline integration and data-integrity tests; uses only unittest and Pandas."""

from pathlib import Path
import shutil
import tempfile
import unittest

import pandas as pd

from hoopscout.data import ROOT, STATS_FILE, SALARY_FILE, load_players, prepare, read_source


class DataTests(unittest.TestCase):
    def test_pipeline_round_trip_and_repeatability(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            shutil.copyfile(ROOT / "archive.zip", root / "archive.zip")
            report = prepare(root)
            output = root / "data/processed/players.csv"
            first = output.read_bytes()
            players = load_players(output)
            self.assertEqual(len(players), 467)
            self.assertEqual(players.player_id.nunique(), 467)
            self.assertEqual(report["shared_column_conflicts"], 0)
            self.assertEqual(int(players.isna().sum().sum()), 45)
            self.assertEqual(players.loc[players.player_name == "Stephen Curry", "salary"].item(), 48070014)
            self.assertTrue(pd.api.types.is_integer_dtype(players.salary))
            self.assertTrue(pd.api.types.is_numeric_dtype(players.pts))
            self.assertEqual(players.loc[players.player_name == "Russell Westbrook", "team"].item(), "LAL/LAC")
            self.assertTrue(pd.isna(players.loc[players.player_name == "Alondes Williams", "fg_pct"].item()))
            for filename in (STATS_FILE, SALARY_FILE):
                source = read_source(root / "data/raw" / filename)
                actual = players.set_index("player_name")[source.columns.drop("player_name")]
                expected = source.set_index("player_name").astype(actual.dtypes.to_dict())
                pd.testing.assert_frame_equal(actual, expected)
            prepare(root)
            self.assertEqual(first, output.read_bytes())

    def test_conflicting_sources_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            shutil.copyfile(ROOT / "archive.zip", root / "archive.zip")
            prepare(root)
            path = root / "data/raw" / SALARY_FILE
            df = pd.read_csv(path)
            df.loc[0, "Salary"] += 1
            df.to_csv(path, index=False)
            with self.assertRaisesRegex(ValueError, "disagree"):
                prepare(root)


if __name__ == "__main__":
    unittest.main()
