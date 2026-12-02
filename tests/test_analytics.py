import unittest

import pandas as pd

from hoopscout.analytics import STYLES, compare_players, filter_players, rank_players
from hoopscout.data import load_players


def fixture():
    return pd.DataFrame({
        "player_id": ["a", "b", "c", "d"], "player_name": ["A", "B", "C", "D"],
        "position": ["PG-SG", "SG", "C", "PF"], "salary": [10, 20, 30, 5],
        "age": [20, 25, 30, 19], "gp": [20, 40, 60, 19],
        "pts": [0., 10., 20., 100.], "ts_pct": [0.4, 0.5, 0.6, 1.],
        "ft": [0., 2., 4., 10.], "ast": [5., 5., 5., 10.],
        "ast_pct": [20., 20., 20., 40.], "tov": [1., 2., 3., 8.],
    })


class AnalyticsTests(unittest.TestCase):
    def test_inclusive_filters_and_compound_positions(self):
        data = fixture()
        result = filter_players(data, position=" sg ", max_salary=10, max_age=20)
        self.assertEqual(result.player_id.tolist(), ["a"])
        self.assertEqual(filter_players(data, position=["PG", "C"]).player_id.tolist(), ["a", "c"])
        self.assertEqual(filter_players(data, position="PG-SG").player_id.tolist(), ["a", "b"])
        self.assertEqual(len(filter_players(data, min_games=19)), 4)

    def test_known_scores_and_breakdown(self):
        result = rank_players(fixture(), "scoring")
        self.assertEqual(result.players.player_id.tolist(), ["c", "b", "a"])
        for actual, expected in zip(result.players.ranking_score, [100, 50, 0]):
            self.assertAlmostEqual(actual, expected)
        sums = result.breakdown.groupby("player_id").contribution.sum()
        for row in result.players.itertuples():
            self.assertAlmostEqual(sums[row.player_id], row.ranking_score)
        self.assertEqual(result.reference_count, 3)

    def test_salary_filter_does_not_change_normalization(self):
        result = rank_players(fixture(), "scoring", max_salary=20, max_age=25)
        self.assertEqual(result.players.player_id.tolist(), ["b", "a"])
        self.assertAlmostEqual(result.players.ranking_score.iloc[0], 50)
        self.assertTrue((result.players.salary <= 20).all())

    def test_lower_turnovers_is_better_and_constant_metrics_neutral(self):
        result = rank_players(fixture(), "playmaking")
        self.assertEqual(result.players.player_id.tolist(), ["a", "b", "c"])
        self.assertAlmostEqual(result.players.ranking_score.iloc[0], 57.5)
        self.assertTrue((result.breakdown.loc[result.breakdown.metric == "ast", "normalized_score"] == 0.5).all())

    def test_missing_metrics_are_not_imputed_or_reweighted(self):
        data = fixture()
        data.loc[2, "ts_pct"] = float("nan")
        original = data.copy(deep=True)
        result = rank_players(data, "scoring")
        self.assertEqual(result.unscored.player_id.tolist(), ["c"])
        self.assertEqual(result.unscored.missing_metrics.iloc[0], ["ts_pct"])
        self.assertNotIn("c", result.players.player_id.tolist())
        pd.testing.assert_frame_equal(data, original)
        data["ts_pct"] = float("nan")
        result = rank_players(data, "scoring")
        self.assertTrue(result.players.empty)
        self.assertEqual(len(result.unscored), 3)

    def test_empty_filters_and_empty_input_have_stable_schema(self):
        for data, options in [(fixture(), {"max_salary": 0}), (fixture().iloc[:0], {})]:
            result = rank_players(data, "scoring", **options)
            self.assertTrue(result.players.empty)
            self.assertIn("ranking_score", result.players)
            self.assertIn("contribution", result.breakdown)
            self.assertEqual(result.message, "No players match the filters.")

    def test_singleton_and_ties(self):
        result = rank_players(fixture().iloc[:1], "scoring")
        self.assertAlmostEqual(result.players.ranking_score.iloc[0], 50)
        data = fixture().iloc[:3].copy()
        data[["pts", "ts_pct", "ft"]] = [10., 0.5, 2.]
        data["salary"] = [20, 10, 10]
        result = rank_players(data.sample(frac=1, random_state=1), "scoring", top_n=2)
        self.assertEqual(result.players.player_id.tolist(), ["b", "c"])

    def test_invalid_inputs(self):
        for options in [{"max_salary": -1}, {"max_age": float("nan")}, {"max_salary": float("inf")},
                        {"min_games": 2.5}, {"min_games": None}, {"max_age": "25"},
                        {"min_games": True}, {"position": "Guard"}, {"position": []},
                        {"position": 3}, {"style": "magic"}, {"style": None},
                        {"top_n": 0}, {"top_n": 1.5}]:
            with self.subTest(options=options), self.assertRaises(ValueError):
                rank_players(fixture(), **options)

    def test_bad_data(self):
        for data in [fixture().drop(columns="pts"), pd.concat([fixture(), fixture()])]:
            with self.assertRaises(ValueError):
                rank_players(data, "scoring")
        data = fixture()
        data.loc[0, "pts"] = float("inf")
        with self.assertRaisesRegex(ValueError, "non-finite"):
            rank_players(data, "scoring")

    def test_unknown_filter_values_do_not_qualify(self):
        data = fixture().astype({"salary": "Float64", "age": "Float64", "gp": "Float64"})
        data.loc[0, "salary"] = pd.NA
        data.loc[1, "age"] = pd.NA
        data.loc[2, "gp"] = pd.NA
        self.assertTrue(filter_players(data).empty)

    def test_comparison_uses_full_population(self):
        result = compare_players(fixture(), ["a", "b"], "scoring")
        self.assertEqual(result.players.player_id.tolist(), ["b", "a"])
        self.assertEqual(result.players.population_rank.tolist(), [2, 3])
        self.assertAlmostEqual(result.players.ranking_score.iloc[0], 50)
        self.assertEqual(set(result.breakdown.player_id), {"a", "b"})
        for ids in [["a"], ["a", "a"], ["a", "unknown"], ["a", "d"], "ab"]:
            with self.subTest(ids=ids), self.assertRaises(ValueError):
                compare_players(fixture(), ids, "scoring")

    def test_comparison_exposes_missing_metrics(self):
        data = fixture()
        data.loc[0, "ts_pct"] = float("nan")
        result = compare_players(data, ["a", "b"], "scoring")
        self.assertEqual(result.unscored.player_id.tolist(), ["a"])
        self.assertEqual(result.players.player_id.tolist(), ["b"])

    def test_real_dataset_all_styles(self):
        data = load_players()
        original = data.copy(deep=True)
        for style, metrics in STYLES.items():
            with self.subTest(style=style):
                self.assertAlmostEqual(sum(w for w, _ in metrics.values()), 1)
                result = rank_players(data, style, max_salary=20_000_000, max_age=30)
                self.assertEqual(len(result.players), 5)
                self.assertTrue(result.players.ranking_score.between(0, 100).all())
                self.assertTrue(result.players.ranking_score.is_monotonic_decreasing)
                self.assertTrue((result.players.salary <= 20_000_000).all())
                self.assertTrue((result.players.age <= 30).all())
                self.assertTrue((result.players.gp >= 20).all())
                self.assertFalse(result.players[list(metrics)].isna().any().any())
        result = rank_players(data, "three-point shooting", min_games=0)
        self.assertEqual(len(result.unscored), 13)
        pd.testing.assert_frame_equal(data, original)


if __name__ == "__main__":
    unittest.main()
