"""Streamlit interface for the verified HoopScout AI backend."""
import os
import html

import pandas as pd
import plotly.express as px
import streamlit as st

from hoopscout.agents import NOTICE, RecruitmentSystem, redact
from hoopscout.analytics import STYLES, compare_players, rank_players
from hoopscout.data import load_players
from hoopscout.groq_client import load_env
from hoopscout.dashboard import ApiGate, execute_ai, local_result, radar_chart, salary_chart

st.set_page_config(page_title="HoopScout AI", page_icon="🏀", layout="wide")


@st.cache_data(show_spinner=False)
def dataset():
    return load_players()


@st.cache_resource
def api_gate():
    return ApiGate()


def design():
    st.markdown("""<style>
    .stApp {background:radial-gradient(ellipse at 90% 0%,#162943 0%,#0A1323 55%);}
    .block-container {max-width:1440px;padding-top:4rem;}
    h1 {font-weight:800!important;letter-spacing:-1.7px!important;}
    h2,h3 {letter-spacing:-.5px;}
    [data-testid="stSidebar"] {background:#0D192B;border-right:1px solid #22314A;}
    [data-testid="stMetric"] {background:#101E33;border:1px solid #263650;padding:16px;border-radius:12px;}
    [data-testid="stForm"] {background:#101D31;border:1px solid #2A3C56;border-radius:16px;}
    .eyebrow {color:#50DDC4;letter-spacing:2px;font-size:12px;font-weight:700;margin-bottom:8px;}
    .profile {background:linear-gradient(145deg,#182B45,#111F34);border:1px solid #30425C;
      border-top:3px solid #50DDC4;border-radius:14px;padding:20px;margin-bottom:18px;min-height:230px;}
    .profile h3 {font-size:21px;margin:9px 0 4px;color:#F1F5FB;}
    .profile .meta {color:#A9BCD4;font-size:13px;}
    .profile .salary {color:#FFAC76;font-size:19px;font-weight:700;margin:12px 0;}
    .stat-grid {display:grid;grid-template-columns:repeat(4,1fr);gap:6px;margin-top:15px;border-top:1px solid #30425C;padding-top:13px;}
    .stat-grid b {display:block;color:#F2F7FF;font-size:18px;}.stat-grid span{font-size:10px;color:#A9BCD4;letter-spacing:.6px;}
    .rank-badge{color:#50DDC4;font-size:12px;font-weight:700;letter-spacing:1px;}
    </style>""", unsafe_allow_html=True)


def profile_cards(frame):
    for start in range(0, min(len(frame), 5), 3):
        columns = st.columns(min(3, len(frame) - start))
        for col, (_, player) in zip(columns, frame.iloc[start:start + 3].iterrows()):
            def stat(key, percent=False):
                value = player.get(key)
                return "—" if pd.isna(value) else f"{value * (100 if percent else 1):.1f}" + ("%" if percent else "")
            with col:
                name = html.escape(str(player.player_name))
                meta = html.escape(f"{player.team}  ·  {player.position}  ·  Age {int(player.age)}")
                score = f" · SCORE {player.ranking_score:.1f}" if "ranking_score" in player else ""
                st.markdown(f'''<div class="profile"><div class="rank-badge">#{start + columns.index(col) + 1}{score}</div>
                  <h3>{name}</h3><div class="meta">{meta}</div><div class="salary">${player.salary:,.0f}</div>
                  <div class="meta">{int(player.gp)} games · historical annual salary</div>
                  <div class="stat-grid"><div><b>{stat('pts')}</b><span>PPG</span></div>
                  <div><b>{stat('trb')}</b><span>RPG</span></div><div><b>{stat('ast')}</b><span>APG</span></div>
                  <div><b>{stat('3p_pct', True)}</b><span>3P%</span></div></div></div>''', unsafe_allow_html=True)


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
    st.dataframe(display, hide_index=True, width="stretch", column_config={
        "rank": "Rank", "player_name": "Player", "position": "Position", "age": "Age", "gp": "Games",
        "salary": st.column_config.NumberColumn("Salary (USD)", format="dollar"),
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
    if result.get("mode") == "local":
        st.info("Local analytics only. The four AI agents were not called; these are deterministic Pandas rankings, not AI-reviewed recommendations.")
        return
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
        label = "Local analytics · no API calls" if result.get("mode") == "local" else "Four-agent reviewed shortlist"
        st.success(f"{label} · {result['filters']['style']}")
        if result.get("reused"):
            st.caption("Reused this session's identical completed request. No new API calls.")
        profile_cards(shortlist)
        player_table(shortlist)
        st.caption("Box-score statistics are per game. Scores reflect the selected style, not a probability of success.")
        st.subheader("Performance versus salary")
        st.plotly_chart(salary_chart(shortlist), width="stretch")
        st.caption("Bubble size = games played. Score reflects the selected statistical style; salary is not part of the score.")
        st.subheader("Compare players")
        names = dict(zip(shortlist.player_id, shortlist.player_name))
        selected = st.multiselect("Players to compare", list(names), default=list(names)[:2],
                                  format_func=names.get, key=f"comparison_{st.session_state.get('run_number', 0)}")
        if len(selected) >= 2:
            comparison = compare_players(players, selected, result["filters"]["style"],
                                         min_games=result["filters"]["min_games"])
            player_table(comparison.players)
            st.plotly_chart(radar_chart(players, selected, result["filters"]["min_games"]), width="stretch")
            st.caption("Radar: observed-stat percentiles among players meeting the games threshold, up to four players. Missing values stay missing. These are not ranking-score components; three-point raw values are fractions.")
        else:
            st.caption("Select at least two players to compare.")
        with st.expander("Scoring breakdowns"):
            st.dataframe(pd.DataFrame(result["breakdown"]), hide_index=True, width="stretch")
    elif status == "clarification":
        st.warning(result.get("question", "Please clarify your recruitment requirements."))
        st.caption("Update the request, prepare it again, and approve the revised request.")
    elif status == "empty":
        st.info(result.get("message", "No eligible players match these requirements."))
    else:
        messages = {"missing_api_key": "Configure GROQ_API_KEY privately in .env or Streamlit Cloud Secrets.",
                    "rate_limit": "Groq's free-tier limit was reached. Wait before preparing another run.",
                    "local_cooldown": "AI runs are temporarily paused to protect the free-tier quota. Local analytics remains available.",
                    "busy": "Another AI run is active. Use local analytics or return shortly.",
                    "authentication": "The configured Groq key was rejected. Check the server's private configuration.",
                    "verification_failed": "The agent output could not be verified. No recommendation was published."}
        st.error(messages.get(result.get("error"), "Recruitment could not complete. No recommendation was published. Please check configuration or try again later."))
        st.caption("Status: " + result.get("error", "unexpected_error"))
        if result.get("provider_error"):
            with st.expander("Sanitized provider diagnostics"):
                st.json(result["provider_error"])
                st.caption("Only provider-supplied limits are shown. An unspecified limit is not assumed to be TPM.")
        if result.get("error") in {"rate_limit", "local_cooldown", "busy", "missing_api_key", "api_error", "authentication", "model_or_request_error", "access_denied"}:
            st.button("Prepare local analytics fallback", on_click=prepare_fallback)
            st.caption("Review manual filters before running locally. Natural-language requirements are never guessed or silently relaxed.")
    if result.get("unscored"):
        with st.expander("Players excluded for missing statistics"):
            st.dataframe(pd.DataFrame(result["unscored"])[["player_name", "missing_metrics"]], hide_index=True)
    show_findings(result)
    with st.expander("Execution trace"):
        st.json(result.get("trace", []))
        if result.get("flags"):
            st.write("Verification flags")
            st.json(result["flags"])
        if result.get("api_usage"):
            st.write("Reported API usage")
            st.dataframe(pd.DataFrame(result["api_usage"]), hide_index=True)


def clear_approval():
    st.session_state.pop("pending", None)
    st.session_state.approved = False


def prepare_fallback():
    clear_approval()
    st.session_state.engine = "Local analytics (no API)"


def explorer(players):
    st.subheader("Player explorer")
    st.caption("Interactive local analytics. No API key, tokens or AI calls required.")
    a, b, c = st.columns([2, 1, 1])
    query = a.text_input("Search player", placeholder="Player name")
    position = b.multiselect("Explore positions", ["PG", "SG", "SF", "PF", "C"])
    style = c.selectbox("Explore style", list(STYLES), index=5)
    d, e, f = st.columns(3)
    salary = d.slider("Salary ceiling ($M)", 0.0, 50.0, 50.0, 0.5)
    age = e.slider("Age ceiling", 19, 45, 45)
    games = f.slider("Games minimum", 0, 82, 20)
    ranking = rank_players(players, style, position=position or None, max_salary=salary * 1e6, max_age=age, min_games=games, top_n=len(players))
    frame = ranking.players
    if query.strip():
        frame = frame.loc[frame.player_name.str.contains(query.strip(), case=False, regex=False)]
    st.caption(f"{len(frame)} matching players · {len(ranking.unscored)} eligible players lack required style statistics")
    if frame.empty:
        st.info("No players match these filters. Try a higher budget or lower games threshold.")
        return
    st.plotly_chart(salary_chart(frame), width="stretch")
    player_table(frame)
    names = dict(zip(frame.player_id, frame.player_name))
    selected = st.multiselect("Explore comparison (up to four)", list(names), default=list(names)[:2], format_func=names.get, max_selections=4)
    if selected:
        profile_cards(frame.loc[frame.player_id.isin(selected)])
    if len(selected) >= 2:
        st.plotly_chart(radar_chart(players, selected, games), width="stretch")
        st.caption("Radar shows cohort percentiles, not absolute ability. Gaps indicate unavailable statistics.")


def main():
    design()
    st.markdown('<div class="eyebrow">2022–23 · NBA SCOUTING WORKSPACE</div>', unsafe_allow_html=True)
    st.title("HoopScout AI")
    st.write("Find the right fit. Back every decision with evidence.")
    try:
        ready = configure_credentials()
        players = dataset()
    except Exception:
        st.error("Could not load the dataset or private configuration. Check data/processed/players.csv and your server settings.")
        return
    with st.sidebar:
        st.markdown("## 🏀 HoopScout\nSCOUTING & RECRUITMENT")
        page = st.radio("Workspace", ["Recruitment", "Player explorer", "About & data"])
        st.divider()
        st.caption("DATA SNAPSHOT")
        st.write("2022–23 NBA season")
        st.caption(f"{len(players)} players · 6 playing styles")
        st.caption("Local analytics always available. AI uses the app owner's Groq quota.")
    st.caption(NOTICE)
    if page == "About & data":
        st.subheader("Evidence before opinion")
        st.write("Rankings use the existing weighted Pandas engine. Missing statistics are not invented. Defense metrics are incomplete box-score proxies, and value ratios are heuristics.")
        st.write("Shooting heatmaps are not included: this dataset contains no shot coordinates. Public shot-data candidates need player-identity and court-coordinate validation before integration.")
        st.link_button("Shot-data candidate reviewed", "https://github.com/brendanwilliam/nbaplays_2022-2023")
        st.info("Local mode performs statistical ranking only. AI mode retains Scout, Performance Analyst, Financial Analyst and Recruitment Manager, with human approval before execution.")
        return
    if page == "Player explorer":
        explorer(players)
        return
    a, b, c = st.columns(3)
    a.metric("Players in database", len(players))
    b.metric("Statistical playing styles", len(STYLES))
    c.metric("Historical season", "2022–23")
    if not ready:
        st.info("Groq is not configured. Choose Local analytics to build a shortlist without API calls.")
    engine = st.radio("Execution mode", ["AI agents (Groq)", "Local analytics (no API)"], horizontal=True, key="engine", on_change=clear_approval)
    if engine == "AI agents (Groq)":
        mode = st.radio("Recruitment input", ["Natural language", "Manual filters"], horizontal=True, on_change=clear_approval)
        if api_gate().remaining:
            st.caption(f"AI quota protection: approximately {api_gate().remaining}s before a new uncached run. Local analytics and cached results remain available.")
    else:
        mode = "Manual filters"
        st.info("Local analytics · no AI agents or API calls. Set and approve your filters below.")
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
            st.session_state.pending = {"request": request.strip(), "filters": filters, "engine": engine}
            st.session_state.approved = False
    pending = st.session_state.get("pending")
    if pending:
        st.subheader("Review and approve")
        st.text(pending["request"])
        is_local = pending["engine"] == "Local analytics (no API)"
        st.caption("Execution: " + pending["engine"])
        st.caption("Local mode stays on the server and makes no API calls. AI mode sends the request and selected historical evidence to Groq, with four calls and at most one correction. Review again after editing your draft.")
        approved = st.checkbox("I approve this request and authorize recruitment execution.", key="approved")
        execute = st.button("Run recruitment", type="primary", disabled=not approved or (not is_local and not ready))
        if execute:
            # Consume approval first; comparison changes and reruns never repeat API work.
            st.session_state.pop("pending", None)
            st.session_state.executed_request = pending["request"]
            st.session_state.run_number = st.session_state.get("run_number", 0) + 1
            with st.spinner("Calculating local rankings…" if is_local else "The four agents are reviewing your request…"):
                try:
                    if is_local:
                        result = local_result(players, pending["filters"])
                    else:
                        result = execute_ai(pending["request"], players, api_gate(), st.session_state.setdefault("ai_cache", {}))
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
