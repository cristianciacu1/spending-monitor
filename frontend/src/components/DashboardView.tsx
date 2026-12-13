import { useEffect, useState } from 'react';
import { icons } from '../assets/icons';
import { apiClient, getErrorMessage, isAbortError } from '../lib/apiClient';
import {
  formatCurrency,
  formatIsoDate,
  formatIsoMonth,
  formatIsoMonthShort,
  formatSignedCurrency,
} from '../lib/formatters';
import type {
  IsoMonth,
  MonthExcludedResponse,
  MonthSummaryResponse,
} from '../types/api';
import { SpendingDonut } from './SpendingDonut';
import './DashboardView.css';

interface DashboardViewProps {
  activeMonth: IsoMonth | null;
  onChangeMonth: (monthKey: IsoMonth) => void;
  isMonthsLoading: boolean;
  monthsError: string | null;
  refreshTrigger: number;
  onOpenAuditInbox: () => void;
  onOpenCategoryDrawer: (categoryId: string) => void;
  onOpenUpload: () => void;
}

interface SummaryFetchState {
  settledKey: string | null;
  data: MonthSummaryResponse | null;
  error: string | null;
}

interface ExcludedFetchState {
  settledKey: string | null;
  data: MonthExcludedResponse | null;
  error: string | null;
}

const SKELETON_CATEGORY_ROWS = [
  { id: 'sk-1', nameWidth: '58%', countWidth: '34%', amtWidth: 74, pctWidth: 42 },
  { id: 'sk-2', nameWidth: '48%', countWidth: '30%', amtWidth: 68, pctWidth: 40 },
  { id: 'sk-3', nameWidth: '42%', countWidth: '28%', amtWidth: 64, pctWidth: 38 },
  { id: 'sk-4', nameWidth: '52%', countWidth: '32%', amtWidth: 60, pctWidth: 36 },
  { id: 'sk-5', nameWidth: '45%', countWidth: '26%', amtWidth: 56, pctWidth: 36 },
];

const SKELETON_LEGEND_ITEMS = [74, 58, 66, 70, 80, 62];

function DashboardSkeleton() {
  return (
    <main
      className="dashboard-main"
      aria-busy="true"
      aria-label="Loading dashboard"
    >
      {/* 1. Summary Card Skeleton */}
      <section className="summary-card" aria-hidden="true">
        <div className="summary-top-row">
          <span
            className="skeleton"
            style={{ width: 212, height: 40, borderRadius: 'var(--radius-sm)' }}
          />
          <span
            className="skeleton skeleton-pill"
            style={{ width: 92, height: 26 }}
          />
        </div>

        <div className="summary-metrics-grid">
          <div className="summary-total-col">
            <span className="skeleton" style={{ width: 152, height: 16 }} />
            <div className="summary-amount-line" style={{ marginTop: 6 }}>
              <span
                className="skeleton"
                style={{ width: 176, height: 44, borderRadius: 10 }}
              />
              <span
                className="skeleton desktop-only"
                style={{ width: 224, height: 20 }}
              />
            </div>
            <span
              className="skeleton mobile-only"
              style={{ width: 200, height: 16, marginTop: 4 }}
            />
          </div>

          <div className="summary-progress-col">
            <div className="progress-labels desktop-only">
              <span className="skeleton" style={{ width: 144, height: 14 }} />
              <span className="skeleton" style={{ width: 42, height: 14 }} />
            </div>
            <div className="progress-track">
              <span
                className="skeleton skeleton-pill"
                style={{ width: '100%', height: '100%' }}
              />
            </div>
          </div>
        </div>

        <div className="summary-cashflow-strip">
          <div className="cashflow-metric">
            <span className="skeleton" style={{ width: 48, height: 16 }} />
            <span className="skeleton" style={{ width: 112, height: 28 }} />
          </div>
          <div className="cashflow-metric cashflow-metric-saved">
            <span className="skeleton" style={{ width: 76, height: 16 }} />
            <div className="cashflow-value-row">
              <span className="skeleton" style={{ width: 112, height: 28 }} />
              <span
                className="skeleton skeleton-pill"
                style={{ width: 96, height: 20 }}
              />
            </div>
          </div>
        </div>
      </section>

      {/* 2. Breakdown Grid Skeleton */}
      <section className="breakdown-grid" aria-hidden="true">
        <div className="breakdown-donut-col">
          <article className="spending-donut-card">
            <header className="donut-card-header">
              <div className="donut-header-copy">
                <span className="skeleton" style={{ width: 118, height: 22 }} />
                <span
                  className="skeleton desktop-only"
                  style={{ width: 210, height: 15, marginTop: 6 }}
                />
              </div>
              <span className="skeleton" style={{ width: 96, height: 16 }} />
            </header>

            <div className="donut-stage">
              <div className="donut-skeleton-wrap">
                <div className="donut-skeleton-ring skeleton" />
                <div className="donut-skeleton-hole">
                  <span className="skeleton" style={{ width: 64, height: 14 }} />
                  <span
                    className="skeleton"
                    style={{ width: 96, height: 24, marginTop: 6 }}
                  />
                </div>
              </div>
            </div>

            <div className="donut-legend desktop-only">
              {SKELETON_LEGEND_ITEMS.map((width, idx) => (
                <div key={idx} className="donut-legend-skeleton-item">
                  <span className="donut-legend-left">
                    <span
                      className="skeleton skeleton-circle"
                      style={{ width: 10, height: 10 }}
                    />
                    <span
                      className="skeleton"
                      style={{ width, height: 14 }}
                    />
                  </span>
                  <span className="skeleton" style={{ width: 34, height: 14 }} />
                </div>
              ))}
            </div>
          </article>
        </div>

        <article className="categories-card">
          <header className="categories-card-header">
            <span className="skeleton" style={{ width: 102, height: 22 }} />
            <span className="skeleton" style={{ width: 88, height: 16 }} />
          </header>

          <div className="categories-list">
            {SKELETON_CATEGORY_ROWS.map((row) => (
              <div key={row.id} className="category-row category-row-skeleton">
                <div className="category-row-left">
                  <span
                    className="skeleton skeleton-circle"
                    style={{ width: 12, height: 12 }}
                  />
                  <div className="category-row-info" style={{ flex: 1 }}>
                    <span
                      className="skeleton"
                      style={{ width: row.nameWidth, height: 18 }}
                    />
                    <span
                      className="skeleton"
                      style={{
                        width: row.countWidth,
                        height: 14,
                        marginTop: 4,
                      }}
                    />
                  </div>
                </div>
                <div className="category-row-right">
                  <div className="category-amounts">
                    <span
                      className="skeleton"
                      style={{ width: row.amtWidth, height: 18 }}
                    />
                    <span
                      className="skeleton"
                      style={{ width: row.pctWidth, height: 14, marginTop: 4 }}
                    />
                  </div>
                </div>
              </div>
            ))}
          </div>
        </article>
      </section>
    </main>
  );
}

export function DashboardView({
  activeMonth,
  onChangeMonth,
  isMonthsLoading,
  monthsError,
  refreshTrigger,
  onOpenAuditInbox,
  onOpenCategoryDrawer,
  onOpenUpload,
}: DashboardViewProps) {
  const [summaryReloadNonce, setSummaryReloadNonce] = useState(0);
  const [summaryState, setSummaryState] = useState<SummaryFetchState>({
    settledKey: null,
    data: null,
    error: null,
  });

  // Month-scoped UI selections (automatically reset when activeMonth changes)
  const [sliceSelection, setSliceSelection] = useState<{
    month: IsoMonth;
    categoryId: string | null;
  } | null>(null);
  const [excludedToggle, setExcludedToggle] = useState<{
    month: IsoMonth;
    open: boolean;
  } | null>(null);

  const [excludedState, setExcludedState] = useState<ExcludedFetchState>({
    settledKey: null,
    data: null,
    error: null,
  });

  const selectedSliceId =
    activeMonth && sliceSelection?.month === activeMonth
      ? sliceSelection.categoryId
      : null;
  const showExcluded =
    Boolean(activeMonth) &&
    excludedToggle?.month === activeMonth &&
    excludedToggle.open;

  const summaryRequestKey = activeMonth
    ? `${activeMonth}:${refreshTrigger}:${summaryReloadNonce}`
    : null;

  // Fetch monthly summary whenever activeMonth or refreshTrigger changes
  useEffect(() => {
    if (!activeMonth || !summaryRequestKey) return;

    const controller = new AbortController();

    apiClient
      .getMonthSummary(activeMonth, controller.signal)
      .then((response) => {
        if (controller.signal.aborted) return;
        setSummaryState({
          settledKey: summaryRequestKey,
          data: response,
          error: null,
        });
      })
      .catch((error: unknown) => {
        if (isAbortError(error) || controller.signal.aborted) return;
        setSummaryState((prev) => ({
          settledKey: summaryRequestKey,
          data: prev.data?.month === activeMonth ? prev.data : null,
          error: getErrorMessage(
            error,
            'Unable to load monthly spending summary.',
          ),
        }));
      });

    return () => {
      controller.abort();
    };
  }, [activeMonth, summaryRequestKey]);

  // Silently retry summary on window focus if last fetch failed
  useEffect(() => {
    if (!summaryState.error) return;
    const handleFocus = () => {
      setSummaryReloadNonce((n) => n + 1);
    };
    window.addEventListener('focus', handleFocus);
    return () => window.removeEventListener('focus', handleFocus);
  }, [summaryState.error]);

  const excludedRequestKey =
    showExcluded && activeMonth ? `${activeMonth}:${refreshTrigger}` : null;

  // Lazy-fetch excluded items only when the user expands the panel
  useEffect(() => {
    if (!activeMonth || !excludedRequestKey) return;
    if (excludedState.settledKey === excludedRequestKey) return;

    const controller = new AbortController();

    apiClient
      .getMonthExcluded(activeMonth, controller.signal)
      .then((response) => {
        if (controller.signal.aborted) return;
        setExcludedState({
          settledKey: excludedRequestKey,
          data: response,
          error: null,
        });
      })
      .catch((error: unknown) => {
        if (isAbortError(error) || controller.signal.aborted) return;
        setExcludedState({
          settledKey: excludedRequestKey,
          data: null,
          error: getErrorMessage(error, 'Unable to load excluded items.'),
        });
      });

    return () => {
      controller.abort();
    };
  }, [activeMonth, excludedRequestKey, excludedState.settledKey]);

  // Show shimmer skeleton placeholders while loading OR if backend is unreachable
  if (isMonthsLoading || monthsError) {
    return <DashboardSkeleton />;
  }

  // Brand-new user with 0 statements / 0 months (confirmed by backend)
  if (!activeMonth) {
    return (
      <main className="dashboard-main">
        <section
          className="state-card state-card-welcome"
          aria-label="Get started with Ledgerly"
        >
          <span className="state-card-icon" aria-hidden="true">
            <img
              src={icons.navUpload}
              alt=""
              width={24}
              height={24}
              className="icon-img"
            />
          </span>
          <h1 className="state-card-title">Upload your first bank statement</h1>
          <p className="state-card-subtitle">
            Import a PDF statement from your bank to see your monthly spending
            mix, track progress against your budget target, and inspect
            categorized expenses.
          </p>
          <button
            type="button"
            className="btn-primary"
            onClick={onOpenUpload}
          >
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

  const isSummaryLoading =
    summaryRequestKey !== null && summaryState.settledKey !== summaryRequestKey;
  const summary = summaryState.data;
  const summaryError = summaryState.error;

  if (!summary && (isSummaryLoading || summaryError)) {
    return <DashboardSkeleton />;
  }

  if (!summary) {
    return <DashboardSkeleton />;
  }

  const { budget, cashflow, counts, navigation, categoryBreakdown, currency } =
    summary;
  const monthLabel = formatIsoMonth(summary.month);
  const monthShortLabel = formatIsoMonthShort(summary.month);
  const effectiveSelectedSliceId = categoryBreakdown.some(
    (row) => row.category.id === selectedSliceId,
  )
    ? selectedSliceId
    : null;

  const isOnTrack = budget.status === 'on_track';
  const isOverBudget = budget.status === 'over_budget';

  const targetCopy =
    budget.status === 'no_budget' || budget.target === null
      ? 'No monthly target set for this month'
      : isOverBudget
        ? `of ${formatCurrency(budget.target, currency)} target — ${formatCurrency(budget.overBy ?? 0, currency)} over`
        : `of ${formatCurrency(budget.target, currency)} target — ${formatCurrency(budget.remaining ?? 0, currency)} remaining`;

  const isExcludedLoading =
    excludedRequestKey !== null &&
    excludedState.settledKey !== excludedRequestKey;
  const excludedData =
    excludedState.data?.month === activeMonth ? excludedState.data : null;
  const excludedError =
    excludedState.settledKey === excludedRequestKey
      ? excludedState.error
      : null;

  const handleSelectCategory = (categoryId: string | null) => {
    setSliceSelection({ month: activeMonth, categoryId });
  };

  const handleToggleExcluded = () => {
    setExcludedToggle({ month: activeMonth, open: !showExcluded });
  };

  const handlePrevMonth = () => {
    if (navigation.prevMonth) {
      onChangeMonth(navigation.prevMonth);
    }
  };

  const handleNextMonth = () => {
    if (navigation.nextMonth) {
      onChangeMonth(navigation.nextMonth);
    }
  };

  return (
    <main className={`dashboard-main${isSummaryLoading ? ' is-refetching' : ''}`}>
      {/* 1. Month Selector + Monthly Summary Header */}
      <section className="summary-card" aria-label="Monthly spending summary">
        <div className="summary-top-row">
          <div className="month-switcher" role="group" aria-label="Month selector">
            <button
              type="button"
              className="month-arrow-btn"
              onClick={handlePrevMonth}
              disabled={!navigation.prevMonth || isSummaryLoading}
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
            <span className="month-label">{monthLabel}</span>
            <button
              type="button"
              className="month-arrow-btn"
              onClick={handleNextMonth}
              disabled={!navigation.nextMonth || isSummaryLoading}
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

          {budget.status === 'no_budget' ? (
            <div className="badge-sage">No budget set</div>
          ) : (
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
          )}
        </div>

        <div className="summary-metrics-grid">
          <div className="summary-total-col">
            <h1 className="summary-kicker">Total spent this month</h1>
            <div className="summary-amount-line">
              <span className="summary-hero-amount tabular-nums">
                {formatCurrency(budget.spent, currency)}
              </span>
              {budget.spentPercentage !== null && (
                <span className="summary-target-pct-mobile mobile-only tabular-nums">
                  {budget.spentPercentage.toFixed(1)}% of target
                </span>
              )}
              <span className="summary-target-copy desktop-only tabular-nums">
                {targetCopy}
              </span>
            </div>
            <p className="summary-target-copy-mobile mobile-only tabular-nums">
              {targetCopy}
            </p>
          </div>

          <div className="summary-progress-col">
            <div className="progress-labels desktop-only">
              <span>Monthly target progress</span>
              <span className="tabular-nums">
                {budget.spentPercentage !== null
                  ? `${budget.spentPercentage.toFixed(1)}%`
                  : '—'}
              </span>
            </div>
            <div
              className="progress-track"
              role="progressbar"
              aria-valuenow={Math.round(budget.progressBarPercentage)}
              aria-valuemin={0}
              aria-valuemax={100}
              aria-label="Monthly target progress"
            >
              <div
                className={`progress-fill${isOverBudget ? ' is-over' : ''}`}
                style={{ width: `${budget.progressBarPercentage}%` }}
              />
            </div>
          </div>
        </div>

        {cashflow.status !== 'no_income' &&
          cashflow.income > 0 &&
          cashflow.saved !== null && (
            <div
              className="summary-cashflow-strip"
              aria-label="Monthly income and net savings"
            >
              <div className="cashflow-metric">
                <span className="cashflow-label">Income</span>
                <span className="cashflow-amount cashflow-income-amount tabular-nums">
                  {formatSignedCurrency(cashflow.income, currency)}
                </span>
              </div>

              <div className="cashflow-metric cashflow-metric-saved">
                <span className="cashflow-label">
                  <span className="desktop-only">Saved</span>
                  <span className="mobile-only">Saved of income</span>
                </span>
                <div className="cashflow-value-row">
                  <span className="cashflow-amount cashflow-saved-amount tabular-nums">
                    {formatSignedCurrency(cashflow.saved, currency)}
                  </span>
                  {cashflow.savingsRatePercentage !== null && (
                    <span
                      className={`cashflow-rate-pill tabular-nums ${
                        cashflow.status === 'deficit'
                          ? 'is-deficit'
                          : cashflow.status === 'break_even'
                            ? 'is-neutral'
                            : 'is-positive'
                      }`}
                    >
                      <span className="desktop-only">
                        {cashflow.savingsRatePercentage.toFixed(1)}% of income
                      </span>
                      <span className="mobile-only">
                        {cashflow.savingsRatePercentage.toFixed(1)}%
                      </span>
                    </span>
                  )}
                </div>
              </div>
            </div>
          )}
      </section>

      {/* 2. Audit Inbox Notification Banner (hidden when openAudits === 0) */}
      {counts.openAudits > 0 && (
        <section className="audit-banner" aria-label="Audit inbox notification">
          <div className="audit-banner-left">
            <span className="audit-dot audit-dot-lg" aria-hidden="true" />
            <p className="audit-banner-text desktop-only">
              <strong>
                {counts.openAudits} spending{' '}
                {counts.openAudits === 1 ? 'item' : 'items'}
              </strong>{' '}
              need a quick review based on your {monthShortLabel} statement.
            </p>
            <p className="audit-banner-text mobile-only">
              <strong>
                {counts.openAudits}{' '}
                {counts.openAudits === 1 ? 'item' : 'items'}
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
            segments={categoryBreakdown}
            totalSpent={budget.spent}
            currency={currency}
            selectedCategoryId={effectiveSelectedSliceId}
            onSelectCategory={handleSelectCategory}
            onInspectCategory={onOpenCategoryDrawer}
          />
        </div>

        <article className="categories-card">
          <header className="categories-card-header">
            <h2 className="card-title">Categories</h2>
            <span className="categories-header-meta">
              {effectiveSelectedSliceId ? (
                '1 selected'
              ) : (
                <>
                  <span className="desktop-only">Sorted by spend</span>
                  <span className="mobile-only">
                    {categoryBreakdown.length} active
                  </span>
                </>
              )}
            </span>
          </header>

          {categoryBreakdown.length === 0 ? (
            <div className="categories-empty-state">
              No categorized expenses recorded for {monthLabel}.
            </div>
          ) : (
            <div className="categories-list">
              {categoryBreakdown.map((row) => {
                const isHighlighted =
                  effectiveSelectedSliceId === row.category.id;
                return (
                  <button
                    key={row.category.id}
                    type="button"
                    className={`category-row${isHighlighted ? ' is-highlighted' : ''}`}
                    onClick={() => onOpenCategoryDrawer(row.category.id)}
                  >
                    <div className="category-row-left">
                      <span
                        className="category-dot"
                        style={{
                          width: isHighlighted ? 14 : 12,
                          height: isHighlighted ? 14 : 12,
                          backgroundColor: row.category.color,
                        }}
                      />
                      <div className="category-row-info">
                        <div className="category-name-line">
                          <span className="category-name">
                            {row.category.name}
                          </span>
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
                          {formatCurrency(row.spent, currency)}
                        </span>
                        <span className="category-pct tabular-nums">
                          {row.sharePercentage.toFixed(1)}%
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
          )}
        </article>
      </section>

      {/* 4. Excluded Items Disclosure (lazy-loaded on expand) */}
      {counts.excluded > 0 && (
        <section className="excluded-section" aria-label="Excluded transactions">
          <button
            type="button"
            className="excluded-toggle-btn"
            onClick={handleToggleExcluded}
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
              View {counts.excluded} excluded{' '}
              {counts.excluded === 1 ? 'item' : 'items'} (income, refunds,
              internal transfers)
            </span>
            <span className="mobile-only">
              View {counts.excluded} excluded{' '}
              {counts.excluded === 1 ? 'item' : 'items'} (income, refunds,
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
              {isExcludedLoading || excludedError ? (
                [1, 2, 3].map((idx) => (
                  <div key={idx} className="excluded-item-row" aria-hidden="true">
                    <div className="excluded-item-left" style={{ gap: 6 }}>
                      <span
                        className="skeleton"
                        style={{ width: 140 + idx * 18, height: 15 }}
                      />
                      <span
                        className="skeleton"
                        style={{ width: 96, height: 12 }}
                      />
                    </div>
                    <span
                      className="skeleton"
                      style={{ width: 68, height: 16 }}
                    />
                  </div>
                ))
              ) : !excludedData || excludedData.items.length === 0 ? (
                <div className="excluded-panel-status">
                  No excluded items for {monthLabel}.
                </div>
              ) : (
                excludedData.items.map((item) => (
                  <div key={item.id} className="excluded-item-row">
                    <div className="excluded-item-left">
                      <span className="excluded-item-merchant">
                        {item.merchant}
                      </span>
                      <span className="excluded-item-meta">
                        {formatIsoDate(item.date)} · {item.typeLabel}
                      </span>
                    </div>
                    <span className="excluded-item-amount tabular-nums">
                      {item.displaySign}
                      {formatCurrency(item.amount, excludedData.currency)}
                    </span>
                  </div>
                ))
              )}
            </div>
          )}
        </section>
      )}
    </main>
  );
}
