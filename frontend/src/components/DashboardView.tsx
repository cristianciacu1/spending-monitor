import { useState } from 'react';
import { icons } from '../assets/icons';
import { formatEuro, MONTHS } from '../data/mockData';
import type { Category, ExcludedItem, MonthKey } from '../types/ledger';
import type { TransactionRecord } from '../data/mockData';
import { SpendingDonut, type DonutSegment } from './SpendingDonut';
import './DashboardView.css';

interface DashboardViewProps {
  monthKey: MonthKey;
  onChangeMonth: (monthKey: MonthKey) => void;
  monthlyTarget: number;
  categories: Category[];
  transactions: TransactionRecord[];
  excludedItems: ExcludedItem[];
  openAuditCount: number;
  onOpenAuditInbox: () => void;
  onOpenCategoryDrawer: (categoryId: string) => void;
}

export function DashboardView({
  monthKey,
  onChangeMonth,
  monthlyTarget,
  categories,
  transactions,
  excludedItems,
  openAuditCount,
  onOpenAuditInbox,
  onOpenCategoryDrawer,
}: DashboardViewProps) {
  const [selectedSliceId, setSelectedSliceId] = useState<string | null>(null);
  const [showExcluded, setShowExcluded] = useState(false);

  const monthIdx = MONTHS.findIndex((m) => m.key === monthKey);
  const currentMonth = MONTHS[monthIdx] ?? MONTHS[MONTHS.length - 1];

  const monthTransactions = transactions.filter(
    (t) => t.month === monthKey && !t.excludeFromBaseChart,
  );
  const monthExcluded = excludedItems.filter((e) => e.month === monthKey);

  const totalSpent = monthTransactions.reduce((sum, tx) => sum + tx.amount, 0);
  const targetRatio = monthlyTarget > 0 ? (totalSpent / monthlyTarget) * 100 : 0;
  const remaining = monthlyTarget - totalSpent;
  const isOnTrack = remaining >= 0;
  const progressWidth = Math.min(100, Math.max(0, targetRatio));

  // Aggregate by category sorted by spend desc
  const groupedMap = new Map<
    string,
    { amount: number; count: number; hasAuditFlag: boolean }
  >();

  for (const tx of monthTransactions) {
    const prev = groupedMap.get(tx.categoryId) ?? {
      amount: 0,
      count: 0,
      hasAuditFlag: false,
    };
    groupedMap.set(tx.categoryId, {
      amount: prev.amount + tx.amount,
      count: prev.count + 1,
      hasAuditFlag:
        prev.hasAuditFlag ||
        (Boolean(tx.isAuditFlagged) &&
          (tx.categoryId === 'dining' || tx.categoryId === 'subscriptions')),
    });
  }

  const categoryRows: (DonutSegment & { hasAuditFlag: boolean })[] = Array.from(
    groupedMap.entries(),
  )
    .map(([categoryId, data]) => {
      const cat = categories.find((c) => c.id === categoryId) ?? {
        id: categoryId,
        name: categoryId,
        shortName: categoryId,
        color: '#546e7a',
      };
      const pct = totalSpent > 0 ? (data.amount / totalSpent) * 100 : 0;
      return {
        categoryId: cat.id,
        name: cat.name,
        shortName: cat.shortName,
        color: cat.color,
        amount: Math.round(data.amount * 100) / 100,
        percentage: pct,
        transactionCount: data.count,
        hasAuditFlag: data.hasAuditFlag,
      };
    })
    .sort((a, b) => b.amount - a.amount);

  const handlePrevMonth = () => {
    if (monthIdx > 0) {
      setSelectedSliceId(null);
      onChangeMonth(MONTHS[monthIdx - 1].key);
    }
  };

  const handleNextMonth = () => {
    if (monthIdx < MONTHS.length - 1) {
      setSelectedSliceId(null);
      onChangeMonth(MONTHS[monthIdx + 1].key);
    }
  };

  return (
    <main className="dashboard-main">
      {/* 1. Month Selector + Monthly Summary Header */}
      <section className="summary-card" aria-label="Monthly spending summary">
        <div className="summary-top-row">
          <div className="month-switcher" role="group" aria-label="Month selector">
            <button
              type="button"
              className="month-arrow-btn"
              onClick={handlePrevMonth}
              disabled={monthIdx <= 0}
              aria-label="Previous month"
            >
              <img
                src={icons.chevronLeft}
                alt=""
                width={18}
                height={18}
                className="icon-img"
              />
            </button>
            <span className="month-label">{currentMonth.label}</span>
            <button
              type="button"
              className="month-arrow-btn"
              onClick={handleNextMonth}
              disabled={monthIdx >= MONTHS.length - 1}
              aria-label="Next month"
            >
              <img
                src={icons.chevronRight}
                alt=""
                width={18}
                height={18}
                className="icon-img"
              />
            </button>
          </div>

          <div className={isOnTrack ? 'badge-mint' : 'badge-over'}>
            <img
              src={icons.checkCircleDesktop}
              alt=""
              width={15}
              height={15}
              className="icon-img desktop-only"
            />
            <img
              src={icons.checkCircleMobile}
              alt=""
              width={14}
              height={14}
              className="icon-img mobile-only"
            />
            <span>{isOnTrack ? 'On track' : 'Over target'}</span>
          </div>
        </div>

        <div className="summary-metrics-grid">
          <div className="summary-total-col">
            <h1 className="summary-kicker">Total spent this month</h1>
            <div className="summary-amount-line">
              <span className="summary-hero-amount tabular-nums">
                {formatEuro(totalSpent)}
              </span>
              <span className="summary-target-pct-mobile mobile-only tabular-nums">
                {targetRatio.toFixed(1)}% of target
              </span>
              <span className="summary-target-copy desktop-only tabular-nums">
                of {formatEuro(monthlyTarget)} target —{' '}
                {isOnTrack
                  ? `${formatEuro(remaining)} remaining`
                  : `${formatEuro(Math.abs(remaining))} over`}
              </span>
            </div>
            <p className="summary-target-copy-mobile mobile-only tabular-nums">
              of {formatEuro(monthlyTarget)} target —{' '}
              {isOnTrack
                ? `${formatEuro(remaining)} remaining`
                : `${formatEuro(Math.abs(remaining))} over`}
            </p>
          </div>

          <div className="summary-progress-col">
            <div className="progress-labels desktop-only">
              <span>Monthly target progress</span>
              <span className="tabular-nums">{targetRatio.toFixed(1)}%</span>
            </div>
            <div
              className="progress-track"
              role="progressbar"
              aria-valuenow={Math.round(targetRatio)}
              aria-valuemin={0}
              aria-valuemax={100}
              aria-label="Monthly target progress"
            >
              <div
                className={`progress-fill${!isOnTrack ? ' is-over' : ''}`}
                style={{ width: `${progressWidth}%` }}
              />
            </div>
          </div>
        </div>
      </section>

      {/* 2. Audit Inbox Notification Banner */}
      {openAuditCount > 0 && (
        <section className="audit-banner" aria-label="Audit inbox notification">
          <div className="audit-banner-left">
            <span className="audit-dot audit-dot-lg" aria-hidden="true" />
            <p className="audit-banner-text desktop-only">
              <strong>
                {openAuditCount} spending{' '}
                {openAuditCount === 1 ? 'item' : 'items'}
              </strong>{' '}
              need a quick review based on your {currentMonth.shortLabel}{' '}
              statement.
            </p>
            <p className="audit-banner-text mobile-only">
              <strong>
                {openAuditCount} {openAuditCount === 1 ? 'item' : 'items'}
              </strong>{' '}
              need a quick review
            </p>
          </div>

          <button
            type="button"
            className="audit-banner-link"
            onClick={onOpenAuditInbox}
            aria-label="Review items in Audit Inbox"
          >
            <span className="desktop-only">Review items</span>
            <img
              src={icons.arrowRight}
              alt=""
              width={18}
              height={18}
              className="icon-img"
            />
          </button>
        </section>
      )}

      {/* 3. Spending Breakdown Grid */}
      <section
        className="breakdown-grid"
        aria-label="Spending breakdown by category"
      >
        <div className="breakdown-donut-col">
          <SpendingDonut
            segments={categoryRows}
            totalSpent={totalSpent}
            selectedCategoryId={selectedSliceId}
            onSelectCategory={setSelectedSliceId}
            onInspectCategory={onOpenCategoryDrawer}
          />
        </div>

        <article className="categories-card">
          <header className="categories-card-header">
            <h2 className="card-title">Categories</h2>
            <span className="categories-header-meta">
              {selectedSliceId ? (
                '1 selected'
              ) : (
                <>
                  <span className="desktop-only">Sorted by spend</span>
                  <span className="mobile-only">
                    {categoryRows.length} active
                  </span>
                </>
              )}
            </span>
          </header>

          <div className="categories-list">
            {categoryRows.map((row) => {
              const isHighlighted = selectedSliceId === row.categoryId;
              return (
                <button
                  key={row.categoryId}
                  type="button"
                  className={`category-row${isHighlighted ? ' is-highlighted' : ''}`}
                  onClick={() => onOpenCategoryDrawer(row.categoryId)}
                >
                  <div className="category-row-left">
                    <span
                      className="category-dot"
                      style={{
                        width: isHighlighted ? 14 : 12,
                        height: isHighlighted ? 14 : 12,
                        backgroundColor: row.color,
                      }}
                    />
                    <div className="category-row-info">
                      <div className="category-name-line">
                        <span className="category-name">{row.name}</span>
                        {row.hasAuditFlag && (
                          <>
                            <span className="badge-amber desktop-only">
                              Audit flag
                            </span>
                            <span
                              className="audit-dot mobile-only"
                              aria-label="Audit flag"
                            />
                          </>
                        )}
                      </div>
                      <span className="category-tx-count">
                        {row.transactionCount}{' '}
                        {row.transactionCount === 1
                          ? 'transaction'
                          : 'transactions'}
                        {isHighlighted ? ' · Tap to open' : ''}
                      </span>
                    </div>
                  </div>

                  <div className="category-row-right">
                    <div className="category-amounts">
                      <span className="category-amount tabular-nums">
                        {formatEuro(row.amount)}
                      </span>
                      <span className="category-pct tabular-nums">
                        {row.percentage.toFixed(1)}%
                      </span>
                    </div>
                    <img
                      src={
                        isHighlighted
                          ? icons.chevronRightDark
                          : icons.chevronRightMuted
                      }
                      alt=""
                      width={18}
                      height={18}
                      className="icon-img"
                    />
                  </div>
                </button>
              );
            })}
          </div>
        </article>
      </section>

      {/* 4. Excluded Items Disclosure */}
      <section className="excluded-section" aria-label="Excluded transactions">
        <button
          type="button"
          className="excluded-toggle-btn"
          onClick={() => setShowExcluded((v) => !v)}
          aria-expanded={showExcluded}
        >
          <img
            src={icons.eyeOff}
            alt=""
            width={16}
            height={16}
            className="icon-img"
          />
          <span className="desktop-only">
            View {monthExcluded.length} excluded items (income, refunds,
            internal transfers)
          </span>
          <span className="mobile-only">
            View {monthExcluded.length} excluded items (income, refunds,
            transfers)
          </span>
          <img
            src={icons.chevronDown}
            alt=""
            width={16}
            height={16}
            className={`icon-img desktop-only excluded-chevron${showExcluded ? ' is-open' : ''}`}
          />
        </button>

        {showExcluded && (
          <div className="excluded-panel">
            {monthExcluded.map((item) => (
              <div key={item.id} className="excluded-item-row">
                <div className="excluded-item-left">
                  <span className="excluded-item-merchant">{item.merchant}</span>
                  <span className="excluded-item-meta">
                    {item.date} · {item.type}
                  </span>
                </div>
                <span className="excluded-item-amount tabular-nums">
                  {item.type === 'Income' || item.type === 'Refund' ? '+' : ''}
                  {formatEuro(item.amount)}
                </span>
              </div>
            ))}
          </div>
        )}
      </section>
    </main>
  );
}
