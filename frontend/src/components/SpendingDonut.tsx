import { icons } from '../assets/icons';
import { formatCurrency } from '../lib/formatters';
import type { CategorySpendSummary, CurrencyCode } from '../types/api';
import './SpendingDonut.css';

interface SpendingDonutProps {
  segments: CategorySpendSummary[];
  totalSpent: number;
  currency: CurrencyCode;
  selectedCategoryId: string | null;
  onSelectCategory: (categoryId: string | null) => void;
  onInspectCategory: (categoryId: string) => void;
}

export function SpendingDonut({
  segments,
  totalSpent,
  currency,
  selectedCategoryId,
  onSelectCategory,
  onInspectCategory,
}: SpendingDonutProps) {
  const size = 224;
  const center = size / 2;
  const radius = 84;
  const baseStroke = 28;
  const selectedStroke = 34;
  const circumference = 2 * Math.PI * radius;

  const selectedSegment =
    segments.find((s) => s.category.id === selectedCategoryId) ?? null;

  // Pure visual SVG geometry derived from backend sharePercentage values
  const shareSum = segments.reduce((sum, seg) => sum + seg.sharePercentage, 0);
  const arcs = segments.reduce<
    (CategorySpendSummary & { dashLength: number; offset: number })[]
  >((acc, seg) => {
    const prevCumulative =
      acc.length > 0
        ? -acc[acc.length - 1].offset + acc[acc.length - 1].dashLength
        : 0;
    const fraction = shareSum > 0 ? seg.sharePercentage / shareSum : 0;
    const dashLength = fraction * circumference;
    acc.push({
      ...seg,
      dashLength,
      offset: -prevCumulative,
    });
    return acc;
  }, []);

  // Top 6 categories shown in desktop compact legend (matching Figma)
  const legendSegments = segments.slice(0, 6);

  return (
    <article className="spending-donut-card">
      <header className="donut-card-header">
        <div className="donut-header-copy">
          <h2 className="card-title">Spending mix</h2>
          <p className="donut-subtitle desktop-only">
            Click a category row to inspect transactions
          </p>
        </div>

        {selectedSegment ? (
          <button
            type="button"
            className="reset-selection-btn"
            onClick={() => onSelectCategory(null)}
          >
            Reset selection
          </button>
        ) : (
          <>
            <span className="donut-meta desktop-only">
              {segments.length}{' '}
              {segments.length === 1 ? 'active category' : 'active categories'}
            </span>
            <span className="donut-meta mobile-only">
              {segments.length > 0 ? 'Tap a slice' : 'No expenses'}
            </span>
          </>
        )}
      </header>

      <div className="donut-stage">
        <div className="donut-wrapper">
          <svg
            className="donut-svg"
            viewBox={`0 0 ${size} ${size}`}
            role="img"
            aria-label="Donut chart of monthly spending by category"
          >
            <g transform={`rotate(-90 ${center} ${center})`}>
              {arcs.length === 0 ? (
                <circle
                  cx={center}
                  cy={center}
                  r={radius}
                  fill="none"
                  stroke="var(--bg-muted)"
                  strokeWidth={baseStroke}
                />
              ) : (
                arcs.map((arc) => {
                  const isSelected = arc.category.id === selectedCategoryId;
                  const isDimmed = selectedCategoryId !== null && !isSelected;
                  return (
                    <circle
                      key={arc.category.id}
                      cx={center}
                      cy={center}
                      r={radius}
                      fill="none"
                      stroke={arc.category.color}
                      strokeWidth={isSelected ? selectedStroke : baseStroke}
                      strokeDasharray={`${arc.dashLength} ${circumference}`}
                      strokeDashoffset={arc.offset}
                      className={`donut-slice${isSelected ? ' is-selected' : ''}${isDimmed ? ' is-dimmed' : ''}`}
                      onClick={() =>
                        onSelectCategory(isSelected ? null : arc.category.id)
                      }
                      role="button"
                      tabIndex={0}
                      aria-label={`${arc.category.name}: ${formatCurrency(arc.spent, currency)} (${arc.sharePercentage.toFixed(1)}%)`}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter' || e.key === ' ') {
                          e.preventDefault();
                          onSelectCategory(isSelected ? null : arc.category.id);
                        }
                      }}
                    />
                  );
                })
              )}
            </g>
          </svg>

          <div className="donut-center-readout">
            {selectedSegment ? (
              <>
                <div className="donut-selected-label">
                  <span
                    className="category-dot"
                    style={{
                      width: 8,
                      height: 8,
                      backgroundColor: selectedSegment.category.color,
                    }}
                  />
                  <span>{selectedSegment.category.name}</span>
                </div>
                <div className="donut-selected-amount tabular-nums">
                  {formatCurrency(selectedSegment.spent, currency)}
                </div>
                <div className="donut-selected-meta tabular-nums">
                  {selectedSegment.sharePercentage.toFixed(1)}% ·{' '}
                  {selectedSegment.transactionCount}{' '}
                  {selectedSegment.transactionCount === 1 ? 'item' : 'items'}
                </div>
              </>
            ) : (
              <>
                <div className="donut-total-label">Total spent</div>
                <div className="donut-total-amount tabular-nums">
                  {formatCurrency(totalSpent, currency)}
                </div>
              </>
            )}
          </div>
        </div>
      </div>

      {selectedSegment ? (
        <button
          type="button"
          className="donut-inspect-bar"
          onClick={() => onInspectCategory(selectedSegment.category.id)}
        >
          <span>
            Inspect {selectedSegment.transactionCount}{' '}
            {selectedSegment.category.name}{' '}
            {selectedSegment.transactionCount === 1 ? 'item' : 'items'}
          </span>
          <img
            src={icons.arrowRight}
            alt=""
            width={18}
            height={18}
            className="icon-img"
          />
        </button>
      ) : legendSegments.length > 0 ? (
        <div className="donut-legend desktop-only">
          {legendSegments.map((seg) => (
            <button
              key={seg.category.id}
              type="button"
              className="donut-legend-item"
              onClick={() => onSelectCategory(seg.category.id)}
            >
              <span className="donut-legend-left">
                <span
                  className="category-dot"
                  style={{
                    width: 10,
                    height: 10,
                    backgroundColor: seg.category.color,
                  }}
                />
                <span className="donut-legend-name">
                  {seg.category.shortName}
                </span>
              </span>
              <span className="donut-legend-pct tabular-nums">
                {seg.sharePercentage.toFixed(1)}%
              </span>
            </button>
          ))}
        </div>
      ) : null}
    </article>
  );
}
