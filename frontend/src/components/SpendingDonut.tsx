import { icons } from '../assets/icons';
import { formatEuro } from '../data/mockData';
import './SpendingDonut.css';

export interface DonutSegment {
  categoryId: string;
  name: string;
  shortName: string;
  color: string;
  amount: number;
  percentage: number;
  transactionCount: number;
}

interface SpendingDonutProps {
  segments: DonutSegment[];
  totalSpent: number;
  selectedCategoryId: string | null;
  onSelectCategory: (categoryId: string | null) => void;
  onInspectCategory: (categoryId: string) => void;
}

export function SpendingDonut({
  segments,
  totalSpent,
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

  const selectedSegment = segments.find((s) => s.categoryId === selectedCategoryId) ?? null;

  // Build cumulative stroke offsets starting from 12 o'clock (-90deg rotation)
  const arcs = segments.reduce<
    (DonutSegment & { dashLength: number; offset: number })[]
  >((acc, seg) => {
    const prevCumulative =
      acc.length > 0
        ? -acc[acc.length - 1].offset + acc[acc.length - 1].dashLength
        : 0;
    const fraction = totalSpent > 0 ? seg.amount / totalSpent : 0;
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
              {segments.length} active categories
            </span>
            <span className="donut-meta mobile-only">Tap a slice</span>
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
              {arcs.map((arc) => {
                const isSelected = arc.categoryId === selectedCategoryId;
                const isDimmed = selectedCategoryId !== null && !isSelected;
                return (
                  <circle
                    key={arc.categoryId}
                    cx={center}
                    cy={center}
                    r={radius}
                    fill="none"
                    stroke={arc.color}
                    strokeWidth={isSelected ? selectedStroke : baseStroke}
                    strokeDasharray={`${arc.dashLength} ${circumference}`}
                    strokeDashoffset={arc.offset}
                    className={`donut-slice${isSelected ? ' is-selected' : ''}${isDimmed ? ' is-dimmed' : ''}`}
                    onClick={() =>
                      onSelectCategory(isSelected ? null : arc.categoryId)
                    }
                    role="button"
                    tabIndex={0}
                    aria-label={`${arc.name}: ${formatEuro(arc.amount)} (${arc.percentage.toFixed(1)}%)`}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault();
                        onSelectCategory(isSelected ? null : arc.categoryId);
                      }
                    }}
                  />
                );
              })}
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
                      backgroundColor: selectedSegment.color,
                    }}
                  />
                  <span>{selectedSegment.name}</span>
                </div>
                <div className="donut-selected-amount tabular-nums">
                  {formatEuro(selectedSegment.amount)}
                </div>
                <div className="donut-selected-meta tabular-nums">
                  {selectedSegment.percentage.toFixed(1)}% ·{' '}
                  {selectedSegment.transactionCount}{' '}
                  {selectedSegment.transactionCount === 1 ? 'item' : 'items'}
                </div>
              </>
            ) : (
              <>
                <div className="donut-total-label">Total spent</div>
                <div className="donut-total-amount tabular-nums">
                  {formatEuro(totalSpent)}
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
          onClick={() => onInspectCategory(selectedSegment.categoryId)}
        >
          <span>
            Inspect {selectedSegment.transactionCount} {selectedSegment.name}{' '}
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
      ) : (
        <div className="donut-legend desktop-only">
          {legendSegments.map((seg) => (
            <button
              key={seg.categoryId}
              type="button"
              className="donut-legend-item"
              onClick={() => onSelectCategory(seg.categoryId)}
            >
              <span className="donut-legend-left">
                <span
                  className="category-dot"
                  style={{ width: 10, height: 10, backgroundColor: seg.color }}
                />
                <span className="donut-legend-name">{seg.shortName}</span>
              </span>
              <span className="donut-legend-pct tabular-nums">
                {seg.percentage.toFixed(1)}%
              </span>
            </button>
          ))}
        </div>
      )}
    </article>
  );
}
