"""
scraper.py
----------
Scrapes public Instagram or TikTok posts and comments via Apify,
detects whether the creator already replied, and provides a realistic
30-comment Mock/Demo dataset for zero-credit local testing.
"""

from __future__ import annotations

import re
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple

from apify_client import ApifyClient
from apify_client.errors import ApifyApiError

IG_POST_ACTOR = "apify/instagram-post-scraper"
IG_COMMENT_ACTOR = "apify/instagram-comment-scraper"
TT_POST_ACTOR = "clockworks/tiktok-scraper"
TT_COMMENT_ACTOR = "clockworks/tiktok-comments-scraper"

ProgressCallback = Optional[Callable[[float, str], None]]


class ScraperError(Exception):
    """Raised when scraping fails or returns unusable responses."""


def normalize_handle(raw_handle: str) -> str:
    """Normalize '@username', 'username', or a profile URL into a clean lowercase handle."""
    cleaned = (raw_handle or "").strip()
    if not cleaned:
        return ""
    url_match = re.search(r"(?:instagram\.com|tiktok\.com)/@?([^/?#]+)", cleaned, re.IGNORECASE)
    if url_match:
        cleaned = url_match.group(1)
    return cleaned.lstrip("@").strip().lower()


def _parse_iso_datetime(value: Any) -> Optional[datetime]:
    """Safely parse ISO timestamps or Unix epoch seconds into UTC datetime."""
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        try:
            ts = value / 1000.0 if value > 1e11 else float(value)
            return datetime.fromtimestamp(ts, tz=timezone.utc)
        except (ValueError, OSError):
            return None
    if isinstance(value, str):
        text = value.strip()
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        try:
            dt = datetime.fromisoformat(text)
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except ValueError:
            return None
    return None


def _emit(cb: ProgressCallback, pct: float, msg: str) -> None:
    if cb:
        cb(max(0.0, min(1.0, pct)), msg)


def scrape_creator_comments(
    platform: str,
    handle: str,
    lookback_days: int = 180,
    max_posts: int = 25,
    max_comments_per_post: int = 100,
    apify_token: str = "",
    mock_mode: bool = False,
    progress_cb: ProgressCallback = None,
) -> Dict[str, Any]:
    clean_handle = normalize_handle(handle) or "claire.living"

    if mock_mode:
        return _run_mock_scrape(
            platform=platform,
            creator_handle=clean_handle,
            lookback_days=lookback_days,
            max_posts=max_posts,
            progress_cb=progress_cb,
        )

    if not apify_token:
        raise ScraperError(
            "Missing Apify API token. Add APIFY_API_TOKEN to your .env file, "
            "enter it in the sidebar, or enable Mock / Demo Mode."
        )

    if not normalize_handle(handle):
        raise ScraperError("Please enter a valid creator username/handle.")

    client = ApifyClient(apify_token)
    cutoff_dt = datetime.now(timezone.utc) - timedelta(days=lookback_days)

    if platform.lower() == "instagram":
        posts_scanned, all_comments = _scrape_instagram(
            client=client,
            creator_handle=clean_handle,
            cutoff_dt=cutoff_dt,
            lookback_days=lookback_days,
            max_posts=max_posts,
            max_comments_per_post=max_comments_per_post,
            progress_cb=progress_cb,
        )
    elif platform.lower() == "tiktok":
        posts_scanned, all_comments = _scrape_tiktok(
            client=client,
            creator_handle=clean_handle,
            cutoff_dt=cutoff_dt,
            max_posts=max_posts,
            max_comments_per_post=max_comments_per_post,
            progress_cb=progress_cb,
        )
    else:
        raise ScraperError(f"Unsupported platform: {platform}")

    unanswered_comments = [c for c in all_comments if not c["creator_replied"]]
    answered_filtered = len(all_comments) - len(unanswered_comments)

    _emit(
        progress_cb,
        1.0,
        f"Scraped {len(all_comments)} comments across {posts_scanned} posts "
        f"({answered_filtered} creator-replied comments filtered out).",
    )

    return {
        "creator_handle": clean_handle,
        "platform": platform,
        "posts_scanned": posts_scanned,
        "total_comments_scanned": len(all_comments),
        "answered_comments_filtered": answered_filtered,
        "all_comments": all_comments,
        "unanswered_comments": unanswered_comments,
    }


def _scrape_instagram(
    client: ApifyClient,
    creator_handle: str,
    cutoff_dt: datetime,
    lookback_days: int,
    max_posts: int,
    max_comments_per_post: int,
    progress_cb: ProgressCallback = None,
) -> Tuple[int, List[Dict[str, Any]]]:
    _emit(progress_cb, 0.10, f"Fetching up to {max_posts} Instagram posts for @{creator_handle}...")

    post_input = {
        "username": [creator_handle],
        "resultsLimit": int(max_posts),
        "onlyPostsNewerThan": f"{lookback_days} days",
        "skipPinnedPosts": False,
    }

    try:
        post_run = client.actor(IG_POST_ACTOR).call(run_input=post_input)
        raw_posts = list(client.dataset(post_run["defaultDatasetId"]).iterate_items())
    except ApifyApiError as exc:
        raise ScraperError(f"Apify Instagram post scraper error: {exc}") from exc
    except Exception as exc:
        raise ScraperError(f"Failed to fetch Instagram posts: {exc}") from exc

    post_date_map: Dict[str, str] = {}
    post_urls: List[str] = []

    for item in raw_posts:
        if item.get("error"):
            continue
        post_dt = _parse_iso_datetime(item.get("timestamp"))
        if post_dt and post_dt < cutoff_dt:
            continue

        url = item.get("url")
        if not url and item.get("shortCode"):
            url = f"https://www.instagram.com/p/{item['shortCode']}/"
        if not url:
            continue

        normalized_url = url.rstrip("/") + "/"
        if normalized_url not in post_date_map:
            post_urls.append(normalized_url)
            post_date_map[normalized_url] = (
                post_dt.strftime("%Y-%m-%d") if post_dt else "Unknown"
            )

        if len(post_urls) >= max_posts:
            break

    if not post_urls:
        return 0, []

    _emit(
        progress_cb,
        0.45,
        f"Found {len(post_urls)} recent posts. Scraping comments and nested replies...",
    )

    comment_input = {
        "directUrls": post_urls,
        "resultsLimit": int(max_comments_per_post),
        "includeNestedComments": True,
    }

    try:
        comment_run = client.actor(IG_COMMENT_ACTOR).call(run_input=comment_input)
        raw_comments = list(client.dataset(comment_run["defaultDatasetId"]).iterate_items())
    except ApifyApiError as exc:
        raise ScraperError(f"Apify Instagram comment scraper error: {exc}") from exc
    except Exception as exc:
        raise ScraperError(f"Failed to fetch Instagram comments: {exc}") from exc

    _emit(progress_cb, 0.85, "Processing Instagram comment threads & creator replies...")

    replied_parent_ids = set()
    for row in raw_comments:
        if row.get("error"):
            continue
        author = normalize_handle(
            row.get("ownerUsername") or (row.get("owner") or {}).get("username", "")
        )
        parent_id = row.get("parentCommentId") or row.get("repliesToId") or row.get("repliedToCommentId")
        if parent_id and author == creator_handle:
            replied_parent_ids.add(str(parent_id))

    normalized_comments: List[Dict[str, Any]] = []
    seen_ids = set()

    for idx, row in enumerate(raw_comments):
        if row.get("error"):
            continue

        parent_id = row.get("parentCommentId") or row.get("repliesToId") or row.get("repliedToCommentId")
        if parent_id:
            continue

        text = (row.get("text") or "").strip()
        if not text:
            continue

        comment_id = str(row.get("id") or f"ig_{idx}")
        if comment_id in seen_ids:
            continue
        seen_ids.add(comment_id)

        commenter = normalize_handle(
            row.get("ownerUsername") or (row.get("owner") or {}).get("username", "")
        )
        raw_post_url = (row.get("postUrl") or row.get("inputUrl") or "").rstrip("/") + "/"
        post_date = post_date_map.get(raw_post_url)
        if not post_date:
            c_dt = _parse_iso_datetime(row.get("timestamp"))
            post_date = c_dt.strftime("%Y-%m-%d") if c_dt else "Unknown"

        nested_replies = row.get("replies") or []
        creator_in_nested = any(
            normalize_handle(r.get("ownerUsername") or (r.get("owner") or {}).get("username", ""))
            == creator_handle
            for r in nested_replies
            if isinstance(r, dict)
        )

        creator_replied = (
            commenter == creator_handle
            or creator_in_nested
            or comment_id in replied_parent_ids
        )

        normalized_comments.append(
            {
                "comment_id": comment_id,
                "post_url": raw_post_url if raw_post_url != "/" else "",
                "post_date": post_date,
                "commenter_handle": f"@{commenter}" if commenter else "@unknown",
                "comment_text": text,
                "likes": int(row.get("likesCount") or row.get("likes") or 0),
                "creator_replied": bool(creator_replied),
            }
        )

    return len(post_urls), normalized_comments


def _scrape_tiktok(
    client: ApifyClient,
    creator_handle: str,
    cutoff_dt: datetime,
    max_posts: int,
    max_comments_per_post: int,
    progress_cb: ProgressCallback = None,
) -> Tuple[int, List[Dict[str, Any]]]:
    _emit(progress_cb, 0.10, f"Fetching up to {max_posts} TikTok videos for @{creator_handle}...")

    post_input = {
        "profiles": [creator_handle],
        "resultsPerPage": int(max_posts),
        "oldestPostDateUnified": cutoff_dt.strftime("%Y-%m-%d"),
        "shouldDownloadVideos": False,
        "shouldDownloadCovers": False,
    }

    try:
        post_run = client.actor(TT_POST_ACTOR).call(run_input=post_input)
        raw_posts = list(client.dataset(post_run["defaultDatasetId"]).iterate_items())
    except ApifyApiError as exc:
        raise ScraperError(f"Apify TikTok post scraper error: {exc}") from exc
    except Exception as exc:
        raise ScraperError(f"Failed to fetch TikTok videos: {exc}") from exc

    post_date_map: Dict[str, str] = {}
    post_urls: List[str] = []

    for item in raw_posts:
        if item.get("error"):
            continue
        post_dt = _parse_iso_datetime(item.get("createTimeISO") or item.get("createTime"))
        if post_dt and post_dt < cutoff_dt:
            continue

        url = item.get("webVideoUrl") or item.get("url")
        if not url and item.get("id"):
            url = f"https://www.tiktok.com/@{creator_handle}/video/{item['id']}"
        if not url:
            continue

        if url not in post_date_map:
            post_urls.append(url)
            post_date_map[url] = post_dt.strftime("%Y-%m-%d") if post_dt else "Unknown"

        if len(post_urls) >= max_posts:
            break

    if not post_urls:
        return 0, []

    _emit(
        progress_cb,
        0.45,
        f"Found {len(post_urls)} recent TikTok videos. Scraping comments and replies...",
    )

    comment_input = {
        "postURLs": post_urls,
        "commentsPerPost": int(max_comments_per_post),
        "maxRepliesPerComment": 10,
    }

    try:
        comment_run = client.actor(TT_COMMENT_ACTOR).call(run_input=comment_input)
        raw_comments = list(client.dataset(comment_run["defaultDatasetId"]).iterate_items())
    except ApifyApiError as exc:
        raise ScraperError(f"Apify TikTok comment scraper error: {exc}") from exc
    except Exception as exc:
        raise ScraperError(f"Failed to fetch TikTok comments: {exc}") from exc

    _emit(progress_cb, 0.85, "Processing TikTok comment threads & creator replies...")

    replied_parent_ids = set()
    for row in raw_comments:
        if row.get("error"):
            continue
        author = normalize_handle(row.get("uniqueId") or (row.get("user") or {}).get("uniqueId", ""))
        parent_id = row.get("repliesToId") or row.get("replyId")
        if parent_id and str(parent_id) != "0" and author == creator_handle:
            replied_parent_ids.add(str(parent_id))

    normalized_comments: List[Dict[str, Any]] = []
    seen_ids = set()

    for idx, row in enumerate(raw_comments):
        if row.get("error"):
            continue

        parent_id = row.get("repliesToId") or row.get("replyId")
        if parent_id and str(parent_id) != "0":
            continue

        text = (row.get("text") or "").strip()
        if not text:
            continue

        comment_id = str(row.get("cid") or row.get("id") or f"tt_{idx}")
        if comment_id in seen_ids:
            continue
        seen_ids.add(comment_id)

        commenter = normalize_handle(
            row.get("uniqueId") or (row.get("user") or {}).get("uniqueId", "")
        )
        video_url = row.get("videoWebUrl") or row.get("submittedVideoUrl") or ""
        post_date = post_date_map.get(video_url)
        if not post_date:
            c_dt = _parse_iso_datetime(row.get("createTimeISO") or row.get("createTime"))
            post_date = c_dt.strftime("%Y-%m-%d") if c_dt else "Unknown"

        nested_replies = row.get("replies") or []
        creator_in_nested = any(
            normalize_handle(r.get("uniqueId") or (r.get("user") or {}).get("uniqueId", ""))
            == creator_handle
            for r in nested_replies
            if isinstance(r, dict)
        )

        creator_replied = (
            commenter == creator_handle
            or creator_in_nested
            or comment_id in replied_parent_ids
        )

        normalized_comments.append(
            {
                "comment_id": comment_id,
                "post_url": video_url,
                "post_date": post_date,
                "commenter_handle": f"@{commenter}" if commenter else "@unknown",
                "comment_text": text,
                "likes": int(row.get("diggCount") or row.get("likes") or 0),
                "creator_replied": bool(creator_replied),
            }
        )

    return len(post_urls), normalized_comments


def _run_mock_scrape(
    platform: str,
    creator_handle: str,
    lookback_days: int,
    max_posts: int,
    progress_cb: ProgressCallback = None,
) -> Dict[str, Any]:
    _emit(progress_cb, 0.25, f"[Mock Mode] Loading sample {platform} posts for @{creator_handle}...")
    time.sleep(0.35)

    base_url = (
        "https://www.instagram.com/p"
        if platform.lower() == "instagram"
        else f"https://www.tiktok.com/@{creator_handle}/video"
    )
    today = datetime.now(timezone.utc)

    def _post_url(slug: str) -> str:
        return f"{base_url}/{slug}/"

    def _days_ago(days: int) -> str:
        capped = min(days, max(1, lookback_days - 1))
        return (today - timedelta(days=capped)).strftime("%Y-%m-%d")

    sample_posts = [
        ("C9xLivingRoom01", _days_ago(8)),
        ("C9xMorningMatcha2", _days_ago(19)),
        ("C9xAutumnFit03", _days_ago(34)),
        ("C9xDeskSetup04", _days_ago(52)),
        ("C9xKitchenTour05", _days_ago(77)),
        ("C9xDateNight06", _days_ago(103)),
        ("C9xBedroomGlow07", _days_ago(131)),
        ("C9xTravelBag08", _days_ago(158)),
    ]

    raw_samples = [
        ("m01", 0, "@hannah.decor", "OMG where is that beige linen sofa from?! Need it for my apartment 😭", 48, False),
        ("m02", 0, "@sophia_k", "ID on the pleated ceramic table lamp please!!", 31, False),
        ("m03", 0, "@lucas.home", "Can you drop the link for the cream linen couch?", 22, False),
        ("m04", 0, "@maya.vibes", "Your apartment looks so cozy and peaceful ✨", 14, False),
        ("m05", 0, "@jess_interiors", "Where did you get that travertine coffee table? Already answered?", 19, True),
        ("m06", 1, "@chloe_drinks", "Link pls for the bamboo matcha whisk set!!", 54, False),
        ("m07", 1, "@emily.roasts", "Wait what brand is that ceramic matcha bowl?? I need to order one", 29, False),
        ("m08", 1, "@nina.daily", "Where is the ribbed glass iced coffee mug from?", 18, False),
        ("m09", 1, "@olivia_m", "Need that mug!! Drop the store name pls", 12, False),
        ("m10", 1, f"@{creator_handle}", "Good morning everyone! Hope you have the best Sunday 🍵", 95, True),
        ("m11", 2, "@zoe.styles", "ID on the oversized wool trench coat?? Obsessed", 63, False),
        ("m12", 2, "@amanda_fitz", "Where are the chunky gold hoops from? Link please!", 41, False),
        ("m13", 2, "@rachel.nyc", "Pls tell me the brand of that camel trench coat 🙏", 27, False),
        ("m14", 2, "@tara_wears", "Link??", 9, False),
        ("m15", 2, "@kate.b", "You literally never miss with fall outfits 🤎", 16, False),
        ("m16", 3, "@devon.tech", "What brand is the walnut monitor stand on your desk?", 35, False),
        ("m17", 3, "@aria_works", "Where's the mushroom lamp on your desk from?", 24, False),
        ("m18", 3, "@samir.dev", "This setup makes me want to clean my entire office lol", 11, False),
        ("m19", 3, "@priya.ux", "Do you have a link to the ergonomic beige desk chair?", 20, True),
        ("m20", 4, "@lauren.cooks", "Where can I buy those olive oil ceramic dispensers?", 26, False),
        ("m21", 4, "@danielle_eats", "Link for the matcha whisk holder and bowl please!", 17, False),
        ("m22", 4, "@megan.k", "What paint color is on your kitchen cabinets?", 8, False),
        ("m23", 5, "@elena.glow", "Where are those gold hoop earrings from?! Need them for a wedding", 39, False),
        ("m24", 5, "@brianna_s", "Brand on the black satin mini bag please??", 33, False),
        ("m25", 5, "@kylie.m", "Drop the link pls!!", 15, False),
        ("m26", 5, "@vanessa.r", "You are glowing!! Love the hair tutorial too", 21, False),
        ("m27", 5, "@tiffany_j", "What lip gloss shade are you wearing here?", 19, True),
        ("m28", 6, "@grace.spaces", "Where's the ceramic bedside lamp from? So pretty!", 28, False),
        ("m29", 6, "@sienna.l", "Could you share where you bought the waffle duvet cover?", 23, True),
        ("m30", 7, "@madison.trips", "Need that canvas weekender tote bag — where did you get it?!", 44, False),
    ]

    _emit(progress_cb, 0.70, "[Mock Mode] Filtering out creator-replied comments...")
    time.sleep(0.25)

    all_comments: List[Dict[str, Any]] = []
    for cid, post_idx, commenter, text, likes, replied in raw_samples:
        slug, pdate = sample_posts[post_idx]
        all_comments.append(
            {
                "comment_id": cid,
                "post_url": _post_url(slug),
                "post_date": pdate,
                "commenter_handle": commenter,
                "comment_text": text,
                "likes": likes,
                "creator_replied": replied,
            }
        )

    unanswered = [c for c in all_comments if not c["creator_replied"]]
    posts_count = min(len(sample_posts), max_posts)

    _emit(progress_cb, 1.0, f"[Mock Mode] Ready: {len(all_comments)} comments ({len(unanswered)} unanswered).")

    return {
        "creator_handle": creator_handle,
        "platform": platform,
        "posts_scanned": posts_count,
        "total_comments_scanned": len(all_comments),
        "answered_comments_filtered": len(all_comments) - len(unanswered),
        "all_comments": all_comments,
        "unanswered_comments": unanswered,
    }
