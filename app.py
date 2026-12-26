"""
app.py
------
Streamlit web app for "Creator Missed Revenue Audit".
"""

from __future__ import annotations

import os

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components
from dotenv import load_dotenv

from classifier import ClassifierError, classify_comments
from report import build_audit_summary
from scraper import ScraperError, scrape_creator_comments

load_dotenv()

st.set_page_config(
    page_title="Creator Missed Revenue Audit",
    page_icon="💸",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
      .block-container { padding-top: 1.5rem; padding-bottom: 2.5rem; }
      div[data-testid="stMetric"] {
        background-color: #f8fafc;
        border: 1px solid #e2e8f0;
        border-radius: 10px;
        padding: 14px 16px;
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


def _render_sidebar() -> dict:
    with st.sidebar:
        st.title("💸 Audit Settings")

        mock_mode = st.toggle(
            "Mock / Demo Mode (30 sample comments)",
            value=True,
            help=(
                "Test the entire scraping, classification, dashboard, and report pipeline "
                "using 30 realistic lifestyle creator comments without spending Apify credits."
            ),
        )
        if mock_mode:
            st.info("Demo Mode active — zero Apify credits used.", icon="🧪")

        st.divider()

        platform = st.selectbox("Platform", options=["Instagram", "TikTok"], index=0)
        creator_handle = st.text_input(
            "Creator Username / Handle",
            value="@claire.living" if mock_mode else "",
            placeholder="@username",
        )

        col1, col2 = st.columns(2)
        with col1:
            lookback_days = st.number_input(
                "Lookback (days)",
                min_value=7,
                max_value=365,
                value=180,
                step=15,
            )
        with col2:
            max_posts = st.number_input(
                "Max Posts",
                min_value=1,
                max_value=200,
                value=25,
                step=5,
                help="Caps Apify scraping cost by limiting how many recent posts are scanned.",
            )

        max_comments_per_post = st.number_input(
            "Max Comments / Post",
            min_value=10,
            max_value=1000,
            value=100,
            step=25,
        )

        st.divider()
        st.subheader("AI & API Keys")

        ai_provider_label = st.selectbox(
            "AI Classifier Model",
            options=[
                "Google Gemini (gemini-2.5-flash)",
                "OpenAI (gpt-4o-mini)",
            ],
            index=0,
        )
        provider = "gemini" if ai_provider_label.startswith("Google") else "openai"
        model_name = "gemini-2.5-flash" if provider == "gemini" else "gpt-4o-mini"

        with st.expander("API Key Overrides (optional in Demo Mode)", expanded=not mock_mode):
            apify_token = st.text_input(
                "Apify API Token",
                value=_get_secret("APIFY_API_TOKEN"),
                type="password",
                help="Loaded from APIFY_API_TOKEN in .env or Streamlit Secrets",
            )
            gemini_key = st.text_input(
                "Gemini API Key",
                value=_get_secret("GEMINI_API_KEY"),
                type="password",
                help="Loaded from GEMINI_API_KEY in .env or Streamlit Secrets",
            )
            openai_key = st.text_input(
                "OpenAI API Key",
                value=_get_secret("OPENAI_API_KEY"),
                type="password",
                help="Loaded from OPENAI_API_KEY in .env or Streamlit Secrets",
            )

        run_clicked = st.button("🚀 Run Audit", type="primary", use_container_width=True)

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


def _execute_audit(cfg: dict) -> None:
    progress_bar = st.progress(0.0, text="Starting Creator Missed Revenue Audit...")
    status_box = st.status("Running audit pipeline...", expanded=True)

    try:
        def on_scrape_progress(pct: float, msg: str) -> None:
            overall = 0.05 + pct * 0.40
            progress_bar.progress(overall, text=msg)
            status_box.write(f"**[Step 1/3 — Scrape]** {msg}")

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
            progress_bar.progress(1.0, text="Audit finished — no public posts found in lookback window.")
            status_box.update(label="No posts found in the selected window.", state="complete")
            st.warning(
                f"No public {cfg['platform']} posts were found for **@{scrape_result['creator_handle']}** "
                f"within the last {cfg['lookback_days']} days. Verify the account is public and the handle is correct."
            )
            return

        def on_classify_progress(pct: float, msg: str) -> None:
            overall = 0.45 + pct * 0.45
            progress_bar.progress(overall, text=msg)
            status_box.write(f"**[Step 2/3 — AI Intent]** {msg}")

        flagged_comments = classify_comments(
            unanswered_comments=scrape_result["unanswered_comments"],
            provider=cfg["provider"],
            api_key=cfg["ai_api_key"],
            model_name=cfg["model_name"],
            mock_fallback=cfg["mock_mode"],
            progress_cb=on_classify_progress,
        )

        progress_bar.progress(0.95, text="Generating 1-page audit report and cold DM pitch...")
        status_box.write("**[Step 3/3 — Report]** Aggregating top items and generating HTML/Markdown audit...")

        summary = build_audit_summary(
            scrape_result=scrape_result,
            flagged_comments=flagged_comments,
            lookback_days=cfg["lookback_days"],
        )

        progress_bar.progress(1.0, text="Audit complete!")
        status_box.update(
            label=f"Audit complete for @{summary['creator_handle']} — "
            f"{summary['unanswered_buying_intent_count']} missed buying-intent comments found!",
            state="complete",
            expanded=False,
        )

        st.session_state["audit_summary"] = summary
        st.session_state["flagged_comments"] = flagged_comments

    except (ScraperError, ClassifierError) as exc:
        progress_bar.empty()
        status_box.update(label="Audit stopped due to an error.", state="error", expanded=True)
        st.error(str(exc))
    except Exception as exc:
        progress_bar.empty()
        status_box.update(label="Unexpected error during audit.", state="error", expanded=True)
        st.exception(exc)


def _render_results() -> None:
    summary = st.session_state.get("audit_summary")
    flagged_comments = st.session_state.get("flagged_comments", [])

    if not summary:
        st.markdown(
            """
            ### How it works
            1. **Configure your target creator** in the sidebar (or keep **Mock / Demo Mode** toggled on for an instant test).
            2. Click **🚀 Run Audit** to scrape recent posts & comments, strip out comments the creator already answered, and batch-classify buying intent via AI.
            3. **Export your 1-Page HTML Report** (Save as PDF) and copy the personalized cold DM pitch.
            """
        )
        return

    handle = summary["creator_handle"]
    df = pd.DataFrame(flagged_comments)

    header_col, dl_col1, dl_col2 = st.columns([2.2, 1, 1.2])
    with header_col:
        st.subheader(f"Audit Results: @{handle} ({summary['platform']})")
        st.caption(
            f"Lookback: Last {summary['lookback_days']} days • "
            f"{summary['total_comments_scanned']} total comments scanned "
            f"({summary['answered_comments_filtered']} creator-replied filtered before AI)"
        )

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
        else "post_date,commenter_handle,comment_text,item_mentioned,confidence,likes,post_url,comment_id\n".encode("utf-8")
    )

    with dl_col1:
        st.download_button(
            label="📥 Download Full CSV",
            data=csv_bytes,
            file_name=f"{handle}_missed_revenue_comments.csv",
            mime="text/csv",
            use_container_width=True,
        )
    with dl_col2:
        st.download_button(
            label="📄 Download 1-Page Audit Report (HTML)",
            data=summary["html_report"].encode("utf-8"),
            file_name=f"{handle}_missed_revenue_audit.html",
            mime="text/html",
            type="primary",
            use_container_width=True,
        )

    kpi1, kpi2, kpi3, kpi4 = st.columns(4)
    kpi1.metric("Posts Scanned", summary["posts_scanned"])
    kpi2.metric("Comments Scanned", summary["total_comments_scanned"])
    kpi3.metric(
        "Ignored Buying Comments",
        summary["unanswered_buying_intent_count"],
        help="Unanswered comments classified as High or Medium buying intent.",
    )
    kpi4.metric(
        "Est. Missed Sales (15%–25%)",
        f"{summary['est_missed_sales_low']} – {summary['est_missed_sales_high']}",
        help="Conservative estimate assuming 15%–25% of unanswered buying-intent viewers would purchase.",
    )

    st.divider()

    tab_table, tab_insights, tab_report = st.tabs(
        ["🔍 Ignored Buying Comments", "📊 Top Items & Cold DM Pitch", "📄 1-Page Audit Report Preview"]
    )

    with tab_table:
        if df.empty:
            st.success("No unanswered buying-intent comments were found for this creator.")
        else:
            f_col1, f_col2 = st.columns([2.5, 1])
            with f_col1:
                search_query = st.text_input(
                    "Search comments, items, or handles",
                    placeholder="e.g., sofa, lamp, hoops, link...",
                )
            with f_col2:
                conf_filter = st.multiselect(
                    "Confidence",
                    options=["high", "medium"],
                    default=["high", "medium"],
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

            filtered_df = filtered_df.sort_values(by=["confidence", "likes"], ascending=[True, False])

            st.caption(f"Showing {len(filtered_df)} of {len(df)} flagged comments")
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
                    "commenter_handle": st.column_config.TextColumn("Commenter", width="small"),
                    "comment_text": st.column_config.TextColumn("Comment", width="large"),
                    "item_mentioned": st.column_config.TextColumn("Item Requested", width="medium"),
                    "confidence": st.column_config.TextColumn("Confidence", width="small"),
                    "likes": st.column_config.NumberColumn("Likes", format="%d", width="small"),
                    "post_url": st.column_config.LinkColumn("Post Link", display_text="Open Post ↗", width="small"),
                },
            )

    with tab_insights:
        left_col, right_col = st.columns([1.1, 1])
        with left_col:
            st.markdown("#### Top 5 Most-Requested Items")
            if summary["top_5_items"]:
                items_df = pd.DataFrame(summary["top_5_items"], columns=["Product", "Unanswered Requests"])
                st.bar_chart(items_df.set_index("Product"), horizontal=True)
                st.dataframe(items_df, use_container_width=True, hide_index=True)
            else:
                st.info("No specific named items were detected.")

            if summary["unspecified_link_requests"] > 0:
                st.caption(
                    f"Note: {summary['unspecified_link_requests']} additional buying-intent comment(s) "
                    "asked for a link without naming a specific item."
                )

        with right_col:
            st.markdown("#### Pre-Written Cold DM Pitch")
            st.caption("Click the copy icon in the top-right corner of the box below:")
            st.code(summary["cold_dm_pitch"], language=None)

            st.markdown("#### Top 5 Highest-Intent Examples")
            for ex in summary["top_5_examples"]:
                st.markdown(
                    f"- **\"{ex['comment_text']}\"**  \n"
                    f"  *{ex['commenter_handle']} • {ex['likes']} likes • Item: `{ex['item_mentioned']}` • "
                    f"[View Post]({ex['post_url']})*"
                )

    with tab_report:
        st.caption(
            "Download the HTML file above, open it in Chrome/Safari, and press **Ctrl/Cmd + P → Save as PDF** "
            "for a clean 1-page creator pitch deck."
        )
        components.html(summary["html_report"], height=920, scrolling=True)

        with st.expander("View Raw Markdown Report"):
            st.markdown(summary["markdown_report"])


def main() -> None:
    st.title("💸 Creator Missed Revenue Audit")
    st.caption(
        "Scan a creator's Instagram or TikTok comments, isolate unanswered buying-intent requests, "
        "and export a pitch-ready 1-page audit report."
    )

    cfg = _render_sidebar()
    if cfg["run_clicked"]:
        _execute_audit(cfg)

    _render_results()


if __name__ == "__main__":
    main()
