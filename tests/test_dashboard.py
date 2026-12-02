import unittest
from unittest.mock import patch
from types import SimpleNamespace

from hoopscout.dashboard import ApiGate, execute_ai, local_result, radar_chart
from hoopscout.data import load_players
from hoopscout.groq_client import safe_error_details


class DashboardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.players = load_players()

    def test_local_matches_filters_and_radar_preserves_missing(self):
        filters = dict(style="scoring", position=["SG"], max_salary=15000000, max_age=27, min_games=20)
        result = local_result(self.players, filters)
        self.assertEqual(result["mode"], "local")
        self.assertEqual(result["agent_outputs"], {})
        self.assertTrue(all(p["salary"] <= 15000000 and p["age"] <= 27 for p in result["shortlist"]))
        missing = self.players.loc[self.players['3p_pct'].isna()].player_id.iloc[0]
        fig = radar_chart(self.players, [missing], 0)
        self.assertIsNone(fig.data[0].r[5])
        self.assertFalse(fig.data[0].connectgaps)

    def test_cache_cooldown_and_busy_make_no_extra_calls(self):
        gate, cache = ApiGate(), {}
        with patch("hoopscout.agents.RecruitmentSystem.run", return_value={"status": "completed"}) as run:
            execute_ai("one", self.players, gate, cache)
            self.assertTrue(execute_ai("one", self.players, gate, cache)["reused"])
            self.assertEqual(execute_ai("two", self.players, gate, cache)["error"], "local_cooldown")
            gate.lock.acquire()
            try:
                self.assertEqual(execute_ai("three", self.players, gate, cache)["error"], "busy")
            finally:
                gate.lock.release()
            self.assertEqual(run.call_count, 1)

    def test_rate_details_are_exact_or_unspecified_and_allowlisted(self):
        error = RuntimeError("not displayed")
        error.status_code = 429
        error.body = {"error": {"message": "Rate limit reached on tokens per minute (TPM). Limit 8000, Used 7000, Requested 2000.", "code": "rate_limit_exceeded"}}
        error.response = SimpleNamespace(headers={"retry-after": "30", "x-ratelimit-remaining-tokens": "0", "Authorization": "secret", "set-cookie": "secret"})
        details = safe_error_details(error)
        self.assertEqual(details["limit_type"], "tokens_per_minute")
        self.assertEqual(details["retry-after"], "30")
        self.assertNotIn("Authorization", details)
        self.assertNotIn("set-cookie", details)
        error.body = {}
        self.assertEqual(safe_error_details(error)["limit_type"], "unspecified")


if __name__ == "__main__":
    unittest.main()
