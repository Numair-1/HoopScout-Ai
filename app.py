"""Streamlit interface for the verified HoopScout AI backend."""
import os

import pandas as pd
import plotly.express as px
import streamlit as st

from hoopscout.agents import NOTICE, RecruitmentSystem, redact
from hoopscout.analytics import STYLES, compare_players, rank_players
from hoopscout.data import load_players
from hoopscout.groq_client import load_env

st.set_page_config(page_title="HoopScout AI", page_icon="🏀", layout="wide")


@st.cache_data(show_spinner=False)
def dataset():
    return load_players()


def configure_credentials():
    # App-owner secrets only; never accept keys from visitors or display values.
    try:
        for name in ("GROQ_API_KEY", "GROQ_MODEL"):
            if name in st.secrets:
                os.environ.setdefault(name, str(st.secrets[name]))
    except (FileNotFoundError, KeyError):
        pass
    load_env()
    key = os.environ.get("GROQ_API_KEY", "").strip()
    return bool(key and key != "your_groq_api_key_here")


def manual_request(filters):
    positions = ", ".join(filters["position"]) if filters["position"] else "any position"
    return (f"Find players at {positions}, with salary at most {filters['max_salary']} dollars, "
            f"age at most {filters['max_age']}, at least {filters['min_games']} games played, "
            f"for the {filters['style']} playing style. Use historical 2022-23 data.")


def player_table(frame):
    columns = [c for c in ["rank", "player_name", "position", "age", "gp", "salary",
                           "ranking_score", "pts", "ast", "trb", "stl", "blk", "3p", "3p_pct"] if c in frame]
    display = frame[columns].copy()
    if "3p_pct" in display:
        display["3p_pct"] = display["3p_pct"] * 100
    st.dataframe(display, hide_index=True, use_container_width=True, column_config={
        "rank": "Rank", "player_name": "Player", "position": "Position", "age": "Age", "gp": "Games",
        "salary": st.column_config.NumberColumn("Salary (USD)", format="$%,d"),
        "ranking_score": st.column_config.NumberColumn("Score / 100", format="%.2f"),
        "3p_pct": st.column_config.NumberColumn("3P %", format="%.1f%%"),
        "pts": "PTS", "ast": "AST", "trb": "REB", "stl": "STL", "blk": "BLK", "3p": "3PM",
    })


def evidence_text(fact):
    category = fact.get("category")
    if category in ("strength", "weakness"):
        return (f"{fact['metric']}: {fact['value']:.3g} · normalized {fact['normalized_score']:.2f} "
                f"· score contribution {fact['contribution']:.2f}. {fact['interpretation']}.")
    if category == "suitability":
        return f"{fact['style'].capitalize()} score: {fact['score']:.2f}/100 across {fact['games']} games."
    if category == "affordability":
        text = f"Historical salary: ${fact['salary']:,.0f}. "
        return text + (f"Budget headroom: ${fact['headroom']:,.0f}." if fact['headroom'] is not None else "No salary budget specified.")
    if category == "value":
        ratio = fact.get("score_per_salary_million")
        return "Value ratio unavailable." if ratio is None else f"{ratio:.2f} ranking-score points per $1M salary (a comparison heuristic)."
    return "Evidence unavailable."


def show_findings(result):
    st.subheader("Agent findings")
    outputs = result.get("agent_outputs", {})
    names = {p["player_id"]: p["player_name"] for p in result.get("shortlist", [])}
    facts = result.get("evidence", {})
    for role, label in [("scout", "Scout"), ("performance", "Performance Analyst"),
                        ("financial", "Financial Analyst"), ("manager", "Recruitment Manager")]:
        with st.expander(label, expanded=False):
            output = outputs.get(role, result.get(role))
            if not output:
                st.caption("Not executed for this request.")
            elif role == "scout":
                st.write("Interpreted recruitment filters (inclusive analytics limits):")
                st.json(result.get("filters", {}))
                if output.get("clarification"):
                    st.text(output["clarification"])
            elif role in ("performance", "financial") and facts:
                for player in output.get("players", []):
                    st.write(names.get(player["player_id"], player["player_id"]))
                    for category, reference in player.items():
                        if category != "player_id" and reference in facts:
                            st.text(f"{category.capitalize()}: {evidence_text(facts[reference])}")
                if role == "financial" and output.get("value_pick"):
                    st.info("Value candidate: " + names.get(output["value_pick"], output["value_pick"]))
            elif role == "manager" and result.get("recommendation"):
                recommendation = result["recommendation"]
                st.write("Recommended player: " + names.get(recommendation["player_id"], recommendation["player_id"]))
                st.text(recommendation["reason"])
                for reference in recommendation["evidence_ids"]:
                    st.text(evidence_text(facts[reference]))
            else:
                st.json(output)


def show_result(result, players):
    st.divider()
    st.subheader("Recruitment results")
    st.caption("Approved request")
    st.text(st.session_state.get("executed_request", ""))
    status = result.get("status")
    if status == "completed":
        shortlist = pd.DataFrame(result["shortlist"])
        st.success(f"{len(shortlist)} verified recommendations · {result['filters']['style']}")
        player_table(shortlist)
        st.caption("Box-score statistics are per game. Scores reflect the selected style, not a probability of success.")
        st.subheader("Performance versus salary")
        figure = px.scatter(shortlist, x="salary", y="ranking_score", color="position",
                            hover_name="player_name", hover_data=["age", "gp"],
                            labels={"salary": "Historical salary (USD)", "ranking_score": "Style score / 100", "position": "Position"})
        figure.update_traces(marker_size=13)
        figure.update_layout(height=360, margin=dict(l=10, r=10, t=10, b=10))
        figure.update_xaxes(tickprefix="$", tickformat="~s")
        st.plotly_chart(figure, use_container_width=True)
        st.subheader("Compare players")
        names = dict(zip(shortlist.player_id, shortlist.player_name))
        selected = st.multiselect("Players to compare", list(names), default=list(names)[:2],
                                  format_func=names.get, key=f"comparison_{st.session_state.get('run_number', 0)}")
        if len(selected) >= 2:
            comparison = compare_players(players, selected, result["filters"]["style"],
                                         min_games=result["filters"]["min_games"])
            player_table(comparison.players)
        else:
            st.caption("Select at least two players to compare.")
        with st.expander("Scoring breakdowns"):
            st.dataframe(pd.DataFrame(result["breakdown"]), hide_index=True, use_container_width=True)
    elif status == "clarification":
        st.warning(result.get("question", "Please clarify your recruitment requirements."))
        st.caption("Update the request, prepare it again, and approve the revised request.")
    elif status == "empty":
        st.info(result.get("message", "No eligible players match these requirements."))
    else:
        messages = {"missing_api_key": "Configure GROQ_API_KEY privately in .env or Streamlit Cloud Secrets.",
                    "rate_limit": "Groq's free-tier limit was reached. Wait before preparing another run.",
                    "authentication": "The configured Groq key was rejected. Check the server's private configuration.",
                    "verification_failed": "The agent output could not be verified. No recommendation was published."}
        st.error(messages.get(result.get("error"), "Recruitment could not complete. No recommendation was published. Please check configuration or try again later."))
        st.caption("Status: " + result.get("error", "unexpected_error"))
    if result.get("unscored"):
        with st.expander("Players excluded for missing statistics"):
            st.dataframe(pd.DataFrame(result["unscored"])[["player_name", "missing_metrics"]], hide_index=True)
    show_findings(result)
    with st.expander("Execution trace"):
        st.json(result.get("trace", []))
        if result.get("flags"):
            st.write("Verification flags")
            st.json(result["flags"])


def main():
    st.title("HoopScout AI")
    st.write("A focused recruitment shortlist, supported by statistics and four specialized agents.")
    st.caption(NOTICE)
    try:
        ready = configure_credentials()
        players = dataset()
    except Exception:
        st.error("Could not load the dataset or private configuration. Check data/processed/players.csv and your server settings.")
        return
    if not ready:
        st.warning("AI execution is unavailable until the app owner configures GROQ_API_KEY privately. You can still prepare a request.")
    mode = st.radio("Recruitment input", ["Natural language", "Manual filters"], horizontal=True)
    with st.form("recruitment_request"):
        filters = None
        if mode == "Natural language":
            request = st.text_area("What kind of player do you need?", max_chars=4000, height=100,
                                   placeholder="Find shooting guards under 28 with salaries below $15 million who are strong three-point shooters.")
        else:
            a, b, c = st.columns(3)
            with a:
                position = st.multiselect("Positions (any when empty)", ["PG", "SG", "SF", "PF", "C"])
                style = st.selectbox("Playing style", list(STYLES), index=list(STYLES).index("balanced performance"))
            with b:
                salary = st.number_input("Maximum salary (USD, inclusive)", min_value=0, value=15000000, step=100000)
                age = st.number_input("Maximum age (inclusive)", min_value=0, value=27, step=1)
            with c:
                games = st.number_input("Minimum games played", min_value=0, value=20, step=1)
                st.caption("Multi-position players match any selected position.")
            filters = dict(position=position or None, max_salary=salary, max_age=age, min_games=games, style=style)
            request = manual_request(filters)
        prepare = st.form_submit_button("Review request", type="primary")
    if prepare:
        if not request.strip():
            st.warning("Enter a recruitment request before reviewing.")
        else:
            st.session_state.pending = {"request": request.strip(), "filters": filters}
            st.session_state.approved = False
    pending = st.session_state.get("pending")
    if pending:
        st.subheader("Review and approve")
        st.text(pending["request"])
        st.caption("Execution sends this request and relevant historical statistics to Groq. Normally four calls, with at most one correction call. Editing the form does not change this prepared request until you select Review request again.")
        approved = st.checkbox("I approve this request and authorize recruitment execution.", key="approved")
        execute = st.button("Run recruitment", type="primary", disabled=not approved or not ready)
        if execute:
            # Consume approval first; comparison changes and reruns never repeat API work.
            st.session_state.pop("pending", None)
            st.session_state.executed_request = pending["request"]
            st.session_state.run_number = st.session_state.get("run_number", 0) + 1
            with st.spinner("Scout, Performance, Financial and Manager agents are reviewing the request…"):
                try:
                    result = RecruitmentSystem().run(pending["request"], players)
                    if result.get("status") == "completed" and pending["filters"] is not None:
                        expected = rank_players(players, **pending["filters"])
                        actual_filters = result.get("filters", {})
                        same_filters = all(actual_filters.get(k) == v for k, v in pending["filters"].items() if k != "position")
                        same_filters &= set(actual_filters.get("position") or []) == set(pending["filters"]["position"] or [])
                        if not same_filters or [p["player_id"] for p in result["shortlist"]] != expected.players.player_id.tolist():
                            result = {"status": "error", "error": "verification_failed", "trace": result.get("trace", []),
                                      "flags": [{"issue": "Manual filters did not match the agent shortlist"}]}
                    st.session_state.result = redact(result)
                except Exception:
                    st.session_state.result = {"status": "error", "error": "unexpected_error", "trace": []}
            st.rerun()
    if "result" in st.session_state:
        show_result(st.session_state.result, players)


if __name__ == "__main__":
    main()
