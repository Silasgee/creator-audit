"""
report.py
---------
Aggregates buying-intent comments, normalizes similar product names,
computes conservative missed-sales & revenue estimates (15%-25%), and generates
an agency-grade 1-page HTML executive dossier, Markdown brief, and outreach DM.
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
        if (
            len(tok) > 4
            and tok.endswith("s")
            and tok not in ("hoops", "glass", "dress", "pants", "shoes", "boots", "jeans")
        ):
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
            overlap = len(phrase_tokens & anchor_tokens) / max(
                1, min(len(phrase_tokens), len(anchor_tokens))
            )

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
    avg_order_value: float = 75.0,
    commission_rate: float = 0.12,
) -> Dict[str, Any]:
    creator_handle = scrape_result["creator_handle"]
    platform = scrape_result["platform"]
    posts_scanned = scrape_result["posts_scanned"]
    total_comments = scrape_result["total_comments_scanned"]
    answered_filtered = scrape_result["answered_comments_filtered"]
    unanswered_total = max(0, total_comments - answered_filtered)
    unanswered_buying_count = len(flagged_comments)

    est_sales_low = int(math.floor(unanswered_buying_count * 0.15)) if unanswered_buying_count else 0
    est_sales_high = int(math.ceil(unanswered_buying_count * 0.25)) if unanswered_buying_count else 0
    if unanswered_buying_count > 0 and est_sales_low == 0:
        est_sales_low = 1
    if est_sales_high < est_sales_low:
        est_sales_high = est_sales_low

    est_gmv_low = int(round(est_sales_low * avg_order_value))
    est_gmv_high = int(round(est_sales_high * avg_order_value))
    est_commission_low = int(round(est_gmv_low * commission_rate))
    est_commission_high = int(round(est_gmv_high * commission_rate))

    top_items = normalize_and_count_top_items(flagged_comments, top_n=5)
    unspecified_count = sum(
        1
        for c in flagged_comments
        if _canonicalize_item_name(c.get("item_mentioned", "")) == "unspecified"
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
        est_gmv_low=est_gmv_low,
        est_gmv_high=est_gmv_high,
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
        "unanswered_total_comments": unanswered_total,
        "unanswered_buying_intent_count": unanswered_buying_count,
        "unspecified_link_requests": unspecified_count,
        "est_missed_sales_low": est_sales_low,
        "est_missed_sales_high": est_sales_high,
        "avg_order_value": float(avg_order_value),
        "commission_rate": float(commission_rate),
        "est_gmv_low": est_gmv_low,
        "est_gmv_high": est_gmv_high,
        "est_commission_low": est_commission_low,
        "est_commission_high": est_commission_high,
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
    est_gmv_low: int,
    est_gmv_high: int,
    top_items: List[Tuple[str, int]],
) -> str:
    window_label = (
        f"last {round(lookback_days / 30)} months"
        if lookback_days >= 60
        else f"last {lookback_days} days"
    )
    top_item_str = (
        ", ".join(item for item, _ in top_items[:3])
        if top_items
        else "products featured in your posts"
    )

    if unanswered_buying_count == 0:
        return (
            f"Hi @{creator_handle}, I reviewed {posts_scanned} of your recent {platform} posts "
            f"from the {window_label} and noticed you do a strong job staying on top of product questions. "
            f"If you ever want to automate product link replies so you capture every buyer without manual work, "
            f"I would be glad to share a brief walkthrough."
        )

    return (
        f"Hi @{creator_handle}, I audited {posts_scanned} of your {platform} posts from the {window_label} "
        f"and identified {unanswered_buying_count} unanswered comments specifically asking where to buy items "
        f"such as {top_item_str}.\n\n"
        f"At a conservative 15% to 25% conversion rate, that represents roughly {est_sales_low} to {est_sales_high} "
        f"missed product orders (an estimated ${est_gmv_low:,} to ${est_gmv_high:,} in untracked GMV) "
        f"sitting inside your comment section.\n\n"
        f"I compiled a 1-page executive breakdown with the exact comments and source links. "
        f"Would you like me to send it over?"
    )


def render_markdown_report(summary: Dict[str, Any]) -> str:
    items_md = (
        "\n".join(
            f"- **{name}** -- {count} unanswered request(s)"
            for name, count in summary["top_5_items"]
        )
        if summary["top_5_items"]
        else "- No specific named items detected (general link requests only)."
    )

    examples_md = (
        "\n".join(
            f"- **\"{c['comment_text']}\"** ({c['commenter_handle']}, {c['likes']} likes, "
            f"item: `{c['item_mentioned']}`) -- [View Post]({c['post_url']})"
            for c in summary["top_5_examples"]
        )
        if summary["top_5_examples"]
        else "- No unanswered buying-intent comments found."
    )

    return f"""# Creator Missed Revenue Dossier: @{summary['creator_handle']}
**Platform:** {summary['platform']} | **Window:** Last {summary['lookback_days']} days | **Date:** {summary['generated_at']}

## Executive Summary
- **Posts Audited:** {summary['posts_scanned']}
- **Comments Analyzed:** {summary['total_comments_scanned']}
- **Unanswered Buying-Intent Comments:** {summary['unanswered_buying_intent_count']}
- **Projected Missed Sales (15%-25%):** {summary['est_missed_sales_low']} - {summary['est_missed_sales_high']} orders
- **Estimated Missed GMV (@ ${summary['avg_order_value']:.0f} AOV):** ${summary['est_gmv_low']:,} - ${summary['est_gmv_high']:,}
- **Estimated Missed Creator Commission ({summary['commission_rate']*100:.0f}%):** ${summary['est_commission_low']:,} - ${summary['est_commission_high']:,}

## Top 5 Most-Requested Products
{items_md}

## Highest-Intent Unanswered Comments
{examples_md}

## Executive Outreach Pitch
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
                <div class="bar-fill" style="width: {max(14, int((cnt / max_item_count) * 100))}%;"></div>
              </div>
            </div>
            """
            for name, cnt in top_items
        )
    else:
        items_html = '<p class="muted">No specific named items extracted (general link requests only).</p>'

    examples = summary["top_5_examples"]
    if examples:
        examples_html = "".join(
            f"""
            <tr>
              <td class="comment-cell">
                <div class="quote">"{esc(c['comment_text'])}"</div>
                <div class="sub">{esc(c['commenter_handle'])} &middot; {esc(str(c['post_date']))} &middot; {int(c['likes'])} likes</div>
              </td>
              <td><span class="tag">{esc(c['item_mentioned'].title())}</span></td>
              <td><span class="conf conf-{esc(c['confidence'])}">{esc(c['confidence'].upper())}</span></td>
              <td><a href="{esc(c['post_url'])}" target="_blank" rel="noopener">Source Post</a></td>
            </tr>
            """
            for c in examples
        )
    else:
        examples_html = '<tr><td colspan="4" class="muted">No unanswered buying-intent comments detected.</td></tr>'

    dm_html = esc(summary["cold_dm_pitch"]).replace("\n", "<br>")
    comm_pct = int(round(summary["commission_rate"] * 100))

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Revenue Leakage Dossier - @{handle}</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap" rel="stylesheet">
  <style>
    @page {{
      size: letter portrait;
      margin: 0.35in;
    }}
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      font-family: "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      color: #0f172a;
      background: #e2e8f0;
      line-height: 1.45;
      padding: 20px;
      -webkit-print-color-adjust: exact;
      print-color-adjust: exact;
    }}
    .page {{
      max-width: 840px;
      margin: 0 auto;
      background: #ffffff;
      border-radius: 10px;
      overflow: hidden;
      box-shadow: 0 20px 45px rgba(15, 23, 42, 0.14);
    }}
    .hero {{
      background: #090b10;
      color: #f8fafc;
      padding: 24px 30px;
      display: flex;
      justify-content: space-between;
      align-items: flex-end;
      border-bottom: 3px solid #6366f1;
    }}
    .eyebrow {{
      font-size: 10px;
      font-weight: 700;
      letter-spacing: 0.14em;
      text-transform: uppercase;
      color: #818cf8;
      margin-bottom: 6px;
    }}
    h1 {{
      font-size: 24px;
      font-weight: 800;
      letter-spacing: -0.025em;
      color: #ffffff;
    }}
    .platform-pill {{
      display: inline-block;
      margin-left: 8px;
      padding: 3px 9px;
      border: 1px solid rgba(255,255,255,0.18);
      border-radius: 4px;
      font-size: 10px;
      font-weight: 600;
      text-transform: uppercase;
      letter-spacing: 0.08em;
      color: #cbd5e1;
      vertical-align: middle;
    }}
    .meta-right {{
      text-align: right;
      font-size: 11px;
      color: #94a3b8;
      line-height: 1.6;
    }}
    .meta-right strong {{ color: #e2e8f0; }}
    .body-wrap {{
      padding: 22px 30px 20px;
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
      border-top: 2px solid #cbd5e1;
      border-radius: 6px;
      padding: 12px 14px;
    }}
    .kpi.accent {{
      background: #0f172a;
      border-color: #0f172a;
      border-top: 2px solid #6366f1;
      color: #ffffff;
    }}
    .kpi.emerald {{
      background: #0f172a;
      border-color: #0f172a;
      border-top: 2px solid #10b981;
      color: #ffffff;
    }}
    .kpi-label {{
      font-size: 9.5px;
      font-weight: 700;
      color: #64748b;
      text-transform: uppercase;
      letter-spacing: 0.08em;
    }}
    .kpi.accent .kpi-label, .kpi.emerald .kpi-label {{ color: #94a3b8; }}
    .kpi-value {{
      font-size: 22px;
      font-weight: 800;
      letter-spacing: -0.02em;
      color: #0f172a;
      margin-top: 4px;
      font-variant-numeric: tabular-nums;
    }}
    .kpi.accent .kpi-value {{ color: #ffffff; }}
    .kpi.emerald .kpi-value {{ color: #34d399; }}
    .kpi-sub {{
      font-size: 10.5px;
      color: #64748b;
      margin-top: 3px;
    }}
    .kpi.accent .kpi-sub, .kpi.emerald .kpi-sub {{ color: #94a3b8; }}
    .section {{
      margin-bottom: 18px;
    }}
    h2 {{
      font-size: 11px;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.1em;
      color: #475569;
      border-bottom: 1px solid #e2e8f0;
      padding-bottom: 5px;
      margin-bottom: 10px;
    }}
    .item-row {{ margin-bottom: 8px; }}
    .item-meta {{
      display: flex;
      justify-content: space-between;
      font-size: 12px;
      margin-bottom: 4px;
    }}
    .item-name {{ font-weight: 600; color: #0f172a; }}
    .item-count {{ color: #475569; font-weight: 600; font-variant-numeric: tabular-nums; }}
    .bar-track {{
      width: 100%;
      height: 6px;
      background: #e2e8f0;
      border-radius: 3px;
      overflow: hidden;
    }}
    .bar-fill {{
      height: 100%;
      background: linear-gradient(90deg, #4f46e5, #0ea5e9);
      border-radius: 3px;
    }}
    table {{
      width: 100%;
      border-collapse: collapse;
      font-size: 11.5px;
    }}
    th {{
      text-align: left;
      font-size: 9.5px;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.08em;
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
    .sub {{ font-size: 10.5px; color: #64748b; }}
    .tag {{
      display: inline-block;
      background: #f1f5f9;
      color: #1e293b;
      padding: 2px 7px;
      border-radius: 4px;
      font-size: 10.5px;
      font-weight: 600;
      white-space: nowrap;
    }}
    .conf {{
      display: inline-block;
      padding: 2px 6px;
      border-radius: 4px;
      font-size: 9.5px;
      font-weight: 700;
      letter-spacing: 0.05em;
    }}
    .conf-high {{ background: #dcfce7; color: #14532d; }}
    .conf-medium {{ background: #fef3c7; color: #78350f; }}
    a {{ color: #4338ca; text-decoration: none; font-weight: 600; white-space: nowrap; }}
    a:hover {{ text-decoration: underline; }}
    .dm-box {{
      background: #f8fafc;
      border: 1px solid #e2e8f0;
      border-left: 3px solid #090b10;
      border-radius: 4px;
      padding: 12px 15px;
      font-size: 11.5px;
      color: #1e293b;
    }}
    .footer {{
      margin-top: 14px;
      padding-top: 10px;
      border-top: 1px solid #e2e8f0;
      display: flex;
      justify-content: space-between;
      font-size: 10px;
      color: #94a3b8;
    }}
    .muted {{ color: #64748b; font-size: 11.5px; }}
    @media print {{
      body {{ background: #ffffff; padding: 0; }}
      .page {{ border: none; box-shadow: none; border-radius: 0; max-width: 100%; }}
    }}
  </style>
</head>
<body>
  <div class="page">
    <div class="hero">
      <div>
        <div class="eyebrow">Confidential Revenue Leakage Audit</div>
        <h1>@{handle}<span class="platform-pill">{platform}</span></h1>
      </div>
      <div class="meta-right">
        <div><strong>Prepared:</strong> {generated_at}</div>
        <div><strong>Audit Window:</strong> Last {summary['lookback_days']} Days</div>
        <div><strong>Sample:</strong> {summary['posts_scanned']} Posts &middot; {summary['total_comments_scanned']} Comments</div>
      </div>
    </div>

    <div class="body-wrap">
      <div class="kpi-grid">
        <div class="kpi">
          <div class="kpi-label">Comments Audited</div>
          <div class="kpi-value">{summary['total_comments_scanned']:,}</div>
          <div class="kpi-sub">{summary['answered_comments_filtered']:,} already answered</div>
        </div>
        <div class="kpi accent">
          <div class="kpi-label">Unanswered Buying Leads</div>
          <div class="kpi-value">{summary['unanswered_buying_intent_count']:,}</div>
          <div class="kpi-sub">Verified high/med intent</div>
        </div>
        <div class="kpi">
          <div class="kpi-label">Est. Missed Orders</div>
          <div class="kpi-value">{summary['est_missed_sales_low']}-{summary['est_missed_sales_high']}</div>
          <div class="kpi-sub">15%-25% conversion model</div>
        </div>
        <div class="kpi emerald">
          <div class="kpi-label">Est. Lost Commission</div>
          <div class="kpi-value">${summary['est_commission_low']:,}-${summary['est_commission_high']:,}</div>
          <div class="kpi-sub">${summary['avg_order_value']:.0f} AOV &middot; {comm_pct}% rate</div>
        </div>
      </div>

      <div class="section">
        <h2>Top 5 Most-Requested Products</h2>
        {items_html}
      </div>

      <div class="section">
        <h2>Highest-Intent Unanswered Comment Samples</h2>
        <table>
          <thead>
            <tr>
              <th style="width: 55%;">Viewer Comment</th>
              <th style="width: 21%;">Requested Product</th>
              <th style="width: 10%;">Signal</th>
              <th style="width: 14%;">Reference</th>
            </tr>
          </thead>
          <tbody>
            {examples_html}
          </tbody>
        </table>
      </div>

      <div class="section" style="margin-bottom: 0;">
        <h2>Recommended Outreach Note</h2>
        <div class="dm-box">{dm_html}</div>
      </div>

      <div class="footer">
        <span>Creator Missed Revenue Audit &middot; Confidential Executive Brief</span>
        <span>Export via Print (Ctrl/Cmd + P) &rarr; Save as PDF</span>
      </div>
    </div>
  </div>
</body>
</html>
"""
