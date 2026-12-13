# Frontend ↔ Backend API Contract (v1)

This document defines the HTTP/JSON contract between the Ledgerly frontend and backend for **v1**:

1. **Authentication** (Supabase Auth with Google OAuth + `Bearer` JWT)
2. **Profile & Settings** (account info, default monthly target, custom categories)
3. **PDF Statement Upload** (synchronous import, reconciliation & categorization; CSV/other formats deferred to v2)
4. **Spent per month vs. budget for that month**
5. **Transactions & spend per category**

> **Deferred to v2:** Audit Inbox endpoints and Advisor Memory endpoints. In v1, `counts.openAudits` defaults to `0` and `isAuditFlagged` / `hasAuditFlag` default to `false`.

---

## Core Design Principles

- **Zero business calculations on the frontend:** The backend owns all aggregation, filtering, sorting, rounding, clamping (`0–100%`), and budget status checks. The frontend only formats numbers/dates for display and computes purely visual geometry (e.g., SVG donut arc offsets from `sharePercentage`).
- **ISO dates only:** The backend sends ISO `YYYY-MM` for months and ISO `YYYY-MM-DD` for dates. The frontend formats them for display (e.g., `"Dec 11"`, `"December 2026"`).
- **Embedded display metadata:** Every transaction and category breakdown row includes lightweight `category` metadata (`id`, `name`, `shortName`, `color`, `isCustom`), so the UI renders without client-side ID joins.
- **Per-month budgets:** Each month (`YYYY-MM`) has its own budget target. Changing a month's budget does not rewrite historical months.
- **Zero-spend categories omitted:** Categories with `0` spend in a given month are omitted from `categoryBreakdown`.
- **Full monthly transaction lists:** `GET /api/months/:month/transactions` returns the full matching list for that month (no pagination).
- **Token-derived user scope:** No endpoint takes `userId` in the URL; the backend verifies the Supabase JWT from the `Authorization` header on every request and extracts `sub` as the authenticated user ID.
- **Refetch on mutation:** After importing a statement, recategorizing a transaction, or updating a budget, the frontend refetches the affected read endpoint(s).

---

## Global Conventions

| Aspect | Convention | Example |
|---|---|---|
| Base path | `/api` | `/api/months/2026-12/summary` |
| Auth | `Authorization: Bearer <supabase_access_token>` | Verified against Supabase JWKS / Auth API |
| Field casing | `camelCase` | `sharePercentage`, `isCustomRule` |
| Month key | ISO `YYYY-MM` | `"2026-12"` |
| Dates | ISO `YYYY-MM-DD` | `"2026-12-11"` |
| Currency | ISO 4217 code | `"EUR"` |
| Money amounts | Decimal number rounded to 2 decimal places | `1420.0`, `31.4` |
| Percentages | Decimal number rounded to 1 decimal place (`0–100`+) | `94.7`, `103.2` |
| Content-Type | `application/json` (except PDF upload: `multipart/form-data`) | |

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

Common status codes: `400` (validation error), `401` (unauthenticated), `404` (resource not found), `409` (conflict, e.g. duplicate custom category name), `413` (PDF too large), `422` (unparseable PDF, failed balance reconciliation, or invalid input), `500` (internal server error).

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

### `MonthCashflowSummary`
Pre-computed monthly income and net savings state for a single month.

```json
{
  "income": 3450.0,
  "saved": 2030.0,
  "savingsRatePercentage": 58.8,
  "status": "positive"
}
```

**Computation rules (enforced by backend):**
- `income`: sum of `Transaction.amount` for the month where `kind === "income"`, rounded to 2 decimal places (`refund` and `internal_transfer` are excluded).
- When `income <= 0`: `income = 0`, `saved = null`, `savingsRatePercentage = null`, `status = "no_income"`.
- When `income > 0`:
  - `saved`: `round(income - spent, 2)` (negative when `spent > income`).
  - `savingsRatePercentage`: `round((saved / income) * 100, 1)` (unclamped; `-0.0` normalized to `0.0`).
  - `status`:
    - `"positive"` when `saved > 0`
    - `"break_even"` when `saved === 0`
    - `"deficit"` when `saved < 0`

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
  "hasAuditFlag": false
}
```

- `sharePercentage`: `totalMonthSpent > 0 ? round((spent / totalMonthSpent) * 100, 1) : 0`.
- `hasAuditFlag`: `false` in v1 (populated by Audit Inbox in v2).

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
  "isAuditFlagged": false,
  "isCustomRule": false
}
```

---

## Endpoints

### A. Authentication (Supabase Auth + Google OAuth)

Authentication is handled directly between the frontend (`@supabase/supabase-js`) and Supabase Auth — your backend does **not** expose `/api/auth/*` routes.

1. **Sign in:** Frontend calls `supabase.auth.signInWithOAuth({ provider: 'google' })`.
2. **Authenticated requests:** Frontend attaches `Authorization: Bearer <session.access_token>` to every `/api/*` request.
3. **Backend verification:** On every request, backend middleware verifies the JWT against Supabase's JWKS (`https://<project-ref>.supabase.co/auth/v1/.well-known/jwks.json`) and extracts `sub` (UUID) as the authenticated user ID. Missing, invalid, or expired tokens return `401 Unauthorized`.
4. **First-login provisioning:** On the first authenticated `GET /api/profile` call for a new `sub`, the backend automatically creates the user's profile row (initializing `email`, `name`, `firstName`, `initials` from JWT claims, and `defaultMonthlyTarget` / `currency` defaults).
5. **Sign out:** Frontend calls `supabase.auth.signOut()` and clears local UI state.

---

### B. Profile & Settings

#### 1. Get Current User & Financial Profile
**`GET /api/profile`**

Called after Supabase session hydration to load (or auto-provision on first login) the user's account display fields, currency, and Settings view. Returns `401 Unauthorized` if the Bearer token is missing or invalid.

##### Response (`200 OK`)
```json
{
  "account": {
    "id": "usr-1",
    "name": "Jordan Meyer",
    "firstName": "Jordan",
    "initials": "JM",
    "email": "jordan.meyer@example.com"
  },
  "financialProfile": {
    "currency": "EUR",
    "defaultMonthlyTarget": 1500.0,
    "advisorTone": "Direct",
    "locationContext": "Berlin, DE"
  }
}
```

#### 2. Update Financial Profile
**`PATCH /api/profile`**

Updates editable profile preferences. All fields are optional (partial update).

##### Request Body
```json
{
  "defaultMonthlyTarget": 1600.0,
  "advisorTone": "Analytical",
  "locationContext": "Berlin, DE",
  "applyTargetToMonth": "2026-12"
}
```
- `defaultMonthlyTarget`: used as the default budget when new months are created.
- `applyTargetToMonth` *(optional, `YYYY-MM`)*: if provided alongside `defaultMonthlyTarget`, also updates that specific month's budget without modifying earlier historical months.

##### Response (`200 OK`)
Returns the updated `ProfileResponse` (same shape as `GET /api/profile`).

---

### C. Bank Statement PDF Upload

#### 3. Upload & Import Bank Statement PDF (Sync)
**`POST /api/imports/pdf`**

Synchronous endpoint for v1: parses the uploaded digital bank statement PDF (v1 supports UBS Switzerland "Account transactions" PDFs; CSV and additional bank formats are deferred to v2), verifies parsed rows against the statement's running balance and turnover totals, deduplicates already-imported rows, separates excluded items (income, refunds, internal transfers), categorizes expenses, and ensures affected months exist with a budget initialized from `defaultMonthlyTarget` (if not already set).

- **Content-Type:** `multipart/form-data`
- **Form fields:**
  - `file` *(required)* — `.pdf` file
  - `statementType` *(optional)* — explicit statement parser selector (`"ubs_bank_statement"` | `"ubs_credit_card_statement"`). When omitted, the backend auto-detects across registered parsers.

##### Response (`200 OK`)
```json
{
  "importId": "imp-20261213-01",
  "status": "completed",
  "fileName": "ubs_statement_nov_2026.pdf",
  "detectedBank": "UBS Switzerland",
  "latestMonth": "2026-11",
  "affectedMonths": ["2026-10", "2026-11"],
  "summary": {
    "importedExpenses": 42,
    "excludedItems": 5,
    "skippedDuplicates": 0
  }
}
```
- After `200 OK`, the frontend switches to `latestMonth` (if non-null) and refetches `GET /api/months` and `GET /api/months/:month/summary`.
- If the PDF contains no new rows (e.g. all duplicates), returns `200 OK` with `importedExpenses: 0`, `excludedItems: 0`, `skippedDuplicates: N`, and `latestMonth: null`.
- Returns `422` with a descriptive `error.message` if the PDF format isn't recognized (e.g. scanned/image-only PDF) or fails balance/turnover reconciliation.

---

### D. Monthly Summary & Budgets

#### 4. Monthly Summary & Category Breakdown
**`GET /api/months/:month/summary`**

Powers the Dashboard header (spent vs. budget, income & net saved cashflow strip), progress bar, excluded-items count, Spending Donut, and Categories list.

- **Path params:** `month` (`YYYY-MM`, e.g. `2026-12`)
- **Sorting:** `categoryBreakdown` sorted by `spent DESC`, tie-breaker `category.name ASC`.
- **Omission rule:** Categories with `spent === 0` are omitted from `categoryBreakdown`.

##### Response (`200 OK`)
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
  "cashflow": {
    "income": 3450.0,
    "saved": 2030.0,
    "savingsRatePercentage": 58.8,
    "status": "positive"
  },
  "counts": {
    "transactions": 50,
    "excluded": 6,
    "openAudits": 0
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
      "hasAuditFlag": false
    }
  ]
}
```

#### 5. List Available Months (Spent vs. Budget Overview)
**`GET /api/months`**

Returns all months that have transactions or a configured budget, sorted chronologically (`month ASC`).

##### Response (`200 OK`)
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
- If the user has no data yet, `months` is `[]` and `defaultMonth` is `null`.

#### 6. Set or Update a Month's Budget
**`PUT /api/months/:month/budget`**

Creates or updates the budget target for a specific month without affecting other months.

##### Request Body
```json
{
  "target": 1600.0
}
```
- `target`: positive number (`> 0`), rounded to 2 decimal places, or `null` to clear the month's budget.

##### Response (`200 OK`)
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

### E. Transactions & Categories

#### 7. Monthly Transactions (All or Per Category)
**`GET /api/months/:month/transactions`**

Powers both the **Transactions** page and the **Category Drawer**.

- **Path params:** `month` (`YYYY-MM`)
- **Query params:**
  - `categoryId` *(optional)* — filter to a single category ID
  - `search` *(optional)* — case-insensitive substring match against `merchant`, `aiReasoning`, and `category.name`
- **Sorting:** `items` sorted by `date DESC`, tie-breaker `id DESC`.

##### Response (`200 OK`) — Example with `?categoryId=dining`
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
    "hasAuditFlag": false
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
      "isAuditFlagged": false,
      "isCustomRule": false
    }
  ]
}
```
- `categorySummary` is `null` when `categoryId` is omitted, and populated when `categoryId` is provided (including `spent: 0, sharePercentage: 0, transactionCount: 0` if empty). Returns `404` if `categoryId` does not exist.

#### 8. Reassign a Transaction's Category
**`PATCH /api/transactions/:transactionId`**

##### Request Body
```json
{
  "categoryId": "groceries"
}
```

##### Response (`200 OK`)
Returns the updated `TransactionItem`. After `200 OK`, the frontend refetches summary/transactions as needed.

#### 9. Excluded Items for a Month
**`GET /api/months/:month/excluded`**

Lazy-loaded when the user expands `"View N excluded items"` on the Dashboard. Sorted by `date DESC`, tie-breaker `id DESC`.

##### Response (`200 OK`)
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

#### 10. List Categories Catalog
**`GET /api/categories`**

Returns categories already partitioned for pickers and filter dropdowns.

##### Response (`200 OK`)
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

#### 11. Create a Custom Category
**`POST /api/categories`**

Creates a custom category (backend assigns slug `id` and `color` from palette) and optionally assigns it to a transaction in one call.

##### Request Body
```json
{
  "name": "Home Office",
  "assignToTransactionId": "tx-sh-2"
}
```
- `assignToTransactionId` is optional.

##### Response (`201 Created`)
```json
{
  "category": {
    "id": "home-office",
    "name": "Home Office",
    "shortName": "Home Office",
    "color": "#4a6b7c",
    "isCustom": true
  },
  "updatedTransaction": {
    "id": "tx-sh-2",
    "month": "2026-12",
    "date": "2026-12-06",
    "merchant": "Muji Berlin Ku-Damm",
    "amount": 19.5,
    "category": {
      "id": "home-office",
      "name": "Home Office",
      "shortName": "Home Office",
      "color": "#4a6b7c",
      "isCustom": true
    },
    "aiReasoning": "Assigned to your saved custom category 'Home Office'.",
    "shortReasoning": "Saved custom rule",
    "isAuditFlagged": false,
    "isCustomRule": true
  }
}
```
- `updatedTransaction` is `null` when `assignToTransactionId` is omitted.

#### 12. Delete a Custom Category
**`DELETE /api/categories/:categoryId`**

Deletes a user-created custom category and reassigns any transactions in that category to a fallback predefined category (e.g. `shopping`). Returns `400` if attempting to delete a predefined category.

##### Response (`200 OK`)
```json
{
  "deletedCategoryId": "home-office",
  "reassignedToCategoryId": "shopping",
  "reassignedTransactionCount": 2
}
```
