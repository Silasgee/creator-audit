"""
app.py
------
AI Operations Command Center for Creator Missed Revenue Audit.
Editorial Swiss-technical UI: zero emojis, zero purple gradients, zero sidebar.
Preserves all Bright Data, Gemini/OpenAI, and Pandas/Report functionality.
"""

from __future__ import annotations

import html
import hmac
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
from scraper import ScraperError, scrape_creator_comments

load_dotenv()

st.set_page_config(
    page_title="CREATOR OPS // COMMAND CENTER",
    layout="wide",
    initial_sidebar_state="expanded",
)


def _get_secret(key: str) -> str:
    env_val = os.getenv(key, "")
    if env_val:
        return env_val
    try:
        return str(st.secrets.get(key, ""))
    except Exception:
        return ""


def _render_authentication_gate() -> bool:
    """Fail closed until a valid server-side password is configured and supplied."""
    expected = _get_secret("CREATOR_OPS_PASSWORD")
    if not expected:
        st.markdown(
            '<div style="max-width:680px;margin:12vh auto 0;padding:28px;border:1.5px solid #111110;background:#FFFFFF;">'
            '<div style="font-family:monospace;color:#D9381E;letter-spacing:.12em;font-size:.75rem;">CREATOR.OPS // PRIVATE INSTANCE</div>'
            '<h1 style="font-family:Georgia,serif;font-weight:400;color:#111110;">Access is not configured</h1>'
            '<p style="color:#5C5A54;">The app owner must add <code>CREATOR_OPS_PASSWORD</code> in Streamlit Community Cloud → App settings → Secrets, then restart the app.</p>'
            '</div>',
            unsafe_allow_html=True,
        )
        return False

    if st.session_state.get("creator_ops_authenticated") is True:
        return True

    st.markdown(
        '<div style="max-width:520px;margin:12vh auto 0;padding:30px;border:1.5px solid #111110;background:#FFFFFF;">'
        '<div style="font-family:monospace;color:#D9381E;letter-spacing:.12em;font-size:.75rem;">CREATOR.OPS // PRIVATE INSTANCE</div>'
        '<h1 style="font-family:Georgia,serif;font-weight:400;color:#111110;margin-bottom:4px;">Command Center</h1>'
        '<p style="font-family:monospace;color:#5C5A54;font-size:.78rem;letter-spacing:.08em;">AUTHORIZED ACCESS ONLY</p>'
        '</div>',
        unsafe_allow_html=True,
    )
    with st.form("creator_ops_login"):
        supplied = st.text_input("ACCESS PASSWORD", type="password")
        submitted = st.form_submit_button("UNLOCK COMMAND CENTER", type="primary", use_container_width=True)
    if submitted:
        if hmac.compare_digest(supplied, expected):
            st.session_state["creator_ops_authenticated"] = True
            st.rerun()
        else:
            st.error("Incorrect password. Please try again.")
    return False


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
    st.session_state["activity_log"] = st.session_state["activity_log"][:200]


def _init_state() -> None:
    defaults: Dict[str, Any] = {
        "active_view": "COMMAND",
        "theme_dark": False,
        "cfg_mock_mode": True,
        "cfg_platform": "Instagram",
        "cfg_handle": "@claire.living",
        "cfg_lookback": 180,
        "cfg_max_posts": 25,
        "cfg_max_comments": 100,
        "cfg_provider": "gemini",
        "cfg_aov": 75,
        "cfg_currency": "USD",
        "cfg_aov_usd": 75,
        "cfg_aov_ngn": 75000,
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
            "Ready for Sample Dataset execution or Live Bright Data + AI audit.",
        )


if not _render_authentication_gate():
    st.stop()

_init_state()

# Creator.OPS product UI — light workspace, precise orange accent, real data only.
st.markdown(
    """
    <style>
      @import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=IBM+Plex+Mono:wght@400;500;600&display=swap');

      :root {
        --canvas: #F5F6F8;
        --surface: #FFFFFF;
        --surface-soft: #F8F9FB;
        --ink: #202936;
        --muted: #697586;
        --line: #E5E8ED;
        --orange: #E85D32;
        --orange-soft: #FFF1EB;
        --green: #16845B;
        --red: #C94343;
        --shadow: 0 1px 2px rgba(16,24,40,.04), 0 8px 24px rgba(16,24,40,.035);
      }

      html, body, .stApp { background:var(--canvas)!important; color:var(--ink)!important; font-family:'DM Sans',sans-serif!important; }
      header[data-testid="stHeader"] { background:rgba(245,246,248,.92)!important; }
      #MainMenu, footer { visibility:hidden; }
      .block-container { max-width:1600px!important; padding:1.65rem 2.2rem 3.5rem!important; }
      [data-testid="stSidebar"] { display:block!important; background:#fff!important; border-right:1px solid var(--line)!important; min-width:248px!important; }
      [data-testid="stSidebar"] > div:first-child { padding:1.4rem 1rem 2rem!important; }
      [data-testid="stSidebar"] [data-testid="stVerticalBlock"] { gap:.45rem!important; }
      [data-testid="stSidebar"] .stButton > button { justify-content:flex-start!important; text-align:left!important; padding:.72rem .85rem!important; border:1px solid transparent!important; border-radius:9px!important; background:transparent!important; color:#536071!important; font-family:'DM Sans',sans-serif!important; font-size:.91rem!important; font-weight:600!important; letter-spacing:0!important; text-transform:none!important; min-height:42px!important; }
      [data-testid="stSidebar"] .stButton > button:hover { background:#F4F6F8!important; border-color:#EDF0F3!important; color:var(--ink)!important; }
      [data-testid="stSidebar"] .stButton > button[kind="primary"] { background:var(--orange-soft)!important; border-color:#F8D9CC!important; color:#C84D27!important; }
      [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p { color:var(--muted); }

      .stTextInput input,.stNumberInput input,.stSelectbox div[data-baseweb="select"]>div,.stMultiSelect div[data-baseweb="select"]>div {
        background:#fff!important; color:var(--ink)!important; border:1px solid #DCE1E7!important; border-radius:8px!important; font-family:'DM Sans',sans-serif!important; font-size:.92rem!important; min-height:42px;
      }
      .stTextInput input:focus,.stNumberInput input:focus { border-color:var(--orange)!important; box-shadow:0 0 0 2px rgba(232,93,50,.12)!important; }
      .stTextInput label,.stNumberInput label,.stSelectbox label,.stMultiSelect label,.stSlider label,.stToggle label {
        color:#596577!important; font-family:'DM Sans',sans-serif!important; font-size:.78rem!important; font-weight:600!important; letter-spacing:.01em!important; text-transform:none!important;
      }
      .stButton>button,.stDownloadButton>button { border-radius:8px!important; font-family:'DM Sans',sans-serif!important; font-size:.88rem!important; font-weight:650!important; letter-spacing:0!important; text-transform:none!important; padding:.62rem .95rem!important; min-height:40px!important; transition:all .15s ease; }
      .stButton>button[kind="primary"],.stDownloadButton>button[kind="primary"] { background:var(--orange)!important; border:1px solid var(--orange)!important; color:#fff!important; box-shadow:0 2px 5px rgba(232,93,50,.16); }
      .stButton>button[kind="primary"]:hover,.stDownloadButton>button[kind="primary"]:hover { background:#D94F27!important; border-color:#D94F27!important; }
      .stButton>button[kind="secondary"],.stDownloadButton>button[kind="secondary"] { background:#fff!important; border:1px solid #DCE1E7!important; color:#344054!important; }
      .stButton>button[kind="secondary"]:hover,.stDownloadButton>button[kind="secondary"]:hover { background:#F8F9FB!important; border-color:#C9D0D9!important; }
      [data-testid="stMetric"] { background:#fff; border:1px solid var(--line); border-radius:12px; padding:16px 18px; box-shadow:var(--shadow); }
      [data-testid="stMetricLabel"] { color:var(--muted)!important; font-size:.78rem!important; }
      [data-testid="stMetricValue"] { color:var(--ink)!important; font-weight:700!important; }
      [data-testid="stDataFrame"],[data-testid="stTable"] { border:1px solid var(--line); border-radius:10px; overflow:hidden; }
      [data-testid="stExpander"],[data-testid="stStatusWidget"] { border:1px solid var(--line)!important; border-radius:10px!important; background:#fff!important; }
      [data-testid="stAlert"] { border-radius:9px!important; }

      .os-topbar { background:#fff; border:1px solid var(--line); border-radius:12px; padding:12px 16px; margin:0 0 24px; display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:10px; box-shadow:var(--shadow); color:var(--muted); font-size:.78rem; }
      .os-left,.os-right { display:flex; align-items:center; gap:16px; flex-wrap:wrap; }
      .os-brand { color:var(--ink); font-weight:750; font-size:.9rem; letter-spacing:-.02em; }
      .led { display:inline-block; width:7px; height:7px; border-radius:50%; margin-right:6px; vertical-align:middle; }
      .led-ok { background:#20A36B; box-shadow:0 0 0 3px #E5F5ED; }
      .led-idle { background:#AAB2BD; }

      .masthead { display:flex; justify-content:space-between; align-items:flex-end; flex-wrap:wrap; gap:14px; padding:0 0 18px; border-bottom:1px solid var(--line); margin-bottom:20px; }
      .eyebrow { color:var(--orange); font-family:'IBM Plex Mono',monospace; font-size:.68rem; font-weight:600; letter-spacing:.06em; margin-bottom:8px; }
      .display-h1 { color:var(--ink); font-size:2.15rem; font-weight:750; line-height:1.12; letter-spacing:-.055em; margin:0; }
      .masthead-meta { color:var(--muted); text-align:right; font-size:.76rem; line-height:1.7; }

      .metric-strip { display:grid; grid-template-columns:repeat(5,minmax(0,1fr)); gap:12px; background:transparent; border:0; margin:18px 0 22px; }
      @media(max-width:1100px){.metric-strip{grid-template-columns:repeat(2,minmax(0,1fr));}}
      @media(max-width:600px){.metric-strip{grid-template-columns:1fr;}}
      .m-cell { background:#fff; border:1px solid var(--line); border-radius:11px; padding:16px; box-shadow:var(--shadow); min-width:0; }
      .m-cell.dark { background:#FFF7F3; border-color:#F5D8CC; color:var(--ink); }
      .m-kicker { color:var(--muted); font-size:.72rem; font-weight:600; letter-spacing:.01em; }
      .m-val { color:var(--ink); font-size:1.75rem; font-weight:750; letter-spacing:-.055em; margin-top:9px; line-height:1.1; font-variant-numeric:tabular-nums; overflow-wrap:anywhere; }
      .m-val.signal { color:var(--orange); }
      .m-sub { color:var(--muted); font-size:.7rem; margin-top:7px; line-height:1.4; }

      .audit-setup { margin-top:18px; }
      .audit-setup .stButton>button { min-height:46px!important; font-size:.94rem!important; }
      .audit-setup .stTextInput input,.audit-setup .stSelectbox div[data-baseweb="select"]>div,.audit-setup .stNumberInput input { min-height:46px!important; }
      .audit-setup .stToggle { padding-top:2px; }
      .frame-box { background:#fff; border:1px solid var(--line); border-radius:12px; padding:18px; margin-bottom:16px; box-shadow:var(--shadow); min-width:0; }
      .frame-box.dark { background:#fff; color:var(--ink); }
      .frame-head { display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px; border-bottom:1px solid var(--line); padding-bottom:12px; margin-bottom:14px; }
      .frame-title { color:var(--ink); font-size:.9rem; font-weight:700; letter-spacing:-.01em; }
      .frame-tag { color:var(--muted); font-size:.7rem; }

      .intervention-bar { background:#FFF8F4; border:1px solid #F5D9CD; border-left:4px solid var(--orange); border-radius:9px; padding:13px 16px; margin-bottom:16px; }
      .intervention-bar.ok { background:#F2FAF6; border-color:#D7EEE2; border-left-color:var(--green); }
      .int-title { color:#C84D27; font-size:.75rem; font-weight:700; margin-bottom:3px; }
      .intervention-bar.ok .int-title { color:var(--green); }
      .int-body { color:#394454; font-size:.86rem; line-height:1.5; }

      .agent-grid { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:14px; margin-bottom:18px; }
      @media(max-width:960px){.agent-grid{grid-template-columns:1fr;}}
      .agent-card { background:#fff; border:1px solid var(--line); border-radius:12px; padding:17px; box-shadow:var(--shadow); min-width:0; }
      .agent-top { display:flex; justify-content:space-between; align-items:center; gap:8px; border-bottom:1px solid var(--line); padding-bottom:11px; margin-bottom:13px; }
      .agent-id { color:#586577; font-size:.7rem; font-weight:700; }
      .pill { border-radius:20px; font-size:.64rem; font-weight:700; padding:4px 9px; background:#F0F2F5; color:#596577; }
      .pill-ok { background:#E8F6EF; color:#16845B; }
      .pill-run { background:#EAF2FF; color:#3268B2; }
      .pill-err { background:#FCECEC; color:#BD3939; }
      .pill-idle { background:#F0F2F5; color:#697586; }
      .agent-name { color:var(--ink); font-size:1.13rem; font-weight:700; letter-spacing:-.025em; margin-bottom:7px; }
      .agent-desc { color:var(--muted); font-size:.82rem; margin-bottom:14px; line-height:1.5; }
      .agent-kv { color:#596577; font-size:.74rem; border-top:1px solid var(--line); padding-top:10px; line-height:1.85; }

      .wf-grid { display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:10px; background:transparent; border:0; margin-bottom:18px; }
      @media(max-width:960px){.wf-grid{grid-template-columns:1fr 1fr;}}
      .wf-node { background:#fff; border:1px solid var(--line); border-radius:11px; padding:16px; box-shadow:var(--shadow); min-width:0; }
      .wf-step { color:var(--orange); font-size:.67rem; font-weight:700; margin-bottom:8px; }
      .wf-title { color:var(--ink); font-size:.9rem; font-weight:700; margin-bottom:6px; }
      .wf-metric { color:var(--ink); font-size:1.2rem; font-weight:750; margin:9px 0 4px; }
      .wf-meta { color:var(--muted); font-size:.72rem; line-height:1.55; }

      .term-row { display:grid; grid-template-columns:95px 72px 130px 1fr; gap:10px; padding:10px 4px; border-bottom:1px solid var(--line); font-size:.74rem; align-items:start; }
      @media(max-width:760px){.term-row{grid-template-columns:1fr;gap:3px;}}
      .term-ts,.term-det { color:var(--muted); }
      .term-lvl-INFO,.term-lvl-AGENT { color:var(--green); font-weight:700; }
      .term-lvl-PIPELINE { color:#A86A12; font-weight:700; }
      .term-lvl-ERROR { color:var(--red); font-weight:700; }
      .term-actor { color:#596577; font-weight:600; }
      .term-msg { color:var(--ink); }
      .term-det { font-size:.68rem; margin-top:3px; }
      .proof-row { background:#fff; border:1px solid var(--line); border-radius:9px; padding:13px 14px; margin-bottom:9px; }
      .proof-q { color:var(--ink); font-size:.88rem; font-weight:500; margin-bottom:7px; line-height:1.45; }
      .proof-meta { display:flex; flex-wrap:wrap; gap:10px; align-items:center; color:var(--muted); font-size:.7rem; }
      .proof-link { margin-left:auto; color:var(--orange)!important; font-weight:700; text-decoration:none; }
      /* Ambient pixel motion: quiet corner detail, never blocks controls. */
      .ambient-pixels { position:fixed; width:150px; height:150px; pointer-events:none; z-index:0; opacity:.62; overflow:hidden; }
      .ambient-pixels.top-right { top:72px; right:18px; }
      .ambient-pixels.bottom-left { bottom:18px; left:258px; }
      .ambient-pixels span { position:absolute; width:5px; height:5px; border-radius:1px; background:#E85D32; opacity:0; animation:pixel-drift 7.5s ease-in-out infinite; }
      .ambient-pixels span:nth-child(3n) { background:#AAB4C2; width:4px; height:4px; animation-duration:9s; }
      .ambient-pixels span:nth-child(4n) { background:#F0A184; width:7px; height:7px; animation-duration:8.2s; }
      .ambient-pixels span:nth-child(1) { left:12%; top:65%; animation-delay:-1s; }
      .ambient-pixels span:nth-child(2) { left:28%; top:28%; animation-delay:-4s; }
      .ambient-pixels span:nth-child(3) { left:48%; top:72%; animation-delay:-2.5s; }
      .ambient-pixels span:nth-child(4) { left:67%; top:18%; animation-delay:-6s; }
      .ambient-pixels span:nth-child(5) { left:82%; top:48%; animation-delay:-3s; }
      .ambient-pixels span:nth-child(6) { left:18%; top:12%; animation-delay:-5s; }
      .ambient-pixels span:nth-child(7) { left:56%; top:42%; animation-delay:-.5s; }
      .ambient-pixels span:nth-child(8) { left:88%; top:82%; animation-delay:-7s; }
      @keyframes pixel-drift {
        0%,100% { transform:translate3d(0,8px,0) scale(.65); opacity:0; }
        18% { opacity:.72; }
        52% { transform:translate3d(13px,-15px,0) scale(1); opacity:.48; }
        82% { opacity:.12; }
      }
      @media (prefers-reduced-motion: reduce) { .ambient-pixels span { animation:none!important; opacity:.22; } }
      pre { background:#F7F8FA!important; color:var(--ink)!important; border:1px solid var(--line)!important; border-radius:8px!important; }
    </style>
    """,
    unsafe_allow_html=True,
)


if st.session_state.get("theme_dark", False):
    st.markdown(
        """
        <style>
        :root { --canvas:#0B1118; --surface:#121B25; --surface-soft:#172330; --ink:#E7EDF4; --muted:#9AA8B8; --line:#293746; --orange:#F07850; --orange-soft:#38241F; --green:#42B883; --red:#F07178; --shadow:0 8px 28px rgba(0,0,0,.24); }
        html,body,.stApp,[data-testid="stAppViewContainer"] { background:var(--canvas)!important; color:var(--ink)!important; }
        header[data-testid="stHeader"] { background:rgba(11,17,24,.94)!important; }
        [data-testid="stSidebar"] { background:#101923!important; border-right:1px solid var(--line)!important; }
        [data-testid="stSidebar"] .stButton>button { color:#C1CBD6!important; }
        [data-testid="stSidebar"] .stButton>button:hover { background:#1B2936!important; border-color:#2C3B4B!important; color:#fff!important; }
        [data-testid="stSidebar"] .stButton>button[kind="primary"] { background:#38241F!important; border-color:#654033!important; color:#FF9A78!important; }
        .stTextInput input,.stNumberInput input,.stSelectbox div[data-baseweb="select"]>div,.stMultiSelect div[data-baseweb="select"]>div { background:#172330!important; color:var(--ink)!important; border-color:#344454!important; }
        .stTextInput label,.stNumberInput label,.stSelectbox label,.stMultiSelect label,.stSlider label,.stToggle label,.stRadio label,.stCheckbox label { color:#B4C0CD!important; }
        .stButton>button[kind="secondary"],.stDownloadButton>button[kind="secondary"] { background:#172330!important; border-color:#344454!important; color:#DCE5EE!important; }
        .stButton>button[kind="secondary"]:hover,.stDownloadButton>button[kind="secondary"]:hover { background:#223242!important; }
        [data-testid="stMetric"],[data-testid="stExpander"],[data-testid="stStatusWidget"],[data-testid="stDataFrame"],[data-testid="stTable"] { background:var(--surface)!important; border-color:var(--line)!important; color:var(--ink)!important; }
        [data-testid="stMetricLabel"],[data-testid="stCaptionContainer"],.stMarkdown p,.stMarkdown li { color:var(--muted); }
        [data-testid="stMetricValue"],[data-testid="stMetricDelta"] { color:var(--ink)!important; }
        .os-topbar,.frame-box,.frame-head,.agent-card,.workflow-card,.report-card,.lead-card,.m-cell,.panel,.surface,.chart-card { background:var(--surface)!important; border-color:var(--line)!important; color:var(--ink)!important; }
        .display-h1,.os-brand,.frame-title,.section-title,.card-title,.m-val { color:var(--ink)!important; }
        .masthead,.frame-head,.section-head { border-color:var(--line)!important; }
        .masthead-meta,.frame-tag,.m-sub,.muted,.eyebrow-sub { color:var(--muted)!important; }
        .m-cell.dark { background:#070C11!important; color:#F1F5F9!important; }
        .intervention-bar { background:#2C211D!important; border-color:#A84E32!important; }
        .intervention-bar .int-body { color:#E7C7BA!important; }
        pre,code,[data-testid="stCode"] { background:#101923!important; color:#E7EDF4!important; border-color:var(--line)!important; }
        [data-testid="stAlert"] { background:#172330!important; color:var(--ink)!important; }
        [data-testid="stPlotlyChart"] { filter:brightness(.92) contrast(1.02); }
        div[data-baseweb="select"] svg { fill:#C7D1DC!important; }
        hr { border-color:var(--line)!important; }
        </style>
        """,
        unsafe_allow_html=True,
    )
else:
    st.markdown(
        '<style>:root{--canvas:#F5F6F8;--surface:#FFFFFF;--surface-soft:#F8F9FB;--ink:#202936;--muted:#697586;--line:#E5E8ED;--orange:#E85D32;--orange-soft:#FFF1EB;}</style>',
        unsafe_allow_html=True,
    )



def _render_binary_boot_sequence():
    """Keep a cinematic execution layer visible while the audit agents work."""
    streams = [
        "01001010 10110100 00101101 11001010 01010110 10100101",
        "10100101 01011010 11010010 00101101 10101001 01010110",
        "00110101 11001010 01010101 10100110 01101001 10010110",
        "11010100 00101101 10101010 01010101 11001010 00110101",
        "01011010 10100101 00110110 11001001 01010110 10101001",
        "10101001 01100101 11010010 00101101 10100101 01011010",
    ]
    columns = "".join(
        f'<div class="binary-column" style="--x:{x}%;--delay:{(i * -0.73):.2f}s">{html.escape(streams[i % len(streams)])}</div>'
        for i, x in enumerate([3, 12, 22, 32, 43, 54, 65, 76, 87, 96])
    )
    overlay_html = f"""
    <style>
      .ops-boot {{ position:fixed; inset:0; z-index:999999; background:rgba(7,10,14,.965);
        color:#E8EDF2; display:grid; place-items:center; overflow:hidden; font-family:ui-monospace,SFMono-Regular,Consolas,monospace; }}
      .ops-boot:before {{ content:""; position:absolute; inset:0; pointer-events:none;
        background:repeating-linear-gradient(0deg,transparent 0 3px,rgba(255,255,255,.035) 4px); }}
      .ops-boot-grid {{ position:absolute; inset:-30%; opacity:.32; background-image:
        linear-gradient(rgba(232,93,50,.12) 1px,transparent 1px),linear-gradient(90deg,rgba(232,93,50,.12) 1px,transparent 1px);
        background-size:44px 44px; transform:perspective(500px) rotateX(58deg) scale(1.5); }}
      .binary-column {{ position:absolute; left:var(--x); top:-65%; width:8%; color:#E85D32;
        font-size:clamp(10px,1.1vw,15px); line-height:2.1; letter-spacing:.12em; opacity:.42;
        overflow-wrap:anywhere; white-space:normal; animation:binary-fall 5.8s linear infinite; animation-delay:var(--delay); }}
      .ops-boot-panel {{ position:relative; z-index:2; width:min(760px,90vw); padding:28px 32px;
        border:1px solid rgba(232,93,50,.55); background:rgba(8,12,17,.92);
        box-shadow:0 0 70px rgba(232,93,50,.14),inset 0 0 35px rgba(232,93,50,.04); }}
      .ops-boot-kicker {{ color:#E85D32; font-size:11px; letter-spacing:.22em; }}
      .ops-boot-title {{ margin:14px 0 7px; font-size:clamp(22px,3.4vw,32px); font-weight:700; letter-spacing:.04em; }}
      .ops-boot-copy {{ color:#9AA6B2; font-size:12px; letter-spacing:.08em; }}
      .ops-boot-track {{ height:3px; margin-top:22px; background:#26303A; overflow:hidden; }}
      .ops-boot-track:after {{ content:""; display:block; height:100%; width:34%; background:#E85D32;
        box-shadow:0 0 14px #E85D32; animation:boot-progress 3.4s ease-in-out infinite; }}
      .ops-boot-status {{ display:flex; justify-content:space-between; margin-top:10px; color:#788692; font-size:10px; letter-spacing:.12em; }}
      .ops-boot-dot {{ display:inline-block; width:6px; height:6px; margin-right:8px; background:#E85D32; border-radius:50%; animation:boot-pulse .8s infinite alternate; }}
      .ops-agent-grid {{ display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:12px; margin-top:24px; }}
      .ops-agent {{ min-height:138px; padding:13px 12px 11px; border:1px solid #303A44; background:rgba(255,255,255,.025); position:relative; overflow:hidden; }}
      .ops-agent:after {{ content:""; position:absolute; inset:0 auto 0 -100%; width:65%; background:linear-gradient(90deg,transparent,rgba(232,93,50,.09),transparent); animation:agent-scan 2.8s linear infinite; }}
      .ops-agent:nth-child(2):after {{ animation-delay:.65s; }}
      .ops-agent:nth-child(3):after {{ animation-delay:1.3s; }}
      .ops-agent-head {{ width:42px; height:34px; margin:1px auto 10px; border:1px solid #E85D32; border-radius:9px 9px 7px 7px; position:relative; background:#141C24; box-shadow:0 0 17px rgba(232,93,50,.14); animation:bot-bob 1.8s ease-in-out infinite; }}
      .ops-agent-head:before {{ content:""; position:absolute; width:4px; height:7px; border-radius:3px; background:#E85D32; top:-9px; left:18px; box-shadow:0 -4px 0 -1px #E85D32; }}
      .ops-agent-head:after {{ content:""; position:absolute; width:5px; height:5px; border-radius:50%; background:#F6A17F; top:13px; left:9px; box-shadow:17px 0 0 #F6A17F,0 0 8px #E85D32,17px 0 8px #E85D32; animation:bot-blink 3.2s infinite; }}
      .ops-agent-arms {{ position:absolute; width:62px; height:12px; left:50%; top:17px; transform:translateX(-50%); border-left:2px solid #8794A0; border-right:2px solid #8794A0; animation:bot-work .55s ease-in-out infinite alternate; }}
      .ops-agent-name {{ color:#E85D32; text-align:center; font-size:10px; letter-spacing:.12em; position:relative; z-index:1; }}
      .ops-agent-task {{ color:#9AA6B2; text-align:center; font-size:10px; margin-top:5px; position:relative; z-index:1; }}
      .ops-agent-led {{ width:5px; height:5px; display:inline-block; border-radius:50%; background:#E85D32; margin-right:5px; animation:boot-pulse .7s infinite alternate; }}
      @keyframes binary-fall {{ from {{ transform:translateY(0); }} to {{ transform:translateY(230vh); }} }}
      @keyframes boot-progress {{ 0% {{ transform:translateX(-100%); }} 100% {{ transform:translateX(300%); }} }}
      @keyframes boot-pulse {{ to {{ opacity:.2; box-shadow:0 0 0 transparent; }} }}
      @keyframes bot-bob {{ 0%,100% {{ transform:translateY(0); }} 50% {{ transform:translateY(-5px); }} }}
      @keyframes bot-work {{ from {{ transform:translateX(-50%) rotate(-8deg); }} to {{ transform:translateX(-50%) rotate(8deg); }} }}
      @keyframes bot-blink {{ 0%,46%,50%,100% {{ opacity:1; }} 48% {{ opacity:.12; }} }}
      @keyframes agent-scan {{ to {{ left:140%; }} }}
      @media(max-width:560px) {{ .ops-agent-grid {{ gap:6px; }} .ops-agent {{ padding:10px 4px; }} .ops-agent-task {{ font-size:9px; }} }}
      @media(prefers-reduced-motion:reduce) {{ .binary-column,.ops-boot-track:after,.ops-boot-dot,.ops-agent:after,.ops-agent-head,.ops-agent-arms {{ animation:none!important; }} }}
    </style>
    <div class="ops-boot" role="status" aria-live="polite">
      <div class="ops-boot-grid"></div>{columns}
      <div class="ops-boot-panel">
        <div class="ops-boot-kicker">CREATOR.OPS // SECURE EXECUTION</div>
        <div class="ops-boot-title">AUDIT SYSTEMS ONLINE</div>
        <div class="ops-boot-copy">Live data extraction · Intent analysis · Revenue intelligence</div>
        <div class="ops-agent-grid">
          <div class="ops-agent"><div class="ops-agent-head"><div class="ops-agent-arms"></div></div><div class="ops-agent-name"><i class="ops-agent-led"></i>AGENT 01</div><div class="ops-agent-task">EXTRACTION / SCANNING</div></div>
          <div class="ops-agent"><div class="ops-agent-head"><div class="ops-agent-arms"></div></div><div class="ops-agent-name"><i class="ops-agent-led"></i>AGENT 02</div><div class="ops-agent-task">CLASSIFICATION / AI</div></div>
          <div class="ops-agent"><div class="ops-agent-head"><div class="ops-agent-arms"></div></div><div class="ops-agent-name"><i class="ops-agent-led"></i>AGENT 03</div><div class="ops-agent-task">DOSSIER / REPORTING</div></div>
        </div>
        <div class="ops-boot-track"></div>
        <div class="ops-boot-status"><span><i class="ops-boot-dot"></i> AGENTS PROCESSING</span><span>DO NOT CLOSE SESSION</span></div>
      </div>
    </div>
    """
    boot_slot = st.empty()
    boot_slot.markdown(overlay_html, unsafe_allow_html=True)
    return boot_slot


def _run_pipeline() -> None:
    mock_mode = bool(st.session_state["cfg_mock_mode"])
    platform = str(st.session_state["cfg_platform"])
    handle = str(st.session_state["cfg_handle"])
    lookback_days = int(st.session_state["cfg_lookback"])
    max_posts = int(st.session_state["cfg_max_posts"])
    max_comments = int(st.session_state["cfg_max_comments"])
    provider = str(st.session_state["cfg_provider"])
    model_name = "gemini-3.5-flash-lite" if provider == "gemini" else "gpt-4o-mini"
    if st.session_state.get("creator_ops_authenticated") is not True:
        st.error("Authentication required. Please sign in again.")
        st.stop()

    brightdata_api_key = _get_secret("BRIGHTDATA_API_KEY")
    ai_key = _get_secret("GEMINI_API_KEY" if provider == "gemini" else "OPENAI_API_KEY")
    if not mock_mode and not brightdata_api_key:
        st.error("Live mode requires BRIGHTDATA_API_KEY in Streamlit Secrets or the server environment.")
        return
    if not mock_mode and not ai_key:
        st.error(f"Live mode requires {'GEMINI_API_KEY' if provider == 'gemini' else 'OPENAI_API_KEY'} in Streamlit Secrets or the server environment.")
        return

    boot_slot = _render_binary_boot_sequence()
    st.session_state["agent_states"] = {"EXTRACTION": "RUNNING", "CLASSIFIER": "QUEUED", "COMPILER": "QUEUED"}
    mode_tag = "SAMPLE" if mock_mode else "LIVE"
    _log_event(
        "PIPELINE",
        "ORCHESTRATOR",
        f"Audit initiated for {handle or '@claire.living'} on {platform}.",
        f"Mode={mode_tag} | Lookback={lookback_days}d | MaxPosts={max_posts} | Engine={model_name}",
    )

    progress_bar = st.progress(0.0, text="STAGE 01 // Initializing extraction agent...")
    status_box = st.status("Executing operational audit pipeline...", expanded=True)

    try:
        t0 = time.perf_counter()

        def on_scrape(pct: float, msg: str) -> None:
            progress_bar.progress(0.05 + pct * 0.40, text=f"STAGE 01 // {msg}")
            status_box.write(f"[AGENT-01 EXTRACTION] {msg}")

        scrape_result = scrape_creator_comments(
            platform=platform,
            handle=handle,
            lookback_days=lookback_days,
            max_posts=max_posts,
            max_comments_per_post=max_comments,
            brightdata_api_key=brightdata_api_key,
            mock_mode=mock_mode,
            progress_cb=on_scrape,
        )
        scrape_s = round(time.perf_counter() - t0, 2)
        st.session_state["agent_states"]["EXTRACTION"] = "COMPLETED"
        _log_event(
            "AGENT",
            "EXTRACTION",
            f"Extracted {scrape_result['total_comments_scanned']} comments across {scrape_result['posts_scanned']} posts in {scrape_s}s.",
            f"Pre-filtered {scrape_result['answered_comments_filtered']} creator-replied comments.",
        )

        if scrape_result["posts_scanned"] == 0:
            st.session_state["agent_states"]["CLASSIFIER"] = "STANDBY"
            st.session_state["agent_states"]["COMPILER"] = "STANDBY"
            progress_bar.empty()
            boot_slot.empty()
            status_box.update(label="0 public posts found in lookback window.", state="complete")
            st.warning(f"No public {platform} posts found for @{scrape_result['creator_handle']} in the last {lookback_days} days.")
            return

        st.session_state["agent_states"]["CLASSIFIER"] = "RUNNING"
        t1 = time.perf_counter()

        def on_classify(pct: float, msg: str) -> None:
            progress_bar.progress(0.45 + pct * 0.45, text=f"STAGE 02 // {msg}")
            status_box.write(f"[AGENT-02 CLASSIFIER] {msg}")

        flagged = classify_comments(
            unanswered_comments=scrape_result["unanswered_comments"],
            provider=provider,
            api_key=ai_key,
            model_name=model_name,
            mock_fallback=mock_mode,
            progress_cb=on_classify,
        )
        classify_s = round(time.perf_counter() - t1, 2)
        st.session_state["agent_states"]["CLASSIFIER"] = "COMPLETED"
        _log_event(
            "AGENT",
            "CLASSIFIER",
            f"Classified {len(scrape_result['unanswered_comments'])} unanswered comments in {classify_s}s.",
            f"Isolated {len(flagged)} high/medium buying-intent leads via {model_name}.",
        )

        st.session_state["agent_states"]["COMPILER"] = "RUNNING"
        t2 = time.perf_counter()
        progress_bar.progress(0.95, text="STAGE 03 // Compiling revenue dossier...")
        _ = build_audit_summary(
            scrape_result=scrape_result,
            flagged_comments=flagged,
            lookback_days=lookback_days,
            avg_order_value=float(st.session_state["cfg_aov"]),
            commission_rate=float(st.session_state["cfg_comm_pct"]) / 100.0,
            currency=st.session_state["cfg_currency"],
        )
        compile_s = round(time.perf_counter() - t2, 3)
        st.session_state["agent_states"]["COMPILER"] = "COMPLETED"

        total_s = round(scrape_s + classify_s + compile_s, 2)
        st.session_state["scrape_result"] = scrape_result
        st.session_state["flagged_comments"] = flagged
        st.session_state["lookback_days"] = lookback_days
        st.session_state["run_metrics"] = {
            "completed_at": _now_utc(),
            "scrape_s": scrape_s,
            "classify_s": classify_s,
            "compile_s": compile_s,
            "total_s": total_s,
            "model": model_name,
        }
        _log_event("AGENT", "COMPILER", f"Compiled executive dossier in {compile_s}s (total: {total_s}s).")
        progress_bar.empty()
        boot_slot.empty()
        status_box.update(label=f"Pipeline complete in {total_s}s -- {len(flagged)} leads isolated.", state="complete", expanded=False)

    except (ScraperError, ClassifierError) as exc:
        progress_bar.empty()
        boot_slot.empty()
        for k, v in st.session_state["agent_states"].items():
            if v == "RUNNING":
                st.session_state["agent_states"][k] = "ERROR"
        _log_event("ERROR", "PIPELINE", str(exc))
        status_box.update(label="Pipeline error.", state="error", expanded=True)
        st.error(str(exc))
    except Exception as exc:
        progress_bar.empty()
        boot_slot.empty()
        _log_event("ERROR", "SYSTEM", f"Unhandled exception: {exc}")
        status_box.update(label="System failure.", state="error", expanded=True)
        st.exception(exc)


def _get_summary() -> Dict[str, Any] | None:
    sr = st.session_state.get("scrape_result")
    if not sr:
        return None
    return build_audit_summary(
        scrape_result=sr,
        flagged_comments=st.session_state.get("flagged_comments", []),
        lookback_days=int(st.session_state.get("lookback_days", 180)),
        avg_order_value=float(st.session_state["cfg_aov"]),
        commission_rate=float(st.session_state["cfg_comm_pct"]) / 100.0,
        currency=st.session_state["cfg_currency"],
    )


def _csv_bytes(flagged: List[Dict[str, Any]]) -> bytes:
    cols = ["post_date", "commenter_handle", "comment_text", "item_mentioned", "confidence", "likes", "post_url", "comment_id"]
    if not flagged:
        return (",".join(cols) + "\n").encode("utf-8")
    return pd.DataFrame(flagged)[cols].to_csv(index=False).encode("utf-8")


EDITORIAL_PLOTLY = dict(
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(0,0,0,0)",
    font=dict(family="IBM Plex Mono, monospace", color="#111110", size=11),
    hoverlabel=dict(bgcolor="#111110", bordercolor="#111110", font=dict(family="IBM Plex Mono, monospace", size=11, color="#F4F3EF")),
    margin=dict(l=10, r=18, t=12, b=14),
)


def _chart_funnel(summary: Dict[str, Any]) -> go.Figure:
    mid = max(0, int(round((summary["est_missed_sales_low"] + summary["est_missed_sales_high"]) / 2)))
    fig = go.Figure(
        go.Funnel(
            y=["AUDITED", "UNANSWERED", "BUYING LEADS", "EST. ORDERS"],
            x=[summary["total_comments_scanned"], summary["unanswered_total_comments"], summary["unanswered_buying_intent_count"], mid],
            textposition="inside",
            textinfo="value+percent initial",
            textfont=dict(family="IBM Plex Mono, monospace", size=11, color="#F4F3EF"),
            marker=dict(color=["#111110", "#4A4842", "#D9381E", "#0D7A5F"], line=dict(width=1, color="#F4F3EF")),
            connector=dict(line=dict(color="#111110", width=1, dash="dot")),
            hovertemplate="<b>%{y}</b><br>COUNT: %{x:,}<br>RATIO: %{percentInitial:.1%}<extra></extra>",
        )
    )
    fig.update_layout(**EDITORIAL_PLOTLY, height=280)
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
        .agg(leads=("comment_id", "count"), likes=("likes", "sum"), top_item=("item_mentioned", lambda s: s.mode().iloc[0] if not s.empty else "unspecified"))
        .sort_values("dt")
    )
    max_likes = max(1, int(grouped["likes"].max()))
    sizes = [8 + (v / max_likes) * 14 for v in grouped["likes"]]
    fig.add_trace(
        go.Scatter(
            x=grouped["dt"], y=grouped["leads"], mode="lines+markers",
            line=dict(color="#111110", width=2), fill="tozeroy", fillcolor="rgba(217, 56, 30, 0.11)",
            marker=dict(size=sizes, color="#D9381E", line=dict(width=1.5, color="#111110")),
            customdata=list(zip(grouped["likes"], grouped["top_item"].str.upper())),
            hovertemplate="<b>%{x|%Y-%m-%d}</b><br>LEADS: %{y}<br>LIKES: %{customdata[0]:,}<br>ITEM: %{customdata[1]}<extra></extra>",
        )
    )
    fig.update_layout(**EDITORIAL_PLOTLY, height=280, xaxis=dict(showgrid=False, linecolor="#111110"), yaxis=dict(showgrid=True, gridcolor="rgba(17,17,16,0.10)", zeroline=False, dtick=1))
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
            x=values, y=labels, orientation="h",
            marker=dict(color=colors, line=dict(color="#111110", width=1)),
            text=[f"{v} ({round(v/total_named*100)}%)" for v in values],
            textposition="outside", cliponaxis=False,
            hovertemplate="<b>%{y}</b><br>REQUESTS: %{x}<extra></extra>",
        )
    )
    fig.update_layout(**EDITORIAL_PLOTLY, height=270, xaxis=dict(showgrid=True, gridcolor="rgba(17,17,16,0.09)", zeroline=True, zerolinecolor="#111110", range=[0, max(values) * 1.35]), yaxis=dict(showgrid=False))
    return fig


def _chart_scatter(df: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    if df.empty:
        return fig
    for conf, color, symbol in [("high", "#D9381E", "square"), ("medium", "#111110", "diamond")]:
        sub = df[df["confidence"] == conf]
        if sub.empty:
            continue
        fig.add_trace(
            go.Scatter(
                x=sub["post_date"], y=sub["likes"], mode="markers", name=f"{conf.upper()} INTENT",
                marker=dict(size=10, color=color, symbol=symbol, line=dict(width=1, color="#F4F3EF")),
                customdata=list(zip(sub["commenter_handle"], sub["item_mentioned"].str.upper(), sub["comment_text"].str.slice(0, 70))),
                hovertemplate="<b>%{customdata[0]}</b> (%{y} likes)<br>ITEM: %{customdata[1]}<br>\"%{customdata[2]}\"<extra></extra>",
            )
        )
    fig.update_layout(**EDITORIAL_PLOTLY, height=270, legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1), xaxis=dict(showgrid=False, linecolor="#111110"), yaxis=dict(title="LIKES", showgrid=True, gridcolor="rgba(17,17,16,0.10)", zeroline=False))
    return fig


def _render_chrome(summary: Dict[str, Any] | None) -> None:
    st.markdown(
        '<div class="ambient-pixels top-right" aria-hidden="true">' + '<span></span>' * 8 + '</div>'
        '<div class="ambient-pixels bottom-left" aria-hidden="true">' + '<span></span>' * 8 + '</div>',
        unsafe_allow_html=True,
    )
    rm = st.session_state.get("run_metrics")
    completed = sum(1 for value in st.session_state["agent_states"].values() if value == "COMPLETED")
    mode_str = "Sample data" if st.session_state["cfg_mock_mode"] else "Live connections"
    led_cls = "led-ok" if summary else "led-idle"
    last_str = f"Last run {rm['completed_at']} · {rm['total_s']}s" if rm else "No audit run yet"
    st.markdown(
        f"""
        <div class="os-topbar">
          <div class="os-left">
            <span class="os-brand">Creator.OPS</span>
            <span><span class="led {led_cls}"></span>{mode_str}</span>
            <span>{completed}/3 agents completed</span>
          </div>
          <div class="os-right"><span>{last_str}</span><span>{_now_utc()}</span></div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _render_sidebar_navigation() -> None:
    modules = [
        ("COMMAND", "Overview"),
        ("AGENTS", "AI agents"),
        ("WORKFLOW", "Workflow"),
        ("CAMPAIGNS", "Campaigns & reports"),
        ("INTELLIGENCE", "Lead intelligence"),
        ("LOG", "Activity log"),
    ]
    with st.sidebar:
        st.markdown(
            '<div style="padding:4px 8px 22px">'
            '<div style="font-size:1.02rem;font-weight:800;letter-spacing:-.04em;color:#202936">Creator<span style="color:#E85D32">.</span>OPS</div>'
            '<div style="font-size:.7rem;color:#8792A2;margin-top:4px">CREATOR REVENUE WORKSPACE</div>'
            '</div><div style="padding:0 8px 9px;font-size:.66rem;font-weight:700;color:#98A2B3;letter-spacing:.08em">WORKSPACE</div>',
            unsafe_allow_html=True,
        )
        for key, label in modules:
            selected = st.session_state.get("active_view", "COMMAND") == key
            if st.button(label, key=f"nav_{key}", type="primary" if selected else "secondary", use_container_width=True):
                st.session_state["active_view"] = key
                st.rerun()
        st.markdown(
            '<div style="height:1px;background:#E8EBEF;margin:22px 4px 14px"></div>'
            '<div style="padding:0 8px 8px;font-size:.68rem;color:#98A2B3">PREFERENCES</div>',
            unsafe_allow_html=True,
        )
        st.toggle("Dark mode", key="theme_dark", help="Switch Creator.OPS between light and dark workspaces.")
        st.markdown(
            '<div style="height:1px;background:#E8EBEF;margin:16px 4px 14px"></div>'
            '<div style="padding:0 8px 8px;font-size:.68rem;color:#98A2B3">PRIVATE WORKSPACE</div>',
            unsafe_allow_html=True,
        )
        if st.button("Sign out", key="creator_ops_logout", use_container_width=True):
            st.session_state["creator_ops_authenticated"] = False
            st.rerun()


def _view_command(summary: Dict[str, Any] | None) -> None:
    handle_disp = f"@{summary['creator_handle']}" if summary else (st.session_state["cfg_handle"] or "@UNASSIGNED")
    plat_upper = html.escape(st.session_state["cfg_platform"].upper())
    st.markdown(
        f"""
        <div class="masthead">
          <div>
            <div class="eyebrow">01 // AI OPERATIONS COMMAND CENTER</div>
            <h1 class="display-h1">Creator Revenue Operations</h1>
          </div>
          <div class="masthead-meta">
            <div>TARGET: {html.escape(handle_disp.upper())} ({plat_upper})</div>
            <div>LOOKBACK: {st.session_state['cfg_lookback']} DAYS / CAP: {st.session_state['cfg_max_posts']} POSTS</div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown('<div class="frame-box audit-setup"><div class="frame-head"><span class="frame-title">Set up your audit</span><span class="frame-tag">Choose a profile and run the analysis</span></div>', unsafe_allow_html=True)
    c1, c2 = st.columns([1, 2])
    with c1:
        st.session_state["cfg_platform"] = st.selectbox("Platform", ["Instagram", "TikTok"], index=0 if st.session_state["cfg_platform"] == "Instagram" else 1, key="cmd_plat")
    with c2:
        st.session_state["cfg_handle"] = st.text_input("Creator username", value=st.session_state["cfg_handle"], placeholder="@username", key="cmd_handle")
    c3, c4, c5 = st.columns([1, 1.2, 1.4])
    with c3:
        st.session_state["cfg_lookback"] = st.number_input("Lookback period (days)", min_value=7, max_value=365, value=int(st.session_state["cfg_lookback"]), step=15, key="cmd_lookback")
    with c4:
        st.markdown("<div style='height: 22px;'></div>", unsafe_allow_html=True)
        st.session_state["cfg_mock_mode"] = st.toggle("Use sample data", value=bool(st.session_state["cfg_mock_mode"]), key="cmd_mock", help="Run with the built-in sample dataset instead of live platform data.")
    with c5:
        st.markdown("<div style='height: 22px;'></div>", unsafe_allow_html=True)
        if st.button("Run audit", type="primary", use_container_width=True, key="cmd_run"):
            _run_pipeline()
            st.rerun()
    st.markdown("</div>", unsafe_allow_html=True)

    selected_ai_secret = "GEMINI_API_KEY" if st.session_state["cfg_provider"] == "gemini" else "OPENAI_API_KEY"
    missing_keys = (not st.session_state["cfg_mock_mode"]) and (
        not _get_secret("BRIGHTDATA_API_KEY") or not _get_secret(selected_ai_secret)
    )
    if missing_keys:
        st.markdown('<div class="intervention-bar"><div class="int-title">HUMAN INTERVENTION REQUIRED // MISSING CREDENTIALS</div><div class="int-body">Add BRIGHTDATA_API_KEY and the selected AI provider key in Streamlit Secrets or server environment variables, or turn Sample Mode back ON.</div></div>', unsafe_allow_html=True)
    elif summary and summary["unanswered_buying_intent_count"] > 0:
        h_esc = html.escape(summary["creator_handle"])
        st.markdown(f'<div class="intervention-bar"><div class="int-title">ACTION REQUIRED // {summary["unanswered_buying_intent_count"]} UNANSWERED BUYER LEADS</div><div class="int-body">@{h_esc} has an estimated <b>{summary["currency_symbol"]}{summary["est_gmv_opportunity"]:,}</b> in revenue opportunity across unanswered buyer leads. Modeled recoverable GMV: {summary["currency_symbol"]}{summary["est_gmv_low"]:,}-{summary["currency_symbol"]}{summary["est_gmv_high"]:,}. Open <b>04 / CAMPAIGNS</b> for the dossier.</div></div>', unsafe_allow_html=True)
    elif summary:
        st.markdown('<div class="intervention-bar ok"><div class="int-title">STATUS NOMINAL // ZERO UNANSWERED BUYING LEADS</div><div class="int-body">All scanned product questions were already answered by the creator.</div></div>', unsafe_allow_html=True)
    else:
        st.markdown('<div class="intervention-bar ok"><div class="int-title">SYSTEM READY // AWAITING EXECUTION COMMAND</div><div class="int-body">Click <b>EXECUTE AUDIT</b> above to launch the 3-agent extraction, AI classification, and revenue modeling pipeline.</div></div>', unsafe_allow_html=True)

    posts_v = f"{summary['posts_scanned']:,}" if summary else "--"
    comm_v = f"{summary['total_comments_scanned']:,}" if summary else "--"
    lead_v = f"{summary['unanswered_buying_intent_count']:,}" if summary else "--"
    ord_v = f"{summary['est_missed_sales_low']}-{summary['est_missed_sales_high']}" if summary else "--"
    rev_v = f"{summary['currency_symbol']}{summary['est_commission_low']:,}-{summary['currency_symbol']}{summary['est_commission_high']:,}" if summary else "--"
    gmv_sub = f"{summary['currency_symbol']}{summary['est_gmv_opportunity']:,} lead opportunity" if summary else "Unanswered leads × AOV"
    filt_sub = f"{summary['answered_comments_filtered']} answered stripped" if summary else "Pre-LLM filter"
    opportunity_v = gmv_sub.removesuffix(" lead opportunity") if summary else "--"

    st.markdown(
        f"""
        <div class="metric-strip">
          <div class="m-cell"><div class="m-kicker">01 / Posts Audited</div><div class="m-val">{posts_v}</div><div class="m-sub">{plat_upper} window</div></div>
          <div class="m-cell"><div class="m-kicker">02 / Comments Scanned</div><div class="m-val">{comm_v}</div><div class="m-sub">{filt_sub}</div></div>
          <div class="m-cell"><div class="m-kicker">03 / Buying Leads</div><div class="m-val signal">{lead_v}</div><div class="m-sub">Unanswered High + Med</div></div>
          <div class="m-cell"><div class="m-kicker">04 / Revenue Opportunity</div><div class="m-val">{opportunity_v}</div><div class="m-sub">{lead_v} unanswered buying leads × average order value</div></div>
          <div class="m-cell dark"><div class="m-kicker">05 / Expected Commission</div><div class="m-val">{rev_v}</div><div class="m-sub">{summary["currency_symbol"] if summary else "$"}{st.session_state['cfg_aov']} AOV / {st.session_state['cfg_comm_pct']}% rate</div></div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    left, right = st.columns([1.35, 1])
    with left:
        st.markdown('<div class="frame-box"><div class="frame-head"><span class="frame-title">Revenue Leakage Funnel</span><span class="frame-tag">Real Pipeline Telemetry</span></div>', unsafe_allow_html=True)
        if summary:
            st.plotly_chart(_chart_funnel(summary), use_container_width=True, config={"displayModeBar": False})
        else:
            st.caption("Execute an audit above to render live comment-to-order leakage.")
        st.markdown("</div>", unsafe_allow_html=True)

        q1, q2, q3 = st.columns(3)
        with q1:
            if st.button("LEAD LEDGER ->", key="go_int", use_container_width=True):
                st.session_state["active_view"] = "INTELLIGENCE"
                st.rerun()
        with q2:
            if st.button("OUTREACH DOSSIER ->", key="go_cmp", use_container_width=True):
                st.session_state["active_view"] = "CAMPAIGNS"
                st.rerun()
        with q3:
            if st.button("AGENT CONSOLE ->", key="go_agt", use_container_width=True):
                st.session_state["active_view"] = "AGENTS"
                st.rerun()

    with right:
        states = st.session_state["agent_states"]
        rm = st.session_state.get("run_metrics") or {}
        t_ext = f"({rm['scrape_s']}s)" if "scrape_s" in rm else ""
        t_cls = f"({rm['classify_s']}s)" if "classify_s" in rm else ""
        t_cmp = f"({rm['compile_s']}s)" if "compile_s" in rm else ""
        st.markdown(
            f"""
            <div class="frame-box">
              <div class="frame-head"><span class="frame-title">Operational Agents</span><span class="frame-tag">3 Active Units</span></div>
              <div class="agent-kv" style="border-top:none; padding-top:0;">
                <div><b>AGENT-01 // EXTRACTION</b> -> {states['EXTRACTION']} {t_ext}</div>
                <div><b>AGENT-02 // CLASSIFIER</b> -> {states['CLASSIFIER']} {t_cls}</div>
                <div><b>AGENT-03 // COMPILER</b> &nbsp;&nbsp;-> {states['COMPILER']} {t_cmp}</div>
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        rows = []
        for e in st.session_state["activity_log"][:6]:
            ts = html.escape(e["timestamp"][:8])
            lvl = html.escape(e["level"])
            act = html.escape(e["actor"])
            msg = html.escape(e["message"])
            rows.append(
                f'<div class="term-row" style="grid-template-columns: 76px 94px 1fr;">'
                f'<span class="term-ts">{ts}</span>'
                f'<span class="term-lvl-{lvl}">{act}</span>'
                f'<span class="term-msg">{msg}</span></div>'
            )
        rows_joined = "".join(rows)
        st.markdown(f'<div class="frame-box dark"><div class="frame-head"><span class="frame-title">Recent System Activity</span><span class="frame-tag">Real Session Log</span></div>{rows_joined}</div>', unsafe_allow_html=True)


def _view_agents(summary: Dict[str, Any] | None) -> None:
    states = st.session_state["agent_states"]
    rm = st.session_state.get("run_metrics") or {}
    st.markdown('<div class="masthead"><div><div class="eyebrow">02 // AUTONOMOUS UNIT MANAGEMENT</div><h1 class="display-h1">AI Agents &amp; Engines</h1></div><div class="masthead-meta"><div>UNITS: 3 REAL MODULES</div><div>SCRAPER / CLASSIFIER / REPORT</div></div></div>', unsafe_allow_html=True)

    def pcls(s: str) -> str:
        return {"COMPLETED": "pill-ok", "RUNNING": "pill-run", "ERROR": "pill-err"}.get(s, "pill-idle")

    brightdata_st = "CONFIGURED" if _get_secret("BRIGHTDATA_API_KEY") else "MISSING (SAMPLE OK)"
    selected_ai_key = _get_secret("GEMINI_API_KEY" if st.session_state["cfg_provider"] == "gemini" else "OPENAI_API_KEY")
    ai_st = "CONFIGURED" if selected_ai_key else "FALLBACK DEMO"
    model_st = "GEMINI-3.5-FLASH-LITE" if st.session_state["cfg_provider"] == "gemini" else "GPT-4O-MINI"
    lat1 = f"{rm['scrape_s']}s" if "scrape_s" in rm else "--"
    lat2 = f"{rm['classify_s']}s" if "classify_s" in rm else "--"
    lat3 = f"{rm['compile_s']}s" if "compile_s" in rm else "--"
    cl_cnt = len(summary["top_5_items"]) if summary else 0

    st.markdown(
        f"""
        <div class="agent-grid">
          <div class="agent-card">
            <div>
              <div class="agent-top"><span class="agent-id">AGENT-01 // SCRAPER.PY</span><span class="pill {pcls(states['EXTRACTION'])}">{states['EXTRACTION']}</span></div>
              <div class="agent-name">Extraction &amp; Thread Filter</div>
              <div class="agent-desc">Pulls recent posts and nested comment threads via Bright Data and strips creator-replied comments before AI classification.</div>
            </div>
            <div class="agent-kv"><div>PLATFORM: {st.session_state['cfg_platform'].upper()}</div><div>BRIGHT DATA KEY: {brightdata_st}</div><div>LATENCY: {lat1}</div></div>
          </div>
          <div class="agent-card">
            <div>
              <div class="agent-top"><span class="agent-id">AGENT-02 // CLASSIFIER.PY</span><span class="pill {pcls(states['CLASSIFIER'])}">{states['CLASSIFIER']}</span></div>
              <div class="agent-name">Batched Intent Classifier</div>
              <div class="agent-desc">Evaluates unanswered comments in strict 25-comment JSON batches to isolate High and Medium buying-intent product requests.</div>
            </div>
            <div class="agent-kv"><div>MODEL: {model_st}</div><div>API KEY: {ai_st}</div><div>LATENCY: {lat2}</div></div>
          </div>
          <div class="agent-card">
            <div>
              <div class="agent-top"><span class="agent-id">AGENT-03 // REPORT.PY</span><span class="pill {pcls(states['COMPILER'])}">{states['COMPILER']}</span></div>
              <div class="agent-name">Dossier &amp; Pitch Compiler</div>
              <div class="agent-desc">Normalizes duplicate product names, models conservative 15%-25% missed orders &amp; commissions, and builds the 1-page HTML dossier.</div>
            </div>
            <div class="agent-kv"><div>CLUSTERS: {cl_cnt}</div><div>EXPORTS: CSV / HTML / MD</div><div>LATENCY: {lat3}</div></div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown('<div class="frame-box"><div class="frame-head"><span class="frame-title">Runtime Parameters</span><span class="frame-tag">Server-side credentials</span></div>', unsafe_allow_html=True)
    r1, r2, r3 = st.columns(3)
    with r1:
        st.session_state["cfg_max_posts"] = st.number_input("Max Posts Cap", min_value=1, max_value=200, value=int(st.session_state["cfg_max_posts"]), step=5, key="ag_mp")
    with r2:
        st.session_state["cfg_max_comments"] = st.number_input("Max Comments / Post", min_value=10, max_value=1000, value=int(st.session_state["cfg_max_comments"]), step=25, key="ag_mc")
    with r3:
        pc = st.selectbox("AI Model", ["Google Gemini (gemini-3.5-flash-lite)", "OpenAI (gpt-4o-mini)"], index=0 if st.session_state["cfg_provider"] == "gemini" else 1, key="ag_pr")
        st.session_state["cfg_provider"] = "gemini" if pc.startswith("Google") else "openai"

    st.caption("API credentials are loaded only from Streamlit Secrets or server environment variables. They are not entered or stored in the dashboard.")

    b1, _ = st.columns([1.2, 2.8])
    with b1:
        if st.button("RUN PIPELINE NOW", type="primary", use_container_width=True, key="ag_run"):
            _run_pipeline()
            st.rerun()
    st.markdown("</div>", unsafe_allow_html=True)


def _view_workflow(summary: Dict[str, Any] | None) -> None:
    rm = st.session_state.get("run_metrics") or {}
    st.markdown('<div class="masthead"><div><div class="eyebrow">03 // AUTOMATION PIPELINE ARCHITECTURE</div><h1 class="display-h1">Execution Workflow</h1></div><div class="masthead-meta"><div>BATCH SIZE: 25 COMMENTS</div><div>RETRY: 4x BACKOFF</div></div></div>', unsafe_allow_html=True)

    s1 = f"{summary['total_comments_scanned']} RAW" if summary else "PENDING"
    s2 = f"{summary['unanswered_total_comments']} KEPT" if summary else "PENDING"
    s3 = f"{summary['unanswered_buying_intent_count']} LEADS" if summary else "PENDING"
    s4 = f"{summary['est_missed_sales_low']}-{summary['est_missed_sales_high']} ORDERS" if summary else "PENDING"
    t1 = f"{rm['scrape_s']}s" if "scrape_s" in rm else "--"
    t2 = f"{rm['classify_s']}s" if "classify_s" in rm else "--"
    t3 = f"{rm['compile_s']}s" if "compile_s" in rm else "--"
    p_cnt = summary["posts_scanned"] if summary else "--"
    e_cnt = summary["answered_comments_filtered"] if summary else "--"
    i_cnt = len(summary["top_5_items"]) if summary else "--"
    m_name = rm.get("model", "gemini-3.5-flash-lite")

    st.markdown(
        f"""
        <div class="wf-grid">
          <div class="wf-node"><div class="wf-step">STAGE 01 // INGEST</div><div class="wf-title">Scrape Posts &amp; Threads</div><div class="wf-metric">{s1}</div><div class="wf-meta">Posts: {p_cnt}<br>Time: {t1}</div></div>
          <div class="wf-node"><div class="wf-step">STAGE 02 // FILTER</div><div class="wf-title">Strip Creator Replies</div><div class="wf-metric">{s2}</div><div class="wf-meta">Excluded: {e_cnt}<br>Pre-LLM token guard</div></div>
          <div class="wf-node"><div class="wf-step">STAGE 03 // CLASSIFY</div><div class="wf-title">Structured JSON AI</div><div class="wf-metric">{s3}</div><div class="wf-meta">Model: {m_name}<br>Time: {t2}</div></div>
          <div class="wf-node"><div class="wf-step">STAGE 04 // COMPILE</div><div class="wf-title">Cluster &amp; Export</div><div class="wf-metric">{s4}</div><div class="wf-meta">Products: {i_cnt}<br>Time: {t3}</div></div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    c_left, c_right = st.columns([1, 1.4])
    with c_left:
        st.markdown('<div class="frame-box"><div class="frame-head"><span class="frame-title">Workflow Controls</span><span class="frame-tag">Manual Dispatch</span></div>', unsafe_allow_html=True)
        if st.button("TRIGGER FULL EXECUTION", type="primary", use_container_width=True, key="wf_run"):
            _run_pipeline()
            st.rerun()
        if summary and st.button("CLEAR SESSION CACHE", type="secondary", use_container_width=True, key="wf_clr"):
            st.session_state["scrape_result"] = None
            st.session_state["flagged_comments"] = []
            st.session_state["run_metrics"] = None
            st.session_state["agent_states"] = {"EXTRACTION": "STANDBY", "CLASSIFIER": "STANDBY", "COMPILER": "STANDBY"}
            _log_event("INFO", "ORCHESTRATOR", "Session cache cleared.")
            st.rerun()
        st.markdown("</div>", unsafe_allow_html=True)

    with c_right:
        st.markdown('<div class="frame-box"><div class="frame-head"><span class="frame-title">Stage Conversion Yield</span><span class="frame-tag">Measured Output</span></div>', unsafe_allow_html=True)
        if summary:
            st.plotly_chart(_chart_funnel(summary), use_container_width=True, config={"displayModeBar": False})
        else:
            st.caption("Execute workflow to measure throughput.")
        st.markdown("</div>", unsafe_allow_html=True)


def _view_campaigns(summary: Dict[str, Any] | None) -> None:
    st.markdown('<div class="masthead"><div><div class="eyebrow">04 // AFFILIATE OPPORTUNITY &amp; OUTREACH</div><h1 class="display-h1">Affiliate Campaigns &amp; Dossier</h1></div><div class="masthead-meta"><div>MODEL: 15%-25% CONVERSION</div><div>LIVE REVENUE CALCULATOR</div></div></div>', unsafe_allow_html=True)

    if not summary:
        st.info("No audit loaded. Go to 01 / COMMAND and click EXECUTE AUDIT.")
        return

    st.markdown('<div class="frame-box"><div class="frame-head"><span class="frame-title">Affiliate Revenue Model &amp; Exports</span><span class="frame-tag">Updates Pitch &amp; HTML Live</span></div>', unsafe_allow_html=True)
    currency = st.selectbox("Revenue currency", ["USD", "NGN"], index=0 if st.session_state["cfg_currency"] == "USD" else 1, key="cp_currency", help="USD is the default. Choose NGN to model values in Nigerian naira.")
    st.session_state["cfg_currency"] = currency
    aov_key = "cp_aov_usd" if currency == "USD" else "cp_aov_ngn"
    aov_default = 75 if currency == "USD" else 75000
    aov_min, aov_max, aov_step = (15, 500, 5) if currency == "USD" else (5000, 500000, 5000)
    s1, s2, s3, s4 = st.columns([1.25, 1.25, 1.0, 1.25])
    with s1:
        st.session_state[aov_key] = st.slider(f"Average Item Price ({currency})", aov_min, aov_max, int(st.session_state.get(aov_key, aov_default)), aov_step, key=f"slider_{currency.lower()}")
        st.session_state["cfg_aov"] = int(st.session_state[aov_key])
    with s2:
        st.session_state["cfg_comm_pct"] = st.slider("Affiliate Commission (%)", 2, 35, int(st.session_state["cfg_comm_pct"]), 1, key="cp_cm")

    summary = _get_summary()
    handle = summary["creator_handle"]
    with s3:
        st.markdown("<div style='height: 20px;'></div>", unsafe_allow_html=True)
        st.download_button("EXPORT CSV LEDGER", data=_csv_bytes(st.session_state.get("flagged_comments", [])), file_name=f"{handle}_missed_revenue_ledger.csv", mime="text/csv", use_container_width=True)
    with s4:
        st.markdown("<div style='height: 20px;'></div>", unsafe_allow_html=True)
        st.download_button("EXPORT 1-PAGE DOSSIER", data=summary["html_report"].encode("utf-8"), file_name=f"{handle}_executive_dossier.html", mime="text/html", type="primary", use_container_width=True)
    st.markdown("</div>", unsafe_allow_html=True)

    col_a, col_b = st.columns([1.05, 1.15])
    with col_a:
        st.markdown('<div class="frame-box"><div class="frame-head"><span class="frame-title">Top 5 Product Opportunities</span><span class="frame-tag">Normalized Clusters</span></div>', unsafe_allow_html=True)
        pfig = _chart_products(summary)
        if pfig.data:
            st.plotly_chart(pfig, use_container_width=True, config={"displayModeBar": False})
            rows = []
            for item_name, cnt in summary["top_5_items"]:
                ord_hi = max(1, round(cnt * 0.25))
                comm_hi = round(ord_hi * summary["avg_order_value"] * summary["commission_rate"])
                rows.append({"Product": item_name, "Asks": cnt, "Est. Orders (25%)": ord_hi, "Est. Commission": f"${comm_hi:,}"})
            st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
        else:
            st.caption("No named products extracted.")
        st.markdown("</div>", unsafe_allow_html=True)

    with col_b:
        st.markdown('<div class="frame-box"><div class="frame-head"><span class="frame-title">Personalized Outreach Pitch</span><span class="frame-tag">Copy Ready</span></div>', unsafe_allow_html=True)
        st.code(summary["cold_dm_pitch"], language=None)
        st.markdown("</div>", unsafe_allow_html=True)

        st.markdown('<div class="frame-box"><div class="frame-head"><span class="frame-title">Top 5 Proof-Point Comments</span><span class="frame-tag">Direct Links</span></div>', unsafe_allow_html=True)
        for ex in summary["top_5_examples"]:
            qt = html.escape(ex["comment_text"])
            ch = html.escape(ex["commenter_handle"])
            pd_s = html.escape(str(ex["post_date"]))
            lk = int(ex["likes"])
            it = html.escape(ex["item_mentioned"].upper())
            pu = html.escape(ex["post_url"])
            st.markdown(
                f'<div class="proof-row"><div class="proof-q">"{qt}"</div>'
                f'<div class="proof-meta"><span>{ch}</span><span>/ {pd_s}</span><span>/ {lk} LIKES</span>'
                f'<span>/ [{it}]</span><a class="proof-link" href="{pu}" target="_blank" rel="noopener">OPEN -></a></div></div>',
                unsafe_allow_html=True,
            )
        st.markdown("</div>", unsafe_allow_html=True)

    with st.expander("PREVIEW 1-PAGE PRINTABLE EXECUTIVE DOSSIER (HTML)", expanded=False):
        components.html(summary["html_report"], height=940, scrolling=True)
    with st.expander("VIEW RAW MARKDOWN BRIEF", expanded=False):
        st.markdown(summary["markdown_report"])


def _view_intelligence(summary: Dict[str, Any] | None) -> None:
    st.markdown(
        '<div class="masthead"><div><div class="eyebrow">05 // LEAD INTELLIGENCE</div>'
        '<h1 class="display-h1">Buying-intent comments</h1></div>'
        '<div class="masthead-meta"><div>UNANSWERED PRODUCT QUESTIONS</div>'
        '<div>SEARCH, FILTER AND OPEN THE ORIGINAL POST</div></div></div>',
        unsafe_allow_html=True,
    )

    if not summary:
        st.info("There are no audit results yet. Go to Overview and run an audit to populate the lead list.")
        return

    df = pd.DataFrame(st.session_state.get("flagged_comments", []))
    st.markdown(
        '<div class="frame-box"><div class="frame-head">'
        '<span class="frame-title">Lead comments</span>'
        '<span class="frame-tag">The most important results, in one place</span></div>',
        unsafe_allow_html=True,
    )
    if df.empty:
        st.success("No unanswered buying-intent comments were found in this audit.")
    else:
        f1, f2, f3 = st.columns([2, 1, 1])
        with f1:
            q = st.text_input("Search comments", placeholder="Search a product, username or phrase…", key="in_q")
        with f2:
            conf_sel = st.multiselect("Intent confidence", ["high", "medium"], default=["high", "medium"], key="in_c")
        with f3:
            sort_opt = st.selectbox("Sort results", ["Highest Likes", "Newest Date", "High Confidence First"], key="in_s")

        vdf = df.copy()
        if conf_sel:
            vdf = vdf[vdf["confidence"].isin(conf_sel)]
        if q.strip():
            ql = q.strip().lower()
            search_mask = (
                vdf["comment_text"].fillna("").astype(str).str.lower().str.contains(ql, na=False)
                | vdf["item_mentioned"].fillna("").astype(str).str.lower().str.contains(ql, na=False)
                | vdf["commenter_handle"].fillna("").astype(str).str.lower().str.contains(ql, na=False)
            )
            vdf = vdf[search_mask]
        if sort_opt == "Highest Likes":
            vdf = vdf.sort_values("likes", ascending=False)
        elif sort_opt == "Newest Date":
            vdf = vdf.sort_values("post_date", ascending=False)
        else:
            vdf = vdf.sort_values(["confidence", "likes"], ascending=[True, False])

        st.caption(f"Showing {len(vdf):,} of {len(df):,} buying-intent comments")
        display_df = vdf[["post_date", "commenter_handle", "comment_text", "item_mentioned", "confidence", "likes", "post_url"]].rename(
            columns={
                "post_date": "Date",
                "commenter_handle": "Username",
                "comment_text": "Comment",
                "item_mentioned": "Product",
                "confidence": "Intent",
                "likes": "Likes",
                "post_url": "Original post",
            }
        )
        st.dataframe(
            display_df,
            use_container_width=True,
            hide_index=True,
            height=min(720, max(300, 68 * min(len(display_df), 10) + 42)),
            row_height=68,
            column_config={
                "Date": st.column_config.TextColumn(width="small"),
                "Username": st.column_config.TextColumn(width="medium"),
                "Comment": st.column_config.TextColumn(width="large"),
                "Product": st.column_config.TextColumn(width="medium"),
                "Intent": st.column_config.TextColumn(width="small"),
                "Likes": st.column_config.NumberColumn(format="%d", width="small"),
                "Original post": st.column_config.LinkColumn(display_text="Open post", width="small"),
            },
        )
    st.markdown("</div>", unsafe_allow_html=True)

    with st.expander("View charts and demand patterns", expanded=False):
        chart_left, chart_right = st.columns(2)
        with chart_left:
            st.markdown("**Missed demand over time**")
            tfig = _chart_timeline(df)
            if tfig.data:
                st.plotly_chart(tfig, use_container_width=True, config={"displayModeBar": False})
            else:
                st.caption("There are no dated leads to chart.")
        with chart_right:
            st.markdown("**Engagement compared with buying intent**")
            sfig = _chart_scatter(df)
            if sfig.data:
                st.plotly_chart(sfig, use_container_width=True, config={"displayModeBar": False})
            else:
                st.caption("There are no leads to chart.")


def _view_log() -> None:
    st.markdown('<div class="masthead"><div><div class="eyebrow">06 // SYSTEM TELEMETRY &amp; AUDIT TRAIL</div><h1 class="display-h1">Activity Log</h1></div><div class="masthead-meta"><div>REAL SESSION EVENTS ONLY</div><div>ZERO FABRICATED ACTIVITY</div></div></div>', unsafe_allow_html=True)

    logs = st.session_state.get("activity_log", [])
    l1, l2 = st.columns([2.2, 1])
    with l1:
        lvls = st.multiselect("Filter Levels", ["INFO", "PIPELINE", "AGENT", "ERROR"], default=["INFO", "PIPELINE", "AGENT", "ERROR"], key="lg_lv")
    with l2:
        st.markdown("<div style='height: 22px;'></div>", unsafe_allow_html=True)
        if st.button("CLEAR LOG", type="secondary", use_container_width=True):
            st.session_state["activity_log"] = []
            _log_event("INFO", "SYSTEM", "Activity log cleared.")
            st.rerun()

    filt = [e for e in logs if e["level"] in lvls]
    rows_list = []
    for e in filt:
        ts = html.escape(e["timestamp"])
        lvl = html.escape(e["level"])
        act = html.escape(e["actor"])
        msg = html.escape(e["message"])
        det_val = e.get("detail", "")
        det_html = f'<div class="term-det">{html.escape(det_val)}</div>' if det_val else ""
        rows_list.append(
            f'<div class="term-row">'
            f'<span class="term-ts">{ts}</span>'
            f'<span class="term-lvl-{lvl}">{lvl}</span>'
            f'<span class="term-actor">{act}</span>'
            f'<div><div class="term-msg">{msg}</div>{det_html}</div>'
            f'</div>'
        )
    rows_html = "".join(rows_list) or '<div class="term-det">No matching events.</div>'
    st.markdown(f'<div class="frame-box dark"><div class="frame-head"><span class="frame-title">Chronological Event Stream ({len(filt)} entries)</span><span class="frame-tag">Newest First</span></div>{rows_html}</div>', unsafe_allow_html=True)


def main() -> None:
    _render_sidebar_navigation()
    summary = _get_summary()
    _render_chrome(summary)
    v = st.session_state.get("active_view", "COMMAND")
    if v == "COMMAND":
        _view_command(summary)
    elif v == "AGENTS":
        _view_agents(summary)
    elif v == "WORKFLOW":
        _view_workflow(summary)
    elif v == "CAMPAIGNS":
        _view_campaigns(summary)
    elif v == "INTELLIGENCE":
        _view_intelligence(summary)
    elif v == "LOG":
        _view_log()



if __name__ == "__main__":
    main()
