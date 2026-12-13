/**
 * Frontend ↔ Backend API Contract Types
 * Source of truth: docs/api-contract.md
 *
 * Conventions:
 * - Months: ISO "YYYY-MM"
 * - Dates: ISO "YYYY-MM-DD"
 * - Money amounts: decimal numbers rounded to 2 decimal places
 * - Percentages: decimal numbers rounded to 1 decimal place
 */

export type IsoMonth = string; // e.g. "2026-12"
export type IsoDate = string; // e.g. "2026-12-11"
export type CurrencyCode = string; // e.g. "EUR"

export type BudgetStatus = 'on_track' | 'over_budget' | 'no_budget';

export type ExcludedItemType = 'income' | 'refund' | 'internal_transfer';

export interface ApiErrorResponse {
  error: {
    code: string;
    message: string;
  };
}

export interface CategoryRef {
  id: string;
  name: string;
  shortName: string;
  color: string;
  isCustom: boolean;
}

export interface MonthBudgetSummary {
  spent: number;
  target: number | null;
  remaining: number | null;
  overBy: number | null;
  spentPercentage: number | null;
  progressBarPercentage: number;
  status: BudgetStatus;
}

export interface CategorySpendSummary {
  category: CategoryRef;
  spent: number;
  sharePercentage: number;
  transactionCount: number;
  hasAuditFlag: boolean;
}

export interface TransactionItem {
  id: string;
  month: IsoMonth;
  date: IsoDate;
  merchant: string;
  amount: number;
  category: CategoryRef;
  aiReasoning: string;
  shortReasoning: string | null;
  isAuditFlagged: boolean;
  isCustomRule: boolean;
}

export interface ExcludedTransactionItem {
  id: string;
  date: IsoDate;
  merchant: string;
  amount: number;
  type: ExcludedItemType;
  typeLabel: string;
  displaySign: '+' | '';
}

// ---------------------------------------------------------------------------
// Endpoint Responses & Requests
// ---------------------------------------------------------------------------

/** GET /api/months/:month/summary */
export interface MonthSummaryResponse {
  month: IsoMonth;
  currency: CurrencyCode;
  navigation: {
    prevMonth: IsoMonth | null;
    nextMonth: IsoMonth | null;
  };
  budget: MonthBudgetSummary;
  counts: {
    transactions: number;
    excluded: number;
    openAudits: number;
  };
  /** Pre-sorted by spent DESC; 0-spend categories are omitted. */
  categoryBreakdown: CategorySpendSummary[];
}

/** GET /api/months */
export interface MonthsListItem {
  month: IsoMonth;
  budget: MonthBudgetSummary;
}

export interface MonthsListResponse {
  currency: CurrencyCode;
  defaultMonth: IsoMonth;
  /** Sorted chronologically (month ASC). */
  months: MonthsListItem[];
}

/** PUT /api/months/:month/budget */
export interface UpdateMonthBudgetRequest {
  target: number | null;
}

export interface UpdateMonthBudgetResponse {
  month: IsoMonth;
  currency: CurrencyCode;
  budget: MonthBudgetSummary;
}

/** GET /api/months/:month/transactions?categoryId=&search= */
export interface MonthTransactionsResponse {
  month: IsoMonth;
  currency: CurrencyCode;
  totalMonthTransactionCount: number;
  filteredCount: number;
  filteredTotalSpent: number;
  /** Populated when categoryId query param is provided; null otherwise. */
  categorySummary: CategorySpendSummary | null;
  /** Full matching list for the month, pre-sorted by date DESC. */
  items: TransactionItem[];
}

/** PATCH /api/transactions/:transactionId */
export interface UpdateTransactionCategoryRequest {
  categoryId: string;
}

export type UpdateTransactionCategoryResponse = TransactionItem;

/** GET /api/months/:month/excluded */
export interface MonthExcludedResponse {
  month: IsoMonth;
  currency: CurrencyCode;
  /** Pre-sorted by date DESC. */
  items: ExcludedTransactionItem[];
}

/** GET /api/categories */
export interface CategoriesCatalogResponse {
  custom: CategoryRef[];
  predefined: CategoryRef[];
}
