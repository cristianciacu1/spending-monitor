import { useEffect } from 'react';
import { icons } from '../assets/icons';
import { formatEuro, MONTHS } from '../data/mockData';
import type { TransactionRecord } from '../data/mockData';
import type { Category, MonthKey } from '../types/ledger';
import './CategoryDrawer.css';

interface CategoryDrawerProps {
  categoryId: string | null;
  monthKey: MonthKey;
  categories: Category[];
  transactions: TransactionRecord[];
  onClose: () => void;
  onChangeTransactionCategory: (txId: string, newCategoryId: string) => void;
  onOpenFullTransactions: (categoryId: string) => void;
}

export function CategoryDrawer({
  categoryId,
  monthKey,
  categories,
  transactions,
  onClose,
  onChangeTransactionCategory,
  onOpenFullTransactions,
}: CategoryDrawerProps) {
  useEffect(() => {
    if (!categoryId) return;
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', handleKey);
    return () => window.removeEventListener('keydown', handleKey);
  }, [categoryId, onClose]);

  if (!categoryId) return null;

  const category = categories.find((c) => c.id === categoryId);
  if (!category) return null;

  const monthInfo = MONTHS.find((m) => m.key === monthKey) ?? MONTHS[MONTHS.length - 1];
  const monthTxs = transactions.filter(
    (t) => t.month === monthKey && !t.excludeFromBaseChart,
  );
  const totalMonthSpent = monthTxs.reduce((s, t) => s + t.amount, 0);

  const categoryTxs = monthTxs.filter((t) => t.categoryId === categoryId);
  const categoryTotal = categoryTxs.reduce((s, t) => s + t.amount, 0);
  const sharePct = totalMonthSpent > 0 ? (categoryTotal / totalMonthSpent) * 100 : 0;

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
            <span
              className="category-dot"
              style={{
                width: 14,
                height: 14,
                backgroundColor: category.color,
              }}
            />
            <div className="drawer-title-group">
              <h2 id="drawer-category-title" className="card-title">
                {category.name}
              </h2>
              <p className="drawer-subtitle desktop-only tabular-nums">
                {formatEuro(categoryTotal)} · {categoryTxs.length}{' '}
                {categoryTxs.length === 1 ? 'transaction' : 'transactions'} ·{' '}
                {sharePct.toFixed(1)}% of {monthInfo.shortLabel} spend
              </p>
              <p className="drawer-subtitle mobile-only tabular-nums">
                {formatEuro(categoryTotal)} · {categoryTxs.length}{' '}
                {categoryTxs.length === 1 ? 'transaction' : 'transactions'}
              </p>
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
          {categoryTxs.length === 0 ? (
            <div className="drawer-empty">
              No transactions remaining in {category.name} for {monthInfo.label}.
            </div>
          ) : (
            categoryTxs.map((tx) => (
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
                    {tx.date} · {tx.shortReasoning ?? tx.aiReasoning}
                  </p>
                  <p className="drawer-tx-meta mobile-only">
                    {tx.date}
                    {tx.isAuditFlagged ? ' · Audit flagged' : ''}
                  </p>

                  <div className="drawer-select-wrap">
                    <select
                      className="drawer-category-select"
                      value={tx.categoryId}
                      aria-label={`Category for ${tx.merchant}`}
                      onChange={(e) =>
                        onChangeTransactionCategory(tx.id, e.target.value)
                      }
                    >
                      {categories.map((cat) => (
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
                  {formatEuro(tx.amount)}
                </div>
              </div>
            ))
          )}
        </div>

        <footer className="drawer-footer">
          <button
            type="button"
            className="drawer-footer-link"
            onClick={() => onOpenFullTransactions(category.id)}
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
