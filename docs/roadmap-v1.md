# Ledgerly — v1 Implementation Roadmap

Detailed step-by-step build plan to take Ledgerly from the mock-data frontend to a working full-stack app using **React + Vite** (`/frontend`), **Python + FastAPI** (`/backend`), and **Supabase** (Google OAuth + Postgres).

- **API Contract (source of truth):** [`docs/api-contract.md`](./api-contract.md)
- **Frontend API Types:** [`frontend/src/types/api.ts`](../frontend/src/types/api.ts)

---

## Architecture Overview

```text
spending_monitor/
├── .gitignore
├── docs/
│   ├── api-contract.md        # REST/JSON contract (v1)
│   └── roadmap-v1.md          # This document
├── frontend/                  # React 19 + TypeScript + Vite
│   ├── .env                   # VITE_SUPABASE_URL, VITE_SUPABASE_ANON_KEY, VITE_API_BASE_URL
│   └── src/
│       ├── context/           # AuthContext.tsx (Supabase session + profile)
│       ├── lib/               # supabase.ts, apiClient.ts, formatters.ts
│       ├── types/api.ts       # Contract types
│       └── components/        # LoginView + pure display views (zero business math)
└── backend/                   # Python + FastAPI + SQLAlchemy + Alembic
    ├── .env                   # SUPABASE_URL, DATABASE_URL, FRONTEND_ORIGIN, AI key
    ├── alembic/               # DB migrations
    ├── app/
    │   ├── main.py            # FastAPI app + CORS + router registration
    │   ├── config.py          # pydantic-settings env loader
    │   ├── db.py              # SQLAlchemy engine & session dependency
    │   ├── auth.py            # Supabase JWKS JWT verification middleware
    │   ├── models.py          # 5 Postgres tables
    │   ├── schemas.py         # Pydantic request/response models (camelCase)
    │   ├── routers/           # profile, months, transactions, categories, imports
    │   └── services/          # budget math, parsers/ (StatementParser + UBS PDF), dedup, AI categorization
    └── tests/                 # pytest suite against api-contract.md
```

**Request flow:**
1. Browser signs into Google via `@supabase/supabase-js` (Supabase handles the OAuth callback and token refresh).
2. Frontend attaches `Authorization: Bearer <session.access_token>` to every FastAPI `/api/*` request.
3. FastAPI verifies the JWT signature against Supabase's JWKS endpoint, extracts `sub` as `user_id`, and scopes every Postgres query to `WHERE user_id = :user_id`.
4. FastAPI performs all aggregation, rounding, sorting, filtering, and budget calculations; React only formats currency/dates and renders UI.

---

## Phase 1 — Supabase & Google OAuth Setup (~10 min in browser)

**Goal:** Provision hosted Postgres + Google OAuth and populate local `.env` files.

### Checklist
- [ ] **Create a Supabase project** (choose a region close to you, e.g., `eu-central-1`, and save the database password).
- [ ] **Collect Supabase credentials:**
  - `SUPABASE_URL` — *Project Settings → Data API* (e.g., `https://<project-ref>.supabase.co`).
  - `SUPABASE_ANON_KEY` (or *Publishable key*) — *Project Settings → API Keys*.
  - `DATABASE_URL` — click **Connect** in the top bar → **Connection String** → choose **Session pooler** (port `5432`, IPv4-compatible) and replace `[YOUR-PASSWORD]` with your DB password.
    > **Pitfall:** Avoid the *Direct connection* hostname on local dev; it is IPv6-only on newer Supabase projects and often fails on home Wi-Fi.
- [ ] **Configure Google OAuth in Google Cloud Console (*Google Auth Platform*):**
  - **Branding:** App name `Ledgerly`, support & developer email = your Gmail.
  - **Audience:** Pick **External**, keep in **Testing** mode (free, no verification needed, up to 100 test users), and add your Gmail under **Test users**.
  - **Data Access (Scopes):** Keep only default non-sensitive scopes (`openid`, `userinfo.email`, `userinfo.profile`).
  - **Clients → Create OAuth Client (Web application):**
    - Authorized JavaScript origin: `http://localhost:5173`
    - Authorized redirect URI: `https://<project-ref>.supabase.co/auth/v1/callback` *(copy verbatim from Supabase; do **not** use `localhost:8000`)*.
- [ ] **Link Google to Supabase:**
  - *Supabase → Authentication → Providers → Google*: enable provider, paste **Client ID** & **Client Secret**, save.
  - *Supabase → Authentication → URL Configuration*:
    - **Site URL:** `http://localhost:5173`
    - **Redirect URLs:** add `http://localhost:5173/**`
- [ ] **Create local `.env` files** (both ignored by root `.gitignore`):
  - `frontend/.env` (from `frontend/.env.example`)
  - `backend/.env` (once `/backend` is scaffolded in Phase 3)

### Definition of Done
- Supabase project is active, Google provider is enabled, and you have `SUPABASE_URL`, `SUPABASE_ANON_KEY`, and `DATABASE_URL` ready.

---

## Phase 2 — Add `/login` & Google Sign-In in `/frontend`

**Goal:** Get real Google Sign-In / Sign-Out working in the browser via Supabase while the rest of the app continues running on `mockData.ts`. Doing this before `/backend` gives you a real Supabase `access_token` JWT to test FastAPI end-to-end starting on Day 1 of Phase 3.

### Checklist
- [ ] **Install Supabase client:** `npm install @supabase/supabase-js` in `/frontend`.
- [ ] **Create `frontend/src/lib/supabase.ts`:** initializes `createClient(VITE_SUPABASE_URL, VITE_SUPABASE_ANON_KEY)`.
- [ ] **Create `frontend/src/context/AuthContext.tsx`:**
  - Listens to `supabase.auth.onAuthStateChange` and loads initial session via `supabase.auth.getSession()`.
  - Exposes `session`, `user`, `isLoading`, `signInWithGoogle()`, and `signOut()`.
  - Derives temporary display values (`name`, `firstName`, `initials`, `email`) from `session.user.user_metadata` until Phase 5 swaps profile loading to `GET /api/profile`.
- [ ] **Create `frontend/src/components/LoginView.tsx` + `LoginView.css` (`/login`):**
  - Minimal Ledgerly-styled card matching existing typography/colors with a single **"Continue with Google"** button calling `supabase.auth.signInWithOAuth({ provider: 'google', options: { redirectTo: window.location.origin + '/dashboard' } })`.
  - No password form, signup form, or reset flow needed.
- [ ] **Add route guards in `App.tsx` & wire Sign Out in `SettingsView.tsx`:**
  - Unauthenticated users visiting `/dashboard`, `/transactions`, `/audit`, or `/settings` redirect to `/login`.
  - Authenticated users visiting `/login` redirect to `/dashboard`.
  - Replace the placeholder `"Demo session"` button in `SettingsView.tsx` with real `signOut()`.

### Definition of Done
- Visiting `http://localhost:5173` while signed out displays `/login`; clicking **"Continue with Google"** signs you in via Supabase and shows your real Google name/initials/email in the header & Settings; clicking **Sign out** returns you to `/login`; a real `session.access_token` JWT is available in the browser.

---

## Phase 3 — Scaffold `/backend` (FastAPI + Postgres + Auth + Profile)

**Goal:** Standing FastAPI service connected to Supabase Postgres, with all 5 tables migrated, predefined categories seeded, JWT auth working, and `GET/PATCH /api/profile` verified.

### Database Schema (5 Tables)

Use `NUMERIC(12, 2)` for all monetary columns so SQL/Decimal arithmetic has zero floating-point drift.

1. **`user_profiles`**
   - `user_id` (`UUID`, PK — matches Supabase `auth.users.id` / JWT `sub`)
   - `email` (`TEXT`, not null)
   - `name` (`TEXT`, not null)
   - `first_name` (`TEXT`, not null)
   - `initials` (`VARCHAR(4)`, not null)
   - `currency` (`VARCHAR(3)`, default `'EUR'`)
   - `default_monthly_target` (`NUMERIC(12, 2)`, default `1500.00`)
   - `advisor_tone` (`VARCHAR(20)`, default `'Direct'`)
   - `location_context` (`TEXT`, default `''`)
   - `created_at`, `updated_at` (`TIMESTAMPTZ`)

2. **`categories`**
   - `id` (`TEXT`, PK — e.g., `'housing'`, `'dining'`, or user-scoped slug/UUID for custom categories)
   - `user_id` (`UUID`, nullable — `NULL` for the 8 global predefined categories, set to `user_id` for custom categories)
   - `name` (`TEXT`, not null)
   - `short_name` (`TEXT`, not null)
   - `color` (`VARCHAR(7)`, not null — hex color)
   - `is_custom` (`BOOLEAN`, not null, default `false`)
   - Unique index on `(user_id, LOWER(name))` for custom categories to prevent duplicates.

3. **`monthly_budgets`**
   - `id` (`UUID`, PK)
   - `user_id` (`UUID`, FK → `user_profiles.user_id`, not null)
   - `month` (`CHAR(7)`, not null — ISO `YYYY-MM`)
   - `target` (`NUMERIC(12, 2)`, nullable — `NULL` means `no_budget`)
   - `updated_at` (`TIMESTAMPTZ`)
   - Unique constraint on `(user_id, month)`.

4. **`csv_imports`**
   - `id` (`UUID`, PK)
   - `user_id` (`UUID`, FK → `user_profiles.user_id`, not null)
   - `file_name` (`TEXT`, not null)
   - `detected_bank` (`TEXT`, nullable)
   - `imported_expenses` (`INT`, not null)
   - `excluded_items` (`INT`, not null)
   - `skipped_duplicates` (`INT`, not null)
   - `created_at` (`TIMESTAMPTZ`)

5. **`transactions`**
   - `id` (`UUID`, PK)
   - `user_id` (`UUID`, FK → `user_profiles.user_id`, not null)
   - `import_id` (`UUID`, FK → `csv_imports.id`, nullable)
   - `month` (`CHAR(7)`, not null — derived from `date`, indexed with `user_id`)
   - `date` (`DATE`, not null — ISO `YYYY-MM-DD`)
   - `merchant` (`TEXT`, not null)
   - `amount` (`NUMERIC(12, 2)`, not null — stored as positive magnitude)
   - `kind` (`VARCHAR(20)`, not null — `'expense' | 'income' | 'refund' | 'internal_transfer'`)
   - `category_id` (`TEXT`, FK → `categories.id`, nullable for excluded kinds)
   - `ai_reasoning` (`TEXT`, not null, default `''`)
   - `short_reasoning` (`TEXT`, nullable)
   - `is_custom_rule` (`BOOLEAN`, not null, default `false`)
   - `dedup_hash` (`TEXT`, not null)
   - `created_at` (`TIMESTAMPTZ`)
   - Unique constraint on `(user_id, dedup_hash)` and composite index on `(user_id, month, kind, date DESC)`.

### Checklist
- [ ] **Initialize Python project** in `/backend` (recommended: `uv init` + `pyproject.toml`, Python 3.12+):
  - Dependencies: `fastapi`, `uvicorn[standard]`, `sqlalchemy`, `psycopg[binary]`, `alembic`, `pydantic-settings`, `pyjwt[crypto]`, `python-multipart`.
  - Dev dependencies: `pytest`, `httpx`, `ruff`.
- [ ] **Create `backend/.env.example` and `backend/.env`** (`SUPABASE_URL`, `DATABASE_URL`, `FRONTEND_ORIGIN=http://localhost:5173`).
- [ ] **Configure FastAPI app (`app/main.py`):**
  - CORS middleware allowing `FRONTEND_ORIGIN` with `Authorization` header.
  - Global exception handler formatting errors into `{ "error": { "code": "...", "message": "..." } }`.
  - `GET /health` endpoint (unauthenticated) for readiness checks.
- [ ] **Implement Supabase JWT verification (`app/auth.py`):**
  - Use `PyJWT`'s `PyJWKClient(f"{SUPABASE_URL}/auth/v1/.well-known/jwks.json")` (caches public keys in memory).
  - Verify signature, expiration (`exp`), and audience (`authenticated`).
  - Provide a FastAPI dependency `get_current_user()` returning `AuthenticatedUser(user_id, email, full_name)` or raising `401`.
- [ ] **Define SQLAlchemy models (`app/models.py`) and initial Alembic migration:**
  - Run `alembic upgrade head` against Supabase Postgres.
  - Seed the **8 predefined categories** (`housing`, `dining`, `groceries`, `transport`, `subscriptions`, `health`, `shopping`, `entertainment`) with their exact names, shortNames, and colors.
- [ ] **Define Pydantic response/request models (`app/schemas.py`):**
  - Configure `alias_generator=to_camel` + `populate_by_name=True` so Python uses `snake_case` internally while serializing exact `camelCase` JSON matching `docs/api-contract.md`.
- [ ] **Implement Profile endpoints (`app/routers/profile.py`):**
  - `GET /api/profile` — auto-provisions `user_profiles` row on first login (extracting `firstName` and `initials` from Google name/email).
  - `PATCH /api/profile` — partial update of `defaultMonthlyTarget`, `advisorTone`, `locationContext`, and if `applyTargetToMonth` is passed, upserts that month's `monthly_budgets` row.
- [ ] *(Optional)* Write a dev seed script (`scripts/seed_mock_data.py`) to load the sample Oct/Nov/Dec transactions for your Google account's `user_id` so you can test Phases 4 & 5 before CSV upload is built.

### Definition of Done
- `uvicorn app.main:app --reload` runs cleanly, Swagger UI loads at `http://localhost:8000/docs`, `alembic upgrade head` creates all 5 tables in Supabase, unauthenticated `GET /api/profile` returns `401`, and passing the real Supabase JWT from Phase 2 returns `200` with your auto-provisioned profile.

---

## Phase 4 — Core Spending, Budgets, Transactions & Categories Endpoints

**Goal:** Implement all read/write endpoints for months, budgets, category breakdowns, transactions, excluded items, and categories with 100% contract fidelity and automated tests.

### Checklist
- [ ] **Budget & percentage calculation helper (`app/services/budget.py`):**
  - Compute `MonthBudgetSummary` using `Decimal` (`ROUND_HALF_UP`):
    - `spent`, `target`, `remaining`, `overBy` rounded to 2 decimal places.
    - `spentPercentage` rounded to 1 decimal place (unclamped); `progressBarPercentage` clamped `0.0–100.0`.
    - Handle `no_budget` (`target is None`), `on_track` (`spent <= target`), and `over_budget` (`spent > target`).
    - Handle `spent == 0` cleanly (no division-by-zero in `sharePercentage`).
- [ ] **Months & Budgets router (`app/routers/months.py`):**
  - `GET /api/months` — union of months present in `transactions` and `monthly_budgets` for `user_id`, sorted `month ASC`, plus `defaultMonth` (latest month or `null`).
  - `GET /api/months/:month/summary` — validates `YYYY-MM`, returns `navigation` (`prevMonth`/`nextMonth`), `budget`, `counts` (`transactions`, `excluded`, `openAudits: 0`), and `categoryBreakdown` (grouped SQL `SUM`/`COUNT`, sorted `spent DESC, category.name ASC`, **0-spend categories omitted**).
  - `PUT /api/months/:month/budget` — validates `target > 0` or `null`, upserts `monthly_budgets`, returns updated `MonthBudgetSummary`.
  - `GET /api/months/:month/excluded` — returns `kind != 'expense'` rows sorted `date DESC, id DESC`, mapping `type`, `typeLabel`, and `displaySign` (`'+'` for income/refund, `''` for internal transfer).
- [ ] **Transactions router (`app/routers/transactions.py`):**
  - `GET /api/months/:month/transactions` — supports optional `categoryId` and `search` (case-insensitive `ILIKE` on `merchant`, `ai_reasoning`, `category.name`).
    - Always returns full matching list sorted `date DESC, id DESC` (no pagination).
    - Always computes `totalMonthTransactionCount` (all expenses in month), `filteredCount`, and `filteredTotalSpent`.
    - When `categoryId` is provided: verifies category exists (else `404`) and populates `categorySummary` (even when 0 items match, returning `spent: 0, sharePercentage: 0, transactionCount: 0`).
  - `PATCH /api/transactions/:transactionId` — verifies transaction belongs to `user_id` and target category is accessible (predefined or user's own custom category), updates `category_id`, `is_custom_rule`, and reasoning, returns updated `TransactionItem`.
- [ ] **Categories router (`app/routers/categories.py`):**
  - `GET /api/categories` — returns `{ custom, predefined }` partitioned cleanly.
  - `POST /api/categories` — validates non-empty unique name (else `409`), generates slug `id` and picks next palette `color`, optionally reassigns `assignToTransactionId`, returns `201` with `{ category, updatedTransaction }`.
  - `DELETE /api/categories/:categoryId` — rejects predefined categories (`400`), reassigns affected transactions to `'shopping'`, deletes category, returns `{ deletedCategoryId, reassignedToCategoryId, reassignedTransactionCount }`.
- [ ] **Automated test suite (`backend/tests/`):**
  - Test against an isolated test DB (SQLite in-memory or dedicated Postgres test schema) with a mocked `get_current_user` dependency.
  - Cover every contract edge case:
    - Over-budget month (`remaining: 0`, `overBy > 0`, `spentPercentage > 100`, `progressBarPercentage == 100`)
    - Month with `target: null` (`status: "no_budget"`)
    - Month with `0` transactions (`categoryBreakdown: []`)
    - Zero-spend categories omitted from `categoryBreakdown`
    - `categorySummary` returned with `0` totals when a category has no transactions in that month
    - User isolation (User A cannot view or patch User B's transactions/categories/budgets)
    - Exact camelCase keys and rounding rules matching `docs/api-contract.md`

### Definition of Done
- All 11 non-CSV endpoints in `docs/api-contract.md` work in Swagger UI and `pytest` passes with 100% of edge cases covered.

---

## Phase 5 — Connect `/frontend` Views to FastAPI Backend

**Goal:** Replace `mockData.ts` and all client-side calculations with real authenticated FastAPI calls (using the Supabase session already wired up in Phase 2).

### Checklist
- [ ] **Create API & formatting helpers (`frontend/src/lib/`):**
  - `apiClient.ts` — thin wrapper around `fetch` that:
    - Reads `session.access_token` from `supabase.auth.getSession()`.
    - Sends `Authorization: Bearer <token>` to `${VITE_API_BASE_URL}/api/...`.
    - Parses typed JSON responses (using `frontend/src/types/api.ts`) and throws structured errors from `ApiErrorResponse`.
    - Handles `401` by signing out / redirecting to `/login`.
  - `formatters.ts` — pure display helpers:
    - `formatCurrency(amount, currency)` (using `Intl.NumberFormat`)
    - `formatIsoDate(isoDate)` → `"Dec 11"` (parse `[y, m, d]` manually or use `timeZone: 'UTC'` to avoid timezone off-by-one shifts!)
    - `formatIsoMonth(isoMonth)` → `"December 2026"` & `formatIsoMonthShort(isoMonth)` → `"December"`
- [ ] **Switch `AuthContext.tsx` to hydrate profile from `GET /api/profile`:**
  - Once signed in with Supabase, fetch `GET /api/profile` so account fields, currency, and financial settings come from Postgres.
  - Hide or mark `/audit` as "Coming soon" for v1.
- [ ] **Migrate views to consume API responses directly (removing all frontend math):**
  - **`DashboardView.tsx`:**
    - Fetch `GET /api/months` (initializes active month from `defaultMonth`) and `GET /api/months/:month/summary`.
    - Remove `totalSpent` reduce, `targetRatio`, `remaining`, `isOnTrack`, `progressWidth` clamping, and `groupedMap` grouping/sorting — render `summary.budget.*` and `summary.categoryBreakdown` directly.
    - Lazy-fetch `GET /api/months/:month/excluded` only when the user expands the excluded disclosure panel.
    - Hide the Audit Inbox banner when `counts.openAudits === 0`.
  - **`CategoryDrawer.tsx`:**
    - Fetch `GET /api/months/:month/transactions?categoryId=...` when opened.
    - Render header directly from `categorySummary` and rows from `items`.
    - On category reassignment (`PATCH /api/transactions/:id`), refetch drawer + dashboard summary.
  - **`TransactionsView.tsx`:**
    - Fetch `GET /api/categories` and `GET /api/months/:month/transactions?categoryId=...&search=...` (debounce search input by ~250 ms).
    - Wire category reassignment (`PATCH /api/transactions/:id`) and custom category creation (`POST /api/categories`), refetching affected queries afterward.
  - **`SettingsView.tsx`:**
    - Render account + financial profile from `GET /api/profile`.
    - Save calls `PATCH /api/profile` (passing `applyTargetToMonth: activeMonth`), Sign out calls `supabase.auth.signOut()`, custom category chip delete calls `DELETE /api/categories/:id`.
- [ ] **Clean up:** Add loading/empty/error states (especially empty state for a brand-new user with 0 uploaded statements prompting them to upload their first CSV) and remove unused `mockData.ts` imports.

### Definition of Done
- Clicking **"Continue with Google"** signs in via Supabase, loads your real name/initials in the header, displays seeded data from Postgres with zero calculations in React, and persists category/budget/profile edits across page reloads.

---

## Phase 6 — Build `POST /api/imports/pdf` (Pluggable Bank Parser + UBS PDF + Deduplication + AI Categorization)

**Goal:** Let users upload UBS Switzerland PDF bank statements from `UploadCsvModal` and see categorized expenses + excluded items appear immediately on the Dashboard. Design the parser layer around a generic `StatementParser` interface + bank registry so adding other banks (or CSV formats later) only requires adding a new parser implementation, while **v1 implements UBS Switzerland PDF only**.

> **DB table note:** Reuse the existing `csv_imports` table already migrated in Phase 3 to log PDF import runs (no schema migration required for v1).

### Generic Parser Architecture (`app/services/parsers/`)

```text
app/services/parsers/
├── base.py       # StatementParser ABC/Protocol, ParsedStatement, RawRow, StatementParseError
├── registry.py   # Ordered registry: resolve_parser(file_bytes, filename) -> StatementParser
└── ubs_pdf.py    # UbsPdfParser(StatementParser) — only concrete bank implementation in v1
```

- **`StatementParser` interface (`base.py`):**
  - `bank_name: str` (e.g. `"UBS Switzerland"`)
  - `can_parse(file_bytes: bytes, filename: str) -> bool` — lightweight format/bank sniff (e.g. checks PDF magic bytes + UBS header markers).
  - `parse(file_bytes: bytes) -> ParsedStatement` — returns normalized `ParsedStatement(bank_name, account_holder, currency, rows: list[RawRow])` in chronological order (oldest → newest), already reconciled and cleaned of non-transaction rows. Raises `StatementParseError` (mapped to `422`) on malformed input or failed reconciliation.
- **`RawRow` normalized contract (`base.py`):**
  - `date: date` (ISO transaction date)
  - `merchant: str` (clean counterparty/merchant display name)
  - `signed_amount: Decimal` (negative = outflow, positive = inflow)
  - `raw_type: str` (bank payment method/type string, e.g. `"Debit card payment"`, `"salary payment"`)
  - `kind_hint: Literal["expense", "income", "refund", "internal_transfer"] | None` (optional bank-specific hint so bank-specific wording stays inside that bank's parser rather than leaking into the generic pipeline)
- **Why this separation matters:** Everything after `parser.parse()` — deduplication, excluded-item classification, AI categorization, and DB persistence — depends **only** on `ParsedStatement` and `RawRow`. Supporting a second bank later is a single new file + 1 line in `registry.py`.

### Pipeline Inside `POST /api/imports/pdf`

```text
Uploaded .pdf file
  │
  ├─▶ 1. Validate file size/type (.pdf / application/pdf, magic bytes %PDF-)
  ├─▶ 2. Resolve bank parser via registry.resolve_parser(file_bytes, filename)
  │       └─▶ v1 matches UbsPdfParser (raises 422 if unsupported/scanned PDF)
  ├─▶ 3. parser.parse(file_bytes) -> ParsedStatement(bank_name, account_holder, currency, rows)
  │       (inside UbsPdfParser: vector coordinate extraction, balance/turnover checksum
  │        verification, zero-amount row filtering, chronological ordering)
  ├─▶ 4. Compute dedup_hash per row (with occurrence_index) & filter out rows already in DB
  ├─▶ 5. Classify excluded items (uses parser kind_hint + generic rules: positive inflows →
  │       income/refund, counterparty matching account_holder → internal_transfer)
  ├─▶ 6. Categorize remaining expenses:
  │       a) Match user's saved custom merchant rules first (fast, free, deterministic)
  │       b) Batch-send remaining expenses to LLM (Gemini / OpenAI structured JSON output)
  │          returning { categoryId, aiReasoning, shortReasoning }
  ├─▶ 7. Persist csv_imports + transactions + auto-initialize missing monthly_budgets
  │       from user's default_monthly_target (in a single DB transaction)
  └─▶ 8. Return PdfImportResponse (200 OK)
```

### Checklist
- [ ] **Add PDF parsing dependency in `/backend`:** `pdfplumber` (or `pymupdf`) for deterministic, coordinate-based vector text extraction (no OCR, no LLM table extraction).
- [ ] **Generic parser contract & registry (`app/services/parsers/base.py`, `registry.py`):**
  - Define `RawRow`, `ParsedStatement`, `StatementParseError`, and the `StatementParser` interface (`bank_name`, `can_parse`, `parse`).
  - Implement `registry.py` to iterate registered parsers (`[UbsPdfParser()]` for v1) and raise `StatementParseError` (`422`) when no parser matches.
- [ ] **UBS Switzerland PDF implementation (`app/services/parsers/ubs_pdf.py`):**
  - Implement `UbsPdfParser(StatementParser)` targeting UBS Switzerland `"Account transactions"` PDFs:
    - `can_parse`: checks `%PDF-` magic bytes and UBS header markers (`UBS Switzerland AG` / `Account transactions`).
    - Slice rows per page using the horizontal grey divider lines (or date-column anchors) and read words by fixed column X-bounds (`Trade/Booking date`, `Description`, `Debit`, `Credit`, `Value date`, `Balance`).
    - Use **Trade date** (`DD.MM.YYYY` → ISO `YYYY-MM-DD`) so month-boundary purchases land in the month they occurred.
    - Parse comma-thousands / dot-decimal numbers (`-1,450.00`, `6,500.00`) into `Decimal`.
    - Split dark multi-line merchant names from light-grey `raw_type` sub-lines (`e-banking payment order`, `salary payment`, `Debit card payment`, `Refund debit card`), and handle inline TWINT descriptions with no grey sub-line (`MERCHANT; Payment UBS TWINT`, `NAME; Debit UBS TWINT`, including leading-comma names like `, ALEX; Debit UBS TWINT`).
    - Extract `account_holder` and `currency` (`CHF`) from page 1 header.
    - Populate `kind_hint` for explicit UBS cues (`salary payment` → `income`, `Refund debit card` / `Reversal UBS TWINT` → `refund`).
    - **Mandatory mathematical reconciliation before returning:** verify row-by-row running balance (`row[i].balance == row[i+1].balance + row[i].signed_amount`), footer transaction count, footer `Total debit` / `Total credit`, and `Opening balance + credits + debits == Closing balance`; raise `StatementParseError` (`422`) on any mismatch.
    - Drop `0.00` service-closing rows (`Balance closing of service prices`) *after* checksum verification, and return rows in chronological order (oldest → newest).
- [ ] **Duplicate protection (`app/services/dedup.py`):**
  - Operate on chronological `RawRow`s and build `dedup_hash = sha256(f"{date}|{amount:.2f}|{normalized_merchant}|{occurrence_index}")`.
  - > **Pitfall:** Including `occurrence_index` (0, 1, 2 for identical charges on the same day within the same statement) ensures two real identical charges on the same day (e.g., two `CHF 20.00` `Bergbahn Beispiel AG` tickets on `08.11.2026`) are **both** kept, while re-uploading an overlapping PDF skips both as duplicates!
- [ ] **Generic excluded item classifier (`app/services/classifier.py`):**
  - Bank-agnostic classifier taking `(row: RawRow, account_holder: str | None)`:
    - Respect `row.kind_hint` when provided by the bank parser.
    - Flag transfers whose counterparty matches `account_holder` as `internal_transfer`.
    - Classify remaining positive inflows as `income` (or `refund` if refund keywords match) and negative outflows as `expense`.
- [ ] **Categorization service (`app/services/categorizer.py`):**
  - Step 1: Check user's existing custom category assignments / merchant rules (`is_custom_rule = True`).
  - Step 2: Send uncategorized expenses in batches (e.g., 25–50 rows per LLM call) using structured JSON output constrained to the user's valid category IDs (`predefined` + `custom`), requesting `{ txIndex, categoryId, aiReasoning, shortReasoning }`.
  - Fallback safely to `'shopping'` if the LLM returns an invalid ID or fails.
- [ ] **Wire `UploadCsvModal.tsx` in `/frontend` (update copy & file filter for PDF):**
  - Accept `.pdf,application/pdf` and update modal labels/hints to reflect UBS PDF bank statements.
  - Send real `FormData` (`file`) to `POST /api/imports/pdf` (with a longer timeout than `DEFAULT_TIMEOUT_MS` to allow LLM batch categorization) and show a loading spinner on the submit button.
  - Display server error messages (`422` / `413`) inline inside the modal.
  - On `200 OK`: close modal, switch `monthKey` to `res.latestMonth` (if non-null), refetch `/api/months` + `/api/months/:month/summary`, and show toast summary (`"Imported 42 expenses · 5 excluded · 3 duplicates skipped"`).
- [ ] **Tests for parser architecture & UBS PDF import pipeline:**
  - Registry & interface tests (unsupported/scanned PDF → `422`, parser selection via `can_parse`).
  - `UbsPdfParser` tests with anonymized UBS-style PDF fixtures covering multi-page parsing, wrapped descriptions, inline TWINT rows, `0.00` service-price skipping, and checksum failure (`422`).
  - Pipeline tests covering re-upload deduplication (0 new rows on 2nd upload), same-day identical purchases, excluded item splitting (salary, card refund, TWINT reversal, self-transfer), and mocked LLM categorization.

### Definition of Done
- Uploading a real UBS PDF statement through the upload modal passes balance/turnover reconciliation and populates the Dashboard and Transactions views with categorized expenses and excluded items; uploading the exact same PDF a second time skips all rows cleanly with `skippedDuplicates` and changes no totals; adding another bank later requires only a new `StatementParser` subclass registered in `registry.py`.

---

## Deferred to v2 (Out of Scope for v1)

Once v1 is running smoothly end-to-end, extend the contract and backend with:
1. **Additional Bank Parsers & CSV Support** — register additional `StatementParser` implementations (other banks' PDFs, plus CSV formats later) in `app/services/parsers/registry.py`.
2. **Audit Inbox** — anomaly/frequency/price-increase detection after statement import, `GET /api/months/:month/audits`, `POST /api/audits/:id/resolve`, `POST /api/audits/:id/dismiss`, and populating `counts.openAudits` / `hasAuditFlag` / `isAuditFlagged`.
3. **Advisor Memory** — `GET /api/advisor-memories`, `DELETE /api/advisor-memories/:id`, feeding saved soft caps and recurring expectations back into audit detection.
4. **Async Statement Import (optional)** — upgrade `POST /api/imports/pdf` to return `202 Accepted` + `GET /api/imports/:importId` polling if users upload multi-year statements with 500+ rows.
