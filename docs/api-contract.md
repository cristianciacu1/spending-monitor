# Frontend ↔ Backend API Contract

This document defines the HTTP/JSON contract between the Ledgerly frontend and backend for:

1. **Transactions** (full monthly list, filtering, and recategorization)
2. **Spent per month vs. budget for that month**
3. **Transactions per category & spend per category**

---

## Core Design Principles

- **Zero business calculations on the frontend:** The backend owns all aggregation, filtering, sorting, rounding, clamping (`0–100%`), and budget status checks. The frontend only formats numbers/dates for display and computes purely visual geometry (e.g., SVG donut arc offsets from `sharePercentage`).
- **Embedded display metadata:** Every transaction and category breakdown row includes lightweight `category` metadata (`id`, `name`, `shortName`, `color`, `isCustom`), so the UI can render without joining IDs client-side.
- **Per-month budgets:** Each month (`YYYY-MM`) has its own budget target. Changing a month's budget does not rewrite historical months.
- **Zero-spend categories omitted:** Categories with `0` spend in a given month are omitted from `categoryBreakdown`.
- **Full monthly transaction lists:** `GET /api/months/:month/transactions` returns the full list for that month (no pagination).
- **Refetch on mutation:** After recategorizing a transaction or updating a month's budget, the frontend refetches the relevant read endpoint(s) rather than recalculating totals locally.

---

## Global Conventions

| Aspect | Convention | Example |
|---|---|---|
| Base path | `/api` | `/api/months/2026-12/summary` |
| Field casing | `camelCase` | `sharePercentage`, `isAuditFlagged` |
| Month key | ISO `YYYY-MM` | `"2026-12"` |
| Dates | ISO `YYYY-MM-DD` | `"2026-12-11"` |
| Currency | ISO 4217 code | `"EUR"` |
| Money amounts | Decimal number rounded to 2 decimal places | `1420.0`, `31.4` |
| Percentages | Decimal number rounded to 1 decimal place (`0–100`+) | `94.7`, `103.2` |
| Content-Type | `application/json` | |

### Standard Error Response

All `4xx` / `5xx` responses return:

```json
{
  "error": {
    "code": "INVALID_MONTH",
    "message": "Month must be in YYYY-MM format."
  }
}
```

Common status codes: `400` (validation error), `404` (resource not found), `422` (unprocessable input), `500` (internal server error).

---

## Shared Schemas

### `CategoryRef`
Embedded wherever a category is displayed.

```json
{
  "id": "dining",
  "name": "Dining & Delivery",
  "shortName": "Dining",
  "color": "#b85d3b",
  "isCustom": false
}
```

### `MonthBudgetSummary`
Pre-computed spent-vs-budget state for a single month.

```json
{
  "spent": 1420.0,
  "target": 1500.0,
  "remaining": 80.0,
  "overBy": 0.0,
  "spentPercentage": 94.7,
  "progressBarPercentage": 94.7,
  "status": "on_track"
}
```

**Computation rules (enforced by backend):**
- `status`:
  - `"no_budget"` when `target` is `null` (no budget set for that month)
  - `"on_track"` when `spent <= target`
  - `"over_budget"` when `spent > target`
- When `status === "on_track"`: `remaining = round(target - spent, 2)`, `overBy = 0`.
- When `status === "over_budget"`: `remaining = 0`, `overBy = round(spent - target, 2)`.
- When `status === "no_budget"`: `target = null`, `remaining = null`, `overBy = null`, `spentPercentage = null`, `progressBarPercentage = 0`.
- `spentPercentage`: `round((spent / target) * 100, 1)` (unclamped — e.g. `103.2` when over budget).
- `progressBarPercentage`: `clamp(spentPercentage, 0, 100)`.

### `CategorySpendSummary`
Pre-computed spend summary for one category in a given month.

```json
{
  "category": {
    "id": "dining",
    "name": "Dining & Delivery",
    "shortName": "Dining",
    "color": "#b85d3b",
    "isCustom": false
  },
  "spent": 280.4,
  "sharePercentage": 19.7,
  "transactionCount": 11,
  "hasAuditFlag": true
}
```

- `sharePercentage`: `totalMonthSpent > 0 ? round((spent / totalMonthSpent) * 100, 1) : 0`.
- `hasAuditFlag`: `true` if the category has an active/open audit flag for that month.

### `TransactionItem`
Expense transaction displayed in Transactions View and Category Drawer.

```json
{
  "id": "tx-d-1",
  "month": "2026-12",
  "date": "2026-12-11",
  "merchant": "Uber Eats — Thai Basil",
  "amount": 31.4,
  "category": {
    "id": "dining",
    "name": "Dining & Delivery",
    "shortName": "Dining",
    "color": "#b85d3b",
    "isCustom": false
  },
  "aiReasoning": "Matched merchant 'Uber Eats' to food delivery orders.",
  "shortReasoning": "Matched merchant 'Uber Eats' to food delivery",
  "isAuditFlagged": true,
  "isCustomRule": false
}
```

---

## Endpoints

### 1. Monthly Summary & Category Breakdown
**`GET /api/months/:month/summary`**

Powers the Dashboard header (spent vs. budget), progress bar, audit banner count, excluded-items count, Spending Donut, and Categories list.

- **Path params:** `month` (`YYYY-MM`, e.g. `2026-12`)
- **Sorting:** `categoryBreakdown` sorted by `spent DESC`, tie-breaker `category.name ASC`.
- **Omission rule:** Categories with `spent === 0` are omitted from `categoryBreakdown`.

#### Response (`200 OK`)
```json
{
  "month": "2026-12",
  "currency": "EUR",
  "navigation": {
    "prevMonth": "2026-11",
    "nextMonth": null
  },
  "budget": {
    "spent": 1420.0,
    "target": 1500.0,
    "remaining": 80.0,
    "overBy": 0.0,
    "spentPercentage": 94.7,
    "progressBarPercentage": 94.7,
    "status": "on_track"
  },
  "counts": {
    "transactions": 50,
    "excluded": 6,
    "openAudits": 4
  },
  "categoryBreakdown": [
    {
      "category": {
        "id": "housing",
        "name": "Housing & Utilities",
        "shortName": "Housing",
        "color": "#2b4c59",
        "isCustom": false
      },
      "spent": 520.0,
      "sharePercentage": 36.6,
      "transactionCount": 3,
      "hasAuditFlag": false
    },
    {
      "category": {
        "id": "dining",
        "name": "Dining & Delivery",
        "shortName": "Dining",
        "color": "#b85d3b",
        "isCustom": false
      },
      "spent": 280.4,
      "sharePercentage": 19.7,
      "transactionCount": 11,
      "hasAuditFlag": true
    }
  ]
}
```

---

### 2. List Available Months (Spent vs. Budget Overview)
**`GET /api/months`**

Returns all months that have data or a configured budget, sorted chronologically (`month ASC`). Useful for initializing the active month (defaults to the latest) and any future month-over-month chart.

#### Response (`200 OK`)
```json
{
  "currency": "EUR",
  "defaultMonth": "2026-12",
  "months": [
    {
      "month": "2026-10",
      "budget": {
        "spent": 1548.0,
        "target": 1500.0,
        "remaining": 0.0,
        "overBy": 48.0,
        "spentPercentage": 103.2,
        "progressBarPercentage": 100.0,
        "status": "over_budget"
      }
    },
    {
      "month": "2026-11",
      "budget": {
        "spent": 1310.5,
        "target": 1500.0,
        "remaining": 189.5,
        "overBy": 0.0,
        "spentPercentage": 87.4,
        "progressBarPercentage": 87.4,
        "status": "on_track"
      }
    },
    {
      "month": "2026-12",
      "budget": {
        "spent": 1420.0,
        "target": 1500.0,
        "remaining": 80.0,
        "overBy": 0.0,
        "spentPercentage": 94.7,
        "progressBarPercentage": 94.7,
        "status": "on_track"
      }
    }
  ]
}
```

---

### 3. Set or Update a Month's Budget
**`PUT /api/months/:month/budget`**

Creates or updates the budget target for a specific month without affecting other months.

#### Request Body
```json
{
  "target": 1600.0
}
```
- `target`: positive number (`> 0`), rounded to 2 decimal places, or `null` to clear the month's budget.

#### Response (`200 OK`)
Returns the updated `MonthBudgetSummary` for that month:
```json
{
  "month": "2026-12",
  "currency": "EUR",
  "budget": {
    "spent": 1420.0,
    "target": 1600.0,
    "remaining": 180.0,
    "overBy": 0.0,
    "spentPercentage": 88.8,
    "progressBarPercentage": 88.8,
    "status": "on_track"
  }
}
```

---

### 4. Monthly Transactions (All or Per Category)
**`GET /api/months/:month/transactions`**

Powers both the **Transactions** page and the **Category Drawer**.

- **Path params:** `month` (`YYYY-MM`)
- **Query params:**
  - `categoryId` *(optional)* — filter to a single category ID
  - `search` *(optional)* — case-insensitive substring match against `merchant`, `aiReasoning`, and `category.name`
- **Sorting:** `items` sorted by `date DESC`, tie-breaker `id DESC`.

#### Response (`200 OK`) — Example with `?categoryId=dining`
```json
{
  "month": "2026-12",
  "currency": "EUR",
  "totalMonthTransactionCount": 50,
  "filteredCount": 11,
  "filteredTotalSpent": 280.4,
  "categorySummary": {
    "category": {
      "id": "dining",
      "name": "Dining & Delivery",
      "shortName": "Dining",
      "color": "#b85d3b",
      "isCustom": false
    },
    "spent": 280.4,
    "sharePercentage": 19.7,
    "transactionCount": 11,
    "hasAuditFlag": true
  },
  "items": [
    {
      "id": "tx-d-1",
      "month": "2026-12",
      "date": "2026-12-11",
      "merchant": "Uber Eats — Thai Basil",
      "amount": 31.4,
      "category": {
        "id": "dining",
        "name": "Dining & Delivery",
        "shortName": "Dining",
        "color": "#b85d3b",
        "isCustom": false
      },
      "aiReasoning": "Matched merchant 'Uber Eats' to food delivery orders.",
      "shortReasoning": "Matched merchant 'Uber Eats' to food delivery",
      "isAuditFlagged": true,
      "isCustomRule": false
    }
  ]
}
```

**Field behavior:**
- `totalMonthTransactionCount`: total number of expenses in the month (ignoring `categoryId`/`search`), used for `"50 expenses"` subtitles and `"All (50)"` filter labels.
- `categorySummary`:
  - `null` when `categoryId` is omitted.
  - Populated when `categoryId` is provided — including when `items` is empty (`spent: 0`, `sharePercentage: 0`, `transactionCount: 0`) so the Category Drawer can still render its header after the last transaction is moved out.
  - Returns `404` if `categoryId` does not exist.

---

### 5. Reassign a Transaction's Category
**`PATCH /api/transactions/:transactionId`**

Updates a transaction's category (used by both Transactions View and Category Drawer). After a `200 OK`, the frontend refetches `/summary` and `/transactions` as needed.

#### Request Body
```json
{
  "categoryId": "groceries"
}
```

#### Response (`200 OK`)
Returns the updated `TransactionItem`:
```json
{
  "id": "tx-d-1",
  "month": "2026-12",
  "date": "2026-12-11",
  "merchant": "Uber Eats — Thai Basil",
  "amount": 31.4,
  "category": {
    "id": "groceries",
    "name": "Groceries",
    "shortName": "Groceries",
    "color": "#3f6653",
    "isCustom": false
  },
  "aiReasoning": "Updated to Groceries by you.",
  "shortReasoning": "Categorized as Groceries",
  "isAuditFlagged": true,
  "isCustomRule": false
}
```

---

### 6. Excluded Items for a Month
**`GET /api/months/:month/excluded`**

Lazy-loaded when the user expands `"View N excluded items"` on the Dashboard (income, refunds, internal transfers excluded from monthly spending).

- **Sorting:** `date DESC`, tie-breaker `id DESC`.

#### Response (`200 OK`)
```json
{
  "month": "2026-12",
  "currency": "EUR",
  "items": [
    {
      "id": "ex-1",
      "date": "2026-12-01",
      "merchant": "Acme GmbH Payroll",
      "amount": 3450.0,
      "type": "income",
      "typeLabel": "Income",
      "displaySign": "+"
    },
    {
      "id": "ex-3",
      "date": "2026-12-05",
      "merchant": "Transfer to Savings Vault",
      "amount": 400.0,
      "type": "internal_transfer",
      "typeLabel": "Internal transfer",
      "displaySign": ""
    }
  ]
}
```

---

### 7. Categories Catalog (for Pickers & Filter Dropdowns)
**`GET /api/categories`**

Returns categories already partitioned into `custom` and `predefined` so category pickers and filter dropdowns don't need to filter by `isCustom`.

#### Response (`200 OK`)
```json
{
  "custom": [
    {
      "id": "pet-care",
      "name": "Pet Care",
      "shortName": "Pet Care",
      "color": "#8c5e73",
      "isCustom": true
    }
  ],
  "predefined": [
    {
      "id": "housing",
      "name": "Housing & Utilities",
      "shortName": "Housing",
      "color": "#2b4c59",
      "isCustom": false
    }
  ]
}
```
