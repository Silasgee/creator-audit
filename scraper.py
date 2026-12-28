"""
scraper.py
----------
Scrapes public Instagram or TikTok posts and comments via Bright Data,
detects whether the creator already replied, and provides a realistic
30-comment Mock/Demo dataset for zero-credit local testing.
"""

from __future__ import annotations

import re
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple

import requests

BRIGHTDATA_BASE_URL = "https://api.brightdata.com/datasets/v3"
IG_POSTS_DATASET = "gd_lk5ns7kz21pck8jpis"
IG_COMMENTS_DATASET = "gd_ltppn085pokosxh13"
TT_POSTS_DATASET = "gd_lu702nij2f790tmv9h"
TT_COMMENTS_DATASET = "gd_lkf2st302ap89utw5k"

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
    brightdata_api_key: str = "",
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

    if not brightdata_api_key:
        raise ScraperError(
            "Missing Bright Data API key. Add BRIGHTDATA_API_KEY to Streamlit Secrets or the server environment, or enable Sample Mode."
        )
    if not normalize_handle(handle):
        raise ScraperError("Please enter a valid creator username/handle.")

    platform_key = platform.lower().strip()
    if platform_key == "instagram":
        posts_scanned, all_comments = _scrape_brightdata_instagram(
            api_key=brightdata_api_key,
            creator_handle=clean_handle,
            lookback_days=lookback_days,
            max_posts=max_posts,
            max_comments_per_post=max_comments_per_post,
            progress_cb=progress_cb,
        )
    elif platform_key == "tiktok":
        posts_scanned, all_comments = _scrape_brightdata_tiktok(
            api_key=brightdata_api_key,
            creator_handle=clean_handle,
            lookback_days=lookback_days,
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
        f"Bright Data collected {len(all_comments)} comments across {posts_scanned} posts "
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


def _brightdata_headers(api_key: str) -> Dict[str, str]:
    return {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }


def _run_brightdata_job(
    api_key: str,
    dataset_id: str,
    inputs: List[Dict[str, Any]],
    progress_cb: ProgressCallback,
    progress_start: float,
    progress_end: float,
    stage_label: str,
    discover_by: str = "",
    limit_per_input: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """Trigger a Bright Data collection, poll its snapshot, and download JSON records."""
    params: Dict[str, Any] = {
        "dataset_id": dataset_id,
        "notify": "false",
        "include_errors": "true",
    }
    if discover_by:
        params.update({"type": "discover_new", "discover_by": discover_by})

    body: Dict[str, Any] = {"input": inputs}
    if limit_per_input is not None:
        body["limit_per_input"] = int(limit_per_input)

    try:
        response = requests.post(
            f"{BRIGHTDATA_BASE_URL}/trigger",
            params=params,
            headers=_brightdata_headers(api_key),
            json=body,
            timeout=60,
        )
        if response.status_code in (401, 403):
            raise ScraperError("Bright Data rejected the API key or its permissions. Check BRIGHTDATA_API_KEY in Streamlit Secrets.")
        if response.status_code == 429:
            raise ScraperError("Bright Data rate limit reached. Wait before starting another collection.")
        response.raise_for_status()
        payload = response.json()
        snapshot_id = payload.get("snapshot_id")
        if not snapshot_id:
            raise ScraperError(f"Bright Data did not return a snapshot ID: {payload}")
    except ScraperError:
        raise
    except requests.RequestException as exc:
        detail = getattr(getattr(exc, "response", None), "text", "") or str(exc)
        raise ScraperError(f"Bright Data request failed: {detail[:700]}") from exc
    except ValueError as exc:
        raise ScraperError("Bright Data returned an unreadable response when starting the collection.") from exc

    for attempt in range(50):
        try:
            status_response = requests.get(
                f"{BRIGHTDATA_BASE_URL}/progress/{snapshot_id}",
                headers=_brightdata_headers(api_key),
                timeout=30,
            )
            status_response.raise_for_status()
            status_payload = status_response.json()
        except (requests.RequestException, ValueError) as exc:
            raise ScraperError(f"Could not check Bright Data collection progress: {exc}") from exc

        status = str(status_payload.get("status", "")).lower()
        pct = min(progress_end, progress_start + (progress_end - progress_start) * ((attempt + 1) / 50))
        _emit(progress_cb, pct, f"{stage_label}: {status or 'processing'} ({attempt + 1}/50 checks)...")
        if status == "ready":
            break
        if status in {"failed", "canceled", "cancelled"}:
            message = status_payload.get("error_message") or status_payload.get("error") or "No error details provided."
            raise ScraperError(f"Bright Data collection {status}: {message}")
        time.sleep(2)
    else:
        raise ScraperError(f"Bright Data collection timed out. Snapshot {snapshot_id} may still finish in your Bright Data dashboard.")

    try:
        result_response = requests.get(
            f"{BRIGHTDATA_BASE_URL}/snapshot/{snapshot_id}",
            params={"format": "json"},
            headers=_brightdata_headers(api_key),
            timeout=90,
        )
        result_response.raise_for_status()
        data = result_response.json()
    except (requests.RequestException, ValueError) as exc:
        raise ScraperError(f"Could not download Bright Data results: {exc}") from exc

    if isinstance(data, dict):
        data = data.get("data") or data.get("results") or []
    if not isinstance(data, list):
        raise ScraperError("Bright Data returned an unexpected result format.")
    return [row for row in data if isinstance(row, dict) and not row.get("error")]


def _username_from_url(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    match = re.search(r"(?:instagram\.com|tiktok\.com)/@?([^/?#]+)", value, re.IGNORECASE)
    return normalize_handle(match.group(1)) if match else ""


def _nested_reply_authors(replies: Any) -> set:
    authors = set()
    if not isinstance(replies, list):
        return authors
    for reply in replies:
        if not isinstance(reply, dict):
            continue
        author = (
            _username_from_url(reply.get("comment_user_url") or reply.get("user_url") or reply.get("url"))
            or normalize_handle(
                reply.get("comment_user")
                or reply.get("username")
                or reply.get("user_name")
                or reply.get("ownerUsername")
                or (reply.get("user") or {}).get("username", "")
            )
        )
        if author:
            authors.add(author)
    return authors


def _scrape_brightdata_instagram(
    api_key: str,
    creator_handle: str,
    lookback_days: int,
    max_posts: int,
    max_comments_per_post: int,
    progress_cb: ProgressCallback = None,
) -> Tuple[int, List[Dict[str, Any]]]:
    cutoff_dt = datetime.now(timezone.utc) - timedelta(days=lookback_days)
    profile_url = f"https://www.instagram.com/{creator_handle}/"
    _emit(progress_cb, 0.05, f"Bright Data: discovering up to {max_posts} Instagram posts for @{creator_handle}...")

    raw_posts = _run_brightdata_job(
        api_key=api_key,
        dataset_id=IG_POSTS_DATASET,
        inputs=[{
            "url": profile_url,
            "num_of_posts": int(max_posts),
            "start_date": cutoff_dt.strftime("%m-%d-%Y"),
            "end_date": datetime.now(timezone.utc).strftime("%m-%d-%Y"),
        }],
        progress_cb=progress_cb,
        progress_start=0.08,
        progress_end=0.38,
        stage_label="Discovering Instagram posts",
        discover_by="url",
        limit_per_input=max_posts,
    )

    post_rows: List[Tuple[str, str, str]] = []
    for row in raw_posts:
        url = row.get("url") or row.get("post_url")
        if not url:
            shortcode = row.get("shortcode") or row.get("shortCode")
            if shortcode:
                url = f"https://www.instagram.com/p/{shortcode}/"
        if not url:
            continue
        post_dt = _parse_iso_datetime(row.get("date_posted") or row.get("timestamp") or row.get("taken_at"))
        if post_dt and post_dt < cutoff_dt:
            continue
        post_rows.append((str(url).rstrip("/") + "/", post_dt.strftime("%Y-%m-%d") if post_dt else "Unknown", str(row.get("caption") or row.get("description") or row.get("text") or "")[:1200]))
        if len(post_rows) >= max_posts:
            break

    if not post_rows:
        return 0, []

    _emit(progress_cb, 0.42, f"Found {len(post_rows)} posts. Collecting public comments and replies...")
    raw_comments = _run_brightdata_job(
        api_key=api_key,
        dataset_id=IG_COMMENTS_DATASET,
        inputs=[{"url": url} for url, _, _ in post_rows],
        progress_cb=progress_cb,
        progress_start=0.44,
        progress_end=0.86,
        stage_label="Collecting Instagram comments",
        limit_per_input=max_comments_per_post,
    )
    post_dates = {url.rstrip("/"): date for url, date, _ in post_rows}
    post_captions = {url.rstrip("/"): caption for url, _, caption in post_rows}
    normalized: List[Dict[str, Any]] = []
    seen_ids = set()

    for idx, row in enumerate(raw_comments):
        text = str(row.get("comment") or row.get("text") or "").strip()
        if not text:
            continue
        comment_id = str(row.get("comment_id") or row.get("id") or f"bd_ig_{idx}")
        if comment_id in seen_ids:
            continue
        seen_ids.add(comment_id)
        commenter = (
            _username_from_url(row.get("comment_user_url"))
            or normalize_handle(row.get("comment_user") or row.get("username") or "")
        )
        post_url = str(row.get("post_url") or row.get("url") or "").rstrip("/")
        post_date = post_dates.get(post_url, "")
        comment_dt = _parse_iso_datetime(row.get("comment_date") or row.get("timestamp"))
        if not post_date:
            post_date = comment_dt.strftime("%Y-%m-%d") if comment_dt else "Unknown"
        creator_replied = commenter == creator_handle or creator_handle in _nested_reply_authors(row.get("replies"))
        normalized.append({
            "comment_id": comment_id,
            "post_url": post_url + "/" if post_url else "",
            "post_date": post_date or "Unknown",
            "post_caption": post_captions.get(post_url.rstrip("/"), ""),
            "commenter_handle": f"@{commenter}" if commenter else "@unknown",
            "comment_text": text,
            "likes": int(row.get("likes_number") or row.get("likes") or 0),
            "creator_replied": bool(creator_replied),
        })
    return len(post_rows), normalized


def _scrape_brightdata_tiktok(
    api_key: str,
    creator_handle: str,
    lookback_days: int,
    max_posts: int,
    max_comments_per_post: int,
    progress_cb: ProgressCallback = None,
) -> Tuple[int, List[Dict[str, Any]]]:
    cutoff_dt = datetime.now(timezone.utc) - timedelta(days=lookback_days)
    profile_url = f"https://www.tiktok.com/@{creator_handle}"
    _emit(progress_cb, 0.05, f"Bright Data: discovering up to {max_posts} TikTok videos for @{creator_handle}...")
    raw_posts = _run_brightdata_job(
        api_key=api_key,
        dataset_id=TT_POSTS_DATASET,
        inputs=[{"url": profile_url, "num_of_posts": int(max_posts)}],
        progress_cb=progress_cb,
        progress_start=0.08,
        progress_end=0.38,
        stage_label="Discovering TikTok posts",
        discover_by="profile_url",
        limit_per_input=max_posts,
    )
    post_rows: List[Tuple[str, str, str]] = []
    for row in raw_posts:
        url = row.get("url") or row.get("post_url")
        if not url and (row.get("video_id") or row.get("id")):
            video_id = row.get("video_id") or row.get("id")
            url = f"https://www.tiktok.com/@{creator_handle}/video/{video_id}"
        if not url:
            continue
        post_dt = _parse_iso_datetime(row.get("date_posted") or row.get("create_time") or row.get("createTime"))
        if post_dt and post_dt < cutoff_dt:
            continue
        post_rows.append((str(url), post_dt.strftime("%Y-%m-%d") if post_dt else "Unknown", str(row.get("caption") or row.get("desc") or row.get("description") or row.get("text") or "")[:1200]))
        if len(post_rows) >= max_posts:
            break
    if not post_rows:
        return 0, []

    _emit(progress_cb, 0.42, f"Found {len(post_rows)} TikTok videos. Collecting public comments...")
    raw_comments = _run_brightdata_job(
        api_key=api_key,
        dataset_id=TT_COMMENTS_DATASET,
        inputs=[{"url": url} for url, _, _ in post_rows],
        progress_cb=progress_cb,
        progress_start=0.44,
        progress_end=0.86,
        stage_label="Collecting TikTok comments",
        limit_per_input=max_comments_per_post,
    )
    post_dates = {url: date for url, date, _ in post_rows}
    post_captions = {url: caption for url, _, caption in post_rows}
    normalized: List[Dict[str, Any]] = []
    seen_ids = set()
    for idx, row in enumerate(raw_comments):
        text = str(row.get("comment") or row.get("text") or "").strip()
        if not text:
            continue
        comment_id = str(row.get("comment_id") or row.get("cid") or row.get("id") or f"bd_tt_{idx}")
        if comment_id in seen_ids:
            continue
        seen_ids.add(comment_id)
        commenter = normalize_handle(
            row.get("comment_user")
            or row.get("username")
            or row.get("user_name")
            or row.get("unique_id")
            or (row.get("user") or {}).get("unique_id", "")
        )
        post_url = str(row.get("post_url") or row.get("url") or "")
        post_date = post_dates.get(post_url, "")
        comment_dt = _parse_iso_datetime(row.get("comment_date") or row.get("create_time") or row.get("timestamp"))
        if not post_date:
            post_date = comment_dt.strftime("%Y-%m-%d") if comment_dt else "Unknown"
        creator_replied = commenter == creator_handle or creator_handle in _nested_reply_authors(row.get("replies"))
        normalized.append({
            "comment_id": comment_id,
            "post_url": post_url,
            "post_date": post_date or "Unknown",
            "post_caption": post_captions.get(post_url, ""),
            "commenter_handle": f"@{commenter}" if commenter else "@unknown",
            "comment_text": text,
            "likes": int(row.get("likes_number") or row.get("digg_count") or row.get("likes") or 0),
            "creator_replied": bool(creator_replied),
        })
    return len(post_rows), normalized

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
