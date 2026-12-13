import { useEffect, useRef, useState } from 'react';
import { icons } from '../assets/icons';
import {
  ApiError,
  apiClient,
  getErrorMessage,
  isAbortError,
} from '../lib/apiClient';
import {
  formatCurrency,
  formatIsoDate,
  formatIsoMonth,
} from '../lib/formatters';
import type {
  CategoriesCatalogResponse,
  IsoMonth,
  MonthTransactionsResponse,
  TransactionItem,
} from '../types/api';
import './TransactionsView.css';

interface TransactionsViewProps {
  activeMonth: IsoMonth | null;
  isMonthsLoading: boolean;
  monthsError: string | null;
  categoryFilter: string;
  onChangeCategoryFilter: (categoryId: string) => void;
  refreshTrigger: number;
  onDataMutated: () => void;
  onOpenUpload: () => void;
  onShowToast: (msg: string) => void;
}

interface TransactionsFetchState {
  settledKey: string | null;
  month: IsoMonth | null;
  data: MonthTransactionsResponse | null;
  error: string | null;
}

const TX_SKELETON_ROWS = [
  { id: 'tx-sk-1', merchantWidth: '46%', reasonWidth: '72%', amtWidth: 64 },
  { id: 'tx-sk-2', merchantWidth: '38%', reasonWidth: '64%', amtWidth: 58 },
  { id: 'tx-sk-3', merchantWidth: '52%', reasonWidth: '78%', amtWidth: 72 },
  { id: 'tx-sk-4', merchantWidth: '40%', reasonWidth: '68%', amtWidth: 54 },
  { id: 'tx-sk-5', merchantWidth: '48%', reasonWidth: '60%', amtWidth: 66 },
  { id: 'tx-sk-6', merchantWidth: '36%', reasonWidth: '70%', amtWidth: 60 },
];

function TransactionsSkeleton() {
  return (
    <main
      className="transactions-main"
      aria-busy="true"
      aria-label="Loading transactions"
    >
      <header className="tx-page-header" aria-hidden="true">
        <div className="tx-header-title-block" style={{ gap: 6 }}>
          <span className="skeleton" style={{ width: 164, height: 32 }} />
          <span className="skeleton" style={{ width: 260, height: 16 }} />
        </div>
        <div className="tx-controls desktop-only">
          <span className="skeleton" style={{ width: 240, height: 38 }} />
          <span className="skeleton" style={{ width: 204, height: 38 }} />
        </div>
      </header>

      {/* Desktop Skeleton Table */}
      <section className="tx-table-card desktop-only" aria-hidden="true">
        <div className="tx-table-header">
          <div className="tx-col-merchant">Merchant &amp; AI reasoning</div>
          <div className="tx-col-date">Date</div>
          <div className="tx-col-category">Category</div>
          <div className="tx-col-amount">Amount</div>
        </div>

        <div className="tx-table-body">
          {TX_SKELETON_ROWS.map((row) => (
            <div key={row.id} className="tx-table-row">
              <div className="tx-col-merchant" style={{ gap: 8 }}>
                <span
                  className="skeleton"
                  style={{ width: row.merchantWidth, height: 18 }}
                />
                <span
                  className="skeleton"
                  style={{ width: row.reasonWidth, height: 14 }}
                />
              </div>
              <div className="tx-col-date">
                <span className="skeleton" style={{ width: 54, height: 16 }} />
              </div>
              <div className="tx-col-category">
                <span
                  className="skeleton skeleton-pill"
                  style={{ width: 168, height: 32 }}
                />
              </div>
              <div
                className="tx-col-amount"
                style={{ display: 'flex', justifyContent: 'flex-end' }}
              >
                <span
                  className="skeleton"
                  style={{ width: row.amtWidth, height: 18 }}
                />
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* Mobile Skeleton Cards */}
      <section className="tx-mobile-list mobile-only" aria-hidden="true">
        {TX_SKELETON_ROWS.slice(0, 4).map((row) => (
          <article key={row.id} className="tx-mobile-card">
            <div className="tx-mobile-card-top">
              <div
                className="tx-mobile-card-info"
                style={{ flex: 1, gap: 6 }}
              >
                <span
                  className="skeleton"
                  style={{ width: row.merchantWidth, height: 18 }}
                />
                <span className="skeleton" style={{ width: 72, height: 14 }} />
              </div>
              <span
                className="skeleton"
                style={{ width: row.amtWidth, height: 18 }}
              />
            </div>
            <span
              className="skeleton"
              style={{ width: '100%', height: 34 }}
            />
            <div className="tx-mobile-card-footer">
              <span
                className="skeleton skeleton-pill"
                style={{ width: 148, height: 34 }}
              />
              <span className="skeleton" style={{ width: 78, height: 14 }} />
            </div>
          </article>
        ))}
      </section>
    </main>
  );
}

export function TransactionsView({
  activeMonth,
  isMonthsLoading,
  monthsError,
  categoryFilter,
  onChangeCategoryFilter,
  refreshTrigger,
  onDataMutated,
  onOpenUpload,
  onShowToast,
}: TransactionsViewProps) {
  const [searchQuery, setSearchQuery] = useState('');
  const [debouncedSearch, setDebouncedSearch] = useState('');

  const [catalog, setCatalog] = useState<CategoriesCatalogResponse | null>(
    null,
  );
  const [localReloadNonce, setLocalReloadNonce] = useState(0);
  const [txState, setTxState] = useState<TransactionsFetchState>({
    settledKey: null,
    month: null,
    data: null,
    error: null,
  });

  const [openPickerTxId, setOpenPickerTxId] = useState<string | null>(null);
  const [newCategoryName, setNewCategoryName] = useState('');
  const [createCategoryError, setCreateCategoryError] = useState<string | null>(
    null,
  );
  const [mutatingTxId, setMutatingTxId] = useState<string | null>(null);
  const popoverRef = useRef<HTMLDivElement | null>(null);

  // Debounce search input by 250ms
  useEffect(() => {
    const timer = window.setTimeout(() => {
      setDebouncedSearch(searchQuery.trim());
    }, 250);
    return () => window.clearTimeout(timer);
  }, [searchQuery]);

  // Close category picker on outside click or Escape
  useEffect(() => {
    if (!openPickerTxId) return;
    const handlePointerDown = (e: MouseEvent) => {
      if (
        popoverRef.current &&
        !popoverRef.current.contains(e.target as Node)
      ) {
        setOpenPickerTxId(null);
      }
    };
    const handleEscape = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setOpenPickerTxId(null);
    };
    document.addEventListener('mousedown', handlePointerDown);
    window.addEventListener('keydown', handleEscape);
    return () => {
      document.removeEventListener('mousedown', handlePointerDown);
      window.removeEventListener('keydown', handleEscape);
    };
  }, [openPickerTxId]);

  // Fetch categories catalog from GET /api/categories
  useEffect(() => {
    const controller = new AbortController();

    apiClient
      .getCategories(controller.signal)
      .then((response) => {
        if (controller.signal.aborted) return;
        setCatalog(response);
      })
      .catch((error: unknown) => {
        if (isAbortError(error) || controller.signal.aborted) return;
      });

    return () => {
      controller.abort();
    };
  }, [refreshTrigger, localReloadNonce]);

  const txRequestKey = activeMonth
    ? `${activeMonth}:${categoryFilter}:${debouncedSearch}:${refreshTrigger}:${localReloadNonce}`
    : null;

  // Fetch filtered monthly transactions from GET /api/months/:month/transactions
  useEffect(() => {
    if (!activeMonth || !txRequestKey) return;

    const controller = new AbortController();

    apiClient
      .getMonthTransactions(
        activeMonth,
        {
          categoryId: categoryFilter !== 'all' ? categoryFilter : undefined,
          search: debouncedSearch || undefined,
        },
        controller.signal,
      )
      .then((response) => {
        if (controller.signal.aborted) return;
        setTxState({
          settledKey: txRequestKey,
          month: activeMonth,
          data: response,
          error: null,
        });
      })
      .catch((error: unknown) => {
        if (isAbortError(error) || controller.signal.aborted) return;
        if (
          error instanceof ApiError &&
          error.status === 404 &&
          categoryFilter !== 'all'
        ) {
          onChangeCategoryFilter('all');
          return;
        }
        setTxState((prev) => ({
          settledKey: txRequestKey,
          month: activeMonth,
          data: prev.month === activeMonth ? prev.data : null,
          error: getErrorMessage(
            error,
            'Unable to load transactions for this month.',
          ),
        }));
      });

    return () => {
      controller.abort();
    };
  }, [
    activeMonth,
    categoryFilter,
    debouncedSearch,
    txRequestKey,
    onChangeCategoryFilter,
  ]);

  // Silently retry on tab focus if last fetch failed
  useEffect(() => {
    if (!txState.error) return;
    const handleFocus = () => {
      setLocalReloadNonce((n) => n + 1);
    };
    window.addEventListener('focus', handleFocus);
    return () => window.removeEventListener('focus', handleFocus);
  }, [txState.error]);

  // Show shimmer skeleton placeholders while loading OR if backend is unreachable
  if (isMonthsLoading || monthsError) {
    return <TransactionsSkeleton />;
  }

  if (!activeMonth) {
    return (
      <main className="transactions-main">
        <section className="state-card state-card-welcome">
          <span className="state-card-icon" aria-hidden="true">
            <img
              src={icons.navUpload}
              alt=""
              width={24}
              height={24}
              className="icon-img"
            />
          </span>
          <h1 className="state-card-title">No transactions yet</h1>
          <p className="state-card-subtitle">
            Upload your first bank statement PDF to inspect expenses, search by
            merchant, and organize custom categories.
          </p>
          <button type="button" className="btn-primary" onClick={onOpenUpload}>
            <img
              src={icons.uploadCsv}
              alt=""
              width={18}
              height={18}
              className="icon-img"
            />
            <span>Upload PDF</span>
          </button>
        </section>
      </main>
    );
  }

  const txData = txState.month === activeMonth ? txState.data : null;
  const txError = txState.month === activeMonth ? txState.error : null;
  const isLoadingTx =
    txRequestKey !== null && txState.settledKey !== txRequestKey;

  if (!txData && (isLoadingTx || txError)) {
    return <TransactionsSkeleton />;
  }

  const monthLabel = formatIsoMonth(activeMonth);
  const customCategories = catalog?.custom ?? [];
  const predefinedCategories = catalog?.predefined ?? [];
  const totalCount = txData?.totalMonthTransactionCount ?? 0;
  const items = txData?.items ?? [];
  const currency = txData?.currency ?? 'EUR';

  const handleChangeTransactionCategory = async (
    txId: string,
    newCategoryId: string,
  ) => {
    setMutatingTxId(txId);
    setOpenPickerTxId(null);
    try {
      const updated = await apiClient.updateTransactionCategory(txId, {
        categoryId: newCategoryId,
      });
      onShowToast(`Moved transaction to ${updated.category.name}`);
      setLocalReloadNonce((n) => n + 1);
      onDataMutated();
    } catch (error: unknown) {
      onShowToast(
        getErrorMessage(error, 'Unable to update transaction category.'),
      );
    } finally {
      setMutatingTxId((cur) => (cur === txId ? null : cur));
    }
  };

  const handleSaveNewCategory = async (txId: string) => {
    const trimmed = newCategoryName.trim();
    if (!trimmed) return;
    setMutatingTxId(txId);
    setCreateCategoryError(null);
    try {
      const created = await apiClient.createCategory({
        name: trimmed,
        assignToTransactionId: txId,
      });
      setNewCategoryName('');
      setOpenPickerTxId(null);
      onShowToast(`Saved custom category "${created.category.name}"`);
      setLocalReloadNonce((n) => n + 1);
      onDataMutated();
    } catch (error: unknown) {
      setCreateCategoryError(
        getErrorMessage(error, 'Unable to create custom category.'),
      );
    } finally {
      setMutatingTxId((cur) => (cur === txId ? null : cur));
    }
  };

  const renderCategoryPickerPopover = (tx: TransactionItem) => (
    <div
      className="category-picker-popover"
      ref={popoverRef}
      role="dialog"
      aria-label={`Select category for ${tx.merchant}`}
    >
      {customCategories.length > 0 && (
        <>
          <div className="picker-section-label">
            Your saved custom categories
          </div>
          {customCategories.map((cat) => {
            const isSelected = tx.category.id === cat.id;
            return (
              <button
                key={cat.id}
                type="button"
                disabled={mutatingTxId === tx.id}
                className={`picker-option-btn${isSelected ? ' is-selected' : ''}`}
                onClick={() => handleChangeTransactionCategory(tx.id, cat.id)}
              >
                <span className="picker-option-left">
                  <span
                    className="category-dot"
                    style={{
                      width: 10,
                      height: 10,
                      backgroundColor: cat.color,
                    }}
                  />
                  <span>{cat.name}</span>
                </span>
                {isSelected && (
                  <img
                    src={icons.checkIcon}
                    alt=""
                    width={16}
                    height={16}
                    className="icon-img"
                  />
                )}
              </button>
            );
          })}
          <div className="picker-divider" />
        </>
      )}

      <div className="picker-section-label">Predefined categories</div>
      <div className="picker-predefined-list">
        {predefinedCategories.map((cat) => {
          const isSelected = tx.category.id === cat.id;
          return (
            <button
              key={cat.id}
              type="button"
              disabled={mutatingTxId === tx.id}
              className={`picker-option-btn${isSelected ? ' is-selected' : ''}`}
              onClick={() => handleChangeTransactionCategory(tx.id, cat.id)}
            >
              <span className="picker-option-left">
                <span
                  className="category-dot"
                  style={{
                    width: 10,
                    height: 10,
                    backgroundColor: cat.color,
                  }}
                />
                <span>{cat.name}</span>
              </span>
              {isSelected && (
                <img
                  src={icons.checkIcon}
                  alt=""
                  width={16}
                  height={16}
                  className="icon-img"
                />
              )}
            </button>
          );
        })}
      </div>

      <div className="picker-create-section">
        <label className="picker-create-label" htmlFor={`new-cat-${tx.id}`}>
          Create &amp; save new category
        </label>
        <div className="picker-create-row">
          <input
            id={`new-cat-${tx.id}`}
            type="text"
            className="picker-create-input"
            placeholder="e.g., Home Office"
            value={newCategoryName}
            disabled={mutatingTxId === tx.id}
            onChange={(e) => {
              setNewCategoryName(e.target.value);
              if (createCategoryError) setCreateCategoryError(null);
            }}
            onKeyDown={(e) => {
              if (e.key === 'Enter') {
                e.preventDefault();
                handleSaveNewCategory(tx.id);
              }
            }}
          />
          <button
            type="button"
            className="btn-primary picker-create-save"
            onClick={() => handleSaveNewCategory(tx.id)}
            disabled={!newCategoryName.trim() || mutatingTxId === tx.id}
          >
            {mutatingTxId === tx.id ? '...' : 'Save'}
          </button>
        </div>
        {createCategoryError && (
          <p className="picker-create-error" role="alert">
            {createCategoryError}
          </p>
        )}
      </div>
    </div>
  );

  // Mobile quick filter chips (All + Custom + Predefined)
  const mobileChips = [
    { id: 'all', label: `All (${totalCount})` },
    ...customCategories.map((c) => ({ id: c.id, label: `${c.name} · Custom` })),
    ...predefinedCategories.map((c) => ({ id: c.id, label: c.shortName })),
  ];

  const isEmptyDueToFilter =
    items.length === 0 &&
    (categoryFilter !== 'all' || debouncedSearch.length > 0);

  return (
    <main className="transactions-main">
      {/* Page Header & Controls */}
      <header className="tx-page-header">
        <div className="tx-header-title-block">
          <h1 className="page-title">Transactions</h1>
          <p className="tx-subtitle desktop-only">
            {monthLabel} · {totalCount}{' '}
            {totalCount === 1 ? 'expense' : 'expenses'} with AI categorization
            reasoning
          </p>
          <p className="tx-subtitle mobile-only">
            {monthLabel} · {totalCount} {totalCount === 1 ? 'item' : 'items'}
          </p>
        </div>

        <span className="tx-mobile-hint mobile-only">AI reasoning shown</span>

        {/* Desktop controls */}
        <div className="tx-controls desktop-only">
          <label className="tx-search-wrap">
            <span className="sr-only">Search merchant</span>
            <img
              src={icons.searchIcon}
              alt=""
              width={18}
              height={18}
              className="tx-search-icon icon-img"
            />
            <input
              type="search"
              className="tx-search-input"
              placeholder="Search merchant..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
            />
          </label>

          <div className="tx-filter-select-wrap">
            <select
              className="tx-filter-select"
              aria-label="Filter by category"
              value={categoryFilter}
              onChange={(e) => onChangeCategoryFilter(e.target.value)}
            >
              <option value="all">All categories ({totalCount})</option>
              {customCategories.map((cat) => (
                <option key={cat.id} value={cat.id}>
                  {cat.name} (Custom)
                </option>
              ))}
              {predefinedCategories.map((cat) => (
                <option key={cat.id} value={cat.id}>
                  {cat.name}
                </option>
              ))}
            </select>
            <img
              src={icons.selectChevron21}
              alt=""
              width={21}
              height={21}
              className="tx-filter-chevron icon-img"
            />
          </div>
        </div>
      </header>

      {/* Mobile Search & Filter Chips */}
      <div className="tx-mobile-controls mobile-only">
        <label className="tx-search-wrap tx-search-wrap-mobile">
          <span className="sr-only">Search merchant or category</span>
          <img
            src={icons.searchIcon}
            alt=""
            width={18}
            height={18}
            className="tx-search-icon icon-img"
          />
          <input
            type="search"
            className="tx-search-input tx-search-input-mobile"
            placeholder="Search merchant or category..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
          />
        </label>

        <div
          className="tx-filter-chips"
          role="tablist"
          aria-label="Category filters"
        >
          {mobileChips.map((chip) => {
            const isActive = categoryFilter === chip.id;
            return (
              <button
                key={chip.id}
                type="button"
                role="tab"
                aria-selected={isActive}
                className={`tx-chip${isActive ? ' is-active' : ''}`}
                onClick={() => onChangeCategoryFilter(chip.id)}
              >
                {chip.label}
              </button>
            );
          })}
        </div>
      </div>

      {/* Desktop Table */}
      <section
        className={`tx-table-card desktop-only${isLoadingTx && txData ? ' is-refetching' : ''}`}
        aria-label="Transactions list"
      >
        <div className="tx-table-header">
          <div className="tx-col-merchant">Merchant &amp; AI reasoning</div>
          <div className="tx-col-date">Date</div>
          <div className="tx-col-category">Category</div>
          <div className="tx-col-amount">Amount</div>
        </div>

        <div className="tx-table-body">
          {items.length === 0 ? (
            <div className="tx-empty-state">
              {isEmptyDueToFilter
                ? 'No transactions match your current filter.'
                : `No expenses recorded for ${monthLabel}.`}
            </div>
          ) : (
            items.map((tx) => {
              const cat = tx.category;
              const isPickerOpen = openPickerTxId === tx.id;

              return (
                <div
                  key={tx.id}
                  className={`tx-table-row${isPickerOpen ? ' has-open-picker' : ''}`}
                >
                  <div className="tx-col-merchant">
                    <div className="tx-merchant-line">
                      <span className="tx-merchant-name">{tx.merchant}</span>
                      {tx.isCustomRule && (
                        <span className="badge-sage">Custom rule</span>
                      )}
                      {tx.isAuditFlagged && (
                        <span
                          className="audit-dot"
                          title="Flagged in Audit Inbox"
                          aria-label="Audit flagged"
                        />
                      )}
                    </div>
                    <p className="tx-reasoning">{tx.aiReasoning}</p>
                  </div>

                  <div className="tx-col-date">{formatIsoDate(tx.date)}</div>

                  <div className="tx-col-category">
                    <div className="tx-picker-anchor">
                      <button
                        type="button"
                        disabled={mutatingTxId === tx.id}
                        className={`tx-category-pill${isPickerOpen ? ' is-open' : ''}`}
                        aria-expanded={isPickerOpen}
                        onClick={() => {
                          setNewCategoryName('');
                          setCreateCategoryError(null);
                          setOpenPickerTxId(isPickerOpen ? null : tx.id);
                        }}
                      >
                        <span className="tx-pill-left">
                          <span
                            className="category-dot"
                            style={{
                              width: 10,
                              height: 10,
                              backgroundColor: cat.color,
                            }}
                          />
                          <span className="tx-pill-label">{cat.name}</span>
                        </span>
                        <img
                          src={icons.chevronDown}
                          alt=""
                          width={16}
                          height={16}
                          className="icon-img"
                        />
                      </button>

                      {isPickerOpen && renderCategoryPickerPopover(tx)}
                    </div>
                  </div>

                  <div className="tx-col-amount tabular-nums">
                    {formatCurrency(tx.amount, currency)}
                  </div>
                </div>
              );
            })
          )}
        </div>
      </section>

      {/* Mobile Cards */}
      <section
        className={`tx-mobile-list mobile-only${isLoadingTx && txData ? ' is-refetching' : ''}`}
        aria-label="Transactions list"
      >
        {items.length === 0 ? (
          <div className="tx-mobile-card tx-empty-state">
            {isEmptyDueToFilter
              ? 'No transactions match your current filter.'
              : `No expenses recorded for ${monthLabel}.`}
          </div>
        ) : (
          items.map((tx) => {
            const cat = tx.category;
            const isPickerOpen = openPickerTxId === tx.id;

            return (
              <article key={tx.id} className="tx-mobile-card">
                <div className="tx-mobile-card-top">
                  <div className="tx-mobile-card-info">
                    <div className="tx-merchant-line">
                      <span className="tx-merchant-name">{tx.merchant}</span>
                      {tx.isAuditFlagged && (
                        <span
                          className="audit-dot"
                          aria-label="Audit flagged"
                        />
                      )}
                    </div>
                    <span className="tx-mobile-date">
                      {formatIsoDate(tx.date)}
                      {tx.isCustomRule ? ' · Saved custom rule' : ''}
                    </span>
                  </div>
                  <span className="tx-mobile-amount tabular-nums">
                    {formatCurrency(tx.amount, currency)}
                  </span>
                </div>

                {tx.aiReasoning && (
                  <div className="tx-mobile-reasoning-box">
                    AI reasoning: {tx.aiReasoning}
                  </div>
                )}

                <div className="tx-mobile-card-footer">
                  <div className="tx-picker-anchor">
                    <button
                      type="button"
                      disabled={mutatingTxId === tx.id}
                      className={`tx-category-pill tx-category-pill-mobile${isPickerOpen ? ' is-open' : ''}`}
                      aria-expanded={isPickerOpen}
                      onClick={() => {
                        setNewCategoryName('');
                        setCreateCategoryError(null);
                        setOpenPickerTxId(isPickerOpen ? null : tx.id);
                      }}
                    >
                      <span className="tx-pill-left">
                        <span
                          className="category-dot"
                          style={{
                            width: 10,
                            height: 10,
                            backgroundColor: cat.color,
                          }}
                        />
                        <span className="tx-pill-label">
                          {cat.name}
                          {cat.isCustom ? ' (Custom)' : ''}
                        </span>
                      </span>
                      <img
                        src={icons.chevronDown}
                        alt=""
                        width={16}
                        height={16}
                        className="icon-img"
                      />
                    </button>

                    {isPickerOpen && renderCategoryPickerPopover(tx)}
                  </div>

                  <button
                    type="button"
                    className="tx-tap-to-change"
                    disabled={mutatingTxId === tx.id}
                    onClick={() => {
                      setNewCategoryName('');
                      setCreateCategoryError(null);
                      setOpenPickerTxId(isPickerOpen ? null : tx.id);
                    }}
                  >
                    Tap to change
                  </button>
                </div>
              </article>
            );
          })
        )}
      </section>
    </main>
  );
}
