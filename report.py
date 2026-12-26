"""
report.py
---------
Aggregates buying-intent comments, normalizes similar product names,
computes conservative missed-sales estimates (15%-25%), and generates
a pitch-ready 1-page HTML report, Markdown summary, and cold DM pitch.
"""

from __future__ import annotations

import html
import math
import re
from collections import Counter
from datetime import datetime, timezone
from difflib import SequenceMatcher
from typing import Any, Dict, List, Tuple

SYNONYM_MAP = {
    "couch": "sofa",
    "earrings": "hoops",
    "gold hoop": "gold hoops",
    "coffee mug": "mug",
    "tote": "tote bag",
    "bedside lamp": "ceramic lamp",
    "table lamp": "ceramic lamp",
    "mushroom lamp": "ceramic lamp",
}

FILLER_WORDS = {
    "the", "a", "an", "that", "those", "this", "your", "her", "his", "my",
    "cute", "pretty", "gorgeous", "nice", "pls", "please",
}


def _canonicalize_item_name(raw_name: str) -> str:
    text = re.sub(r"[^a-z0-9\s]", " ", (raw_name or "").lower()).strip()
    text = re.sub(r"\s+", " ", text)
    if not text or text in ("unspecified", "none", "unknown", "n a"):
        return "unspecified"

    for old, new in SYNONYM_MAP.items():
        text = re.sub(rf"\b{re.escape(old)}\b", new, text)

    tokens = [t for t in text.split() if t not in FILLER_WORDS]
    if not tokens:
        return "unspecified"

    cleaned_tokens = []
    for tok in tokens:
        if len(tok) > 4 and tok.endswith("s") and tok not in ("hoops", "glass", "dress", "pants", "shoes", "boots", "jeans"):
            cleaned_tokens.append(tok[:-1])
        else:
            cleaned_tokens.append(tok)

    return " ".join(cleaned_tokens)


def normalize_and_count_top_items(
    flagged_comments: List[Dict[str, Any]],
    top_n: int = 5,
) -> List[Tuple[str, int]]:
    named_items = [
        _canonicalize_item_name(c.get("item_mentioned", ""))
        for c in flagged_comments
    ]
    named_items = [item for item in named_items if item != "unspecified"]
    if not named_items:
        return []

    raw_counts = Counter(named_items)
    clusters: List[Dict[str, Any]] = []

    for phrase, count in raw_counts.most_common():
        phrase_tokens = set(phrase.split())
        placed = False

        for cluster in clusters:
            anchor = cluster["anchor"]
            anchor_tokens = set(anchor.split())
            seq_ratio = SequenceMatcher(None, phrase, anchor).ratio()
            overlap = len(phrase_tokens & anchor_tokens) / max(1, min(len(phrase_tokens), len(anchor_tokens)))

            if seq_ratio >= 0.72 or overlap >= 0.67:
                cluster["count"] += count
                cluster["variants"].append((phrase, count))
                placed = True
                break

        if not placed:
            clusters.append({"anchor": phrase, "count": count, "variants": [(phrase, count)]})

    clusters.sort(key=lambda c: (-c["count"], c["anchor"]))
    return [(c["anchor"].title(), c["count"]) for c in clusters[:top_n]]


def build_audit_summary(
    scrape_result: Dict[str, Any],
    flagged_comments: List[Dict[str, Any]],
    lookback_days: int,
) -> Dict[str, Any]:
    creator_handle = scrape_result["creator_handle"]
    platform = scrape_result["platform"]
    posts_scanned = scrape_result["posts_scanned"]
    total_comments = scrape_result["total_comments_scanned"]
    answered_filtered = scrape_result["answered_comments_filtered"]
    unanswered_buying_count = len(flagged_comments)

    est_sales_low = int(math.floor(unanswered_buying_count * 0.15)) if unanswered_buying_count else 0
    est_sales_high = int(math.ceil(unanswered_buying_count * 0.25)) if unanswered_buying_count else 0
    if unanswered_buying_count > 0 and est_sales_low == 0:
        est_sales_low = 1
    if est_sales_high < est_sales_low:
        est_sales_high = est_sales_low

    top_items = normalize_and_count_top_items(flagged_comments, top_n=5)
    unspecified_count = sum(
        1 for c in flagged_comments if _canonicalize_item_name(c.get("item_mentioned", "")) == "unspecified"
    )

    confidence_rank = {"high": 2, "medium": 1, "low": 0}
    sorted_examples = sorted(
        flagged_comments,
        key=lambda c: (
            confidence_rank.get(c.get("confidence", "low"), 0),
            1 if _canonicalize_item_name(c.get("item_mentioned", "")) != "unspecified" else 0,
            int(c.get("likes", 0)),
        ),
        reverse=True,
    )
    top_examples = sorted_examples[:5]

    cold_dm = generate_cold_dm_pitch(
        creator_handle=creator_handle,
        platform=platform,
        lookback_days=lookback_days,
        posts_scanned=posts_scanned,
        unanswered_buying_count=unanswered_buying_count,
        est_sales_low=est_sales_low,
        est_sales_high=est_sales_high,
        top_items=top_items,
    )

    summary = {
        "generated_at": datetime.now(timezone.utc).strftime("%B %d, %Y"),
        "creator_handle": creator_handle,
        "platform": platform,
        "lookback_days": lookback_days,
        "posts_scanned": posts_scanned,
        "total_comments_scanned": total_comments,
        "answered_comments_filtered": answered_filtered,
        "unanswered_buying_intent_count": unanswered_buying_count,
        "unspecified_link_requests": unspecified_count,
        "est_missed_sales_low": est_sales_low,
        "est_missed_sales_high": est_sales_high,
        "top_5_items": top_items,
        "top_5_examples": top_examples,
        "cold_dm_pitch": cold_dm,
    }

    summary["markdown_report"] = render_markdown_report(summary)
    summary["html_report"] = render_html_report(summary)
    return summary


def generate_cold_dm_pitch(
    creator_handle: str,
    platform: str,
    lookback_days: int,
    posts_scanned: int,
    unanswered_buying_count: int,
    est_sales_low: int,
    est_sales_high: int,
    top_items: List[Tuple[str, int]],
) -> str:
    window_label = f"last {round(lookback_days / 30)} months" if lookback_days >= 60 else f"last {lookback_days} days"
    top_item_str = (
        ", ".join(item for item, _ in top_items[:3])
        if top_items
        else "items featured in your posts"
    )

    if unanswered_buying_count == 0:
        return (
            f"Hey @{creator_handle}! Huge fan of your {platform} content — I ran a quick check across "
            f"{posts_scanned} of your posts from the {window_label} and you're doing an awesome job keeping up "
            f"with product questions. If you ever want to automate affiliate link DMs so you never spend hours "
            f"replying manually, happy to share a quick setup!"
        )

    return (
        f"Hey @{creator_handle}! Love your {platform} content — I noticed a ton of your followers asking "
        f"for product links in your comments.\n\n"
        f"I ran a quick audit on {posts_scanned} of your posts from the {window_label} and found "
        f"{unanswered_buying_count} unanswered comments specifically asking where to buy items like "
        f"{top_item_str}. Even at a conservative 15–25% conversion rate, that's roughly "
        f"{est_sales_low}–{est_sales_high} missed affiliate sales sitting right in your comment section.\n\n"
        f"I put together a clean 1-page breakdown with the exact comments and post links — mind if I send it over?"
    )


def render_markdown_report(summary: Dict[str, Any]) -> str:
    items_md = (
        "\n".join(f"- **{name}** — {count} unanswered request(s)" for name, count in summary["top_5_items"])
        if summary["top_5_items"]
        else "- No specific named items detected (general link requests only)."
    )

    examples_md = (
        "\n".join(
            f"- **\"{c['comment_text']}\"** ({c['commenter_handle']}, {c['likes']} likes, "
            f"item: `{c['item_mentioned']}`) — [View Post]({c['post_url']})"
            for c in summary["top_5_examples"]
        )
        if summary["top_5_examples"]
        else "- No unanswered buying-intent comments found."
    )

    return f"""# Creator Missed Revenue Audit: @{summary['creator_handle']}
**Platform:** {summary['platform']} | **Window:** Last {summary['lookback_days']} days | **Date:** {summary['generated_at']}

## Key Metrics
- **Posts Scanned:** {summary['posts_scanned']}
- **Total Comments Scanned:** {summary['total_comments_scanned']}
- **Unanswered Buying-Intent Comments:** {summary['unanswered_buying_intent_count']}
- **Conservative Est. Missed Sales (15%–25%):** {summary['est_missed_sales_low']} – {summary['est_missed_sales_high']} sales

## Top 5 Most-Requested Items
{items_md}

## Top 5 High-Intent Missed Comments
{examples_md}

## Ready-to-Send Cold DM Pitch
> {summary['cold_dm_pitch'].replace(chr(10), chr(10) + '> ')}
"""


def render_html_report(summary: Dict[str, Any]) -> str:
    esc = html.escape
    handle = esc(summary["creator_handle"])
    platform = esc(summary["platform"])
    generated_at = esc(summary["generated_at"])

    top_items = summary["top_5_items"]
    max_item_count = max((cnt for _, cnt in top_items), default=1)
    if top_items:
        items_html = "".join(
            f"""
            <div class="item-row">
              <div class="item-meta">
                <span class="item-name">{esc(name)}</span>
                <span class="item-count">{cnt} request{"s" if cnt != 1 else ""}</span>
              </div>
              <div class="bar-track">
                <div class="bar-fill" style="width: {max(12, int((cnt / max_item_count) * 100))}%;"></div>
              </div>
            </div>
            """
            for name, cnt in top_items
        )
    else:
        items_html = '<p class="muted">No specific named items extracted (general link asks only).</p>'

    examples = summary["top_5_examples"]
    if examples:
        examples_html = "".join(
            f"""
            <tr>
              <td class="comment-cell">
                <div class="quote">"{esc(c['comment_text'])}"</div>
                <div class="sub">{esc(c['commenter_handle'])} &bull; {esc(str(c['post_date']))} &bull; &#9829; {int(c['likes'])}</div>
              </td>
              <td><span class="tag">{esc(c['item_mentioned'].title())}</span></td>
              <td><span class="conf conf-{esc(c['confidence'])}">{esc(c['confidence'].upper())}</span></td>
              <td><a href="{esc(c['post_url'])}" target="_blank" rel="noopener">Open Post &rarr;</a></td>
            </tr>
            """
            for c in examples
        )
    else:
        examples_html = '<tr><td colspan="4" class="muted">No unanswered buying-intent comments detected.</td></tr>'

    dm_html = esc(summary["cold_dm_pitch"]).replace("\n", "<br>")

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Missed Revenue Audit — @{handle}</title>
  <style>
    @page {{
      size: letter portrait;
      margin: 0.45in;
    }}
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, Helvetica, Arial, sans-serif;
      color: #0f172a;
      background: #f8fafc;
      line-height: 1.4;
      padding: 24px;
    }}
    .page {{
      max-width: 820px;
      margin: 0 auto;
      background: #ffffff;
      border: 1px solid #e2e8f0;
      border-radius: 12px;
      padding: 28px 32px;
      box-shadow: 0 8px 24px rgba(15, 23, 42, 0.06);
    }}
    .header {{
      display: flex;
      justify-content: space-between;
      align-items: flex-start;
      border-bottom: 2px solid #0f172a;
      padding-bottom: 14px;
      margin-bottom: 18px;
    }}
    .eyebrow {{
      font-size: 11px;
      font-weight: 700;
      letter-spacing: 0.08em;
      text-transform: uppercase;
      color: #4f46e5;
      margin-bottom: 4px;
    }}
    h1 {{
      font-size: 22px;
      font-weight: 800;
      color: #0f172a;
    }}
    .meta-right {{
      text-align: right;
      font-size: 12px;
      color: #475569;
    }}
    .kpi-grid {{
      display: grid;
      grid-template-columns: repeat(4, 1fr);
      gap: 12px;
      margin-bottom: 20px;
    }}
    .kpi {{
      background: #f8fafc;
      border: 1px solid #e2e8f0;
      border-radius: 10px;
      padding: 12px 14px;
    }}
    .kpi.highlight {{
      background: #eef2ff;
      border-color: #c7d2fe;
    }}
    .kpi-label {{
      font-size: 11px;
      font-weight: 600;
      color: #64748b;
      text-transform: uppercase;
      letter-spacing: 0.04em;
    }}
    .kpi-value {{
      font-size: 24px;
      font-weight: 800;
      color: #0f172a;
      margin-top: 2px;
    }}
    .kpi.highlight .kpi-value {{
      color: #4338ca;
    }}
    .kpi-sub {{
      font-size: 11px;
      color: #64748b;
      margin-top: 2px;
    }}
    h2 {{
      font-size: 13px;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.06em;
      color: #334155;
      margin-bottom: 10px;
    }}
    .section {{
      margin-bottom: 18px;
    }}
    .item-row {{
      margin-bottom: 8px;
    }}
    .item-meta {{
      display: flex;
      justify-content: space-between;
      font-size: 12.5px;
      margin-bottom: 3px;
    }}
    .item-name {{ font-weight: 600; color: #1e293b; }}
    .item-count {{ color: #64748b; font-weight: 600; }}
    .bar-track {{
      width: 100%;
      height: 8px;
      background: #e2e8f0;
      border-radius: 999px;
      overflow: hidden;
    }}
    .bar-fill {{
      height: 100%;
      background: linear-gradient(90deg, #4f46e5, #7c3aed);
      border-radius: 999px;
    }}
    table {{
      width: 100%;
      border-collapse: collapse;
      font-size: 12px;
    }}
    th {{
      text-align: left;
      font-size: 10.5px;
      text-transform: uppercase;
      letter-spacing: 0.05em;
      color: #64748b;
      border-bottom: 1px solid #cbd5e1;
      padding: 6px 8px;
    }}
    td {{
      padding: 8px;
      border-bottom: 1px solid #f1f5f9;
      vertical-align: top;
    }}
    .quote {{ font-weight: 500; color: #0f172a; margin-bottom: 2px; }}
    .sub {{ font-size: 11px; color: #64748b; }}
    .tag {{
      display: inline-block;
      background: #f1f5f9;
      color: #334155;
      padding: 2px 7px;
      border-radius: 6px;
      font-size: 11px;
      font-weight: 600;
      white-space: nowrap;
    }}
    .conf {{
      display: inline-block;
      padding: 2px 6px;
      border-radius: 6px;
      font-size: 10px;
      font-weight: 700;
    }}
    .conf-high {{ background: #dcfce7; color: #166534; }}
    .conf-medium {{ background: #fef9c3; color: #854d0e; }}
    a {{ color: #4f46e5; text-decoration: none; font-weight: 600; white-space: nowrap; }}
    a:hover {{ text-decoration: underline; }}
    .dm-box {{
      background: #f8fafc;
      border-left: 4px solid #4f46e5;
      border-radius: 0 8px 8px 0;
      padding: 12px 14px;
      font-size: 12px;
      color: #1e293b;
    }}
    .footer {{
      margin-top: 14px;
      padding-top: 10px;
      border-top: 1px solid #e2e8f0;
      display: flex;
      justify-content: space-between;
      font-size: 10.5px;
      color: #94a3b8;
    }}
    .muted {{ color: #64748b; font-size: 12px; }}
    @media print {{
      body {{ background: #ffffff; padding: 0; }}
      .page {{ border: none; box-shadow: none; padding: 0; max-width: 100%; }}
    }}
  </style>
</head>
<body>
  <div class="page">
    <div class="header">
      <div>
        <div class="eyebrow">Creator Missed Revenue Audit</div>
        <h1>@{handle} ({platform})</h1>
      </div>
      <div class="meta-right">
        <div><strong>Audit Date:</strong> {generated_at}</div>
        <div><strong>Lookback Window:</strong> Last {summary['lookback_days']} days</div>
        <div><strong>Methodology:</strong> Unanswered Buying-Intent Comments</div>
      </div>
    </div>

    <div class="kpi-grid">
      <div class="kpi">
        <div class="kpi-label">Posts Scanned</div>
        <div class="kpi-value">{summary['posts_scanned']}</div>
        <div class="kpi-sub">Public posts reviewed</div>
      </div>
      <div class="kpi">
        <div class="kpi-label">Comments Scanned</div>
        <div class="kpi-value">{summary['total_comments_scanned']}</div>
        <div class="kpi-sub">{summary['answered_comments_filtered']} already answered</div>
      </div>
      <div class="kpi highlight">
        <div class="kpi-label">Ignored Buying Leads</div>
        <div class="kpi-value">{summary['unanswered_buying_intent_count']}</div>
        <div class="kpi-sub">High/Med purchase intent</div>
      </div>
      <div class="kpi highlight">
        <div class="kpi-label">Est. Missed Sales</div>
        <div class="kpi-value">{summary['est_missed_sales_low']}–{summary['est_missed_sales_high']}</div>
        <div class="kpi-sub">Conservative 15%–25% conv.</div>
      </div>
    </div>

    <div class="section">
      <h2>Top 5 Most-Requested Products</h2>
      {items_html}
    </div>

    <div class="section">
      <h2>Top 5 High-Intent Unanswered Comments</h2>
      <table>
        <thead>
          <tr>
            <th style="width: 55%;">Viewer Comment</th>
            <th style="width: 21%;">Requested Item</th>
            <th style="width: 10%;">Intent</th>
            <th style="width: 14%;">Source</th>
          </tr>
        </thead>
        <tbody>
          {examples_html}
        </tbody>
      </table>
    </div>

    <div class="section" style="margin-bottom: 0;">
      <h2>Suggested Outreach DM</h2>
      <div class="dm-box">{dm_html}</div>
    </div>

    <div class="footer">
      <span>Generated by Creator Missed Revenue Audit</span>
      <span>Tip: Press Ctrl/Cmd + P &rarr; Save as PDF to share this 1-page report.</span>
    </div>
  </div>
</body>
</html>
"""
