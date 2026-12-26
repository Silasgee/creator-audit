"""
app.py
------
AI Operations Command Center for Creator Missed Revenue Audit.
Editorial Swiss-technical UI: zero emojis, zero purple gradients, zero generic
sidebar-and-cards layout. Preserves 100% of existing Apify, Gemini/OpenAI,
and Pandas/Report functionality across 6 operational environments.
"""

from __future__ import annotations

import html
import os
import time
from datetime import datetime, timezone
from typing import Any, Dict, List

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import streamlit.components.v1 as components
from dotenv import load_dotenv

from classifier import ClassifierError, classify_comments
from report import build_audit_summary
from scraper import ScraperError, normalize_handle, scrape_creator_comments

load_dotenv()

st.set_page_config(
    page_title="CREATOR OPS // COMMAND CENTER",
    layout="wide",
    initial_sidebar_state="collapsed",
)


# ---------------------------------------------------------------------------
# Secrets & Persistent Operational State
# ---------------------------------------------------------------------------
def _get_secret(key: str) -> str:
    env_val = os.getenv(key, "")
    if env_val:
        return env_val
    try:
        return str(st.secrets.get(key, ""))
    except Exception:
        return ""


def _now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%H:%M:%S UTC")


def _log_event(level: str, actor: str, message: str, detail: str = "") -> None:
    if "activity_log" not in st.session_state:
        st.session_state["activity_log"] = []
    st.session_state["activity_log"].insert(
        0,
        {
            "timestamp": _now_utc(),
            "level": level.upper(),
            "actor": actor.upper(),
            "message": message,
            "detail": detail,
        },
    )
    st.session_state["activity_log"] = st.session_state["activity_log"][:250]


def _init_state() -> None:
    defaults: Dict[str, Any] = {
        "active_view": "COMMAND",
        "cfg_mock_mode": True,
        "cfg_platform": "Instagram",
        "cfg_handle": "@claire.living",
        "cfg_lookback": 180,
        "cfg_max_posts": 25,
        "cfg_max_comments": 100,
        "cfg_provider": "gemini",
        "cfg_apify_token": _get_secret("APIFY_API_TOKEN"),
        "cfg_gemini_key": _get_secret("GEMINI_API_KEY"),
        "cfg_openai_key": _get_secret("OPENAI_API_KEY"),
        "cfg_aov": 75,
        "cfg_comm_pct": 12,
        "scrape_result": None,
        "flagged_comments": [],
        "lookback_days": 180,
        "run_metrics": None,
        "agent_states": {
            "EXTRACTION": "STANDBY",
            "CLASSIFIER": "STANDBY",
            "COMPILER": "STANDBY",
        },
        "last_error": "",
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v

    if "activity_log" not in st.session_state:
        st.session_state["activity_log"] = []
        _log_event(
            "INFO",
            "SYSTEM",
            "Operations Command Center initialized.",
            "Ready for Sample Dataset execution or Live Apify + AI audit.",
        )


_init_state()


# ---------------------------------------------------------------------------
# Art-Directed Swiss Editorial & Technical Command Center CSS
# ---------------------------------------------------------------------------
st.markdown(
    """
    <style>
      @import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600&family=Instrument+Serif:ital@0;1&family=Space+Grotesk:wght@400;500;600;700&display=swap');

      :root {
        --paper: #F4F3EF;
        --paper-alt: #ECEAE3;
        --paper-pure: #FFFFFF;
        --ink: #111110;
        --ink-muted: #5C5A54;
        --rule: #141413;
        --rule-soft: #CFCBC1;
        --signal: #D9381E;
        --ok: #0D7A5F;
        --warn: #B45309;
      }

      /* Eliminate default Streamlit chrome & sidebar */
      section[data-testid="stSidebar"],
      button[data-testid="stSidebarCollapsedControl"],
      div[data-testid="collapsedControl"],
      header[data-testid="stHeader"],
      #MainMenu,
      footer {
        display: none !important;
      }

      html, body, .stApp {
        background-color: var(--paper) !important;
        color: var(--ink) !important;
        font-family: 'Space Grotesk', -apple-system, sans-serif !important;
      }

      .block-container {
        padding: 0 1.8rem 3rem 1.8rem !important;
        max-width: 1480px !important;
      }

      /* Sharp 0px architectural inputs */
      .stTextInput input,
      .stNumberInput input,
      .stSelectbox div[data-baseweb="select"] > div,
      .stMultiSelect div[data-baseweb="select"] > div {
        background-color: var(--paper-pure) !important;
        color: var(--ink) !important;
        border: 1px solid var(--ink) !important;
        border-radius: 0px !important;
        font-family: 'IBM Plex Mono', monospace !important;
        font-size: 0.82rem !important;
      }

      .stTextInput label,
      .stNumberInput label,
      .stSelectbox label,
      .stMultiSelect label,
      .stSlider label,
      .stToggle label {
        font-family: 'IBM Plex Mono', monospace !important;
        font-size: 0.70rem !important;
        font-weight: 600 !important;
        text-transform: uppercase !important;
        letter-spacing: 0.08em !important;
        color: var(--ink-muted) !important;
      }

      /* Sharp buttons & navigation rail */
      .stButton > button,
      .stDownloadButton > button {
        border-radius: 0px !important;
        font-family: 'IBM Plex Mono', monospace !important;
        font-size: 0.74rem !important;
        font-weight: 600 !important;
        letter-spacing: 0.07em !important;
        text-transform: uppercase !important;
        padding: 0.58rem 0.9rem !important;
        transition: background-color 0.14s ease, color 0.14s ease, border-color 0.14s ease !important;
      }
      .stButton > button[kind="primary"],
      .stDownloadButton > button[kind="primary"] {
        background-color: var(--ink) !important;
        color: var(--paper) !important;
        border: 1px solid var(--ink) !important;
      }
      .stButton > button[kind="primary"]:hover,
      .stDownloadButton > button[kind="primary"]:hover {
        background-color: var(--signal) !important;
        border-color: var(--signal) !important;
        color: #FFFFFF !important;
      }
      .stButton > button[kind="secondary"],
      .stDownloadButton > button[kind="secondary"] {
        background-color: var(--paper-pure) !important;
        color: var(--ink) !important;
        border: 1px solid var(--ink) !important;
      }
      .stButton > button[kind="secondary"]:hover,
      .stDownloadButton > button[kind="secondary"]:hover {
        background-color: var(--paper-alt) !important;
      }

      /* Top OS Telemetry Bar */
      .os-topbar {
        background: var(--ink);
        color: var(--paper);
        margin: 0 -1.8rem 1.2rem -1.8rem;
        padding: 10px 1.8rem;
        display: flex;
        flex-wrap: wrap;
        justify-content: space-between;
        align-items: center;
        gap: 12px;
        font-family: 'IBM Plex Mono', monospace;
        font-size: 0.72rem;
        letter-spacing: 0.09em;
        text-transform: uppercase;
        border-bottom: 2px solid var(--signal);
      }
      .os-left, .os-right {
        display: flex;
        align-items: center;
        gap: 18px;
        flex-wrap: wrap;
      }
      .os-brand {
        font-weight: 600;
        color: #FFFFFF;
        letter-spacing: 0.14em;
      }
      .led {
        display: inline-block;
        width: 7px;
        height: 7px;
        margin-right: 6px;
        vertical-align: middle;
      }
      .led-ok { background: #10B981; }
      .led-signal { background: #D9381E; }
      .led-idle { background: #A6A49C; }

      /* Masthead */
      .masthead {
        display: flex;
        justify-content: space-between;
        align-items: flex-end;
        flex-wrap: wrap;
        gap: 12px;
        padding-bottom: 14px;
        border-bottom: 1.5px solid var(--ink);
        margin-bottom: 14px;
      }
      .eyebrow {
        font-family: 'IBM Plex Mono', monospace;
        font-size: 0.70rem;
        font-weight: 600;
        letter-spacing: 0.13em;
        text-transform: uppercase;
        color: var(--signal);
        margin-bottom: 4px;
      }
      .display-h1 {
        font-family: 'Instrument Serif', Georgia, serif;
        font-size: 2.85rem;
        font-weight: 400;
        line-height: 0.98;
        letter-spacing: -0.01em;
        color: var(--ink);
        margin: 0;
      }
      .masthead-meta {
        font-family: 'IBM Plex Mono', monospace;
        font-size: 0.73rem;
        color: var(--ink-muted);
        text-align: right;
        line-height: 1.65;
      }

      /* Swiss Architectural Metric Strip */
      .metric-strip {
        display: grid;
        grid-template-columns: repeat(5, minmax(0, 1fr));
        border: 1.5px solid var(--ink);
        background: var(--paper-pure);
        margin: 14px 0 18px 0;
      }
      @media (max-width: 1050px) {
        .metric-strip { grid-template-columns: repeat(2, minmax(0, 1fr)); }
      }
      .m-cell {
        padding: 16px 18px;
        border-right: 1px solid var(--ink);
        border-bottom: 1px solid var(--ink);
      }
      .m-cell:last-child { border-right: none; }
      .m-cell.dark {
        background: var(--ink);
        color: var(--paper);
      }
      .m-kicker {
        font-family: 'IBM Plex Mono', monospace;
        font-size: 0.67rem;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.09em;
        color: var(--ink-muted);
      }
      .m-cell.dark .m-kicker { color: #A6A49C; }
      .m-val {
        font-family: 'Space Grotesk', sans-serif;
        font-size: 2.0rem;
        font-weight: 700;
        letter-spacing: -0.03em;
        margin-top: 6px;
        line-height: 1.05;
        font-variant-numeric: tabular-nums;
      }
      .m-val.signal { color: var(--signal); }
      .m-val.ok { color: var(--ok); }
      .m-sub {
        font-family: 'IBM Plex Mono', monospace;
        font-size: 0.69rem;
        color: var(--ink-muted);
        margin-top: 6px;
      }
      .m-cell.dark .m-sub { color: #A6A49C; }

      /* Section Frames */
      .frame-box {
        border: 1.5px solid var(--ink);
        background: var(--paper-pure);
        padding: 16px 18px;
        margin-bottom: 16px;
      }
      .frame-box.dark {
        background: var(--ink);
        color: var(--paper);
      }
      .frame-head {
        display: flex;
        justify-content: space-between;
        align-items: baseline;
        border-bottom: 1px solid var(--ink);
        padding-bottom: 7px;
        margin-bottom: 12px;
      }
      .frame-box.dark .frame-head {
        border-bottom-color: rgba(244, 243, 239, 0.22);
      }
      .frame-title {
        font-family: 'IBM Plex Mono', monospace;
        font-size: 0.74rem;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.11em;
      }
      .frame-tag {
        font-family: 'IBM Plex Mono', monospace;
        font-size: 0.68rem;
        color: var(--ink-muted);
        text-transform: uppercase;
      }
      .frame-box.dark .frame-tag { color: #A6A49C; }

      /* Attention / Human Intervention Banner */
      .intervention-bar {
        display: flex;
        justify-content: space-between;
        align-items: center;
        flex-wrap: wrap;
        gap: 12px;
        border: 1.5px solid var(--ink);
        border-left: 6px solid var(--signal);
        background: #FFFDFB;
        padding: 12px 16px;
        margin-bottom: 16px;
      }
      .intervention-bar.ok {
        border-left-color: var(--ok);
      }
      .int-title {
        font-family: 'IBM Plex Mono', monospace;
        font-size: 0.72rem;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.09em;
        color: var(--signal);
        margin-bottom: 2px;
      }
      .intervention-bar.ok .int-title { color: var(--ok); }
      .int-body {
        font-size: 0.88rem;
        color: var(--ink);
      }

      /* Agent Cards */
      .agent-grid {
        display: grid;
        grid-template-columns: repeat(3, minmax(0, 1fr));
        gap: 14px;
        margin-bottom: 16px;
      }
      @media (max-width: 960px) {
        .agent-grid { grid-template-columns: 1fr; }
      }
      .agent-card {
        border: 1.5px solid var(--ink);
        background: var(--paper-pure);
        padding: 16px;
        display: flex;
        flex-direction: column;
        justify-content: space-between;
      }
      .agent-top {
        display: flex;
        justify-content: space-between;
        align-items: center;
        border-bottom: 1px solid var(--rule-soft);
        padding-bottom: 8px;
        margin-bottom: 10px;
      }
      .agent-id {
        font-family: 'IBM Plex Mono', monospace;
        font-size: 0.72rem;
        font-weight: 600;
        letter-spacing: 0.08em;
      }
      .pill {
        font-family: 'IBM Plex Mono', monospace;
        font-size: 0.66rem;
        font-weight: 600;
        padding: 2px 7px;
        text-transform: uppercase;
        letter-spacing: 0.07em;
        border: 1px solid var(--ink);
      }
      .pill-ok { background: var(--ink); color: #F4F3EF; }
      .pill-run { background: var(--ok); color: #FFFFFF; border-color: var(--ok); }
      .pill-err { background: var(--signal); color: #FFFFFF; border-color: var(--signal); }
      .pill-idle { background: var(--paper-alt); color: var(--ink); }
      .agent-name {
        font-family: 'Instrument Serif', Georgia, serif;
        font-size: 1.55rem;
        line-height: 1.05;
        margin-bottom: 6px;
      }
      .agent-desc {
        font-size: 0.82rem;
        color: var(--ink-muted);
        margin-bottom: 12px;
        line-height: 1.45;
      }
      .agent-kv {
        font-family: 'IBM Plex Mono', monospace;
        font-size: 0.72rem;
        border-top: 1px dashed var(--rule-soft);
        padding-top: 8px;
        line-height: 1.75;
      }

      /* Visual Workflow Pipeline Schematic */
      .wf-grid {
        display: grid;
        grid-template-columns: repeat(4, minmax(0, 1fr));
        border: 1.5px solid var(--ink);
        background: var(--paper-pure);
        margin-bottom: 16px;
      }
      @media (max-width: 960px) {
        .wf-grid { grid-template-columns: 1fr; }
      }
      .wf-node {
        padding: 16px;
        border-right: 1px solid var(--ink);
        position: relative;
      }
      .wf-node:last-child { border-right: none; }
      .wf-step {
        font-family: 'IBM Plex Mono', monospace;
        font-size: 0.68rem;
        font-weight: 600;
        color: var(--signal);
        letter-spacing: 0.1em;
        margin-bottom: 6px;
      }
      .wf-title {
        font-size: 0.96rem;
        font-weight: 700;
        margin-bottom: 6px;
      }
      .wf-metric {
        font-family: 'IBM Plex Mono', monospace;
        font-size: 1.25rem;
        font-weight: 600;
        margin: 8px 0 4px 0;
      }
      .wf-meta {
        font-family: 'IBM Plex Mono', monospace;
        font-size: 0.70rem;
        color: var(--ink-muted);
        line-height: 1.5;
      }

      /* Terminal Activity Log */
      .term-row {
        display: grid;
        grid-template-columns: 95px 72px 130px 1fr;
        gap: 10px;
        padding: 8px 10px;
        border-bottom: 1px solid rgba(244, 243, 239, 0.12);
        font-family: 'IBM Plex Mono', monospace;
        font-size: 0.74rem;
        align-items: start;
      }
      @media (max-width: 760px) {
        .term-row { grid-template-columns: 1fr; gap: 2px; }
      }
      .term-ts { color: #9C9A92; }
      .term-lvl-INFO { color: #CBD5E1; font-weight: 600; }
      .term-lvl-AGENT { color: #34D399; font-weight: 600; }
      .term-lvl-PIPELINE { color: #FBBF24; font-weight: 600; }
      .term-lvl-ERROR { color: #F87171; font-weight: 600; }
      .term-actor { color: #E2E0D8; }
      .term-msg { color: #FFFFFF; }
      .term-det { color: #9C9A92; font-size: 0.69rem; margin-top: 2px; }

      /* Evidence quote strip */
      .proof-row {
        border: 1px solid var(--ink);
        background: var(--paper-pure);
        padding: 12px 14px;
        margin-bottom: 8px;
      }
      .proof-q {
        font-size: 0.90rem;
        font-weight: 500;
        color: var(--ink);
        margin-bottom: 6px;
      }
      .proof-meta {
        display: flex;
        flex-wrap: wrap;
        gap: 10px;
        align-items: center;
        font-family: 'IBM Plex Mono', monospace;
        font-size: 0.70rem;
        color: var(--ink-muted);
      }
      .proof-link {
        margin-left: auto;
        color: var(--signal) !important;
        font-weight: 600;
        text-decoration: none;
      }
      .proof-link:hover { text-decoration: underline; }

      /* Clean code blocks & expanders */
      pre {
        background: var(--ink) !important;
        color: var(--paper) !important;
        border: 1px solid var(--ink) !important;
        border-radius: 0px !important;
        font-family: 'IBM Plex Mono', monospace !important;
      }
      div[data-testid="stExpander"] {
        border: 1px solid var(--ink) !important;
        border-radius: 0px !important;
        background: var(--paper-pure) !important;
      }
      div[data-testid="stStatusWidget"] {
        border: 1.5px solid var(--ink) !important;
        border-radius: 0px !important;
        background: var(--paper-pure) !important;
      }
    </style>
    """,
    unsafe_allow_html=True,
)


# ---------------------------------------------------------------------------
# Audit Pipeline Execution (100% Real Backend Calls & Measured Latency)
# ---------------------------------------------------------------------------
def _run_pipeline() -> None:
    mock_mode = bool(st.session_state["cfg_mock_mode"])
    platform = str(st.session_state["cfg_platform"])
    handle = str(st.session_state["cfg_handle"])
    lookback_days = int(st.session_state["cfg_lookback"])
    max_posts = int(st.session_state["cfg_max_posts"])
    max_comments = int(st.session_state["cfg_max_comments"])
    provider = str(st.session_state["cfg_provider"])
    model_name = "gemini-2.5-flash" if provider == "gemini" else "gpt-4o-mini"
    apify_token = str(st.session_state["cfg_apify_token"])
    ai_key = (
        str(st.session_state["cfg_gemini_key"])
        if provider == "gemini"
        else str(st.session_state["cfg_openai_key"])
    )

    st.session_state["last_error"] = ""
    st.session_state["agent_states"] = {
        "EXTRACTION": "RUNNING",
        "CLASSIFIER": "QUEUED",
        "COMPILER": "QUEUED",
    }

    _log_event(
        "PIPELINE",
        "ORCHESTRATOR",
        f"Audit initiated for {handle or '@claire.living'} on {platform}.",
        f"Mode={'SAMPLE' if mock_mode else 'LIVE'} | Lookback={lookback_days}d | MaxPosts={max_posts} | Engine={model_name}",
    )

    progress_bar = st.progress(0.0, text="STAGE 01 // Initializing extraction agent...")
    status_box = st.status("Executing operational audit pipeline...", expanded=True)

    try:
        # Stage 1: Scraping & Pre-Filtering
        t0 = time.perf_counter()

        def on_scrape_progress(pct: float, msg: str) -> None:
            progress_bar.progress(0.05 + pct * 0.40, text=f"STAGE 01 // {msg}")
            status_box.write(f"[AGENT-01 EXTRACTION] {msg}")

        scrape_result = scrape_creator_comments(
            platform=platform,
            handle=handle,
            lookback_days=lookback_days,
            max_posts=max_posts,
            max_comments_per_post=max_comments,
            apify_token=apify_token,
            mock_mode=mock_mode,
            progress_cb=on_scrape_progress,
        )
        scrape_s = round(time.perf_counter() - t0, 2)
        st.session_state["agent_states"]["EXTRACTION"] = "COMPLETED"
        _log_event(
            "AGENT",
            "EXTRACTION",
            f"Extracted {scrape_result['total_comments_scanned']} comments across {scrape_result['posts_scanned']} posts in {scrape_s}s.",
            f"Pre-filtered {scrape_result['answered_comments_filtered']} creator-replied comments before AI.",
        )

        if scrape_result["posts_scanned"] == 0:
            st.session_state["agent_states"]["CLASSIFIER"] = "STANDBY"
            st.session_state["agent_states"]["COMPILER"] = "STANDBY"
            progress_bar.empty()
            status_box.update(label="Pipeline halted -- 0 public posts found in lookback window.", state="complete")
            _log_event(
                "INFO",
                "EXTRACTION",
                f"Zero public posts found for @{scrape_result['creator_handle']} in last {lookback_days} days.",
            )
            st.warning(
                f"No public {platform} posts were found for @{scrape_result['creator_handle']} "
                f"within the last {lookback_days} days."
            )
            return

        # Stage 2: Batched AI Intent Classification
        st.session_state["agent_states"]["CLASSIFIER"] = "RUNNING"
        t1 = time.perf_counter()

        def on_classify_progress(pct: float, msg: str) -> None:
            progress_bar.progress(0.45 + pct * 0.45, text=f"STAGE 02 // {msg}")
            status_box.write(f"[AGENT-02 CLASSIFIER] {msg}")

        flagged_comments = classify_comments(
            unanswered_comments=scrape_result["unanswered_comments"],
            provider=provider,
            api_key=ai_key,
            model_name=model_name,
            mock_fallback=mock_mode,
            progress_cb=on_classify_progress,
        )
        classify_s = round(time.perf_counter() - t1, 2)
        st.session_state["agent_states"]["CLASSIFIER"] = "COMPLETED"
        _log_event(
            "AGENT",
            "CLASSIFIER",
            f"Classified {len(scrape_result['unanswered_comments'])} unanswered comments in {classify_s}s.",
            f"Isolated {len(flagged_comments)} high/medium buying-intent leads via {model_name}.",
        )

        # Stage 3: Report Compilation
        st.session_state["agent_states"]["COMPILER"] = "RUNNING"
        t2 = time.perf_counter()
        progress_bar.progress(0.95, text="STAGE 03 // Compiling revenue dossier and outreach brief...")
        status_box.write("[AGENT-03 COMPILER] Clustering product mentions and generating 1-page dossier...")

        _ = build_audit_summary(
            scrape_result=scrape_result,
            flagged_comments=flagged_comments,
            lookback_days=lookback_days,
            avg_order_value=float(st.session_state["cfg_aov"]),
            commission_rate=float(st.session_state["cfg_comm_pct"]) / 100.0,
        )
        compile_s = round(time.perf_counter() - t2, 3)
        st.session_state["agent_states"]["COMPILER"] = "COMPLETED"

        total_s = round(scrape_s + classify_s + compile_s, 2)
        st.session_state["scrape_result"] = scrape_result
        st.session_state["flagged_comments"] = flagged_comments
        st.session_state["lookback_days"] = lookback_days
        st.session_state["run_metrics"] = {
            "completed_at": _now_utc(),
            "scrape_s": scrape_s,
            "classify_s": classify_s,
            "compile_s": compile_s,
            "total_s": total_s,
            "mode": "SAMPLE" if mock_mode else "LIVE",
            "model": model_name,
        }

        _log_event(
            "AGENT",
            "COMPILER",
            f"Compiled executive dossier & outreach brief in {compile_s}s (total run: {total_s}s).",
            f"Target: @{scrape_result['creator_handle']} | Ready for CSV/HTML export.",
        )

        progress_bar.empty()
        status_box.update(
            label=f"Pipeline complete in {total_s}s -- {len(flagged_comments)} unanswered buying leads isolated.",
            state="complete",
            expanded=False,
        )

    except (ScraperError, ClassifierError) as exc:
        progress_bar.empty()
        st.session_state["last_error"] = str(exc)
        for k, v in st.session_state["agent_states"].items():
            if v == "RUNNING":
                st.session_state["agent_states"][k] = "ERROR"
        _log_event("ERROR", "PIPELINE", str(exc))
        status_box.update(label="Pipeline interrupted by operational error.", state="error", expanded=True)
        st.error(str(exc))
    except Exception as exc:
        progress_bar.empty()
        st.session_state["last_error"] = str(exc)
        _log_event("ERROR", "SYSTEM", f"Unhandled exception: {exc}")
        status_box.update(label="Unexpected system failure.", state="error", expanded=True)
        st.exception(exc)


def _get_current_summary() -> Dict[str, Any] | None:
    scrape_result = st.session_state.get("scrape_result")
    if not scrape_result:
        return None
    return build_audit_summary(
        scrape_result=scrape_result,
        flagged_comments=st.session_state.get("flagged_comments", []),
        lookback_days=int(st.session_state.get("lookback_days", 180)),
        avg_order_value=float(st.session_state["cfg_aov"]),
        commission_rate=float(st.session_state["cfg_comm_pct"]) / 100.0,
    )


def _build_csv_bytes(flagged: List[Dict[str, Any]]) -> bytes:
    cols = [
        "post_date",
        "commenter_handle",
        "comment_text",
        "item_mentioned",
        "confidence",
        "likes",
        "post_url",
        "comment_id",
    ]
    if not flagged:
        return (",".join(cols) + "\n").encode("utf-8")
    return pd.DataFrame(flagged)[cols].to_csv(index=False).encode("utf-8")


# ---------------------------------------------------------------------------
# Editorial High-Contrast Plotly Visuals (Zero Purple, Zero Fluff)
# ---------------------------------------------------------------------------
EDITORIAL_PLOTLY = dict(
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(0,0,0,0)",
    font=dict(family="IBM Plex Mono, monospace", color="#111110", size=11),
    hoverlabel=dict(
        bgcolor="#111110",
        bordercolor="#111110",
        font=dict(family="IBM Plex Mono, monospace", size=11, color="#F4F3EF"),
    ),
    margin=dict(l=10, r=18, t=12, b=14),
)


def _chart_funnel(summary: Dict[str, Any]) -> go.Figure:
    mid_sales = max(
        0, int(round((summary["est_missed_sales_low"] + summary["est_missed_sales_high"]) / 2))
    )
    fig = go.Figure(
        go.Funnel(
            y=["AUDITED", "UNANSWERED", "BUYING LEADS", "EST. ORDERS"],
            x=[
                summary["total_comments_scanned"],
                summary["unanswered_total_comments"],
                summary["unanswered_buying_intent_count"],
                mid_sales,
            ],
            textposition="inside",
            textinfo="value+percent initial",
            textfont=dict(family="IBM Plex Mono, monospace", size=11, color="#F4F3EF"),
            marker=dict(
                color=["#111110", "#4A4842", "#D9381E", "#0D7A5F"],
                line=dict(width=1, color="#F4F3EF"),
            ),
            connector=dict(line=dict(color="#111110", width=1, dash="dot")),
            hovertemplate="<b>%{y}</b><br>COUNT: %{x:,}<br>RATIO: %{percentInitial:.1%}<extra></extra>",
        )
    )
    fig.update_layout(**EDITORIAL_PLOTLY, height=285)
    return fig


def _chart_timeline(df: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    if df.empty or "post_date" not in df.columns:
        return fig
    valid = df[df["post_date"].astype(str) != "Unknown"].copy()
    valid["dt"] = pd.to_datetime(valid["post_date"], errors="coerce")
    valid = valid.dropna(subset=["dt"])
    if valid.empty:
        return fig

    grouped = (
        valid.groupby("dt", as_index=False)
        .agg(
            leads=("comment_id", "count"),
            likes=("likes", "sum"),
            top_item=("item_mentioned", lambda s: s.mode().iloc[0] if not s.empty else "unspecified"),
        )
        .sort_values("dt")
    )
    max_likes = max(1, int(grouped["likes"].max()))
    sizes = [8 + (v / max_likes) * 14 for v in grouped["likes"]]

    fig.add_trace(
        go.Scatter(
            x=grouped["dt"],
            y=grouped["leads"],
            mode="lines+markers",
            line=dict(color="#111110", width=2),
            fill="tozeroy",
            fillcolor="rgba(217, 56, 30, 0.11)",
            marker=dict(size=sizes, color="#D9381E", line=dict(width=1.5, color="#111110")),
            customdata=list(zip(grouped["likes"], grouped["top_item"].str.upper())),
            hovertemplate=(
                "<b>%{x|%Y-%m-%d}</b><br>"
                "MISSED LEADS: %{y}<br>"
                "TOTAL LIKES: %{customdata[0]:,}<br>"
                "PRIMARY ITEM: %{customdata[1]}<extra></extra>"
            ),
        )
    )
    fig.update_layout(
        **EDITORIAL_PLOTLY,
        height=285,
        xaxis=dict(showgrid=False, linecolor="#111110", ticks="outside"),
        yaxis=dict(showgrid=True, gridcolor="rgba(17,17,16,0.10)", zeroline=False, dtick=1),
    )
    return fig


def _chart_products(summary: Dict[str, Any]) -> go.Figure:
    fig = go.Figure()
    top_items = summary["top_5_items"]
    if not top_items:
        return fig

    ordered = list(reversed(top_items))
    labels = [x[0].upper() for x in ordered]
    values = [x[1] for x in ordered]
    total_named = max(1, sum(values))
    colors = ["#8C8A82", "#6B6962", "#4A4842", "#111110", "#D9381E"][-len(values):]

    fig.add_trace(
        go.Bar(
            x=values,
            y=labels,
            orientation="h",
            marker=dict(color=colors, line=dict(color="#111110", width=1)),
            text=[f"{v} ({round(v/total_named*100)}%)" for v in values],
            textposition="outside",
            cliponaxis=False,
            hovertemplate="<b>%{y}</b><br>UNANSWERED REQUESTS: %{x}<extra></extra>",
        )
    )
    fig.update_layout(
        **EDITORIAL_PLOTLY,
        height=275,
        xaxis=dict(
            showgrid=True,
            gridcolor="rgba(17,17,16,0.09)",
            zeroline=True,
            zerolinecolor="#111110",
            range=[0, max(values) * 1.35],
        ),
        yaxis=dict(showgrid=False),
    )
    return fig


def _chart_engagement_scatter(df: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    if df.empty:
        return fig

    for conf, color, symbol in [("high", "#D9381E", "square"), ("medium", "#111110", "diamond")]:
        sub = df[df["confidence"] == conf]
        if sub.empty:
            continue
        fig.add_trace(
            go.Scatter(
                x=sub["post_date"],
                y=sub["likes"],
                mode="markers",
                name=f"{conf.upper()} INTENT",
                marker=dict(size=10, color=color, symbol=symbol, line=dict(width=1, color="#F4F3EF")),
                customdata=list(
                    zip(
                        sub["commenter_handle"],
                        sub["item_mentioned"].str.upper(),
                        sub["comment_text"].str.slice(0, 70),
                    )
                ),
                hovertemplate=(
                    "<b>%{customdata[0]}</b> (%{y} likes)<br>"
                    "ITEM: %{customdata[1]}<br>"
                    "\"%{customdata[2]}\"<extra></extra>"
                ),
            )
        )
    fig.update_layout(
        **EDITORIAL_PLOTLY,
        height=275,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        xaxis=dict(showgrid=False, linecolor="#111110"),
        yaxis=dict(title="LIKES", showgrid=True, gridcolor="rgba(17,17,16,0.10)", zeroline=False),
    )
    return fig


# ---------------------------------------------------------------------------
# Persistent OS Telemetry Strip & 6-Module Command Rail
# ---------------------------------------------------------------------------
def _render_chrome(summary: Dict[str, Any] | None) -> None:
    mock_mode = st.session_state["cfg_mock_mode"]
    rm = st.session_state.get("run_metrics")
    active_agents = sum(1 for v in st.session_state["agent_states"].values() if v == "COMPLETED")
    mode_str = "SAMPLE ENGINE" if mock_mode else "LIVE APIFY+AI"
    led_cls = "led-ok" if summary else "led-idle"
    last_run_str = f"LAST RUN {rm['completed_at']} ({rm['total_s']}s)" if rm else "NO RUN IN SESSION"

    st.markdown(
        f"""
        <div class="os-topbar">
          <div class="os-left">
            <span class="os-brand">CREATOR.OPS // V2</span>
            <span><span class="led {led_cls}"></span>MODE: {mode_str}</span>
            <span>AGENTS READY: {active_agents}/3</span>
          </div>
          <div class="os-right">
            <span>{last_run_str}</span>
            <span>CLOCK: {_now_utc()}</span>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # 6-Module Navigation Rail
    modules = [
        ("COMMAND", "01 / COMMAND"),
        ("AGENTS", "02 / AGENTS"),
        ("WORKFLOW", "03 / WORKFLOW"),
        ("CAMPAIGNS", "04 / CAMPAIGNS"),
        ("INTELLIGENCE", "05 / INTELLIGENCE"),
        ("LOG", "06 / ACTIVITY LOG"),
    ]
    cols = st.columns(len(modules))
    for col, (key, label) in zip(cols, modules):
        with col:
            btn_type = "primary" if st.session_state["active_view"] == key else "secondary"
            if st.button(label, key=f"nav_{key}", type=btn_type, use_container_width=True):
                st.session_state["active_view"] = key
                st.rerun()

    st.markdown("<div style='height: 10px;'></div>", unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# VIEW 01: COMMAND CENTER
# ---------------------------------------------------------------------------
def _view_command(summary: Dict[str, Any] | None) -> None:
    handle_disp = (
        f"@{summary['creator_handle']}"
        if summary
        else (st.session_state["cfg_handle"] or "@UNASSIGNED")
    )
    st.markdown(
        f"""
        <div class="masthead">
          <div>
            <div class="eyebrow">01 // AI OPERATIONS COMMAND CENTER</div>
            <h1 class="display-h1">Creator Revenue Operations</h1>
          </div>
          <div class="masthead-meta">
            <div>TARGET: {html.escape(handle_disp.upper())} ({html.escape(st.session_state['cfg_platform'].upper())})</div>
            <div>LOOKBACK: {st.session_state['cfg_lookback']} DAYS / CAP: {st.session_state['cfg_max_posts']} POSTS</div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Inline Command Control Strip (Replaces Generic Sidebar)
    with st.container():
        c1, c2, c3, c4, c5 = st.columns()
        with c1:
            st.session_state["cfg_platform"] = st.selectbox(
                "Platform",
                ["Instagram", "TikTok"],
                index=0 if st.session_state["cfg_platform"] == "Instagram" else 1,
                key="cmd_plat",
            )
        with c2:
            st.session_state["cfg_handle"] = st.text_input(
                "Target Creator Handle",
                value=st.session_state["cfg_handle"],
                placeholder="@username",
                key="cmd_handle",
            )
        with c3:
            st.session_state["cfg_lookback"] = st.number_input(
                "Window (Days)",
                min_value=7,
                max_value=365,
                value=int(st.session_state["cfg_lookback"]),
                step=15,
                key="cmd_lookback",
            )
        with c4:
            st.markdown("<div style='height: 22px;'></div>", unsafe_allow_html=True)
            st.session_state["cfg_mock_mode"] = st.toggle(
                "Sample Mode (30 Comments)",
                value=bool(st.session_state["cfg_mock_mode"]),
                key="cmd_mock",
            )
        with c5:
            st.markdown("<div style='height: 22px;'></div>", unsafe_allow_html=True)
            if st.button("EXECUTE AUDIT", type="primary", use_container_width=True, key="cmd_run"):
                _run_pipeline()
                st.rerun()

    # Human Intervention & System Attention Banner
    missing_live_keys = (not st.session_state["cfg_mock_mode"]) and (
        not st.session_state["cfg_apify_token"]
        or (
            st.session_state["cfg_provider"] == "gemini"
            and not st.session_state["cfg_gemini_key"]
        )
        or (
            st.session_state["cfg_provider"] == "openai"
            and not st.session_state["cfg_openai_key"]
        )
    )

    if missing_live_keys:
        st.markdown(
            """
            <div class="intervention-bar">
              <div>
                <div class="int-title">HUMAN INTERVENTION REQUIRED // MISSING CREDENTIALS</div>
                <div class="int-body">Live mode is active without Apify or AI credentials. Open <b>02 / AGENTS</b> to enter API keys or switch Sample Mode back on.</div>
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    elif summary and summary["unanswered_buying_intent_count"] > 0:
        st.markdown(
            f"""
            <div class="intervention-bar">
              <div>
                <div class="int-title">ACTION REQUIRED // {summary['unanswered_buying_intent_count']} UNANSWERED BUYER LEADS DETECTED</div>
                <div class="int-body">
                  @{html.escape(summary['creator_handle'])} has <b>${summary['est_gmv_low']:,}–${summary['est_gmv_high']:,}</b> in estimated untracked GMV across {summary['posts_scanned']} posts.
                  Review outreach pitch and export the 1-page dossier under <b>04 / CAMPAIGNS</b>.
                </div>
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    elif summary:
        st.markdown(
            """
            <div class="intervention-bar ok">
              <div>
                <div class="int-title">STATUS NOMINAL // ZERO UNANSWERED BUYING LEADS</div>
                <div class="int-body">All scanned product inquiries were already answered by the creator.</div>
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            """
            <div class="intervention-bar ok">
              <div>
                <div class="int-title">SYSTEM READY // AWAITING EXECUTION COMMAND</div>
                <div class="int-body">Click <b>EXECUTE AUDIT</b> above to run the 3-agent extraction, classification, and revenue modeling pipeline.</div>
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    # 5-Cell Swiss Architectural KPI Strip
    posts_val = f"{summary['posts_scanned']:,}" if summary else "--"
    comments_val = f"{summary['total_comments_scanned']:,}" if summary else "--"
    leads_val = f"{summary['unanswered_buying_intent_count']:,}" if summary else "--"
    orders_val = (
        f"{summary['est_missed_sales_low']}-{summary['est_missed_sales_high']}"
        if summary
        else "--"
    )
    comm_val = (
        f"${summary['est_commission_low']:,}-${summary['est_commission_high']:,}"
        if summary
        else "--"
    )
    gmv_sub = (
        f"GMV ${summary['est_gmv_low']:,}-${summary['est_gmv_high']:,}"
        if summary
        else "15%-25% conversion model"
    )
    filt_sub = (
        f"{summary['answered_comments_filtered']} creator-replied stripped"
        if summary
        else "Pre-LLM thread filter"
    )

    st.markdown(
        f"""
        <div class="metric-strip">
          <div class="m-cell">
            <div class="m-kicker">01 / Posts Audited</div>
            <div class="m-val">{posts_val}</div>
            <div class="m-sub">{st.session_state['cfg_platform'].upper()} window</div>
          </div>
          <div class="m-cell">
            <div class="m-kicker">02 / Comments Scanned</div>
            <div class="m-val">{comments_val}</div>
            <div class="m-sub">{filt_sub}</div>
          </div>
          <div class="m-cell">
            <div class="m-kicker">03 / Buying-Intent Leads</div>
            <div class="m-val signal">{leads_val}</div>
            <div class="m-sub">Unanswered High + Med</div>
          </div>
          <div class="m-cell">
            <div class="m-kicker">04 / Est. Missed Orders</div>
            <div class="m-val">{orders_val}</div>
            <div class="m-sub">{gmv_sub}</div>
          </div>
          <div class="m-cell dark">
            <div class="m-kicker">05 / Lost Commission</div>
            <div class="m-val">{comm_val}</div>
            <div class="m-sub">${st.session_state['cfg_aov']} AOV / {st.session_state['cfg_comm_pct']}% rate</div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Operational Split: Left = Active Funnel / Demand Visual | Right = Live Agent Status + Recent Activity
    left, right = st.columns([1.35, 1])
    with left:
        st.markdown(
            """
            <div class="frame-box">
              <div class="frame-head">
                <span class="frame-title">Revenue Leakage Funnel</span>
                <span class="frame-tag">Real Pipeline Telemetry</span>
              </div>
            """,
            unsafe_allow_html=True,
        )
        if summary:
            st.plotly_chart(
                _chart_funnel(summary),
                use_container_width=True,
                config={"displayModeBar": False},
            )
        else:
            st.caption("Run an audit to visualize live comment-to-order leakage across your target creator.")
        st.markdown("</div>", unsafe_allow_html=True)

        # Contextual Quick Navigation Bar
        q1, q2, q3 = st.columns(3)
        with q1:
            if st.button("INSPECT LEAD LEDGER ->", key="goto_intel", use_container_width=True):
                st.session_state["active_view"] = "INTELLIGENCE"
                st.rerun()
        with q2:
            if st.button("OPEN OUTREACH DOSSIER ->", key="goto_camp", use_container_width=True):
                st.session_state["active_view"] = "CAMPAIGNS"
                st.rerun()
        with q3:
            if st.button("CONFIGURE AGENTS ->", key="goto_agents", use_container_width=True):
                st.session_state["active_view"] = "AGENTS"
                st.rerun()

    with right:
        # Agent Status Snapshot
        states = st.session_state["agent_states"]
        rm = st.session_state.get("run_metrics") or {}
        st.markdown(
            f"""
            <div class="frame-box">
              <div class="frame-head">
                <span class="frame-title">Operational Agents</span>
                <span class="frame-tag">3 Managed Units</span>
              </div>
              <div class="agent-kv" style="border-top:none; padding-top:0;">
                <div><b>AGENT-01 // EXTRACTION</b> &nbsp;->&nbsp; {states['EXTRACTION']} {f"({rm['scrape_s']}s)" if 'scrape_s' in rm else ""}</div>
                <div><b>AGENT-02 // CLASSIFIER</b> &nbsp;->&nbsp; {states['CLASSIFIER']} {f"({rm['classify_s']}s)" if 'classify_s' in rm else ""}</div>
                <div><b>AGENT-03 // COMPILER</b> &nbsp;&nbsp;&nbsp;->&nbsp; {states['COMPILER']} {f"({rm['compile_s']}s)" if 'compile_s' in rm else ""}</div>
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        # Recent Activity Terminal Feed (Real Logs Only)
        recent_logs = st.session_state["activity_log"][:6]
        log_rows = "".join(
            f"""
            <div class="term-row" style="grid-template-columns: 78px 92px 1fr;">
              <span class="term-ts">{html.escape(e['timestamp'][:8])}</span>
              <span class="term-lvl-{html.escape(e['level'])}">{html.escape(e['actor'])}</span>
              <span class="term-msg">{html.escape(e['message'])}</span>
            </div>
            """
            for e in recent_logs
        )
        st.markdown(
            f"""
            <div class="frame-box dark">
              <div class="frame-head">
                <span class="frame-title">Recent System Activity</span>
                <span class="frame-tag">Live Session Log</span>
              </div>
              {log_rows}
            </div>
            """,
            unsafe_allow_html=True,
        )


# ---------------------------------------------------------------------------
# VIEW 02: AI AGENTS CONSOLE
# ---------------------------------------------------------------------------
def _view_agents(summary: Dict[str, Any] | None) -> None:
    states = st.session_state["agent_states"]
    rm = st.session_state.get("run_metrics") or {}

    st.markdown(
        """
        <div class="masthead">
          <div>
            <div class="eyebrow">02 // AUTONOMOUS UNIT MANAGEMENT</div>
            <h1 class="display-h1">AI Agents &amp; Engines</h1>
          </div>
          <div class="masthead-meta">
            <div>ACTIVE UNITS: 3 REAL PIPELINE MODULES</div>
            <div>SCRAPER.PY / CLASSIFIER.PY / REPORT.PY</div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    def _pill_cls(status: str) -> str:
        if status == "COMPLETED":
            return "pill-ok"
        if status == "RUNNING":
            return "pill-run"
        if status == "ERROR":
            return "pill-err"
        return "pill-idle"

    apify_ready = "CONFIGURED" if st.session_state["cfg_apify_token"] else "MISSING (SAMPLE OK)"
    ai_ready = (
        "CONFIGURED"
        if (
            (st.session_state["cfg_provider"] == "gemini" and st.session_state["cfg_gemini_key"])
            or (st.session_state["cfg_provider"] == "openai" and st.session_state["cfg_openai_key"])
        )
        else "FALLBACK DEMO"
    )
    model_str = "gemini-2.5-flash" if st.session_state["cfg_provider"] == "gemini" else "gpt-4o-mini"

    st.markdown(
        f"""
        <div class="agent-grid">
          <div class="agent-card">
            <div>
              <div class="agent-top">
                <span class="agent-id">AGENT-01 // SCRAPER.PY</span>
                <span class="pill {_pill_cls(states['EXTRACTION'])}">{states['EXTRACTION']}</span>
              </div>
              <div class="agent-name">Extraction &amp; Thread Filter</div>
              <div class="agent-desc">
                Connects to Apify Instagram/TikTok actors, retrieves posts within the lookback window,
                walks nested replies, and strips out creator-answered comments prior to AI billing.
              </div>
            </div>
            <div class="agent-kv">
              <div>PLATFORM: {st.session_state['cfg_platform'].upper()}</div>
              <div>APIFY TOKEN: {apify_ready}</div>
              <div>LAST OUTPUT: {f"{summary['total_comments_scanned']} comments / {summary['answered_comments_filtered']} stripped" if summary else "Awaiting run"}</div>
              <div>LATENCY: {f"{rm['scrape_s']}s" if 'scrape_s' in rm else "--"}</div>
            </div>
          </div>

          <div class="agent-card">
            <div>
              <div class="agent-top">
                <span class="agent-id">AGENT-02 // CLASSIFIER.PY</span>
                <span class="pill {_pill_cls(states['CLASSIFIER'])}">{states['CLASSIFIER']}</span>
              </div>
              <div class="agent-name">Batched Intent Classifier</div>
              <div class="agent-desc">
                Dispatches unanswered comments in strict 25-comment JSON schema batches to isolate
                purchase-intent asks, extract product names, and filter to High/Medium confidence.
              </div>
            </div>
            <div class="agent-kv">
              <div>MODEL: {model_str.upper()}</div>
              <div>API KEY: {ai_ready}</div>
              <div>LAST YIELD: {f"{summary['unanswered_buying_intent_count']} buying leads" if summary else "Awaiting run"}</div>
              <div>LATENCY: {f"{rm['classify_s']}s" if 'classify_s' in rm else "--"}</div>
            </div>
          </div>

          <div class="agent-card">
            <div>
              <div class="agent-top">
                <span class="agent-id">AGENT-03 // REPORT.PY</span>
                <span class="pill {_pill_cls(states['COMPILER'])}">{states['COMPILER']}</span>
              </div>
              <div class="agent-name">Dossier &amp; Pitch Compiler</div>
              <div class="agent-desc">
                Normalizes synonymous product mentions, models conservative 15%-25% missed conversion
                revenue, drafts personalized outreach copy, and compiles a 1-page printable HTML dossier.
              </div>
            </div>
            <div class="agent-kv">
              <div>TOP ITEMS CLUSTERED: {len(summary['top_5_items']) if summary else 0}</div>
              <div>REVENUE MODEL: ${st.session_state['cfg_aov']} AOV / {st.session_state['cfg_comm_pct']}%</div>
              <div>OUTPUTS: CSV + HTML + MARKDOWN</div>
              <div>LATENCY: {f"{rm['compile_s']}s" if 'compile_s' in rm else "--"}</div>
            </div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Real Agent Configuration & Credential Controls
    st.markdown(
        """
        <div class="frame-box">
          <div class="frame-head">
            <span class="frame-title">Agent Runtime Configuration &amp; Credentials</span>
            <span class="frame-tag">Live Overrides (.env / Secrets Loaded Automatically)</span>
          </div>
        """,
        unsafe_allow_html=True,
    )
    r1, r2, r3 = st.columns(3)
    with r1:
        st.session_state["cfg_max_posts"] = st.number_input(
            "Max Posts Cap (Cost Control)",
            min_value=1,
            max_value=200,
            value=int(st.session_state["cfg_max_posts"]),
            step=5,
            key="ag_max_posts",
        )
    with r2:
        st.session_state["cfg_max_comments"] = st.number_input(
            "Max Comments Per Post",
            min_value=10,
            max_value=1000,
            value=int(st.session_state["cfg_max_comments"]),
            step=25,
            key="ag_max_comments",
        )
    with r3:
        prov_choice = st.selectbox(
            "AI Classification Provider",
            ["Google Gemini (gemini-2.5-flash)", "OpenAI (gpt-4o-mini)"],
            index=0 if st.session_state["cfg_provider"] == "gemini" else 1,
            key="ag_provider",
        )
        st.session_state["cfg_provider"] = "gemini" if prov_choice.startswith("Google") else "openai"

    k1, k2, k3 = st.columns(3)
    with k1:
        st.session_state["cfg_apify_token"] = st.text_input(
            "Apify API Token",
            value=st.session_state["cfg_apify_token"],
            type="password",
            key="ag_apify",
        )
    with k2:
        st.session_state["cfg_gemini_key"] = st.text_input(
            "Gemini API Key",
            value=st.session_state["cfg_gemini_key"],
            type="password",
            key="ag_gemini",
        )
    with k3:
        st.session_state["cfg_openai_key"] = st.text_input(
            "OpenAI API Key",
            value=st.session_state["cfg_openai_key"],
            type="password",
            key="ag_openai",
        )

    b1, _ = st.columns([1.2, 2.8])
    with b1:
        if st.button("RUN PIPELINE WITH THESE AGENTS", type="primary", use_container_width=True, key="ag_run"):
            _run_pipeline()
            st.rerun()

    st.markdown("</div>", unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# VIEW 03: AUTOMATION WORKFLOWS
# ---------------------------------------------------------------------------
def _view_workflow(summary: Dict[str, Any] | None) -> None:
    rm = st.session_state.get("run_metrics") or {}
    st.markdown(
        """
        <div class="masthead">
          <div>
            <div class="eyebrow">03 // AUTOMATION PIPELINE ARCHITECTURE</div>
            <h1 class="display-h1">Execution Workflow</h1>
          </div>
          <div class="masthead-meta">
            <div>BATCHING: 25 COMMENTS / LLM CALL</div>
            <div>RETRY POLICY: 4x EXPONENTIAL BACKOFF</div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    s1_val = f"{summary['total_comments_scanned']} RAW" if summary else "PENDING"
    s2_val = f"{summary['unanswered_total_comments']} KEPT" if summary else "PENDING"
    s3_val = f"{summary['unanswered_buying_intent_count']} LEADS" if summary else "PENDING"
    s4_val = (
        f"{summary['est_missed_sales_low']}-{summary['est_missed_sales_high']} ORDERS"
        if summary
        else "PENDING"
    )

    st.markdown(
        f"""
        <div class="wf-grid">
          <div class="wf-node">
            <div class="wf-step">STAGE 01 // INGEST</div>
            <div class="wf-title">Scrape Posts &amp; Threads</div>
            <div class="wf-metric">{s1_val}</div>
            <div class="wf-meta">
              Actor: {'IG Post+Comment' if st.session_state['cfg_platform'] == 'Instagram' else 'TikTok Video+Comment'}<br>
              Posts Scanned: {summary['posts_scanned'] if summary else '--'}<br>
              Time: {f"{rm['scrape_s']}s" if 'scrape_s' in rm else '--'}
            </div>
          </div>
          <div class="wf-node">
            <div class="wf-step">STAGE 02 // FILTER</div>
            <div class="wf-title">Strip Creator Replies</div>
            <div class="wf-metric">{s2_val}</div>
            <div class="wf-meta">
              Excluded: {summary['answered_comments_filtered'] if summary else '--'} comments<br>
              Rule: Author or nested reply matches creator<br>
              Purpose: Token cost protection
            </div>
          </div>
          <div class="wf-node">
            <div class="wf-step">STAGE 03 // CLASSIFY</div>
            <div class="wf-title">Structured JSON Intent AI</div>
            <div class="wf-metric">{s3_val}</div>
            <div class="wf-meta">
              Model: {rm.get('model', 'gemini-2.5-flash')}<br>
              Threshold: High + Medium confidence<br>
              Time: {f"{rm['classify_s']}s" if 'classify_s' in rm else '--'}
            </div>
          </div>
          <div class="wf-node">
            <div class="wf-step">STAGE 04 // COMPILE</div>
            <div class="wf-title">Cluster &amp; Dossier Export</div>
            <div class="wf-metric">{s4_val}</div>
            <div class="wf-meta">
              Top Products: {len(summary['top_5_items']) if summary else '--'} clusters<br>
              Artifacts: HTML Dossier, CSV, DM<br>
              Time: {f"{rm['compile_s']}s" if 'compile_s' in rm else '--'}
            </div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    c_left, c_right = st.columns()
    with c_left:
        st.markdown(
            """
            <div class="frame-box">
              <div class="frame-head">
                <span class="frame-title">Workflow Controls</span>
                <span class="frame-tag">Manual Trigger</span>
              </div>
            """,
            unsafe_allow_html=True,
        )
        st.caption(
            "Trigger a full end-to-end execution using the current target handle, lookback window, and agent settings."
        )
        if st.button("TRIGGER WORKFLOW EXECUTION", type="primary", use_container_width=True, key="wf_run"):
            _run_pipeline()
            st.rerun()
        if summary:
            if st.button("CLEAR SESSION RESULTS", type="secondary", use_container_width=True, key="wf_clear"):
                st.session_state["scrape_result"] = None
                st.session_state["flagged_comments"] = []
                st.session_state["run_metrics"] = None
                st.session_state["agent_states"] = {
                    "EXTRACTION": "STANDBY",
                    "CLASSIFIER": "STANDBY",
                    "COMPILER": "STANDBY",
                }
                _log_event("INFO", "ORCHESTRATOR", "Session audit cache cleared by operator.")
                st.rerun()
        st.markdown("</div>", unsafe_allow_html=True)

    with c_right:
        st.markdown(
            """
            <div class="frame-box">
              <div class="frame-head">
                <span class="frame-title">Stage-by-Stage Conversion Yield</span>
                <span class="frame-tag">Measured Throughput</span>
              </div>
            """,
            unsafe_allow_html=True,
        )
        if summary:
            st.plotly_chart(
                _chart_funnel(summary),
                use_container_width=True,
                config={"displayModeBar": False},
            )
        else:
            st.caption("Execute the workflow to inspect stage-by-stage throughput and drop-off.")
        st.markdown("</div>", unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# VIEW 04: AFFILIATE CAMPAIGNS & MONETIZATION DOSSIER
# ---------------------------------------------------------------------------
def _view_campaigns(summary: Dict[str, Any] | None) -> None:
    st.markdown(
        """
        <div class="masthead">
          <div>
            <div class="eyebrow">04 // AFFILIATE OPPORTUNITY &amp; OUTREACH</div>
            <h1 class="display-h1">Affiliate Campaigns &amp; Dossier</h1>
          </div>
          <div class="masthead-meta">
            <div>CONVERSION MODEL: 15% - 25% CONSERVATIVE</div>
            <div>LIVE FINANCIAL SIMULATION</div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if not summary:
        st.info("No creator audit loaded yet. Click EXECUTE AUDIT in 01 / COMMAND to model affiliate revenue.")
        return

    # Live Revenue Simulation Controls + Export Bar
    st.markdown(
        """
        <div class="frame-box">
          <div class="frame-head">
            <span class="frame-title">Affiliate Economics Simulator &amp; Exports</span>
            <span class="frame-tag">Updates Pitch &amp; Dossier Live</span>
          </div>
        """,
        unsafe_allow_html=True,
    )
    s1, s2, s3, s4 = st.columns([1.25, 1.25, 1.0, 1.25])
    with s1:
        st.session_state["cfg_aov"] = st.slider(
            "Average Item Value (USD)",
            min_value=15,
            max_value=500,
            value=int(st.session_state["cfg_aov"]),
            step=5,
            key="camp_aov",
        )
    with s2:
        st.session_state["cfg_comm_pct"] = st.slider(
            "Affiliate Commission Rate (%)",
            min_value=2,
            max_value=35,
            value=int(st.session_state["cfg_comm_pct"]),
            step=1,
            key="camp_comm",
        )

    # Recompute immediately with updated slider values
    summary = _get_current_summary()
    handle = summary["creator_handle"]
    csv_bytes = _build_csv_bytes(st.session_state.get("flagged_comments", []))

    with s3:
        st.markdown("<div style='height: 20px;'></div>", unsafe_allow_html=True)
        st.download_button(
            "EXPORT CSV LEDGER",
            data=csv_bytes,
            file_name=f"{handle}_missed_revenue_ledger.csv",
            mime="text/csv",
            use_container_width=True,
        )
    with s4:
        st.markdown("<div style='height: 20px;'></div>", unsafe_allow_html=True)
        st.download_button(
            "EXPORT 1-PAGE DOSSIER (HTML)",
            data=summary["html_report"].encode("utf-8"),
            file_name=f"{handle}_executive_dossier.html",
            mime="text/html",
            type="primary",
            use_container_width=True,
        )
    st.markdown("</div>", unsafe_allow_html=True)

    # Product-Level Affiliate Opportunity Table + Personalized Pitch
    col_a, col_b = st.columns([1.05, 1.15])
    with col_a:
        st.markdown(
            """
            <div class="frame-box">
              <div class="frame-head">
                <span class="frame-title">Product-Level Affiliate Demand</span>
                <span class="frame-tag">Top 5 Clusters</span>
              </div>
            """,
            unsafe_allow_html=True,
        )
        prod_fig = _chart_products(summary)
        if prod_fig.data:
            st.plotly_chart(prod_fig, use_container_width=True, config={"displayModeBar": False})
            # Real item-level table
            rows = []
            for item_name, req_cnt in summary["top_5_items"]:
                est_ord_hi = max(1, round(req_cnt * 0.25))
                est_comm_hi = round(
                    est_ord_hi * summary["avg_order_value"] * summary["commission_rate"]
                )
                rows.append(
                    {
                        "Product Cluster": item_name,
                        "Unanswered Asks": req_cnt,
                        "Est. Orders (25%)": est_ord_hi,
                        "Est. Commission (USD)": f"${est_comm_hi:,}",
                    }
                )
            st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
        else:
            st.caption("No specific named products detected in unanswered buying-intent comments.")
        st.markdown("</div>", unsafe_allow_html=True)

    with col_b:
        st.markdown(
            """
            <div class="frame-box">
              <div class="frame-head">
                <span class="frame-title">Personalized Cold Outreach Pitch</span>
                <span class="frame-tag">Ready To Dispatch</span>
              </div>
            """,
            unsafe_allow_html=True,
        )
        st.code(summary["cold_dm_pitch"], language=None)
        st.markdown("</div>", unsafe_allow_html=True)

        st.markdown(
            """
            <div class="frame-box">
              <div class="frame-head">
                <span class="frame-title">Top 5 Proof-Point Comments</span>
                <span class="frame-tag">Direct Source Links</span>
              </div>
            """,
            unsafe_allow_html=True,
        )
        for ex in summary["top_5_examples"]:
            st.markdown(
                f"""
                <div class="proof-row">
                  <div class="proof-q">"{html.escape(ex['comment_text'])}"</div>
                  <div class="proof-meta">
                    <span>{html.escape(ex['commenter_handle'])}</span>
                    <span>/ {html.escape(str(ex['post_date']))}</span>
                    <span>/ {int(ex['likes'])} LIKES</span>
                    <span>/ [{html.escape(ex['item_mentioned'].upper())}]</span>
                    <a class="proof-link" href="{html.escape(ex['post_url'])}" target="_blank" rel="noopener">OPEN POST -></a>
                  </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        st.markdown("</div>", unsafe_allow_html=True)

    # Full 1-Page Executive Dossier Preview
    with st.expander("INSPECT PRINT-READY 1-PAGE EXECUTIVE DOSSIER (HTML PREVIEW)", expanded=False):
        components.html(summary["html_report"], height=940, scrolling=True)
    with st.expander("VIEW RAW MARKDOWN BRIEF", expanded=False):
        st.markdown(summary["markdown_report"])


# ---------------------------------------------------------------------------
# VIEW 05: DATA INTELLIGENCE
# ---------------------------------------------------------------------------
def _view_intelligence(summary: Dict[str, Any] | None) -> None:
    st.markdown(
        """
        <div class="masthead">
          <div>
            <div class="eyebrow">05 // OPERATIONAL DATA EXPLORER</div>
            <h1 class="display-h1">Data Intelligence</h1>
          </div>
          <div class="masthead-meta">
            <div>SEARCHABLE LEAD LEDGER</div>
            <div>INTERACTIVE DEMAND ANALYTICS</div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if not summary:
        st.info("No dataset loaded. Execute an audit in 01 / COMMAND to explore demand patterns and leads.")
        return

    df = pd.DataFrame(st.session_state.get("flagged_comments", []))

    c1, c2 = st.columns(2)
    with c1:
        st.markdown(
            """
            <div class="frame-box">
              <div class="frame-head">
                <span class="frame-title">Missed Demand Velocity Over Time</span>
                <span class="frame-tag">Post Date vs. Unanswered Leads</span>
              </div>
            """,
            unsafe_allow_html=True,
        )
        t_fig = _chart_timeline(df)
        if t_fig.data:
            st.plotly_chart(t_fig, use_container_width=True, config={"displayModeBar": False})
        else:
            st.caption("No dated buying-intent comments available to plot.")
        st.markdown("</div>", unsafe_allow_html=True)

    with c2:
        st.markdown(
            """
            <div class="frame-box">
              <div class="frame-head">
                <span class="frame-title">Engagement vs. Intent Signal Matrix</span>
                <span class="frame-tag">Comment Likes by Confidence</span>
              </div>
            """,
            unsafe_allow_html=True,
        )
        s_fig = _chart_engagement_scatter(df)
        if s_fig.data:
            st.plotly_chart(s_fig, use_container_width=True, config={"displayModeBar": False})
        else:
            st.caption("No buying-intent leads to plot.")
        st.markdown("</div>", unsafe_allow_html=True)

    # Full Interactive Lead Ledger
    st.markdown(
        """
        <div class="frame-box">
          <div class="frame-head">
            <span class="frame-title">Unanswered Buying-Intent Lead Ledger</span>
            <span class="frame-tag">Searchable &amp; Exportable</span>
          </div>
        """,
        unsafe_allow_html=True,
    )
    if df.empty:
        st.caption("Zero unanswered buying-intent comments found.")
    else:
        f1, f2, f3 = st.columns()
        with f1:
            q = st.text_input(
                "Search Comment, Product, or Viewer Handle",
                placeholder="sofa, lamp, hoops, link...",
                key="intel_search",
            )
        with f2:
            conf_sel = st.multiselect(
                "Confidence Signal",
                options=["high", "medium"],
                default=["high", "medium"],
                key="intel_conf",
            )
        with f3:
            sort_opt = st.selectbox(
                "Sort By",
                ["Highest Likes", "Newest Date", "High Confidence First"],
                key="intel_sort",
            )

        view_df = df.copy()
        if conf_sel:
            view_df = view_df[view_df["confidence"].isin(conf_sel)]
        if q.strip():
            ql = q.strip().lower()
            mask = (
                view_df["comment_text"].str.lower().str.contains(ql, na=False)
                | view_df["item_mentioned"].str.lower().str.contains(ql, na=False)
                | view_df["commenter_handle"].str.lower().str.contains(ql, na=False)
            )
            view_df = view_df[mask]

        if sort_opt == "Highest Likes":
            view_df = view_df.sort_values("likes", ascending=False)
        elif sort_opt == "Newest Date":
            view_df = view_df.sort_values("post_date", ascending=False)
        else:
            view_df = view_df.sort_values(["confidence", "likes"], ascending=[True, False])

        st.caption(f"SHOWING {len(view_df)} OF {len(df)} ISOLATED BUYING LEADS")
        st.dataframe(
            view_df[
                [
                    "post_date",
                    "commenter_handle",
                    "comment_text",
                    "item_mentioned",
                    "confidence",
                    "likes",
                    "post_url",
                ]
            ],
            use_container_width=True,
            hide_index=True,
            column_config={
                "post_date": st.column_config.TextColumn("DATE", width="small"),
                "commenter_handle": st.column_config.TextColumn("VIEWER", width="small"),
                "comment_text": st.column_config.TextColumn("COMMENT", width="large"),
                "item_mentioned": st.column_config.TextColumn("PRODUCT", width="medium"),
                "confidence": st.column_config.TextColumn("SIGNAL", width="small"),
                "likes": st.column_config.NumberColumn("LIKES", format="%d", width="small"),
                "post_url": st.column_config.LinkColumn("SOURCE", display_text="OPEN ->", width="small"),
            },
        )
    st.markdown("</div>", unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# VIEW 06: CHRONOLOGICAL ACTIVITY LOG (Real Session Telemetry Only)
# ---------------------------------------------------------------------------
def _view_log() -> None:
    st.markdown(
        """
        <div class="masthead">
          <div>
            <div class="eyebrow">06 // SYSTEM TELEMETRY &amp; AUDIT TRAIL</div>
            <h1 class="display-h1">Activity Log</h1>
          </div>
          <div class="masthead-meta">
            <div>RECORDED EVENTS: REAL SESSION ACTIONS ONLY</div>
            <div>ZERO FABRICATED TELEMETRY</div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    logs = st.session_state.get("activity_log", [])
    l1, l2 = st.columns([2.2, 1])
    with l1:
        lvl_filter = st.multiselect(
            "Filter Event Levels",
            options=["INFO", "PIPELINE", "AGENT", "ERROR"],
            default=["INFO", "PIPELINE", "AGENT", "ERROR"],
            key="log_lvl",
        )
    with l2:
        st.markdown("<div style='height: 22px;'></div>", unsafe_allow_html=True)
        if st.button("CLEAR LOG BUFFER", type="secondary", use_container_width=True):
            st.session_state["activity_log"] = []
            _log_event("INFO", "SYSTEM", "Activity log cleared by operator.")
            st.rerun()

    filtered = [e for e in logs if e["level"] in lvl_filter]
    rows_html = "".join(
        f"""
        <div class="term-row">
          <span class="term-ts">{html.escape(e['timestamp'])}</span>
          <span class="term-lvl-{html.escape(e['level'])}">{html.escape(e['level'])}</span>
          <span class="term-actor">{html.escape(e['actor'])}</span>
          <div>
            <div class="term-msg">{html.escape(e['message'])}</div>
            {f"<div class='term-det'>{html.escape(e['detail'])}</div>" if e.get('detail') else ""}
          </div>
        </div>
        """
        for e in filtered
    )

    st.markdown(
        f"""
        <div class="frame-box dark">
          <div class="frame-head">
            <span class="frame-title">Chronological Event Stream ({len(filtered)} entries)</span>
            <span class="frame-tag">Newest First</span>
          </div>
          {rows_html or "<div class='term-det'>No events match the active filter.</div>"}
        </div>
        """,
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# Entrypoint Router
# ---------------------------------------------------------------------------
def main() -> None:
    summary = _get_current_summary()
    _render_chrome(summary)

    view = st.session_state.get("active_view", "COMMAND")
    if view == "COMMAND":
        _view_command(summary)
    elif view == "AGENTS":
        _view_agents(summary)
    elif view == "WORKFLOW":
        _view_workflow(summary)
    elif view == "CAMPAIGNS":
        _view_campaigns(summary)
    elif view == "INTELLIGENCE":
        _view_intelligence(summary)
    elif view == "LOG":
        _view_log()


if __name__ == "__main__":
    main()
