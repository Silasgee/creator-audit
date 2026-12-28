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
    page_title="Creator.OPS | Social Commerce Intelligence",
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
    st.session_state["cfg_mock_mode"] = False  # Live audits only; sample mode is disabled.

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
        "cfg_mock_mode": False,
        "cfg_platform": "Instagram",
        "cfg_handle": "",
        "cfg_lookback": 30,
        "cfg_max_posts": 5,
        "cfg_max_comments": 25,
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
    if st.session_state.get("cfg_handle") == "@claire.living":
        st.session_state["cfg_handle"] = ""

    if "activity_log" not in st.session_state:
        st.session_state["activity_log"] = []
        _log_event(
            "INFO",
            "SYSTEM",
            "Operations Command Center initialized.",
            "Live audit workspace initialized.",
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
    
      .sidebar-brand{padding:8px 10px 28px}.sidebar-brand-name{font-size:1.2rem;font-weight:800;letter-spacing:-.055em;color:var(--ink)}.sidebar-brand-name span{color:var(--orange)}.sidebar-brand-caption{font-size:.61rem;letter-spacing:.09em;color:#8993A1;margin-top:5px}.sidebar-section-label{padding:0 10px 10px;font-size:.65rem;font-weight:700;color:#98A2B3;letter-spacing:.1em}.sidebar-bottom{height:1px;background:var(--line);margin:24px 4px 16px}.workspace-heading{display:flex;align-items:flex-start;justify-content:space-between;gap:16px;padding:8px 0 24px}.workspace-subtitle,.section-intro p{color:var(--muted);font-size:.88rem;margin:7px 0 0}.workspace-profile{font-size:.76rem;color:var(--muted);background:#fff;border:1px solid var(--line);border-radius:20px;padding:8px 12px}.section-intro{display:flex;justify-content:space-between;align-items:flex-end;gap:12px;margin:22px 0 12px}.section-intro h3{font-size:1.02rem;font-weight:700;letter-spacing:-.025em;margin:0;color:var(--ink)}.section-intro p{font-size:.78rem;margin-top:4px}.snapshot-date{font-size:.72rem;color:var(--muted)}.workspace-metrics{grid-template-columns:repeat(4,minmax(0,1fr));margin:12px 0 18px}.workspace-metrics .m-cell{padding:18px}.empty-state{padding:38px 18px;text-align:center;background:var(--surface-soft);border:1px dashed var(--line);border-radius:10px}.empty-state-title{font-weight:700;color:var(--ink);font-size:.95rem}.empty-state p{font-size:.8rem;color:var(--muted);margin:7px 0 0}.revenue-highlight{padding:12px 4px 20px}.revenue-number{font-size:2rem;font-weight:750;letter-spacing:-.05em;color:var(--orange);margin:10px 0}.audit-setup{margin-top:0}.audit-setup .stButton>button{min-height:44px!important}.os-topbar{display:none}.ambient-pixels{display:none}
      @media(max-width:900px){.workspace-metrics{grid-template-columns:repeat(2,minmax(0,1fr))}.workspace-heading{display:block}.workspace-profile{display:inline-block;margin-top:12px}}
      @media(max-width:560px){.workspace-metrics{grid-template-columns:1fr}}

      /* Streamlit theme normalization and audit form cleanup */
      [data-baseweb="select"] > div { background:#FFFFFF!important; color:#202936!important; border:1px solid #DCE1E7!important; border-radius:8px!important; }
      [data-baseweb="select"] input,[data-baseweb="select"] span,[data-baseweb="select"] div { color:#202936!important; }
      [data-baseweb="select"] svg { fill:#697586!important; }
      .stTextInput input { background:#FFFFFF!important; color:#202936!important; }
      [data-testid="stAlert"] { background:#F7F8FA!important; border:1px solid #E5E8ED!important; color:#344054!important; }
      [data-testid="stAlert"] p,[data-testid="stAlert"] div { color:#344054!important; }

      /* Workspace shell: searchable navigation and tool-directory cards */
      .os-topbar{display:flex!important;margin-bottom:22px!important;border-radius:10px!important;padding:10px 14px!important}
      .sidebar-brand{display:flex;align-items:center;gap:10px;padding:8px 8px 22px}
      .sidebar-brand-mark{width:34px;height:34px;border-radius:9px;background:#202936;color:#fff;display:flex;align-items:center;justify-content:center;font-size:1.1rem;font-weight:800}
      .sidebar-brand-name{font-size:.94rem;font-weight:750;letter-spacing:-.035em;color:#202936}
      .sidebar-brand-caption{font-size:.62rem;letter-spacing:.12em;color:#8A94A3;margin-top:3px}
      .sidebar-tools-label{margin-top:20px}
      .tool-card{background:#fff;border:1px solid #E5E8ED;border-radius:13px;padding:22px;min-height:150px;margin:0 0 10px;box-shadow:0 2px 8px rgba(16,24,40,.025)}
      .tool-card-kicker{font-size:.63rem;font-weight:700;letter-spacing:.1em;color:#E85D32;margin-bottom:12px}
      .tool-card-title{font-size:1.05rem;font-weight:750;color:#202936;letter-spacing:-.025em}
      .tool-card-desc{font-size:.82rem;color:#697586;line-height:1.55;margin-top:8px}
      [data-testid="stSidebar"] .stTextInput input{font-size:.82rem!important}
      .workspace-heading{margin-bottom:8px}
      @media(max-width:700px){.tool-card{min-height:130px;padding:16px}}
      .sidebar-brand-name{font-size:1.02rem!important;font-weight:800!important}
      .workspace-heading{padding:4px 0 28px!important}
      .section-intro{margin:24px 0 14px!important}
      .stSelectbox div[data-baseweb="select"]>div{min-height:46px!important;background:#fff!important;color:#202936!important}
      .stSelectbox div[data-baseweb="select"] span{color:#202936!important}
      .stSelectbox div[data-baseweb="select"] svg{fill:#596579!important}
      .stTextInput input{min-height:46px!important}
      .workspace-metrics .m-cell{min-height:126px}
      .workspace-heading .workspace-subtitle{max-width:680px}
      /* Explicit light styling for native Streamlit select controls */
      [data-testid="stSelectbox"] [data-baseweb="select"] > div,
      [data-testid="stSelectbox"] [data-baseweb="select"] > div > div,
      [data-testid="stSelectbox"] [role="combobox"] {
        background:#FFFFFF!important;
        background-color:#FFFFFF!important;
        color:#202936!important;
        border-color:#DCE1E7!important;
      }
      [data-testid="stSelectbox"] [data-baseweb="select"] span,
      [data-testid="stSelectbox"] [role="combobox"] * {
        color:#202936!important;
        -webkit-text-fill-color:#202936!important;
      }
      [data-testid="stSelectbox"] [data-baseweb="select"] svg { fill:#697586!important; }
      [data-testid="stSelectbox"] [data-baseweb="select"] input { color:#202936!important; }
      [data-testid="stTextInput"] input { border-color:#DCE1E7!important; }
      [data-testid="stTextInput"] input:focus { border-color:#E85D32!important; box-shadow:0 0 0 2px rgba(232,93,50,.10)!important; }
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



def _run_pipeline() -> None:
    mock_mode = False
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
    if not brightdata_api_key:
        st.error("Add BRIGHTDATA_API_KEY to Streamlit Secrets to run a live audit.")
        return
    if not ai_key:
        st.error(f"Add {'GEMINI_API_KEY' if provider == 'gemini' else 'OPENAI_API_KEY'} to Streamlit Secrets to run a live audit.")
        return

    # Keep the workspace visible while the audit runs; no blocking splash screen.
    st.session_state["agent_states"] = {"EXTRACTION": "RUNNING", "CLASSIFIER": "QUEUED", "COMPILER": "QUEUED"}
    mode_tag = "LIVE"
    _log_event(
        "PIPELINE",
        "ORCHESTRATOR",
        f"Audit initiated for {handle or '@claire.living'} on {platform}.",
        f"Mode={mode_tag} | Lookback={lookback_days}d | MaxPosts={max_posts} | Engine={model_name}",
    )

    progress_bar = st.progress(0.0, text="Extracting public comments…")
    status_box = st.status("Audit in progress", expanded=False)

    try:
        t0 = time.perf_counter()

        def on_scrape(pct: float, msg: str) -> None:
            progress_bar.progress(0.05 + pct * 0.40, text=f"Extracting · {msg}")

        scrape_result = scrape_creator_comments(
            platform=platform,
            handle=handle,
            lookback_days=lookback_days,
            max_posts=max_posts,
            max_comments_per_post=max_comments,
            brightdata_api_key=brightdata_api_key,
            mock_mode=False,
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
            status_box.update(label="0 public posts found in lookback window.", state="complete")
            st.warning(f"No public {platform} posts found for @{scrape_result['creator_handle']} in the last {lookback_days} days.")
            return

        st.session_state["agent_states"]["CLASSIFIER"] = "RUNNING"
        t1 = time.perf_counter()

        def on_classify(pct: float, msg: str) -> None:
            progress_bar.progress(0.45 + pct * 0.45, text=f"Analysing intent · {msg}")

        flagged = classify_comments(
            unanswered_comments=scrape_result["unanswered_comments"],
            provider=provider,
            api_key=ai_key,
            model_name=model_name,
            mock_fallback=False,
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
        progress_bar.progress(0.95, text="Preparing report…")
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
        status_box.update(label=f"Audit complete · {len(flagged)} buying leads found · {total_s}s", state="complete", expanded=False)

    except (ScraperError, ClassifierError) as exc:
        progress_bar.empty()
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
    """Readable horizontal audit-stage chart; avoids the narrow, distorted funnel."""
    mid = max(0, int(round((summary["est_missed_sales_low"] + summary["est_missed_sales_high"]) / 2)))
    labels = ["Audited comments", "Unanswered comments", "Buying-intent leads", "Estimated orders"]
    values = [
        int(summary["total_comments_scanned"]),
        int(summary["unanswered_total_comments"]),
        int(summary["unanswered_buying_intent_count"]),
        mid,
    ]
    colors = ["#A7B0BC", "#7B8794", "#E85D32", "#26966F"]
    fig = go.Figure(
        go.Bar(
            x=values,
            y=labels,
            orientation="h",
            marker=dict(color=colors, line=dict(width=0), cornerradius=6),
            text=[f"{v:,}" for v in values],
            textposition="outside",
            textfont=dict(family="DM Sans, sans-serif", size=12, color="#344054"),
            cliponaxis=False,
            hovertemplate="<b>%{y}</b><br>%{x:,} comments/orders<extra></extra>",
        )
    )
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="DM Sans, sans-serif", color="#344054", size=12),
        height=300,
        margin=dict(l=8, r=38, t=8, b=8),
        showlegend=False,
        bargap=0.48,
        xaxis=dict(visible=False, showgrid=False, zeroline=False, rangemode="tozero"),
        yaxis=dict(
            showgrid=False,
            zeroline=False,
            ticks="",
            autorange="reversed",
            tickfont=dict(family="DM Sans, sans-serif", size=12, color="#596579"),
        ),
        hoverlabel=dict(bgcolor="#202936", bordercolor="#202936", font=dict(family="DM Sans, sans-serif", size=11, color="#FFFFFF")),
    )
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
    """No extra status strip; keep the workspace focused on the work."""
    return



def _render_sidebar_navigation() -> None:
    modules = [
        ("COMMAND", "Home"),
        ("TOOLS", "All tools"),
        ("INTELLIGENCE", "Buying leads"),
        ("CAMPAIGNS", "Revenue & reports"),
        ("LOG", "Recent activity"),
    ]
    with st.sidebar:
        st.markdown(
            '<div class="sidebar-brand"><div class="sidebar-brand-mark">C</div><div><div class="sidebar-brand-name">Creator.OPS</div><div class="sidebar-brand-caption">SOCIAL COMMERCE INTELLIGENCE</div></div></div>',
            unsafe_allow_html=True,
        )
        st.text_input("Find a tool", placeholder="Search tools…", key="workspace_search")
        st.markdown('<div class="sidebar-section-label">WORKSPACE</div>', unsafe_allow_html=True)
        for key, label in modules:
            selected = st.session_state.get("active_view", "COMMAND") == key
            if st.button(label, key=f"nav_{key}", type="primary" if selected else "secondary", use_container_width=True):
                st.session_state["active_view"] = key
                st.rerun()
        st.markdown('<div class="sidebar-section-label sidebar-tools-label">TOOLS</div>', unsafe_allow_html=True)
        for key, label in [("AGENTS", "AI configuration"), ("WORKFLOW", "Audit workflow")]:
            selected = st.session_state.get("active_view", "COMMAND") == key
            if st.button(label, key=f"nav_{key}", type="primary" if selected else "secondary", use_container_width=True):
                st.session_state["active_view"] = key
                st.rerun()
        st.markdown('<div class="sidebar-bottom"></div>', unsafe_allow_html=True)
        st.toggle("Dark mode", key="theme_dark", help="Switch workspace appearance.")
        if st.button("Sign out", key="creator_ops_logout", use_container_width=True):
            st.session_state["creator_ops_authenticated"] = False
            st.rerun()


def _view_tools(summary: Dict[str, Any] | None) -> None:
    st.markdown(
        '<div class="workspace-heading"><div><div class="eyebrow">CREATOR.OPS TOOLS</div>'
        '<h1 class="display-h1">All tools</h1><p class="workspace-subtitle">Everything you need to audit conversations and recover missed opportunities.</p></div>'
        '</div>',
        unsafe_allow_html=True,
    )
    tools = [
        ("INTELLIGENCE", "Buying leads", "Find unanswered comments from people showing purchase intent.", "View lead list"),
        ("CAMPAIGNS", "Revenue & reports", "Estimate revenue opportunity and export client-ready reports.", "Open revenue tools"),
        ("AGENTS", "AI configuration", "Manage the scraper, AI classifier and reporting engine.", "View configuration"),
        ("WORKFLOW", "Audit workflow", "Understand each stage of the audit and run the pipeline.", "View workflow"),
        ("LOG", "Recent activity", "Review audit runs, system events and processing history.", "Open activity"),
    ]
    query = st.session_state.get("workspace_search", "").strip().casefold()
    if query:
        tools = [item for item in tools if query in " ".join(item[1:3]).casefold()]
    cols = st.columns(2)
    for idx, (key, title, desc, action) in enumerate(tools):
        with cols[idx % 2]:
            st.markdown(
                f'<div class="tool-card"><div class="tool-card-kicker">CREATOR.OPS TOOL</div><div class="tool-card-title">{title}</div><div class="tool-card-desc">{desc}</div></div>',
                unsafe_allow_html=True,
            )
            if st.button(action, key=f"tool_open_{key}", use_container_width=True):
                st.session_state["active_view"] = key
                st.rerun()



def _view_command(summary: Dict[str, Any] | None) -> None:
    handle_disp = f"@{summary['creator_handle']}" if summary else (st.session_state["cfg_handle"] or "No profile selected")
    plat_upper = html.escape(st.session_state["cfg_platform"])
    rm = st.session_state.get("run_metrics") or {}

    st.markdown(
        f"""
        <div class="workspace-heading">
          <div>
            <div class="eyebrow">COMMENT INTELLIGENCE</div>
            <h1 class="display-h1">Overview</h1>
            <p class="workspace-subtitle">Find the people asking to buy. Follow up before the conversation goes cold.</p>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown('<div class="section-intro"><div><h3>Start an audit</h3><p>Scan public comments for unanswered product questions and buying intent.</p></div></div>', unsafe_allow_html=True)
    c1, c2, c3 = st.columns([1, 1.7, 1])
    with c1:
        st.session_state["cfg_platform"] = st.selectbox("Platform", ["Instagram", "TikTok"], index=0 if st.session_state["cfg_platform"] == "Instagram" else 1, key="cmd_plat")
    with c2:
        st.session_state["cfg_handle"] = st.text_input("Profile username", value=st.session_state["cfg_handle"], placeholder="@username", key="cmd_handle")
    with c3:
        st.session_state["cfg_lookback"] = st.selectbox("Date range", [30, 60, 90, 180, 365], index=[30, 60, 90, 180, 365].index(min([30, 60, 90, 180, 365], key=lambda x: abs(x-int(st.session_state["cfg_lookback"])) )) , format_func=lambda x: f"Last {x} days", key="cmd_lookback_select")
    if st.button("Run live audit", type="primary", use_container_width=True, key="cmd_run"):
        _run_pipeline()
        st.rerun()

    selected_ai_secret = "GEMINI_API_KEY" if st.session_state["cfg_provider"] == "gemini" else "OPENAI_API_KEY"
    missing_keys = (
        not _get_secret("BRIGHTDATA_API_KEY") or not _get_secret(selected_ai_secret)
    )
    if missing_keys:
        notice = "Add your Bright Data and selected AI provider credentials in Streamlit Secrets to enable live audits."
        notice_kind = "warning"
    elif summary and summary["unanswered_buying_intent_count"] > 0:
        notice = f"{summary['unanswered_buying_intent_count']:,} unanswered buying-intent comments found for {handle_disp}. Review the lead list to follow up."
        notice_kind = "success"
    elif summary:
        notice = "Audit complete. No unanswered buying-intent comments were found in this scan."
        notice_kind = "neutral"
    else:
        notice = "Ready when you are. Run a live audit to see buying leads, comment activity and revenue opportunities."
        notice_kind = "neutral"
    notice_bg = "#FFF6EF" if notice_kind == "warning" else "#EFF8F3" if notice_kind == "success" else "#FFFFFF"
    notice_border = "#F2D7C7" if notice_kind == "warning" else "#D7EBDD" if notice_kind == "success" else "#E5E8ED"
    notice_color = "#8B4A25" if notice_kind == "warning" else "#226344" if notice_kind == "success" else "#596579"
    st.markdown(
        f'<div style="background:{notice_bg};border:1px solid {notice_border};border-radius:10px;padding:13px 16px;color:{notice_color};font-size:.86rem;line-height:1.5;margin:12px 0 18px">{html.escape(notice)}</div>',
        unsafe_allow_html=True,
    )

    posts_v = f"{summary['posts_scanned']:,}" if summary else "—"
    comm_v = f"{summary['total_comments_scanned']:,}" if summary else "—"
    lead_v = f"{summary['unanswered_buying_intent_count']:,}" if summary else "—"
    opp_v = f"{summary['currency_symbol']}{summary['est_gmv_opportunity']:,}" if summary else "—"
    rev_v = f"{summary['currency_symbol']}{summary['est_commission_low']:,}–{summary['currency_symbol']}{summary['est_commission_high']:,}" if summary else "—"

    st.markdown(
        f"""
        <div class="section-intro"><div><h3>Audit snapshot</h3><p>{'Latest scan for ' + html.escape(handle_disp) + ' · ' + plat_upper if summary else 'Your latest results will appear here after the first audit.'}</p></div><span class="snapshot-date">{'Completed ' + html.escape(str(rm.get('completed_at', '')) ) if rm else 'No audits yet'}</span></div>
        <div class="metric-strip workspace-metrics">
          <div class="m-cell"><div class="m-kicker">Posts audited</div><div class="m-val">{posts_v}</div><div class="m-sub">Public posts scanned</div></div>
          <div class="m-cell"><div class="m-kicker">Comments scanned</div><div class="m-val">{comm_v}</div><div class="m-sub">Conversation volume</div></div>
          <div class="m-cell"><div class="m-kicker">Buying leads</div><div class="m-val signal">{lead_v}</div><div class="m-sub">Unanswered high and medium intent</div></div>
          <div class="m-cell"><div class="m-kicker">Revenue opportunity</div><div class="m-val">{opp_v}</div><div class="m-sub">Lead value estimate · based on AOV</div></div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    left, right = st.columns([1.35, 1])
    with left:
        st.markdown('<div class="frame-box"><div class="frame-head"><span class="frame-title">Conversation overview</span><span class="frame-tag">Latest audit</span></div>', unsafe_allow_html=True)
        if summary:
            st.plotly_chart(_chart_funnel(summary), use_container_width=True, config={"displayModeBar": False})
        else:
            st.markdown('<div class="empty-state"><div class="empty-state-title">Your insights will appear here</div><p>Run your first audit to see how comments move from conversations to buying leads.</p></div>', unsafe_allow_html=True)
        st.markdown("</div>", unsafe_allow_html=True)
    with right:
        st.markdown('<div class="frame-box"><div class="frame-head"><span class="frame-title">Revenue estimate</span><span class="frame-tag">Current model</span></div>', unsafe_allow_html=True)
        st.markdown(f'<div class="revenue-highlight"><div class="m-kicker">Estimated affiliate commission</div><div class="revenue-number">{rev_v}</div><div class="m-sub">Modeled from buying leads and your commission settings. Not confirmed sales.</div></div>', unsafe_allow_html=True)
        if st.button("View revenue report", use_container_width=True, key="go_cmp"):
            st.session_state["active_view"] = "CAMPAIGNS"
            st.rerun()
        st.markdown("</div>", unsafe_allow_html=True)

    st.markdown('<div class="section-intro"><div><h3>Quick access</h3><p>Go straight to the work that needs your attention.</p></div></div>', unsafe_allow_html=True)
    qa1, qa2, qa3 = st.columns(3)
    with qa1:
        if st.button("View buying leads", use_container_width=True, key="go_int"):
            st.session_state["active_view"] = "INTELLIGENCE"
            st.rerun()
    with qa2:
        if st.button("Reports & campaigns", use_container_width=True, key="go_campaigns"):
            st.session_state["active_view"] = "CAMPAIGNS"
            st.rerun()
    with qa3:
        if st.button("Audit activity", use_container_width=True, key="go_log"):
            st.session_state["active_view"] = "LOG"
            st.rerun()


def _view_agents(summary: Dict[str, Any] | None) -> None:
    states = st.session_state["agent_states"]
    rm = st.session_state.get("run_metrics") or {}
    st.markdown('<div class="masthead"><div><div class="eyebrow">02 // AUTONOMOUS UNIT MANAGEMENT</div><h1 class="display-h1">AI Agents &amp; Engines</h1></div><div class="masthead-meta"><div>UNITS: 3 REAL MODULES</div><div>SCRAPER / CLASSIFIER / REPORT</div></div></div>', unsafe_allow_html=True)

    def pcls(s: str) -> str:
        return {"COMPLETED": "pill-ok", "RUNNING": "pill-run", "ERROR": "pill-err"}.get(s, "pill-idle")

    brightdata_st = "CONFIGURED" if _get_secret("BRIGHTDATA_API_KEY") else "MISSING"
    selected_ai_key = _get_secret("GEMINI_API_KEY" if st.session_state["cfg_provider"] == "gemini" else "OPENAI_API_KEY")
    ai_st = "CONFIGURED" if selected_ai_key else "NOT CONFIGURED"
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
        st.session_state["cfg_max_posts"] = st.number_input("Max Posts Cap", min_value=1, max_value=200, value=int(st.session_state["cfg_max_posts"]), step=5, key="ag_mp", help="Fast default: 5 posts. Increase only when you need a deeper scan.")
    with r2:
        st.session_state["cfg_max_comments"] = st.number_input("Max Comments / Post", min_value=10, max_value=1000, value=int(st.session_state["cfg_max_comments"]), step=25, key="ag_mc", help="Fast default: 25 comments per post. Increase for a deeper scan.")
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
    raw_comments = st.session_state.get("scrape_result", {}).get("unanswered_comments", [])
    st.markdown(
        '<div class="frame-box"><div class="frame-head">'
        '<span class="frame-title">Lead comments</span>'
        '<span class="frame-tag">The most important results, in one place</span></div>',
        unsafe_allow_html=True,
    )
    if df.empty:
        st.markdown(
            '<div style="background:#F8FAFC;border:1px solid #E2E8F0;border-radius:10px;padding:14px 16px;color:#475569;font-size:.88rem;line-height:1.5;margin:12px 0 16px">No comments were qualified as buying leads. Review the scanned comments below to check whether any genuine enquiries were missed.</div>',
            unsafe_allow_html=True,
        )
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

    st.markdown(
        f'<div style="margin:22px 0 8px"><div style="font-size:19px;font-weight:750;color:#202936">Review all scanned comments <span style="font-size:13px;font-weight:500;color:#7A8493">({len(raw_comments):,})</span></div><div style="font-size:13px;color:#697586;margin-top:5px">Search, filter and review comments in manageable pages.</div></div>',
        unsafe_allow_html=True,
    )
    if not raw_comments:
        st.caption("No unanswered comments are available for review in this audit.")
    else:
        review_controls = st.columns([2.2, 1.25, 1])
        with review_controls[0]:
            review_query = st.text_input("Search comments", placeholder="Username or comment text…", key="review_comment_search")
        with review_controls[1]:
            review_filter = st.selectbox("Classification", ["All comments", "Qualified", "Not qualified"], key="review_comment_filter")
        with review_controls[2]:
            st.selectbox("Per page", [10, 20, 50], index=0, key="review_page_size")

        qualified_by_id = {
            str(item.get("comment_id", "")): item
            for item in st.session_state.get("flagged_comments", [])
        }
        reviewed_rows = []
        q = review_query.strip().casefold()
        for comment in raw_comments:
            comment_id = str(comment.get("comment_id", ""))
            qualified = qualified_by_id.get(comment_id)
            username = str(comment.get("commenter_handle") or "Unknown account")
            body = str(comment.get("comment_text") or "")
            if review_filter == "Qualified" and not qualified:
                continue
            if review_filter == "Not qualified" and qualified:
                continue
            if q and q not in username.casefold() and q not in body.casefold():
                continue
            reviewed_rows.append((comment, qualified))

        page_size = int(st.session_state["review_page_size"])
        total_filtered = len(reviewed_rows)
        page_count = max(1, (total_filtered + page_size - 1) // page_size)
        if st.session_state.get("review_comment_page", 1) > page_count:
            st.session_state["review_comment_page"] = page_count
        if st.session_state.get("review_comment_page", 1) < 1:
            st.session_state["review_comment_page"] = 1
        current_page = int(st.session_state.get("review_comment_page", 1))
        page_rows = reviewed_rows[(current_page - 1) * page_size:current_page * page_size]
        st.caption(f"Showing {len(page_rows)} of {total_filtered:,} matching comments · Page {current_page} of {page_count}")

        for idx, (comment, qualified) in enumerate(page_rows):
            username = str(comment.get("commenter_handle") or "Unknown account")
            body = str(comment.get("comment_text") or "")
            caption = str(comment.get("post_caption") or "")
            post_url = str(comment.get("post_url") or "")
            post_date = str(comment.get("post_date") or "")
            confidence = str(qualified.get("confidence", "")).upper() if qualified else ""
            state_label = f"QUALIFIED · {confidence}" if qualified else "NOT QUALIFIED"
            state_color = "#16734A" if qualified else "#687386"
            safe_user = html.escape(username)
            safe_body = html.escape(body)
            st.markdown(
                f'<div style="border:1px solid #E5E8ED;border-radius:10px;padding:13px 15px;margin:0 0 7px;background:#FFFFFF">'
                f'<div style="display:flex;justify-content:space-between;gap:12px;align-items:center;margin-bottom:8px">'
                f'<span style="font-weight:650;color:#202936">{safe_user}</span>'
                f'<span style="font-size:10px;font-weight:700;letter-spacing:.06em;color:{state_color}">{state_label}</span>'
                f'</div><div style="color:#344054;font-size:14px;line-height:1.55;overflow-wrap:anywhere">{safe_body}</div>'
                f'<div style="color:#8792A2;font-size:11px;margin-top:8px">{html.escape(post_date)}</div></div>',
                unsafe_allow_html=True,
            )
            if caption:
                with st.expander("Post context", expanded=False):
                    st.write(caption)
            if post_url.startswith(("https://", "http://")):
                st.markdown(f'<a href="{html.escape(post_url, quote=True)}" target="_blank" rel="noopener noreferrer" style="display:inline-block;color:#B84A2B;font-size:12px;font-weight:650;text-decoration:none;margin:0 0 12px">Open original post ↗</a>', unsafe_allow_html=True)

        if page_count > 1:
            prev_col, page_col, next_col = st.columns([1, 2, 1])
            with prev_col:
                if st.button("← Previous", disabled=current_page <= 1, use_container_width=True, key="review_prev_page"):
                    st.session_state["review_comment_page"] = current_page - 1
                    st.rerun()
            with page_col:
                st.markdown(f'<div style="text-align:center;padding:9px;color:#697586;font-size:13px">Page {current_page} of {page_count}</div>', unsafe_allow_html=True)
            with next_col:
                if st.button("Next →", disabled=current_page >= page_count, use_container_width=True, key="review_next_page"):
                    st.session_state["review_comment_page"] = current_page + 1
                    st.rerun()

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
    elif v == "TOOLS":
        _view_tools(summary)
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
