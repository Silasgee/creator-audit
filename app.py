"""
app.py
------
Executive SaaS web application for "Creator Missed Revenue Audit".
Dark obsidian UI, zero emojis, interactive Plotly analytics, and live
revenue-leakage simulation.
"""

from __future__ import annotations

import html
import os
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
    page_title="Creator Missed Revenue Audit",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------------------------------------------------------------------------
# Custom Obsidian Luxury SaaS Design System
# ---------------------------------------------------------------------------
st.markdown(
    """
    <style>
      @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

      html, body, [class*="css"] {
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif !important;
      }

      /* Root obsidian canvas */
      .stApp {
        background-color: #090B10;
        background-image: radial-gradient(ellipse 80% 38% at 50% -12%, rgba(99, 102, 241, 0.16), transparent 70%);
        color: #F1F5F9;
      }

      /* Clean transparent header bar (keeps sidebar toggle usable) */
      header[data-testid="stHeader"] {
        background: transparent !important;
      }
      #MainMenu { visibility: hidden; }
      footer { visibility: hidden; }

      .block-container {
        padding-top: 1.8rem;
        padding-bottom: 3rem;
        max-width: 1380px;
      }

      /* Sidebar styling */
      section[data-testid="stSidebar"] {
        background-color: #0D1017 !important;
        border-right: 1px solid rgba(255, 255, 255, 0.08);
      }
      section[data-testid="stSidebar"] * {
        color: #E2E8F0;
      }
      section[data-testid="stSidebar"] label {
        color: #94A3B8 !important;
        font-size: 0.78rem !important;
        font-weight: 600 !important;
        text-transform: uppercase;
        letter-spacing: 0.05em;
      }

      /* Form controls in dark surface */
      .stTextInput input,
      .stNumberInput input,
      .stSelectbox div[data-baseweb="select"] > div,
      .stMultiSelect div[data-baseweb="select"] > div {
        background-color: #131722 !important;
        border: 1px solid rgba(255, 255, 255, 0.11) !important;
        color: #F8FAFC !important;
        border-radius: 8px !important;
      }
      .stTextInput input:focus,
      .stNumberInput input:focus {
        border-color: #6366F1 !important;
        box-shadow: 0 0 0 1px #6366F1 !important;
      }

      /* Buttons */
      .stButton > button[kind="primary"],
      .stDownloadButton > button[kind="primary"] {
        background: linear-gradient(135deg, #4F46E5 0%, #6366F1 100%) !important;
        color: #FFFFFF !important;
        border: 1px solid rgba(255, 255, 255, 0.14) !important;
        border-radius: 8px !important;
        font-weight: 600 !important;
        letter-spacing: 0.01em;
        padding: 0.55rem 1rem !important;
        transition: all 0.18s ease;
      }
      .stButton > button[kind="primary"]:hover,
      .stDownloadButton > button[kind="primary"]:hover {
        background: linear-gradient(135deg, #4338CA 0%, #4F46E5 100%) !important;
        box-shadow: 0 8px 24px rgba(99, 102, 241, 0.35);
        transform: translateY(-1px);
      }

      .stDownloadButton > button[kind="secondary"],
      .stButton > button[kind="secondary"] {
        background-color: #131722 !important;
        color: #E2E8F0 !important;
        border: 1px solid rgba(255, 255, 255, 0.14) !important;
        border-radius: 8px !important;
        font-weight: 600 !important;
      }
      .stDownloadButton > button[kind="secondary"]:hover,
      .stButton > button[kind="secondary"]:hover {
        border-color: rgba(99, 102, 241, 0.65) !important;
        color: #FFFFFF !important;
      }

      /* Tabs */
      .stTabs [data-baseweb="tab-list"] {
        gap: 6px;
        border-bottom: 1px solid rgba(255, 255, 255, 0.09);
        padding-bottom: 0;
      }
      .stTabs [data-baseweb="tab"] {
        background-color: transparent !important;
        color: #94A3B8 !important;
        font-size: 0.85rem !important;
        font-weight: 600 !important;
        letter-spacing: 0.01em;
        padding: 10px 18px !important;
        border-bottom: 2px solid transparent !important;
      }
      .stTabs [aria-selected="true"] {
        color: #FFFFFF !important;
        border-bottom: 2px solid #6366F1 !important;
      }

      /* Expander & status */
      div[data-testid="stExpander"] {
        background-color: #111520 !important;
        border: 1px solid rgba(255, 255, 255, 0.08) !important;
        border-radius: 10px !important;
      }
      div[data-testid="stStatusWidget"] {
        background-color: #111520 !important;
        border: 1px solid rgba(255, 255, 255, 0.09) !important;
        border-radius: 10px !important;
      }

      /* Typography & Custom Executive Components */
      .brand-kicker {
        font-size: 0.72rem;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.16em;
        color: #818CF8;
        margin-bottom: 6px;
      }
      .hero-title {
        font-size: 2.05rem;
        font-weight: 800;
        letter-spacing: -0.03em;
        color: #FFFFFF;
        margin: 0 0 6px 0;
        line-height: 1.15;
      }
      .hero-subtitle {
        font-size: 0.95rem;
        color: #94A3B8;
        margin: 0;
        max-width: 720px;
      }
      .status-pill {
        display: inline-flex;
        align-items: center;
        gap: 8px;
        padding: 5px 12px;
        border-radius: 999px;
        font-size: 0.72rem;
        font-weight: 600;
        letter-spacing: 0.05em;
        text-transform: uppercase;
        border: 1px solid rgba(255, 255, 255, 0.1);
        background: rgba(17, 21, 32, 0.9);
        color: #CBD5E1;
      }
      .dot-demo {
        width: 7px; height: 7px; border-radius: 50%;
        background: #38BDF8;
        box-shadow: 0 0 8px #38BDF8;
      }
      .dot-live {
        width: 7px; height: 7px; border-radius: 50%;
        background: #10B981;
        box-shadow: 0 0 8px #10B981;
      }

      /* Bespoke KPI Cards */
      .kpi-grid {
        display: grid;
        grid-template-columns: repeat(4, minmax(0, 1fr));
        gap: 14px;
        margin: 18px 0 22px 0;
      }
      @media (max-width: 900px) {
        .kpi-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
      }
      .kpi-card {
        background: linear-gradient(180deg, #131722 0%, #0F131C 100%);
        border: 1px solid rgba(255, 255, 255, 0.08);
        border-top: 2px solid rgba(148, 163, 184, 0.35);
        border-radius: 12px;
        padding: 18px 20px;
        transition: border-color 0.2s ease, transform 0.2s ease;
      }
      .kpi-card:hover {
        border-color: rgba(255, 255, 255, 0.16);
        transform: translateY(-2px);
      }
      .kpi-card.indigo { border-top-color: #6366F1; }
      .kpi-card.cyan   { border-top-color: #38BDF8; }
      .kpi-card.emerald{ border-top-color: #10B981; }
      .kpi-label {
        font-size: 0.70rem;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.10em;
        color: #94A3B8;
        margin-bottom: 8px;
      }
      .kpi-val {
        font-size: 1.95rem;
        font-weight: 800;
        letter-spacing: -0.03em;
        color: #F8FAFC;
        font-variant-numeric: tabular-nums;
        line-height: 1.1;
      }
      .kpi-card.emerald .kpi-val { color: #34D399; }
      .kpi-card.indigo .kpi-val { color: #A5B4FC; }
      .kpi-sub {
        font-size: 0.76rem;
        color: #64748B;
        margin-top: 8px;
      }

      /* Chart & Section Surfaces */
      .panel-card {
        background: #111520;
        border: 1px solid rgba(255, 255, 255, 0.08);
        border-radius: 12px;
        padding: 18px 20px 10px 20px;
        margin-bottom: 16px;
      }
      .panel-title {
        font-size: 0.80rem;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.09em;
        color: #CBD5E1;
        margin-bottom: 2px;
      }
      .panel-desc {
        font-size: 0.78rem;
        color: #64748B;
        margin-bottom: 8px;
      }

      /* Simulator bar */
      .sim-header {
        font-size: 0.75rem;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.10em;
        color: #818CF8;
        margin-bottom: 4px;
      }

      /* Evidence quote cards */
      .evidence-card {
        background: #111520;
        border: 1px solid rgba(255, 255, 255, 0.08);
        border-left: 3px solid #6366F1;
        border-radius: 8px;
        padding: 14px 16px;
        margin-bottom: 10px;
      }
      .evidence-quote {
        font-size: 0.92rem;
        font-weight: 500;
        color: #F1F5F9;
        margin-bottom: 6px;
      }
      .evidence-meta {
        display: flex;
        flex-wrap: wrap;
        gap: 10px;
        align-items: center;
        font-size: 0.76rem;
        color: #94A3B8;
      }
      .badge-item {
        background: rgba(99, 102, 241, 0.16);
        color: #C7D2FE;
        padding: 2px 8px;
        border-radius: 4px;
        font-weight: 600;
      }
      .badge-high {
        background: rgba(16, 185, 129, 0.16);
        color: #6EE7B7;
        padding: 2px 7px;
        border-radius: 4px;
        font-weight: 700;
        text-transform: uppercase;
        font-size: 0.68rem;
        letter-spacing: 0.06em;
      }
      .badge-medium {
        background: rgba(245, 158, 11, 0.16);
        color: #FCD34D;
        padding: 2px 7px;
        border-radius: 4px;
        font-weight: 700;
        text-transform: uppercase;
        font-size: 0.68rem;
        letter-spacing: 0.06em;
      }
      .evidence-link {
        color: #38BDF8 !important;
        text-decoration: none;
        font-weight: 600;
        margin-left: auto;
      }
      .evidence-link:hover { text-decoration: underline; }

      /* Empty state architectural grid */
      .pillar-grid {
        display: grid;
        grid-template-columns: repeat(3, minmax(0, 1fr));
        gap: 16px;
        margin: 26px 0;
      }
      @media (max-width: 900px) {
        .pillar-grid { grid-template-columns: 1fr; }
      }
      .pillar-card {
        background: linear-gradient(180deg, #131722 0%, #0E111A 100%);
        border: 1px solid rgba(255, 255, 255, 0.08);
        border-radius: 12px;
        padding: 22px;
      }
      .pillar-num {
        font-size: 0.72rem;
        font-weight: 700;
        letter-spacing: 0.14em;
        color: #6366F1;
        margin-bottom: 10px;
      }
      .pillar-title {
        font-size: 1.02rem;
        font-weight: 700;
        color: #F8FAFC;
        margin-bottom: 6px;
      }
      .pillar-body {
        font-size: 0.85rem;
        color: #94A3B8;
        line-height: 1.55;
      }

      /* Code block styling for DM copy */
      pre {
        background-color: #111520 !important;
        border: 1px solid rgba(255, 255, 255, 0.1) !important;
        border-radius: 10px !important;
        color: #E2E8F0 !important;
      }
    </style>
    """,
    unsafe_allow_html=True,
)


def _get_secret(key: str) -> str:
    """Safely read API keys from .env/environment or Streamlit Cloud Secrets."""
    env_val = os.getenv(key, "")
    if env_val:
        return env_val
    try:
        return str(st.secrets.get(key, ""))
    except Exception:
        return ""


# ---------------------------------------------------------------------------
# Interactive Plotly Visuals
# ---------------------------------------------------------------------------
PLOTLY_LAYOUT_BASE = dict(
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(0,0,0,0)",
    font=dict(family="Inter, sans-serif", color="#CBD5E1", size=12),
    hoverlabel=dict(
        bgcolor="#0F172A",
        bordercolor="#475569",
        font=dict(family="Inter, sans-serif", size=12, color="#F8FAFC"),
    ),
    margin=dict(l=12, r=18, t=12, b=12),
)


def _chart_leakage_funnel(summary: Dict[str, Any]) -> go.Figure:
    total = summary["total_comments_scanned"]
    unanswered = summary["unanswered_total_comments"]
    buying = summary["unanswered_buying_intent_count"]
    midpoint_sales = max(
        0,
        int(round((summary["est_missed_sales_low"] + summary["est_missed_sales_high"]) / 2)),
    )

    fig = go.Figure(
        go.Funnel(
            y=[
                "Comments Audited",
                "Unanswered Comments",
                "Buying-Intent Leads",
                "Est. Missed Orders (Mid)",
            ],
            x=[total, unanswered, buying, midpoint_sales],
            textposition="inside",
            textinfo="value+percent initial",
            textfont=dict(color="#FFFFFF", size=12, family="Inter, sans-serif"),
            marker=dict(
                color=["#1E293B", "#334155", "#4F46E5", "#10B981"],
                line=dict(width=1, color="rgba(255,255,255,0.08)"),
            ),
            connector=dict(line=dict(color="rgba(148,163,184,0.18)", width=1)),
            hovertemplate="<b>%{y}</b><br>Volume: %{x:,}<br>Share of Total: %{percentInitial:.1%}<extra></extra>",
        )
    )
    fig.update_layout(
        **PLOTLY_LAYOUT_BASE,
        height=310,
        yaxis=dict(tickfont=dict(color="#CBD5E1", size=11)),
    )
    return fig


def _chart_demand_timeline(df: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    if df.empty or "post_date" not in df.columns:
        return fig

    valid = df[df["post_date"].astype(str) != "Unknown"].copy()
    if valid.empty:
        return fig

    valid["parsed_date"] = pd.to_datetime(valid["post_date"], errors="coerce")
    valid = valid.dropna(subset=["parsed_date"])
    if valid.empty:
        return fig

    grouped = (
        valid.groupby("parsed_date", as_index=False)
        .agg(
            missed_leads=("comment_id", "count"),
            total_likes=("likes", "sum"),
            top_item=("item_mentioned", lambda s: s.mode().iloc[0] if not s.empty else "unspecified"),
        )
        .sort_values("parsed_date")
    )

    max_likes = max(1, int(grouped["total_likes"].max()))
    marker_sizes = [10 + (val / max_likes) * 16 for val in grouped["total_likes"]]

    fig.add_trace(
        go.Scatter(
            x=grouped["parsed_date"],
            y=grouped["missed_leads"],
            mode="lines+markers",
            line=dict(color="#6366F1", width=2.5, shape="spline"),
            fill="tozeroy",
            fillcolor="rgba(99, 102, 241, 0.15)",
            marker=dict(
                size=marker_sizes,
                color="#38BDF8",
                line=dict(width=2, color="#090B10"),
            ),
            customdata=list(zip(grouped["total_likes"], grouped["top_item"].str.title())),
            hovertemplate=(
                "<b>%{x|%b %d, %Y}</b><br>"
                "Missed Buying Leads: <b>%{y}</b><br>"
                "Comment Engagement: %{customdata[0]:,} likes<br>"
                "Primary Item: %{customdata[1]}<extra></extra>"
            ),
        )
    )
    fig.update_layout(
        **PLOTLY_LAYOUT_BASE,
        height=310,
        xaxis=dict(
            showgrid=False,
            tickfont=dict(color="#94A3B8", size=11),
            linecolor="rgba(255,255,255,0.08)",
        ),
        yaxis=dict(
            title="",
            gridcolor="rgba(255,255,255,0.06)",
            zeroline=False,
            dtick=1,
            tickfont=dict(color="#94A3B8", size=11),
        ),
    )
    return fig


def _chart_top_products(summary: Dict[str, Any]) -> go.Figure:
    top_items = summary["top_5_items"]
    fig = go.Figure()
    if not top_items:
        return fig

    ordered = list(reversed(top_items))
    labels = [item[0] for item in ordered]
    values = [item[1] for item in ordered]
    total_named = max(1, sum(values))
    pcts = [round((v / total_named) * 100, 1) for v in values]

    palette = ["#334155", "#3B4A6B", "#4338CA", "#4F46E5", "#6366F1"]
    bar_colors = palette[-len(values):]

    fig.add_trace(
        go.Bar(
            x=values,
            y=labels,
            orientation="h",
            marker=dict(color=bar_colors, line=dict(width=0)),
            text=[f"{v}  ({p}%)" for v, p in zip(values, pcts)],
            textposition="outside",
            textfont=dict(color="#E2E8F0", size=11),
            cliponaxis=False,
            hovertemplate="<b>%{y}</b><br>Unanswered Requests: %{x}<extra></extra>",
        )
    )
    fig.update_layout(
        **PLOTLY_LAYOUT_BASE,
        height=290,
        xaxis=dict(
            showgrid=True,
            gridcolor="rgba(255,255,255,0.05)",
            zeroline=False,
            range=[0, max(values) * 1.32],
            tickfont=dict(color="#64748B", size=10),
        ),
        yaxis=dict(
            showgrid=False,
            tickfont=dict(color="#E2E8F0", size=12),
        ),
    )
    return fig


def _chart_confidence_donut(df: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    if df.empty:
        return fig

    high_cnt = int((df["confidence"] == "high").sum())
    med_cnt = int((df["confidence"] == "medium").sum())
    total = high_cnt + med_cnt

    fig.add_trace(
        go.Pie(
            labels=["High-Intent Explicit Ask", "Medium-Intent Implicit Ask"],
            values=[high_cnt, med_cnt],
            hole=0.68,
            marker=dict(
                colors=["#10B981", "#6366F1"],
                line=dict(color="#111520", width=3),
            ),
            textinfo="percent",
            textfont=dict(color="#F8FAFC", size=11),
            hovertemplate="<b>%{label}</b><br>Leads: %{value} (%{percent})<extra></extra>",
        )
    )
    fig.update_layout(
        **PLOTLY_LAYOUT_BASE,
        height=290,
        showlegend=True,
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=-0.16,
            xanchor="center",
            x=0.5,
            font=dict(color="#CBD5E1", size=11),
        ),
        annotations=[
            dict(
                text=f"<b>{total}</b><br><span style='font-size:11px;color:#94A3B8'>LEADS</span>",
                x=0.5,
                y=0.5,
                font=dict(size=22, color="#FFFFFF", family="Inter, sans-serif"),
                showarrow=False,
            )
        ],
    )
    return fig


# ---------------------------------------------------------------------------
# Sidebar Controls
# ---------------------------------------------------------------------------
def _render_sidebar() -> dict:
    with st.sidebar:
        st.markdown(
            """
            <div style="padding: 4px 0 12px 0;">
              <div class="brand-kicker" style="margin-bottom: 3px;">Revenue Intelligence</div>
              <div style="font-size: 1.15rem; font-weight: 800; color: #FFFFFF; letter-spacing: -0.02em;">
                Audit Parameters
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        mock_mode = st.toggle(
            "Sample Dataset Mode (30 comments)",
            value=True,
            help=(
                "Run the full analytics pipeline using 30 realistic lifestyle creator comments "
                "without consuming Apify scraping credits."
            ),
        )

        st.markdown("<div style='height: 6px;'></div>", unsafe_allow_html=True)

        platform = st.selectbox("Platform", options=["Instagram", "TikTok"], index=0)
        creator_handle = st.text_input(
            "Creator Handle",
            value="@claire.living" if mock_mode else "",
            placeholder="@username",
        )

        c1, c2 = st.columns(2)
        with c1:
            lookback_days = st.number_input(
                "Lookback (Days)",
                min_value=7,
                max_value=365,
                value=180,
                step=15,
            )
        with c2:
            max_posts = st.number_input(
                "Max Posts",
                min_value=1,
                max_value=200,
                value=25,
                step=5,
            )

        max_comments_per_post = st.number_input(
            "Max Comments Per Post",
            min_value=10,
            max_value=1000,
            value=100,
            step=25,
        )

        st.markdown("<hr style='border-color: rgba(255,255,255,0.08); margin: 16px 0;'>", unsafe_allow_html=True)

        ai_provider_label = st.selectbox(
            "Classification Engine",
            options=[
                "Google Gemini (gemini-2.5-flash)",
                "OpenAI (gpt-4o-mini)",
            ],
            index=0,
        )
        provider = "gemini" if ai_provider_label.startswith("Google") else "openai"
        model_name = "gemini-2.5-flash" if provider == "gemini" else "gpt-4o-mini"

        with st.expander("API Credentials", expanded=not mock_mode):
            apify_token = st.text_input(
                "Apify API Token",
                value=_get_secret("APIFY_API_TOKEN"),
                type="password",
            )
            gemini_key = st.text_input(
                "Gemini API Key",
                value=_get_secret("GEMINI_API_KEY"),
                type="password",
            )
            openai_key = st.text_input(
                "OpenAI API Key",
                value=_get_secret("OPENAI_API_KEY"),
                type="password",
            )

        st.markdown("<div style='height: 10px;'></div>", unsafe_allow_html=True)
        run_clicked = st.button("Run Revenue Audit", type="primary", use_container_width=True)

    return {
        "mock_mode": mock_mode,
        "platform": platform,
        "creator_handle": creator_handle,
        "lookback_days": int(lookback_days),
        "max_posts": int(max_posts),
        "max_comments_per_post": int(max_comments_per_post),
        "provider": provider,
        "model_name": model_name,
        "apify_token": apify_token,
        "ai_api_key": gemini_key if provider == "gemini" else openai_key,
        "run_clicked": run_clicked,
    }


# ---------------------------------------------------------------------------
# Audit Pipeline Execution
# ---------------------------------------------------------------------------
def _execute_audit(cfg: dict) -> None:
    progress_bar = st.progress(0.0, text="Initializing audit pipeline...")
    status_box = st.status("Executing revenue audit...", expanded=True)

    try:
        def on_scrape_progress(pct: float, msg: str) -> None:
            overall = 0.05 + pct * 0.40
            progress_bar.progress(overall, text=msg)
            status_box.write(f"Stage 1 / Scrape: {msg}")

        scrape_result = scrape_creator_comments(
            platform=cfg["platform"],
            handle=cfg["creator_handle"],
            lookback_days=cfg["lookback_days"],
            max_posts=cfg["max_posts"],
            max_comments_per_post=cfg["max_comments_per_post"],
            apify_token=cfg["apify_token"],
            mock_mode=cfg["mock_mode"],
            progress_cb=on_scrape_progress,
        )

        if scrape_result["posts_scanned"] == 0:
            progress_bar.progress(1.0, text="Complete -- no public posts found in range.")
            status_box.update(label="No posts found in the selected lookback window.", state="complete")
            st.warning(
                f"No public {cfg['platform']} posts were found for @{scrape_result['creator_handle']} "
                f"within the last {cfg['lookback_days']} days."
            )
            return

        def on_classify_progress(pct: float, msg: str) -> None:
            overall = 0.45 + pct * 0.45
            progress_bar.progress(overall, text=msg)
            status_box.write(f"Stage 2 / Intent AI: {msg}")

        flagged_comments = classify_comments(
            unanswered_comments=scrape_result["unanswered_comments"],
            provider=cfg["provider"],
            api_key=cfg["ai_api_key"],
            model_name=cfg["model_name"],
            mock_fallback=cfg["mock_mode"],
            progress_cb=on_classify_progress,
        )

        progress_bar.progress(1.0, text="Audit finalized.")
        status_box.update(
            label=f"Audit complete for @{scrape_result['creator_handle']} -- {len(flagged_comments)} unanswered buying leads isolated.",
            state="complete",
            expanded=False,
        )
        progress_bar.empty()

        st.session_state["scrape_result"] = scrape_result
        st.session_state["flagged_comments"] = flagged_comments
        st.session_state["lookback_days"] = cfg["lookback_days"]

    except (ScraperError, ClassifierError) as exc:
        progress_bar.empty()
        status_box.update(label="Audit halted.", state="error", expanded=True)
        st.error(str(exc))
    except Exception as exc:
        progress_bar.empty()
        status_box.update(label="Unexpected pipeline error.", state="error", expanded=True)
        st.exception(exc)


# ---------------------------------------------------------------------------
# Main Dashboard & Interactive Views
# ---------------------------------------------------------------------------
def _render_empty_state(cfg: dict) -> None:
    st.markdown(
        """
        <div class="pillar-grid">
          <div class="pillar-card">
            <div class="pillar-num">01 / EXTRACTION</div>
            <div class="pillar-title">Comment Thread Auditing</div>
            <div class="pillar-body">
              Pulls public Instagram or TikTok posts across your chosen lookback window and automatically
              filters out every thread where the creator already responded.
            </div>
          </div>
          <div class="pillar-card">
            <div class="pillar-num">02 / CLASSIFICATION</div>
            <div class="pillar-title">Batched Purchase-Intent AI</div>
            <div class="pillar-body">
              Evaluates unanswered comments in structured batches of 25 to isolate explicit product
              inquiries, link requests, and brand lookups with confidence scoring.
            </div>
          </div>
          <div class="pillar-card">
            <div class="pillar-num">03 / MONETIZATION</div>
            <div class="pillar-title">Executive Revenue Dossier</div>
            <div class="pillar-body">
              Quantifies missed orders, untracked GMV, and lost affiliate commissions, outputting a
              print-ready 1-page pitch dossier and personalized outreach note.
            </div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    col_cta, _ = st.columns([1.2, 2.8])
    with col_cta:
        if st.button("Launch Sample Audit Now", type="primary", use_container_width=True):
            _execute_audit(cfg)
            st.rerun()


def _render_dashboard() -> None:
    scrape_result = st.session_state.get("scrape_result")
    flagged_comments: List[Dict[str, Any]] = st.session_state.get("flagged_comments", [])
    lookback_days: int = st.session_state.get("lookback_days", 180)

    if not scrape_result:
        return

    # Interactive Live Revenue Simulator Bar
    with st.container():
        st.markdown(
            '<div class="sim-header">Live Revenue Leakage Model</div>',
            unsafe_allow_html=True,
        )
        sim_c1, sim_c2, sim_c3, sim_c4 = st.columns([1.3, 1.3, 1.1, 1.2])
        with sim_c1:
            avg_order_value = st.slider(
                "Average Item Price (USD)",
                min_value=15,
                max_value=500,
                value=75,
                step=5,
            )
        with sim_c2:
            commission_pct = st.slider(
                "Affiliate Commission Rate (%)",
                min_value=2,
                max_value=35,
                value=12,
                step=1,
            )

        summary = build_audit_summary(
            scrape_result=scrape_result,
            flagged_comments=flagged_comments,
            lookback_days=lookback_days,
            avg_order_value=float(avg_order_value),
            commission_rate=float(commission_pct) / 100.0,
        )

        handle = summary["creator_handle"]
        df = pd.DataFrame(flagged_comments)

        csv_bytes = (
            df[
                [
                    "post_date",
                    "commenter_handle",
                    "comment_text",
                    "item_mentioned",
                    "confidence",
                    "likes",
                    "post_url",
                    "comment_id",
                ]
            ]
            .to_csv(index=False)
            .encode("utf-8")
            if not df.empty
            else "post_date,commenter_handle,comment_text,item_mentioned,confidence,likes,post_url,comment_id\n".encode(
                "utf-8"
            )
        )

        with sim_c3:
            st.markdown("<div style='height: 22px;'></div>", unsafe_allow_html=True)
            st.download_button(
                label="Export CSV Ledger",
                data=csv_bytes,
                file_name=f"{handle}_missed_revenue_ledger.csv",
                mime="text/csv",
                use_container_width=True,
            )
        with sim_c4:
            st.markdown("<div style='height: 22px;'></div>", unsafe_allow_html=True)
            st.download_button(
                label="Export 1-Page Dossier (HTML)",
                data=summary["html_report"].encode("utf-8"),
                file_name=f"{handle}_executive_revenue_dossier.html",
                mime="text/html",
                type="primary",
                use_container_width=True,
            )

    # Bespoke Executive KPI Grid
    st.markdown(
        f"""
        <div class="kpi-grid">
          <div class="kpi-card">
            <div class="kpi-label">Posts Audited</div>
            <div class="kpi-val">{summary['posts_scanned']:,}</div>
            <div class="kpi-sub">{summary['total_comments_scanned']:,} comments scanned ({summary['answered_comments_filtered']:,} answered)</div>
          </div>
          <div class="kpi-card indigo">
            <div class="kpi-label">Unanswered Buying Leads</div>
            <div class="kpi-val">{summary['unanswered_buying_intent_count']:,}</div>
            <div class="kpi-sub">Verified high &amp; medium purchase intent</div>
          </div>
          <div class="kpi-card cyan">
            <div class="kpi-label">Projected Missed Orders</div>
            <div class="kpi-val">{summary['est_missed_sales_low']}&ndash;{summary['est_missed_sales_high']}</div>
            <div class="kpi-sub">Est. GMV: ${summary['est_gmv_low']:,}&ndash;${summary['est_gmv_high']:,} (15%&ndash;25% conv.)</div>
          </div>
          <div class="kpi-card emerald">
            <div class="kpi-label">Est. Lost Commission</div>
            <div class="kpi-val">${summary['est_commission_low']:,}&ndash;${summary['est_commission_high']:,}</div>
            <div class="kpi-sub">At ${avg_order_value} AOV &middot; {commission_pct}% creator rate</div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Main Workspace Tabs
    tab_exec, tab_ledger, tab_pitch, tab_dossier = st.tabs(
        ["Executive Overview", "Lead Ledger", "Outreach & Evidence", "1-Page Dossier Preview"]
    )

    with tab_exec:
        row1_left, row1_right = st.columns([1, 1.35])
        with row1_left:
            st.markdown(
                """
                <div class="panel-card">
                  <div class="panel-title">Comment-to-Order Leakage Funnel</div>
                  <div class="panel-desc">Volume drop-off from raw engagement to projected missed conversions</div>
                """,
                unsafe_allow_html=True,
            )
            st.plotly_chart(
                _chart_leakage_funnel(summary),
                use_container_width=True,
                config={"displayModeBar": False},
            )
            st.markdown("</div>", unsafe_allow_html=True)

        with row1_right:
            st.markdown(
                """
                <div class="panel-card">
                  <div class="panel-title">Missed Buying Demand Over Time</div>
                  <div class="panel-desc">Unanswered purchase requests by post date (marker size reflects comment likes)</div>
                """,
                unsafe_allow_html=True,
            )
            timeline_fig = _chart_demand_timeline(df)
            if timeline_fig.data:
                st.plotly_chart(
                    timeline_fig,
                    use_container_width=True,
                    config={"displayModeBar": False},
                )
            else:
                st.info("No dated buying-intent comments available to plot.")
            st.markdown("</div>", unsafe_allow_html=True)

        row2_left, row2_right = st.columns([1.35, 1])
        with row2_left:
            st.markdown(
                """
                <div class="panel-card">
                  <div class="panel-title">Top 5 Most-Requested Products</div>
                  <div class="panel-desc">Normalized product demand across unanswered viewer comments</div>
                """,
                unsafe_allow_html=True,
            )
            prod_fig = _chart_top_products(summary)
            if prod_fig.data:
                st.plotly_chart(
                    prod_fig,
                    use_container_width=True,
                    config={"displayModeBar": False},
                )
            else:
                st.info("No specific named items extracted (general link asks only).")
            st.markdown("</div>", unsafe_allow_html=True)

        with row2_right:
            st.markdown(
                """
                <div class="panel-card">
                  <div class="panel-title">Intent Signal Composition</div>
                  <div class="panel-desc">Distribution between explicit product asks and implicit link requests</div>
                """,
                unsafe_allow_html=True,
            )
            donut_fig = _chart_confidence_donut(df)
            if donut_fig.data:
                st.plotly_chart(
                    donut_fig,
                    use_container_width=True,
                    config={"displayModeBar": False},
                )
            else:
                st.info("No buying-intent signals to display.")
            st.markdown("</div>", unsafe_allow_html=True)

    with tab_ledger:
        if df.empty:
            st.info("No unanswered buying-intent comments were isolated for this creator.")
        else:
            f1, f2, f3 = st.columns([2.2, 1.1, 1.1])
            with f1:
                search_query = st.text_input(
                    "Filter Comments, Products, or Commenters",
                    placeholder="Search e.g. sofa, trench coat, hoops, link...",
                )
            with f2:
                conf_filter = st.multiselect(
                    "Signal Confidence",
                    options=["high", "medium"],
                    default=["high", "medium"],
                )
            with f3:
                sort_by = st.selectbox(
                    "Sort Order",
                    options=["Highest Likes", "Newest Post", "Confidence (High First)"],
                    index=0,
                )

            filtered_df = df.copy()
            if conf_filter:
                filtered_df = filtered_df[filtered_df["confidence"].isin(conf_filter)]
            if search_query.strip():
                q = search_query.strip().lower()
                mask = (
                    filtered_df["comment_text"].str.lower().str.contains(q, na=False)
                    | filtered_df["item_mentioned"].str.lower().str.contains(q, na=False)
                    | filtered_df["commenter_handle"].str.lower().str.contains(q, na=False)
                )
                filtered_df = filtered_df[mask]

            if sort_by == "Highest Likes":
                filtered_df = filtered_df.sort_values(by=["likes"], ascending=False)
            elif sort_by == "Newest Post":
                filtered_df = filtered_df.sort_values(by=["post_date"], ascending=False)
            else:
                filtered_df = filtered_df.sort_values(
                    by=["confidence", "likes"], ascending=[True, False]
                )

            st.caption(f"Displaying {len(filtered_df)} of {len(df)} unanswered buying-intent leads")
            st.dataframe(
                filtered_df[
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
                    "post_date": st.column_config.TextColumn("Post Date", width="small"),
                    "commenter_handle": st.column_config.TextColumn("Viewer", width="small"),
                    "comment_text": st.column_config.TextColumn("Comment", width="large"),
                    "item_mentioned": st.column_config.TextColumn("Requested Product", width="medium"),
                    "confidence": st.column_config.TextColumn("Signal", width="small"),
                    "likes": st.column_config.NumberColumn("Likes", format="%d", width="small"),
                    "post_url": st.column_config.LinkColumn(
                        "Source", display_text="Open Post", width="small"
                    ),
                },
            )

    with tab_pitch:
        p_left, p_right = st.columns([1, 1.15])
        with p_left:
            st.markdown(
                '<div class="panel-title" style="margin-bottom: 6px;">Personalized Outreach Pitch</div>',
                unsafe_allow_html=True,
            )
            st.caption(
                "Dynamically populated from live audit figures and your Revenue Leakage Model sliders. "
                "Use the copy icon in the top-right corner."
            )
            st.code(summary["cold_dm_pitch"], language=None)

            with st.expander("View Markdown Executive Summary"):
                st.markdown(summary["markdown_report"])

        with p_right:
            st.markdown(
                '<div class="panel-title" style="margin-bottom: 10px;">Top 5 High-Intent Proof Points</div>',
                unsafe_allow_html=True,
            )
            if not summary["top_5_examples"]:
                st.info("No high-intent comment samples available.")
            else:
                for ex in summary["top_5_examples"]:
                    conf = ex.get("confidence", "medium")
                    badge_cls = "badge-high" if conf == "high" else "badge-medium"
                    st.markdown(
                        f"""
                        <div class="evidence-card">
                          <div class="evidence-quote">"{html.escape(ex['comment_text'])}"</div>
                          <div class="evidence-meta">
                            <span>{html.escape(ex['commenter_handle'])}</span>
                            <span>&middot;</span>
                            <span>{html.escape(str(ex['post_date']))}</span>
                            <span>&middot;</span>
                            <span>{int(ex['likes'])} likes</span>
                            <span class="badge-item">{html.escape(ex['item_mentioned'].title())}</span>
                            <span class="{badge_cls}">{html.escape(conf)}</span>
                            <a class="evidence-link" href="{html.escape(ex['post_url'])}" target="_blank" rel="noopener">Source Post</a>
                          </div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )

    with tab_dossier:
        st.caption(
            "Download the HTML Dossier using the primary button above, open it in any browser, "
            "and press Ctrl/Cmd + P -> Save as PDF for a single-page executive presentation."
        )
        components.html(summary["html_report"], height=940, scrolling=True)


def main() -> None:
    cfg = _render_sidebar()

    # Executive Top Header Bar
    mode_dot = "dot-demo" if cfg["mock_mode"] else "dot-live"
    mode_label = "Sample Dataset Engine" if cfg["mock_mode"] else "Live Apify + AI Engine"

    h_left, h_right = st.columns([3.2, 1])
    with h_left:
        st.markdown(
            """
            <div class="brand-kicker">Creator Commerce Intelligence</div>
            <h1 class="hero-title">Creator Missed Revenue Audit</h1>
            <p class="hero-subtitle">
              Isolate unanswered purchase-intent comments across Instagram and TikTok, quantify missed
              affiliate volume, and generate an agency-grade 1-page pitch dossier.
            </p>
            """,
            unsafe_allow_html=True,
        )
    with h_right:
        st.markdown(
            f"""
            <div style="display:flex; justify-content:flex-end; align-items:flex-start; padding-top: 8px;">
              <div class="status-pill">
                <span class="{mode_dot}"></span>
                <span>{mode_label}</span>
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.markdown("<hr style='border-color: rgba(255,255,255,0.08); margin: 18px 0 14px 0;'>", unsafe_allow_html=True)

    if cfg["run_clicked"]:
        _execute_audit(cfg)

    if st.session_state.get("scrape_result"):
        _render_dashboard()
    else:
        _render_empty_state(cfg)


if __name__ == "__main__":
    main()
