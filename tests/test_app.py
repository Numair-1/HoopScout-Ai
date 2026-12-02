"""Essential UI checks. Recruitment is always mocked; no Groq calls."""
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest
import streamlit as st

from hoopscout.agents import RecruitmentSystem
from hoopscout.data import load_players
from tests.test_agents import FakeClient, REQUEST

APP = Path(__file__).resolve().parents[1] / "app.py"


def widget(elements, label):
    return next(item for item in elements if item.label == label)


class FrontendTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = RecruitmentSystem(FakeClient()).run(REQUEST, load_players())

    def setUp(self):
        st.cache_resource.clear()
        self.environment = patch.dict(os.environ, {"GROQ_API_KEY": "test-placeholder"})
        self.environment.start()
        self.addCleanup(self.environment.stop)

    def prepare(self, app):
        app.text_area[0].set_value(REQUEST)
        widget(app.button, "Review request").click().run()
        self.assertFalse(app.exception)

    def execute(self, app):
        app.checkbox(key="approved").check().run()
        widget(app.button, "Run recruitment").click().run()
        self.assertFalse(app.exception)

    def test_approval_results_comparison_and_no_repeat_calls(self):
        with patch("hoopscout.agents.RecruitmentSystem.run", return_value=self.result) as run:
            app = AppTest.from_file(str(APP), default_timeout=15).run()
            self.assertFalse(app.exception)
            self.assertEqual(app.title[0].value, "HoopScout AI")
            run.assert_not_called()
            self.prepare(app)
            self.assertTrue(widget(app.button, "Run recruitment").disabled)
            run.assert_not_called()
            self.execute(app)
            self.assertEqual(run.call_count, 1)
            self.assertGreaterEqual(len(app.dataframe), 3)
            self.assertGreaterEqual(len(app.get("plotly_chart")), 2)
            self.assertTrue(any(e.label == "Execution trace" for e in app.expander))
            self.assertTrue(any(e.label == "Recruitment Manager" for e in app.expander))
            app.multiselect[0].set_value([p["player_id"] for p in self.result["shortlist"][:3]]).run()
            self.assertFalse(app.exception)
            self.assertEqual(run.call_count, 1)
            self.prepare(app)
            self.assertTrue(widget(app.button, "Run recruitment").disabled)

    def test_manual_filters_require_review_and_mismatch_is_rejected(self):
        with patch("hoopscout.agents.RecruitmentSystem.run", return_value=self.result) as run:
            app = AppTest.from_file(str(APP), default_timeout=15).run()
            widget(app.radio, "Recruitment input").set_value("Manual filters").run()
            widget(app.button, "Review request").click().run()
            run.assert_not_called()
            self.assertTrue(widget(app.button, "Run recruitment").disabled)
            self.execute(app)
            self.assertTrue(app.error)
            self.assertEqual(app.session_state["result"]["error"], "verification_failed")
            widget(app.number_input, "Maximum salary (USD, inclusive)").set_value(20000000)
            widget(app.number_input, "Maximum age (inclusive)").set_value(30)
            widget(app.selectbox, "Playing style").set_value("scoring")
            st.cache_resource.clear()
            widget(app.button, "Review request").click().run()
            self.execute(app)
            self.assertEqual(app.session_state["result"]["status"], "completed")

    def test_empty_clarification_and_api_error(self):
        for result in [
            {"status": "empty", "message": "No players match the filters.", "trace": []},
            {"status": "clarification", "question": "Please specify a budget.", "trace": []},
            {"status": "error", "error": "rate_limit", "trace": []},
        ]:
            with self.subTest(status=result["status"]), patch("hoopscout.agents.RecruitmentSystem.run", return_value=result):
                app = AppTest.from_file(str(APP), default_timeout=15).run()
                self.prepare(app)
                self.execute(app)
                self.assertTrue(app.info or app.warning or app.error)

    def test_missing_key_disables_execution(self):
        with patch.dict(os.environ, {"GROQ_API_KEY": ""}), patch("hoopscout.agents.RecruitmentSystem.run") as run:
            app = AppTest.from_file(str(APP), default_timeout=15).run()
            self.prepare(app)
            app.checkbox(key="approved").check().run()
            self.assertTrue(widget(app.button, "Run recruitment").disabled)
            run.assert_not_called()

    def test_local_mode_and_explorer_work_without_api(self):
        with patch.dict(os.environ, {"GROQ_API_KEY": ""}), patch("hoopscout.agents.RecruitmentSystem.run") as run:
            app = AppTest.from_file(str(APP), default_timeout=15).run()
            widget(app.radio, "Execution mode").set_value("Local analytics (no API)").run()
            widget(app.button, "Review request").click().run()
            self.execute(app)
            self.assertEqual(app.session_state["result"]["mode"], "local")
            self.assertTrue(app.success)
            widget(app.radio, "Workspace").set_value("Player explorer").run()
            self.assertFalse(app.exception)
            widget(app.text_input, "Search player").set_value("Curry").run()
            self.assertFalse(app.exception)
            self.assertTrue(app.dataframe)
            run.assert_not_called()

    def test_rate_limit_diagnostics_and_approved_local_fallback(self):
        error = {"status": "error", "error": "rate_limit", "trace": [],
                 "provider_error": {"limit_type": "tokens_per_minute", "retry-after": "2"}}
        with patch("hoopscout.agents.RecruitmentSystem.run", return_value=error) as run:
            app = AppTest.from_file(str(APP), default_timeout=15).run()
            self.prepare(app)
            self.execute(app)
            self.assertTrue(any(e.label == "Sanitized provider diagnostics" for e in app.expander))
            widget(app.button, "Prepare local analytics fallback").click().run()
            self.assertFalse(app.exception)
            widget(app.button, "Review request").click().run()
            self.assertTrue(widget(app.button, "Run recruitment").disabled)
            self.execute(app)
            self.assertEqual(app.session_state["result"]["mode"], "local")
            self.assertEqual(run.call_count, 1)


if __name__ == "__main__":
    unittest.main()
