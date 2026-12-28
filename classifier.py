"""
classifier.py
-------------
Batched (25 comments per call) AI buying-intent classification using strict
JSON structured outputs via Google Gemini (`google-genai`) or OpenAI (`openai`).
"""

from __future__ import annotations

import json
import re
import time
from typing import Any, Callable, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

BATCH_SIZE = 25
MAX_RETRIES = 4
ProgressCallback = Optional[Callable[[float, str], None]]


class ClassifierError(Exception):
    """Raised when LLM classification cannot complete."""


class CommentIntent(BaseModel):
    comment_id: str = Field(description="Exact comment_id from the input list.")
    is_buying_intent: bool = Field(
        description=(
            "True if the commenter is asking where to buy an item, asking for a link, "
            "brand name, product ID, or expressing direct purchase intent for an item "
            "shown in the post. Otherwise False."
        )
    )
    item_mentioned: str = Field(
        description=(
            "The specific product requested (e.g., 'beige sofa', 'gold hoops', "
            "'matcha whisk'), or 'unspecified' if they only asked for a link/source "
            "without naming the product."
        )
    )
    confidence: Literal["high", "medium", "low"] = Field(
        description="Confidence level of the buying-intent classification."
    )


class BatchIntentResponse(BaseModel):
    results: List[CommentIntent]


SYSTEM_PROMPT = """You are a conservative social-commerce lead qualification analyst. Your job is to identify people who are plausibly trying to purchase a product, not general fans, people discussing launches, or people expressing product preferences.

Classify EACH comment independently. Do not assume that every positive, excited, or product-related comment is a buying lead. A post caption may be provided as context: use it only to resolve what a phrase such as 'these shoes' refers to. Never treat the caption itself as evidence that the commenter wants to buy.

1. is_buying_intent (boolean):
   TRUE only when the comment contains a clear purchase-oriented signal:
   - Asking where to buy/get a product, asking for a shopping link, store, seller, brand, or product ID.
   - Clearly saying they want, need, or intend to purchase/get the item (e.g. "I need this", "I want to order one", "how can I get these?").
   - Asking about price, availability, sizes, or shipping in a way that clearly relates to obtaining the product.
   FALSE for:
   - Restock, release, or product-demand requests (e.g. "bring this back", "please restock", "drop this again"). These are demand signals, but not a direct buying enquiry.
   - Launch announcements, release hype, predictions, or comments that merely say a product is coming soon.
   - Tagging friends, naming a product, saying a product is nice, or posting fire/heart emojis.
   - Ambiguous fragments that do not clearly express a desire or attempt to obtain the product.
   - General compliments, unrelated questions, spam, or random emojis.
   When uncertain, classify FALSE rather than inventing purchase intent.

2. item_mentioned (string):
   - Extract only a product explicitly identifiable from the comment text.
   - Use a concise lowercase product name (e.g. "panda by you sneakers", "dream tracksuit").
   - Do not invent product details or infer a product category from vague wording such as "these", "this", or "it".
   - Use "unspecified" if is_buying_intent is TRUE but the item cannot be identified from the comment alone.
   - Use "none" if is_buying_intent is FALSE.

3. confidence ("high", "medium", or "low"):
   - "high": Explicit shopping question, purchase request, price/availability question, or request for a purchase link.
   - "medium": Clear desire to own/get the product, but no direct shopping question yet.
   - "low": Weak, ambiguous, or uncertain signal. Low-confidence comments must not be treated as qualified buying leads.

Return exactly one result per input comment_id in the requested JSON schema. Be conservative and never inflate the number of buying leads."""


def classify_comments(
    unanswered_comments: List[Dict[str, Any]],
    provider: str = "gemini",
    api_key: str = "",
    model_name: Optional[str] = None,
    mock_fallback: bool = False,
    progress_cb: ProgressCallback = None,
) -> List[Dict[str, Any]]:
    if not unanswered_comments:
        _emit(progress_cb, 1.0, "No unanswered comments to classify.")
        return []

    use_offline_demo = mock_fallback and not api_key.strip()
    if not use_offline_demo and not api_key.strip():
        raise ClassifierError(
            f"Missing API key for {provider}. Add it to Streamlit Secrets or the server environment, or enable Mock / Demo Mode."
        )

    total_batches = (len(unanswered_comments) + BATCH_SIZE - 1) // BATCH_SIZE
    classified_map: Dict[str, CommentIntent] = {}

    for batch_idx in range(total_batches):
        start = batch_idx * BATCH_SIZE
        end = min(start + BATCH_SIZE, len(unanswered_comments))
        batch = unanswered_comments[start:end]

        _emit(
            progress_cb,
            batch_idx / total_batches,
            f"Classifying batch {batch_idx + 1}/{total_batches} "
            f"({len(batch)} comments via {'Demo Classifier' if use_offline_demo else provider.title()})...",
        )

        if use_offline_demo:
            time.sleep(0.35)
            batch_results = _classify_batch_mock(batch)
        elif provider.lower() == "gemini":
            batch_results = _call_with_retries(
                _classify_batch_gemini,
                batch=batch,
                api_key=api_key.strip(),
                model_name=model_name or "gemini-3.5-flash-lite",
            )
        elif provider.lower() == "openai":
            batch_results = _call_with_retries(
                _classify_batch_openai,
                batch=batch,
                api_key=api_key.strip(),
                model_name=model_name or "gpt-4o-mini",
            )
        else:
            raise ClassifierError(f"Unsupported AI provider: {provider}")

        for item in batch_results:
            classified_map[str(item.comment_id)] = item

    flagged: List[Dict[str, Any]] = []
    for comment in unanswered_comments:
        cid = str(comment["comment_id"])
        intent = classified_map.get(cid)
        if not intent:
            continue
        if intent.is_buying_intent and intent.confidence in ("high", "medium"):
            item_clean = (intent.item_mentioned or "unspecified").strip().lower()
            if not item_clean or item_clean in ("none", "n/a", "unknown"):
                item_clean = "unspecified"
            flagged.append(
                {
                    **comment,
                    "is_buying_intent": True,
                    "item_mentioned": item_clean,
                    "confidence": intent.confidence,
                }
            )

    _emit(
        progress_cb,
        1.0,
        f"Classification complete: {len(flagged)} high/medium buying-intent comments found.",
    )
    return flagged


def _build_user_payload(batch: List[Dict[str, Any]]) -> str:
    compact = [
        {"comment_id": str(c["comment_id"]), "comment_text": c["comment_text"], "post_caption": str(c.get("post_caption") or "")[:1200]}
        for c in batch
    ]
    return (
        "Classify the following viewer comments:\n"
        + json.dumps(compact, ensure_ascii=False, indent=2)
    )


def _classify_batch_gemini(
    batch: List[Dict[str, Any]],
    api_key: str,
    model_name: str,
) -> List[CommentIntent]:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=model_name,
        contents=_build_user_payload(batch),
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            response_mime_type="application/json",
            response_schema=BatchIntentResponse,
            temperature=0.0,
        ),
    )

    if response.parsed is not None:
        return response.parsed.results

    raw_text = (response.text or "").strip()
    parsed = BatchIntentResponse.model_validate_json(raw_text)
    return parsed.results


def _classify_batch_openai(
    batch: List[Dict[str, Any]],
    api_key: str,
    model_name: str,
) -> List[CommentIntent]:
    from openai import OpenAI

    client = OpenAI(api_key=api_key)
    parse_fn = getattr(client.chat.completions, "parse", client.beta.chat.completions.parse)

    completion = parse_fn(
        model=model_name,
        temperature=0.0,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": _build_user_payload(batch)},
        ],
        response_format=BatchIntentResponse,
    )

    parsed_obj = completion.choices[0].message.parsed
    if parsed_obj is None:
        raw_content = completion.choices[0].message.content or "{}"
        parsed_obj = BatchIntentResponse.model_validate_json(raw_content)
    return parsed_obj.results


def _call_with_retries(fn: Callable[..., List[CommentIntent]], **kwargs: Any) -> List[CommentIntent]:
    last_exc: Optional[Exception] = None
    for attempt in range(MAX_RETRIES):
        try:
            return fn(**kwargs)
        except Exception as exc:
            last_exc = exc
            err_msg = str(exc).lower()
            is_retryable = any(
                token in err_msg
                for token in ("429", "rate limit", "quota", "resource_exhausted", "timeout", "503", "500")
            )
            if not is_retryable or attempt == MAX_RETRIES - 1:
                raise ClassifierError(f"AI classification API error: {exc}") from exc
            wait_seconds = 2 ** (attempt + 1)
            time.sleep(wait_seconds)
    raise ClassifierError(f"AI classification failed after retries: {last_exc}")


def _classify_batch_mock(batch: List[Dict[str, Any]]) -> List[CommentIntent]:
    item_patterns = [
        (r"sofa|couch", "beige linen sofa"),
        (r"table lamp|bedside lamp|ceramic.*lamp|mushroom lamp", "ceramic lamp"),
        (r"matcha whisk|whisk set", "matcha whisk set"),
        (r"matcha bowl", "ceramic matcha bowl"),
        (r"mug", "ribbed glass mug"),
        (r"trench coat", "oversized wool trench coat"),
        (r"hoop", "chunky gold hoops"),
        (r"monitor stand", "walnut monitor stand"),
        (r"olive oil.*dispenser", "ceramic olive oil dispenser"),
        (r"mini bag|satin.*bag", "black satin mini bag"),
        (r"weekender|tote bag", "canvas weekender tote bag"),
    ]
    high_triggers = ("where is", "where's", "where are", "where can i buy", "where did you get", "id on", "brand", "link for", "link to", "link pls for", "link please")
    medium_triggers = ("link", "need that", "drop the store")

    results: List[CommentIntent] = []
    for row in batch:
        cid = str(row["comment_id"])
        text_low = row["comment_text"].lower()

        matched_item = "unspecified"
        for pattern, label in item_patterns:
            if re.search(pattern, text_low):
                matched_item = label
                break

        if any(t in text_low for t in high_triggers):
            results.append(
                CommentIntent(
                    comment_id=cid,
                    is_buying_intent=True,
                    item_mentioned=matched_item,
                    confidence="high",
                )
            )
        elif any(t in text_low for t in medium_triggers):
            results.append(
                CommentIntent(
                    comment_id=cid,
                    is_buying_intent=True,
                    item_mentioned=matched_item,
                    confidence="medium",
                )
            )
        else:
            results.append(
                CommentIntent(
                    comment_id=cid,
                    is_buying_intent=False,
                    item_mentioned="none",
                    confidence="high",
                )
            )
    return results


def _emit(cb: ProgressCallback, pct: float, msg: str) -> None:
    if cb:
        cb(max(0.0, min(1.0, pct)), msg)
