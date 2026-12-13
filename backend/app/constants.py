from typing import TypedDict


class PredefinedCategorySpec(TypedDict):
    id: str
    name: str
    short_name: str
    color: str
    is_custom: bool


PREDEFINED_CATEGORIES: tuple[PredefinedCategorySpec, ...] = (
    {
        "id": "housing",
        "name": "Housing & Utilities",
        "short_name": "Housing",
        "color": "#2b4c59",
        "is_custom": False,
    },
    {
        "id": "dining",
        "name": "Dining & Delivery",
        "short_name": "Dining",
        "color": "#b85d3b",
        "is_custom": False,
    },
    {
        "id": "groceries",
        "name": "Groceries",
        "short_name": "Groceries",
        "color": "#3f6653",
        "is_custom": False,
    },
    {
        "id": "transport",
        "name": "Transport & Commuting",
        "short_name": "Transport",
        "color": "#546e7a",
        "is_custom": False,
    },
    {
        "id": "subscriptions",
        "name": "Subscriptions & Software",
        "short_name": "Subscriptions",
        "color": "#4a5899",
        "is_custom": False,
    },
    {
        "id": "health",
        "name": "Health & Wellness",
        "short_name": "Health",
        "color": "#2e7d6b",
        "is_custom": False,
    },
    {
        "id": "shopping",
        "name": "Shopping & Retail",
        "short_name": "Shopping",
        "color": "#7d5a50",
        "is_custom": False,
    },
    {
        "id": "entertainment",
        "name": "Entertainment & Leisure",
        "short_name": "Entertainment",
        "color": "#9a6b2f",
        "is_custom": False,
    },
)

CUSTOM_CATEGORY_PALETTE: tuple[str, ...] = (
    "#8c5e73",
    "#5b6f4b",
    "#4a6b7c",
    "#9c6b4e",
    "#5f5c8a",
    "#3e7869",
)

FALLBACK_CATEGORY_ID = "shopping"

PREDEFINED_CATEGORY_ORDER: dict[str, int] = {
    spec["id"]: idx for idx, spec in enumerate(PREDEFINED_CATEGORIES)
}

EXCLUDED_ITEM_META: dict[str, tuple[str, str]] = {
    "income": ("Income", "+"),
    "refund": ("Refund", "+"),
    "internal_transfer": ("Internal transfer", ""),
}
