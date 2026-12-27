"""
report.py
---------
Aggregates buying-intent comments, normalizes similar product names,
computes conservative missed-sales & revenue estimates (15%-25%), and generates
a Swiss-editorial 1-page HTML executive dossier, Markdown brief, and outreach DM.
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
    currency: str = "USD",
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

    currency = currency.upper() if currency.upper() in ("USD", "NGN") else "USD"
    currency_symbol = "$" if currency == "USD" else "₦"
    est_gmv_opportunity = int(round(unanswered_buying_count * avg_order_value))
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
        currency_symbol=currency_symbol,
    )

    summary = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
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
        "currency": currency,
        "currency_symbol": currency_symbol,
        "est_gmv_opportunity": est_gmv_opportunity,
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
    currency_symbol: str = "$",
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
            f"from the {window_label} and noticed you keep up closely with viewer product questions. "
            f"If you ever want to automate product-link replies without manual effort, I can share a concise setup."
        )

    return (
        f"Hi @{creator_handle}, I audited {posts_scanned} of your {platform} posts from the {window_label} "
        f"and isolated {unanswered_buying_count} unanswered comments specifically asking where to buy items "
        f"including {top_item_str}.\n\n"
        f"Using a conservative 15% to 25% conversion model, that represents roughly {est_sales_low} to {est_sales_high} "
        f"missed orders (approximately {currency_symbol}{est_gmv_low:,} to {currency_symbol}{est_gmv_high:,} in modeled GMV) "
        f"left uncaptured in your comment section.\n\n"
        f"I compiled a 1-page briefing with the exact comments and direct source links. "
        f"Would you like me to send it across?"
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
            f"item: `{c['item_mentioned']}`) -- [Source Post]({c['post_url']})"
            for c in summary["top_5_examples"]
        )
        if summary["top_5_examples"]
        else "- No unanswered buying-intent comments found."
    )

    return f"""# REVENUE LEAKAGE DOSSIER // @{summary['creator_handle']}
**Platform:** {summary['platform']} | **Audit Window:** {summary['lookback_days']} Days | **Date:** {summary['generated_at']}

## Operational Summary
- **Posts Audited:** {summary['posts_scanned']}
- **Comments Processed:** {summary['total_comments_scanned']} ({summary['answered_comments_filtered']} creator-replied excluded)
- **Unanswered Buying-Intent Leads:** {summary['unanswered_buying_intent_count']}
- **Projected Missed Orders (15%-25%):** {summary['est_missed_sales_low']} - {summary['est_missed_sales_high']}
- **Revenue Opportunity Across All Unanswered Leads:** {summary['currency_symbol']}{summary['est_gmv_opportunity']:,}
- **Modeled Recoverable GMV (15%-25% conversion, {summary['currency_symbol']}{summary['avg_order_value']:.0f} AOV):** {summary['currency_symbol']}{summary['est_gmv_low']:,} - {summary['currency_symbol']}{summary['est_gmv_high']:,}
- **Expected Commission ({summary['commission_rate']*100:.0f}%):** {summary['currency_symbol']}{summary['est_commission_low']:,} - {summary['currency_symbol']}{summary['est_commission_high']:,}

## Top 5 Most-Requested Products
{items_md}

## Highest-Intent Unanswered Comments
{examples_md}

## Recommended Outreach Note
> {summary['cold_dm_pitch'].replace(chr(10), chr(10) + '> ')}
"""


def render_html_report(summary: Dict[str, Any]) -> str:
    """Swiss-editorial & stark technical print-ready 1-page HTML executive dossier."""
    esc = html.escape
    handle = esc(summary["creator_handle"])
    platform = esc(summary["platform"].upper())
    generated_at = esc(summary["generated_at"])

    top_items = summary["top_5_items"]
    max_item_count = max((cnt for _, cnt in top_items), default=1)
    if top_items:
        items_html = "".join(
            f"""
            <div class="item-row">
              <div class="item-meta">
                <span class="item-name">{esc(name)}</span>
                <span class="item-count">{cnt:02d} REQ</span>
              </div>
              <div class="bar-track">
                <div class="bar-fill" style="width: {max(12, int((cnt / max_item_count) * 100))}%;"></div>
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
                <div class="sub">{esc(c['commenter_handle'])} &nbsp;/&nbsp; {esc(str(c['post_date']))} &nbsp;/&nbsp; {int(c['likes'])} LIKES</div>
              </td>
              <td><span class="tag">{esc(c['item_mentioned'].upper())}</span></td>
              <td><span class="conf conf-{esc(c['confidence'])}">{esc(c['confidence'].upper())}</span></td>
              <td><a href="{esc(c['post_url'])}" target="_blank" rel="noopener">OPEN &rarr;</a></td>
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
  <title>DOSSIER // @{handle}</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600&family=Instrument+Serif:ital@0;1&family=Space+Grotesk:wght@400;500;600;700&display=swap" rel="stylesheet">
  <style>
    @page {{
      size: letter portrait;
      margin: 0.35in;
    }}
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      font-family: "Space Grotesk", -apple-system, sans-serif;
      color: #111110;
      background: #E5E3DC;
      line-height: 1.4;
      padding: 20px;
      -webkit-print-color-adjust: exact;
      print-color-adjust: exact;
    }}
    .page {{
      max-width: 840px;
      margin: 0 auto;
      background: #F4F3EF;
      border: 1.5px solid #111110;
    }}
    .topbar {{
      background: #111110;
      color: #F4F3EF;
      padding: 10px 24px;
      display: flex;
      justify-content: space-between;
      font-family: "IBM Plex Mono", monospace;
      font-size: 10px;
      letter-spacing: 0.1em;
      text-transform: uppercase;
    }}
    .hero {{
      padding: 22px 24px 18px;
      border-bottom: 1.5px solid #111110;
      display: flex;
      justify-content: space-between;
      align-items: flex-end;
    }}
    .kicker {{
      font-family: "IBM Plex Mono", monospace;
      font-size: 10px;
      font-weight: 600;
      letter-spacing: 0.12em;
      text-transform: uppercase;
      color: #D9381E;
      margin-bottom: 4px;
    }}
    h1 {{
      font-family: "Instrument Serif", Georgia, serif;
      font-size: 36px;
      font-weight: 400;
      line-height: 1;
      color: #111110;
    }}
    .meta-right {{
      text-align: right;
      font-family: "IBM Plex Mono", monospace;
      font-size: 10.5px;
      color: #4A4A46;
      line-height: 1.65;
    }}
    .kpi-grid {{
      display: grid;
      grid-template-columns: repeat(4, 1fr);
      border-bottom: 1.5px solid #111110;
    }}
    .kpi {{
      padding: 14px 18px;
      border-right: 1px solid #111110;
      background: #F4F3EF;
    }}
    .kpi:last-child {{ border-right: none; }}
    .kpi.dark {{
      background: #111110;
      color: #F4F3EF;
    }}
    .kpi-label {{
      font-family: "IBM Plex Mono", monospace;
      font-size: 9.5px;
      text-transform: uppercase;
      letter-spacing: 0.09em;
      color: #5C5A54;
    }}
    .kpi.dark .kpi-label {{ color: #A6A49C; }}
    .kpi-val {{
      font-family: "Space Grotesk", sans-serif;
      font-size: 24px;
      font-weight: 700;
      letter-spacing: -0.02em;
      margin-top: 4px;
      font-variant-numeric: tabular-nums;
    }}
    .kpi.alert .kpi-val {{ color: #D9381E; }}
    .kpi.dark .kpi-val {{ color: #F4F3EF; }}
    .kpi-sub {{
      font-family: "IBM Plex Mono", monospace;
      font-size: 9.5px;
      color: #6B6962;
      margin-top: 3px;
    }}
    .kpi.dark .kpi-sub {{ color: #A6A49C; }}
    .content {{
      padding: 18px 24px 20px;
    }}
    .section {{ margin-bottom: 18px; }}
    h2 {{
      font-family: "IBM Plex Mono", monospace;
      font-size: 10.5px;
      font-weight: 600;
      text-transform: uppercase;
      letter-spacing: 0.12em;
      color: #111110;
      border-bottom: 1px solid #111110;
      padding-bottom: 4px;
      margin-bottom: 10px;
    }}
    .item-row {{ margin-bottom: 7px; }}
    .item-meta {{
      display: flex;
      justify-content: space-between;
      font-size: 12px;
      margin-bottom: 3px;
    }}
    .item-name {{ font-weight: 600; }}
    .item-count {{ font-family: "IBM Plex Mono", monospace; font-size: 11px; color: #5C5A54; }}
    .bar-track {{
      width: 100%;
      height: 6px;
      background: #DEDCD4;
    }}
    .bar-fill {{
      height: 100%;
      background: #111110;
    }}
    table {{
      width: 100%;
      border-collapse: collapse;
      font-size: 11.5px;
    }}
    th {{
      text-align: left;
      font-family: "IBM Plex Mono", monospace;
      font-size: 9.5px;
      text-transform: uppercase;
      letter-spacing: 0.08em;
      color: #5C5A54;
      border-bottom: 1px solid #111110;
      padding: 5px 6px;
    }}
    td {{
      padding: 7px 6px;
      border-bottom: 1px solid #D6D4CC;
      vertical-align: top;
    }}
    .quote {{ font-weight: 500; color: #111110; margin-bottom: 2px; }}
    .sub {{ font-family: "IBM Plex Mono", monospace; font-size: 9.5px; color: #6B6962; }}
    .tag {{
      display: inline-block;
      font-family: "IBM Plex Mono", monospace;
      border: 1px solid #111110;
      padding: 1px 6px;
      font-size: 9.5px;
      font-weight: 600;
      white-space: nowrap;
    }}
    .conf {{
      display: inline-block;
      font-family: "IBM Plex Mono", monospace;
      padding: 2px 5px;
      font-size: 9px;
      font-weight: 600;
    }}
    .conf-high {{ background: #111110; color: #F4F3EF; }}
    .conf-medium {{ background: #DEDCD4; color: #111110; }}
    a {{
      font-family: "IBM Plex Mono", monospace;
      font-size: 10px;
      font-weight: 600;
      color: #D9381E;
      text-decoration: none;
      white-space: nowrap;
    }}
    .dm-box {{
      background: #FFFFFF;
      border: 1px solid #111110;
      border-left: 4px solid #D9381E;
      padding: 11px 14px;
      font-size: 11.5px;
      color: #111110;
    }}
    .footer {{
      padding: 9px 24px;
      border-top: 1px solid #111110;
      display: flex;
      justify-content: space-between;
      font-family: "IBM Plex Mono", monospace;
      font-size: 9.5px;
      color: #5C5A54;
      background: #ECEAE3;
    }}
    .muted {{ font-size: 11.5px; color: #5C5A54; }}
    @media print {{
      body {{ background: #FFFFFF; padding: 0; }}
      .page {{ max-width: 100%; border-width: 1px; }}
    }}
  </style>
</head>
<body>
  <div class="page">
    <div class="topbar">
      <span>CREATOR COMMERCE OPERATIONS // AUDIT BRIEF</span>
      <span>PLATFORM: {platform} &nbsp;|&nbsp; ISSUED: {generated_at}</span>
    </div>

    <div class="hero">
      <div>
        <div class="kicker">CONFIDENTIAL REVENUE LEAKAGE DOSSIER</div>
        <h1>@{handle}</h1>
      </div>
      <div class="meta-right">
        <div>WINDOW: LAST {summary['lookback_days']} DAYS</div>
        <div>SAMPLE: {summary['posts_scanned']} POSTS / {summary['total_comments_scanned']} COMMENTS</div>
        <div>MODEL: 15%-25% CONSERVATIVE CONVERSION</div>
      </div>
    </div>

    <div class="kpi-grid">
      <div class="kpi">
        <div class="kpi-label">01 / Audited</div>
        <div class="kpi-val">{summary['total_comments_scanned']:,}</div>
        <div class="kpi-sub">{summary['answered_comments_filtered']:,} answered filtered</div>
      </div>
      <div class="kpi alert">
        <div class="kpi-label">02 / Unanswered Leads</div>
        <div class="kpi-val">{summary['unanswered_buying_intent_count']:,}</div>
        <div class="kpi-sub">High + Med buying intent</div>
      </div>
      <div class="kpi">
        <div class="kpi-label">03 / Missed Orders</div>
        <div class="kpi-val">{summary['est_missed_sales_low']}-{summary['est_missed_sales_high']}</div>
        <div class="kpi-sub">{summary['currency_symbol']}{summary['est_gmv_opportunity']:,} total lead opportunity</div>
        <div class="kpi-sub">{summary['currency_symbol']}{summary['est_gmv_low']:,}-{summary['currency_symbol']}{summary['est_gmv_high']:,} modeled GMV</div>
      </div>
      <div class="kpi dark">
        <div class="kpi-label">04 / Lost Commission</div>
        <div class="kpi-val">{summary['currency_symbol']}{summary['est_commission_low']:,}-{summary['currency_symbol']}{summary['est_commission_high']:,}</div>
        <div class="kpi-sub">{summary['currency_symbol']}{summary['avg_order_value']:.0f} AOV / {comm_pct}% rate</div>
      </div>
    </div>

    <div class="content">
      <div class="section">
        <h2>01 // Top 5 Most-Requested Products</h2>
        {items_html}
      </div>

      <div class="section">
        <h2>02 // Verified High-Intent Unanswered Samples</h2>
        <table>
          <thead>
            <tr>
              <th style="width: 55%;">Viewer Inquiry</th>
              <th style="width: 22%;">Product</th>
              <th style="width: 11%;">Signal</th>
              <th style="width: 12%;">Source</th>
            </tr>
          </thead>
          <tbody>
            {examples_html}
          </tbody>
        </table>
      </div>

      <div class="section" style="margin-bottom: 0;">
        <h2>03 // Recommended Executive Outreach</h2>
        <div class="dm-box">{dm_html}</div>
      </div>
    </div>

    <div class="footer">
      <span>GENERATED BY CREATOR OPS COMMAND CENTER</span>
      <span>PRINT (CTRL/CMD + P) -> SAVE AS PDF</span>
    </div>
  </div>
</body>
</html>
"""
