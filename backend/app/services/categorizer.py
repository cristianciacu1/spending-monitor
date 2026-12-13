import json
import logging
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Protocol

import httpx
from sqlalchemy import desc, or_, select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.constants import FALLBACK_CATEGORY_ID
from app.models import Category, Transaction
from app.services.dedup import normalize_merchant
from app.services.parsers.base import RawRow

logger = logging.getLogger(__name__)
_UNSET: Any = object()


@dataclass(frozen=True)
class CategorizationResult:
    category_id: str
    ai_reasoning: str
    short_reasoning: str
    is_custom_rule: bool


@dataclass(frozen=True)
class ExpenseToCategorize:
    tx_index: int
    row: RawRow


class BatchCategorizerClient(Protocol):
    def categorize_batch(
        self,
        expenses: Sequence[ExpenseToCategorize],
        categories: Sequence[Category],
        currency: str,
        location_context: str,
    ) -> list[dict[str, Any]]:
        """Return list of {txIndex, categoryId, aiReasoning, shortReasoning} dicts."""


# ---------------------------------------------------------------------------
# LLM Provider Clients (Gemini & OpenAI via httpx with structured JSON output)
# ---------------------------------------------------------------------------


def _build_categorization_prompt(
    expenses: Sequence[ExpenseToCategorize],
    categories: Sequence[Category],
    currency: str,
    location_context: str,
) -> str:
    category_lines = [f'- "{c.id}": {c.name}' for c in categories]
    tx_lines = [
        json.dumps(
            {
                "txIndex": item.tx_index,
                "date": item.row.date.isoformat(),
                "merchant": item.row.merchant,
                "amount": float(abs(item.row.signed_amount)),
                "currency": currency,
                "paymentType": item.row.raw_type,
            },
            ensure_ascii=False,
        )
        for item in expenses
    ]
    location_note = f"User location context: {location_context}\n" if location_context else ""
    return (
        "You are a personal finance expense categorizer.\n"
        f"{location_note}"
        "Assign every transaction below to EXACTLY ONE categoryId from the allowed list.\n"
        "Allowed categories:\n"
        + "\n".join(category_lines)
        + "\n\nRules:\n"
        "- Only use an exact categoryId from the allowed list above.\n"
        "- Keep aiReasoning to 1 concise sentence explaining why the merchant fits.\n"
        "- Keep shortReasoning to 2-5 words (e.g., 'Swiss supermarket groceries').\n"
        "- Return JSON matching the requested schema with one item per txIndex.\n\n"
        "Transactions:\n"
        + "\n".join(tx_lines)
    )


class GeminiCategorizerClient:
    def __init__(self, api_key: str, model: str, timeout_seconds: float = 45.0) -> None:
        self._api_key = api_key
        self._model = model
        self._timeout = timeout_seconds

    def categorize_batch(
        self,
        expenses: Sequence[ExpenseToCategorize],
        categories: Sequence[Category],
        currency: str,
        location_context: str,
    ) -> list[dict[str, Any]]:
        valid_ids = [c.id for c in categories]
        prompt = _build_categorization_prompt(expenses, categories, currency, location_context)
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self._model}:generateContent"
        )
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0.1,
                "responseMimeType": "application/json",
                "responseSchema": {
                    "type": "OBJECT",
                    "properties": {
                        "items": {
                            "type": "ARRAY",
                            "items": {
                                "type": "OBJECT",
                                "properties": {
                                    "txIndex": {"type": "INTEGER"},
                                    "categoryId": {"type": "STRING", "enum": valid_ids},
                                    "aiReasoning": {"type": "STRING"},
                                    "shortReasoning": {"type": "STRING"},
                                },
                                "required": [
                                    "txIndex",
                                    "categoryId",
                                    "aiReasoning",
                                    "shortReasoning",
                                ],
                            },
                        }
                    },
                    "required": ["items"],
                },
            },
        }
        with httpx.Client(timeout=self._timeout) as client:
            response = client.post(
                url,
                headers={
                    "Content-Type": "application/json",
                    "x-goog-api-key": self._api_key,
                },
                json=payload,
            )
            response.raise_for_status()
            data = response.json()

        candidates = data.get("candidates") or []
        parts = candidates[0].get("content", {}).get("parts", []) if candidates else []
        raw_text = "".join(part.get("text", "") for part in parts)
        parsed = json.loads(raw_text)
        items = parsed.get("items") if isinstance(parsed, dict) else parsed
        return items if isinstance(items, list) else []


class OpenAICategorizerClient:
    def __init__(self, api_key: str, model: str, timeout_seconds: float = 45.0) -> None:
        self._api_key = api_key
        self._model = model
        self._timeout = timeout_seconds

    def categorize_batch(
        self,
        expenses: Sequence[ExpenseToCategorize],
        categories: Sequence[Category],
        currency: str,
        location_context: str,
    ) -> list[dict[str, Any]]:
        valid_ids = [c.id for c in categories]
        prompt = _build_categorization_prompt(expenses, categories, currency, location_context)
        payload = {
            "model": self._model,
            "temperature": 0.1,
            "messages": [
                {
                    "role": "system",
                    "content": "You categorize bank transactions into allowed category IDs.",
                },
                {"role": "user", "content": prompt},
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "transaction_categorization",
                    "strict": True,
                    "schema": {
                        "type": "OBJECT",
                        "properties": {
                            "items": {
                                "type": "ARRAY",
                                "items": {
                                    "type": "OBJECT",
                                    "properties": {
                                        "txIndex": {"type": "INTEGER"},
                                        "categoryId": {"type": "STRING", "enum": valid_ids},
                                        "aiReasoning": {"type": "STRING"},
                                        "shortReasoning": {"type": "STRING"},
                                    },
                                    "required": [
                                        "txIndex",
                                        "categoryId",
                                        "aiReasoning",
                                        "shortReasoning",
                                    ],
                                    "additionalProperties": False,
                                },
                            }
                        },
                        "required": ["items"],
                        "additionalProperties": False,
                    },
                },
            },
        }
        with httpx.Client(timeout=self._timeout) as client:
            response = client.post(
                "https://api.openai.com/v1/chat/completions",
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {self._api_key}",
                },
                json=payload,
            )
            response.raise_for_status()
            data = response.json()

        content = data["choices"][0]["message"]["content"]
        parsed = json.loads(content)
        items = parsed.get("items") if isinstance(parsed, dict) else parsed
        return items if isinstance(items, list) else []


def build_default_llm_client(settings: Settings | None = None) -> BatchCategorizerClient | None:
    cfg = settings or get_settings()
    if cfg.gemini_api_key and cfg.gemini_api_key.strip():
        return GeminiCategorizerClient(
            api_key=cfg.gemini_api_key.strip(),
            model=cfg.gemini_model,
            timeout_seconds=cfg.llm_timeout_seconds,
        )
    if cfg.openai_api_key and cfg.openai_api_key.strip():
        return OpenAICategorizerClient(
            api_key=cfg.openai_api_key.strip(),
            model=cfg.openai_model,
            timeout_seconds=cfg.llm_timeout_seconds,
        )
    return None


# ---------------------------------------------------------------------------
# Deterministic Local Heuristic (used only when no LLM API key is configured)
# ---------------------------------------------------------------------------

_HEURISTIC_RULES: tuple[tuple[str, tuple[str, ...], str, str], ...] = (
    (
        "housing",
        ("mietzins", "rent", "immobilien", "ewz", "strom", "verwaltung", "baugenossenschaft"),
        "Matched rent or housing-related payment.",
        "Housing & rent payment",
    ),
    (
        "groceries",
        (
            "grocery stores",
            "coop",
            "migros",
            "migrolino",
            "aldi",
            "lidl",
            "denner",
            "spar",
            "volg",
            "avec",
            "backerei",
            "bäckerei",
            "kiosk",
            "kkiosk",
        ),
        "Matched supermarket, grocery, or convenience store merchant.",
        "Grocery & convenience store",
    ),
    (
        "transport",
        (
            "transportation services",
            "taxicabs",
            "sbb",
            "zvv",
            "zuercher verkehrsverbund",
            "verkehrsverbund",
            "uber",
            "bolt.eu",
            "publibike",
            "parking",
            "easypark",
            "p+r",
            "swiss air",
            "swiss int",
            "lime",
            "tankstelle",
        ),
        "Matched public transit, ride-hail, parking, fuel, or travel operator.",
        "Transport & travel",
    ),
    (
        "subscriptions",
        (
            "swisscom",
            "sunrise",
            "mobile",
            "spotify",
            "netflix",
            "apple.com/bill",
            "icloud",
            "openai",
            "google one",
            "github",
            "adobe",
        ),
        "Matched recurring telecom or digital subscription.",
        "Telecom or subscription",
    ),
    (
        "health",
        (
            "insurance",
            "versicherung",
            "apotheke",
            "pharmacy",
            "coiffeur",
            "fitness",
            "gym",
            "doctor",
            "arzt",
            "dental",
        ),
        "Matched health insurance, pharmacy, wellness, or fitness merchant.",
        "Health, insurance & wellness",
    ),
    (
        "dining",
        (
            "restaurants, bars",
            "package stores - beer",
            "restaurant",
            "osteria",
            "mcdonalds",
            "pizza",
            "burger",
            "bistro",
            "bar",
            "cafe",
            "coffee",
            "takeaway",
            "uber eats",
            "wolt",
        ),
        "Matched restaurant, cafe, bar, or takeaway dining merchant.",
        "Dining, cafe or bar",
    ),
    (
        "entertainment",
        (
            "hotels",
            "hotel ",
            "ticketcorner",
            "eventfrog",
            "club",
            "cinema",
            "kino",
            "museum",
            "concert",
            "theater",
        ),
        "Matched events, travel lodging, nightlife, ticketing, or leisure venue.",
        "Events, travel & leisure",
    ),
    (
        "shopping",
        (
            "department stores",
            "duty-free shop",
            "office supply stores",
            "digitec",
            "galaxus",
            "media markt",
            "ikea",
            "decathlon",
            "interdiscount",
            "jumbo",
            "amazon",
        ),
        "Matched retail, electronics, apparel, or home goods merchant.",
        "Retail & shopping",
    ),
)


def _heuristic_categorize(row: RawRow, valid_ids: set[str]) -> CategorizationResult:
    haystack = f"{row.merchant} {row.raw_type}".lower()
    for category_id, keywords, reasoning, short in _HEURISTIC_RULES:
        if category_id in valid_ids and any(kw in haystack for kw in keywords):
            return CategorizationResult(
                category_id=category_id,
                ai_reasoning=reasoning,
                short_reasoning=short,
                is_custom_rule=False,
            )

    fallback = FALLBACK_CATEGORY_ID if FALLBACK_CATEGORY_ID in valid_ids else next(iter(valid_ids))
    return CategorizationResult(
        category_id=fallback,
        ai_reasoning=f"Assigned '{row.merchant}' to default fallback category.",
        short_reasoning="Default fallback",
        is_custom_rule=False,
    )


def _fallback_result(row: RawRow, valid_ids: set[str], reason: str) -> CategorizationResult:
    fallback = FALLBACK_CATEGORY_ID if FALLBACK_CATEGORY_ID in valid_ids else next(iter(valid_ids))
    return CategorizationResult(
        category_id=fallback,
        ai_reasoning=reason,
        short_reasoning="Fallback category",
        is_custom_rule=False,
    )


# ---------------------------------------------------------------------------
# Main Categorization Orchestrator
# ---------------------------------------------------------------------------


def _load_accessible_categories(db: Session, user_id: uuid.UUID) -> list[Category]:
    return list(
        db.scalars(
            select(Category).where(
                or_(Category.user_id.is_(None), Category.user_id == user_id)
            )
        ).all()
    )


def _load_user_custom_merchant_rules(
    db: Session,
    user_id: uuid.UUID,
    valid_categories: dict[str, Category],
) -> dict[str, Category]:
    """
    Build normalized_merchant -> Category map from the user's saved custom-rule
    transactions (most recently created assignment wins).
    """
    rows = db.execute(
        select(Transaction.merchant, Transaction.category_id)
        .where(
            Transaction.user_id == user_id,
            Transaction.kind == "expense",
            Transaction.is_custom_rule.is_(True),
            Transaction.category_id.is_not(None),
        )
        .order_by(desc(Transaction.created_at), desc(Transaction.date))
    ).all()

    rules: dict[str, Category] = {}
    for merchant, category_id in rows:
        if not category_id or category_id not in valid_categories:
            continue
        key = normalize_merchant(merchant)
        if key and key not in rules:
            rules[key] = valid_categories[category_id]
    return rules


def categorize_expenses(
    db: Session,
    user_id: uuid.UUID,
    expense_rows: Sequence[RawRow],
    *,
    currency: str = "CHF",
    location_context: str = "",
    llm_client: BatchCategorizerClient | None = _UNSET,
    batch_size: int | None = None,
) -> list[CategorizationResult]:
    """
    Categorize expense rows in two steps:
    1. Apply user's saved custom merchant rules (fast, free, deterministic).
    2. Batch-categorize remaining expenses via LLM (or deterministic fallback if no LLM configured).
    """
    if not expense_rows:
        return []

    categories = _load_accessible_categories(db, user_id)
    valid_categories = {c.id: c for c in categories}
    valid_ids = set(valid_categories.keys())

    custom_rules = _load_user_custom_merchant_rules(db, user_id, valid_categories)
    results: list[CategorizationResult | None] = [None] * len(expense_rows)
    uncategorized: list[ExpenseToCategorize] = []

    # Step 1: Saved custom merchant rules
    for idx, row in enumerate(expense_rows):
        matched_cat = custom_rules.get(normalize_merchant(row.merchant))
        if matched_cat is not None:
            results[idx] = CategorizationResult(
                category_id=matched_cat.id,
                ai_reasoning=(
                    f"Matched your saved custom category rule '{matched_cat.name}' "
                    f"for '{row.merchant}'."
                ),
                short_reasoning="Saved custom rule",
                is_custom_rule=True,
            )
        else:
            uncategorized.append(ExpenseToCategorize(tx_index=idx, row=row))

    if not uncategorized:
        return [r for r in results if r is not None]

    # Step 2: LLM batch categorization (or local heuristic when no LLM client configured)
    settings = get_settings()
    active_client: BatchCategorizerClient | None = (
        build_default_llm_client(settings) if llm_client is _UNSET else llm_client
    )
    effective_batch_size = max(1, batch_size or settings.llm_batch_size)

    if active_client is None:
        for item in uncategorized:
            results[item.tx_index] = _heuristic_categorize(item.row, valid_ids)
        return [r for r in results if r is not None]

    for start in range(0, len(uncategorized), effective_batch_size):
        batch = uncategorized[start : start + effective_batch_size]
        batch_by_index = {item.tx_index: item for item in batch}

        try:
            llm_items = active_client.categorize_batch(
                expenses=batch,
                categories=categories,
                currency=currency,
                location_context=location_context,
            )
        except Exception as exc:
            logger.warning("LLM categorization batch failed; falling back to default: %s", exc)
            for item in batch:
                results[item.tx_index] = _fallback_result(
                    item.row,
                    valid_ids,
                    "Assigned to fallback category because AI categorization failed.",
                )
            continue

        for raw_item in llm_items:
            if not isinstance(raw_item, dict):
                continue
            tx_index = raw_item.get("txIndex")
            if not isinstance(tx_index, int) or tx_index not in batch_by_index:
                continue
            item = batch_by_index[tx_index]
            cat_id = raw_item.get("categoryId")
            if isinstance(cat_id, str) and cat_id in valid_ids:
                ai_reasoning = str(raw_item.get("aiReasoning") or "").strip()
                short_reasoning = str(raw_item.get("shortReasoning") or "").strip()
                if not ai_reasoning:
                    cat_name = valid_categories[cat_id].name
                    ai_reasoning = f"Categorized '{item.row.merchant}' as {cat_name}."
                if not short_reasoning:
                    short_reasoning = valid_categories[cat_id].short_name
                results[tx_index] = CategorizationResult(
                    category_id=cat_id,
                    ai_reasoning=ai_reasoning,
                    short_reasoning=short_reasoning,
                    is_custom_rule=False,
                )
            else:
                results[tx_index] = _fallback_result(
                    item.row,
                    valid_ids,
                    "Assigned to fallback category because AI returned an unrecognized category.",
                )

        # Fill any rows omitted by the LLM response
        for item in batch:
            if results[item.tx_index] is None:
                results[item.tx_index] = _fallback_result(
                    item.row,
                    valid_ids,
                    "Assigned to fallback category because AI omitted this transaction.",
                )

    return [r for r in results if r is not None]
