import { useEffect, useState } from 'react';
import { icons } from '../assets/icons';
import { apiClient, getErrorMessage, isAbortError } from '../lib/apiClient';
import {
  formatCurrency,
  formatIsoDate,
  formatIsoMonth,
  formatIsoMonthShort,
} from '../lib/formatters';
import type {
  CategoriesCatalogResponse,
  IsoMonth,
  MonthTransactionsResponse,
} from '../types/api';
import './CategoryDrawer.css';

interface CategoryDrawerProps {
  categoryId: string | null;
  monthKey: IsoMonth | null;
  categoriesCatalog: CategoriesCatalogResponse | null;
  onClose: () => void;
  onTransactionUpdated: () => void;
  onOpenFullTransactions: (categoryId: string) => void;
  onShowToast: (msg: string) => void;
}

interface DrawerFetchState {
  settledKey: string | null;
  categoryId: string | null;
  monthKey: IsoMonth | null;
  data: MonthTransactionsResponse | null;
  error: string | null;
}

const DRAWER_SKELETON_ROWS = [
  { id: 'dsk-1', titleWidth: '58%', metaWidth: '76%', amtWidth: 62 },
  { id: 'dsk-2', titleWidth: '46%', metaWidth: '68%', amtWidth: 54 },
  { id: 'dsk-3', titleWidth: '62%', metaWidth: '72%', amtWidth: 68 },
  { id: 'dsk-4', titleWidth: '50%', metaWidth: '62%', amtWidth: 58 },
];

export function CategoryDrawer({
  categoryId,
  monthKey,
  categoriesCatalog,
  onClose,
  onTransactionUpdated,
  onOpenFullTransactions,
  onShowToast,
}: CategoryDrawerProps) {
  const [reloadNonce, setReloadNonce] = useState(0);
  const [drawerState, setDrawerState] = useState<DrawerFetchState>({
    settledKey: null,
    categoryId: null,
    monthKey: null,
    data: null,
    error: null,
  });
  const [updatingTxId, setUpdatingTxId] = useState<string | null>(null);

  useEffect(() => {
    if (!categoryId) return;
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', handleKey);
    return () => window.removeEventListener('keydown', handleKey);
  }, [categoryId, onClose]);

  const requestKey =
    categoryId && monthKey ? `${monthKey}:${categoryId}:${reloadNonce}` : null;

  useEffect(() => {
    if (!categoryId || !monthKey || !requestKey) return;

    const controller = new AbortController();

    apiClient
      .getMonthTransactions(monthKey, { categoryId }, controller.signal)
      .then((response) => {
        if (controller.signal.aborted) return;
        setDrawerState({
          settledKey: requestKey,
          categoryId,
          monthKey,
          data: response,
          error: null,
        });
      })
      .catch((err: unknown) => {
        if (isAbortError(err) || controller.signal.aborted) return;
        setDrawerState({
          settledKey: requestKey,
          categoryId,
          monthKey,
          data: null,
          error: getErrorMessage(
            err,
            'Unable to load transactions for this category.',
          ),
        });
      });

    return () => {
      controller.abort();
    };
  }, [categoryId, monthKey, requestKey]);

  if (!categoryId || !monthKey) return null;

  const isSameScope =
    drawerState.categoryId === categoryId && drawerState.monthKey === monthKey;
  const data = isSameScope ? drawerState.data : null;
  const error = isSameScope ? drawerState.error : null;
  const isLoading = requestKey !== null && drawerState.settledKey !== requestKey;

  const allCategories = categoriesCatalog
    ? [...categoriesCatalog.custom, ...categoriesCatalog.predefined]
    : [];
  const fallbackCategory =
    allCategories.find((c) => c.id === categoryId) ?? null;
  const categorySummary = data?.categorySummary ?? null;
  const headerCategory = categorySummary?.category ?? fallbackCategory;

  const monthLabel = formatIsoMonth(monthKey);
  const monthShortLabel = formatIsoMonthShort(monthKey);

  const handleCategoryChange = async (txId: string, newCategoryId: string) => {
    setUpdatingTxId(txId);
    try {
      const updated = await apiClient.updateTransactionCategory(txId, {
        categoryId: newCategoryId,
      });
      onShowToast(`Moved transaction to ${updated.category.name}`);
      setReloadNonce((n) => n + 1);
      onTransactionUpdated();
    } catch (err: unknown) {
      onShowToast(
        getErrorMessage(err, 'Unable to update transaction category.'),
      );
    } finally {
      setUpdatingTxId((cur) => (cur === txId ? null : cur));
    }
  };

  return (
    <div
      className="drawer-scrim"
      role="presentation"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        className="category-drawer"
        role="dialog"
        aria-modal="true"
        aria-labelledby="drawer-category-title"
      >
        {/* Mobile drag handle */}
        <div className="drawer-drag-handle mobile-only" aria-hidden="true">
          <span className="drawer-drag-pill" />
        </div>

        <header className="drawer-header">
          <div className="drawer-header-left">
            {headerCategory && (
              <span
                className="category-dot"
                style={{
                  width: 14,
                  height: 14,
                  backgroundColor: headerCategory.color,
                }}
              />
            )}
            <div className="drawer-title-group">
              <h2 id="drawer-category-title" className="card-title">
                {headerCategory?.name ?? 'Category'}
              </h2>
              {categorySummary && data ? (
                <>
                  <p className="drawer-subtitle desktop-only tabular-nums">
                    {formatCurrency(categorySummary.spent, data.currency)} ·{' '}
                    {categorySummary.transactionCount}{' '}
                    {categorySummary.transactionCount === 1
                      ? 'transaction'
                      : 'transactions'}{' '}
                    · {categorySummary.sharePercentage.toFixed(1)}% of{' '}
                    {monthShortLabel} spend
                  </p>
                  <p className="drawer-subtitle mobile-only tabular-nums">
                    {formatCurrency(categorySummary.spent, data.currency)} ·{' '}
                    {categorySummary.transactionCount}{' '}
                    {categorySummary.transactionCount === 1
                      ? 'transaction'
                      : 'transactions'}
                  </p>
                </>
              ) : (
                <span
                  className="skeleton"
                  style={{ width: 210, height: 14, marginTop: 4 }}
                  aria-hidden="true"
                />
              )}
            </div>
          </div>

          <button
            type="button"
            className="drawer-close-btn"
            onClick={onClose}
            aria-label="Close category transactions"
          >
            <img
              src={icons.closeIcon}
              alt=""
              width={20}
              height={20}
              className="icon-img"
            />
          </button>
        </header>

        <div className="drawer-body">
          {!data && (isLoading || error) ? (
            DRAWER_SKELETON_ROWS.map((row) => (
              <div key={row.id} className="drawer-tx-row" aria-hidden="true">
                <div className="drawer-tx-left" style={{ gap: 8 }}>
                  <span
                    className="skeleton"
                    style={{ width: row.titleWidth, height: 18 }}
                  />
                  <span
                    className="skeleton"
                    style={{ width: row.metaWidth, height: 14 }}
                  />
                  <span
                    className="skeleton"
                    style={{ width: 180, height: 28, marginTop: 2 }}
                  />
                </div>
                <span
                  className="skeleton"
                  style={{ width: row.amtWidth, height: 18 }}
                />
              </div>
            ))
          ) : !data || data.items.length === 0 ? (
            <div className="drawer-empty">
              No transactions remaining in{' '}
              {headerCategory?.name ?? 'this category'} for {monthLabel}.
            </div>
          ) : (
            data.items.map((tx) => {
              const selectOptions =
                allCategories.length > 0 ? allCategories : [tx.category];
              return (
                <div key={tx.id} className="drawer-tx-row">
                  <div className="drawer-tx-left">
                    <div className="drawer-tx-title-line">
                      <span className="drawer-tx-merchant">{tx.merchant}</span>
                      {tx.isAuditFlagged && (
                        <>
                          <span className="badge-amber desktop-only">
                            Audit flag
                          </span>
                          <span
                            className="audit-dot mobile-only"
                            aria-label="Audit flagged"
                          />
                        </>
                      )}
                    </div>

                    <p className="drawer-tx-meta desktop-only">
                      {formatIsoDate(tx.date)} ·{' '}
                      {tx.shortReasoning ?? tx.aiReasoning}
                    </p>
                    <p className="drawer-tx-meta mobile-only">
                      {formatIsoDate(tx.date)}
                      {tx.isAuditFlagged ? ' · Audit flagged' : ''}
                    </p>

                    <div className="drawer-select-wrap">
                      <select
                        className="drawer-category-select"
                        value={tx.category.id}
                        disabled={updatingTxId === tx.id}
                        aria-label={`Category for ${tx.merchant}`}
                        onChange={(e) =>
                          handleCategoryChange(tx.id, e.target.value)
                        }
                      >
                        {selectOptions.map((cat) => (
                          <option key={cat.id} value={cat.id}>
                            {cat.name}
                            {cat.isCustom ? ' (Custom)' : ''}
                          </option>
                        ))}
                      </select>
                      <img
                        src={icons.selectChevron18}
                        alt=""
                        width={18}
                        height={18}
                        className="drawer-select-chevron icon-img"
                      />
                    </div>
                  </div>

                  <div className="drawer-tx-amount tabular-nums">
                    {formatCurrency(tx.amount, data.currency)}
                  </div>
                </div>
              );
            })
          )}
        </div>

        <footer className="drawer-footer">
          <button
            type="button"
            className="drawer-footer-link"
            onClick={() => onOpenFullTransactions(categoryId)}
          >
            <span className="desktop-only">Open full Transactions tab →</span>
            <span className="mobile-only">See all in Transactions →</span>
          </button>

          <button type="button" className="btn-primary" onClick={onClose}>
            Done
          </button>
        </footer>
      </div>
    </div>
  );
}
