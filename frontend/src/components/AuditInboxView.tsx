import { useState } from 'react';
import { icons } from '../assets/icons';
import { formatEuro, MONTHS } from '../data/mockData';
import type { TransactionRecord } from '../data/mockData';
import type { AuditCardItem, MonthKey } from '../types/ledger';
import './AuditInboxView.css';

interface AuditInboxViewProps {
  monthKey: MonthKey;
  auditCards: AuditCardItem[];
  transactions: TransactionRecord[];
  onResolveCard: (
    cardId: string,
    selectedOptionId: string,
    capAmount?: number,
  ) => void;
  onDismissCard: (cardId: string) => void;
}

export function AuditInboxView({
  monthKey,
  auditCards,
  transactions,
  onResolveCard,
  onDismissCard,
}: AuditInboxViewProps) {
  const [activeSubTab, setActiveSubTab] = useState<'review' | 'resolved'>(
    'review',
  );
  const [selectedOptions, setSelectedOptions] = useState<
    Record<string, string>
  >(() => {
    const initial: Record<string, string> = {};
    for (const card of auditCards) {
      if (card.defaultSelectedOptionId) {
        initial[card.id] = card.defaultSelectedOptionId;
      }
    }
    return initial;
  });

  const [capValues, setCapValues] = useState<Record<string, string>>(() => {
    const initial: Record<string, string> = {};
    for (const card of auditCards) {
      for (const opt of card.options) {
        if (opt.hasCapInput && opt.defaultCap !== undefined) {
          initial[`${card.id}:${opt.id}`] = String(opt.defaultCap);
        }
      }
    }
    return initial;
  });

  const [expandedCards, setExpandedCards] = useState<Record<string, boolean>>(
    {},
  );

  const monthInfo =
    MONTHS.find((m) => m.key === monthKey) ?? MONTHS[MONTHS.length - 1];

  const openCards = auditCards.filter((c) => c.status === 'open');
  const resolvedCards = auditCards.filter((c) => c.status === 'resolved');
  const totalCount = openCards.length + resolvedCards.length;

  const toggleLinkedPreview = (cardId: string) => {
    setExpandedCards((prev) => ({ ...prev, [cardId]: !prev[cardId] }));
  };

  return (
    <main className="audit-main">
      {/* Header & Progress Cue */}
      <header className="audit-header">
        <div className="audit-header-left">
          <h1 className="page-title">Audit Inbox</h1>
          <p className="audit-subtitle desktop-only">
            {monthInfo.label} · Quick single-turn review
          </p>
          <p className="audit-subtitle mobile-only">{monthInfo.label}</p>
        </div>
        <span className="audit-progress-cue tabular-nums">
          {resolvedCards.length} of {totalCount} reviewed
        </span>
      </header>

      {/* Tabs */}
      <div className="audit-tablist" role="tablist" aria-label="Audit card status">
        <button
          type="button"
          role="tab"
          aria-selected={activeSubTab === 'review'}
          className={`audit-tab${activeSubTab === 'review' ? ' is-active' : ''}`}
          onClick={() => setActiveSubTab('review')}
        >
          To Review ({openCards.length})
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={activeSubTab === 'resolved'}
          className={`audit-tab${activeSubTab === 'resolved' ? ' is-active' : ''}`}
          onClick={() => setActiveSubTab('resolved')}
        >
          Resolved ({resolvedCards.length})
        </button>
      </div>

      {/* Panel: To Review */}
      {activeSubTab === 'review' && (
        <section className="audit-cards-stack" role="tabpanel">
          {openCards.length === 0 ? (
            <div className="audit-empty-card">
              <div className="badge-mint">All caught up</div>
              <h2 className="audit-empty-title">
                You&apos;ve reviewed every flagged item for {monthInfo.shortLabel}
              </h2>
              <p className="audit-empty-desc">
                Your responses have been saved to Advisor Memory and will shape
                future spending nudges.
              </p>
            </div>
          ) : (
            openCards.map((card) => {
              const selectedOptId = selectedOptions[card.id] ?? '';
              const isExpanded = Boolean(expandedCards[card.id]);
              const linkedTxs = card.linkedMerchant
                ? transactions.filter(
                    (t) =>
                      t.month === card.month &&
                      t.merchant
                        .toLowerCase()
                        .includes(card.linkedMerchant!.toLowerCase()),
                  )
                : [];

              return (
                <article key={card.id} className="audit-card">
                  <header className="audit-card-header">
                    <span
                      className={
                        card.badgeTone === 'amber'
                          ? 'badge-amber badge-amber-lg'
                          : 'badge-sage badge-sage-lg'
                      }
                    >
                      {card.badgeLabel}
                    </span>
                    <span className="audit-card-amount tabular-nums">
                      {formatEuro(card.amount)}
                    </span>
                  </header>

                  <div className="audit-card-copy">
                    <h2 className="audit-card-title">{card.title}</h2>
                    <p className="audit-card-desc desktop-only">
                      {card.description}
                    </p>
                    <p className="audit-card-desc mobile-only">
                      {card.mobileDescription ?? card.description}
                    </p>
                  </div>

                  {card.linkedSummary && (
                    <div className="linked-preview-box">
                      <button
                        type="button"
                        className="linked-preview-toggle"
                        onClick={() => toggleLinkedPreview(card.id)}
                        aria-expanded={isExpanded}
                      >
                        <span className="linked-preview-label desktop-only">
                          {card.linkedSummary}
                        </span>
                        <span className="linked-preview-label mobile-only">
                          {card.mobileLinkedSummary ?? card.linkedSummary}
                        </span>
                        <span className="linked-preview-action">
                          {isExpanded ? 'Hide' : 'Show all'}
                        </span>
                      </button>

                      {isExpanded && linkedTxs.length > 0 && (
                        <div className="linked-tx-list">
                          {linkedTxs.map((tx) => (
                            <div key={tx.id} className="linked-tx-row">
                              <span className="linked-tx-merchant">
                                {tx.merchant}{' '}
                                <span className="linked-tx-date">
                                  · {tx.date}
                                </span>
                              </span>
                              <span className="linked-tx-amount tabular-nums">
                                {formatEuro(tx.amount)}
                              </span>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  )}

                  <div
                    className="audit-options-list"
                    role="radiogroup"
                    aria-label={card.title}
                  >
                    {card.options.map((opt) => {
                      const isSelected = selectedOptId === opt.id;
                      const capKey = `${card.id}:${opt.id}`;
                      const capVal =
                        capValues[capKey] ?? String(opt.defaultCap ?? 150);

                      return (
                        <div
                          key={opt.id}
                          className={`audit-option-box${isSelected ? ' is-selected' : ''}`}
                        >
                          <button
                            type="button"
                            role="radio"
                            aria-checked={isSelected}
                            className="audit-option-btn"
                            onClick={() =>
                              setSelectedOptions((prev) => ({
                                ...prev,
                                [card.id]: opt.id,
                              }))
                            }
                          >
                            <span className="audit-option-label desktop-only">
                              {opt.label}
                            </span>
                            <span className="audit-option-label mobile-only">
                              {opt.mobileLabel ?? opt.label}
                            </span>
                            <img
                              src={
                                isSelected
                                  ? icons.radioChecked
                                  : icons.radioUnchecked
                              }
                              alt=""
                              width={18}
                              height={18}
                              className="icon-img"
                            />
                          </button>

                          {isSelected && opt.hasCapInput && (
                            <div className="audit-cap-section">
                              <label
                                className="audit-cap-label"
                                htmlFor={`cap-${card.id}-${opt.id}`}
                              >
                                {opt.capLabel ?? 'Monthly cap to hold me to'}
                              </label>
                              <div className="audit-cap-input-wrap">
                                <span className="audit-cap-prefix">€</span>
                                <input
                                  id={`cap-${card.id}-${opt.id}`}
                                  type="number"
                                  min={0}
                                  step={10}
                                  className="audit-cap-input tabular-nums"
                                  value={capVal}
                                  onChange={(e) =>
                                    setCapValues((prev) => ({
                                      ...prev,
                                      [capKey]: e.target.value,
                                    }))
                                  }
                                />
                              </div>
                              {opt.capHelperTemplate && (
                                <p className="audit-cap-helper desktop-only">
                                  {opt.capHelperTemplate.replace(
                                    '{cap}',
                                    capVal || '0',
                                  )}
                                </p>
                              )}
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </div>

                  <footer className="audit-card-footer">
                    <button
                      type="button"
                      className="btn-ghost"
                      onClick={() => onDismissCard(card.id)}
                    >
                      Dismiss
                    </button>
                    <button
                      type="button"
                      className="btn-primary audit-save-btn"
                      disabled={!selectedOptId}
                      onClick={() => {
                        if (!selectedOptId) return;
                        const capKey = `${card.id}:${selectedOptId}`;
                        const capNum = capValues[capKey]
                          ? Number(capValues[capKey])
                          : undefined;
                        onResolveCard(card.id, selectedOptId, capNum);
                      }}
                    >
                      Save response
                    </button>
                  </footer>
                </article>
              );
            })
          )}
        </section>
      )}

      {/* Panel: Resolved */}
      {activeSubTab === 'resolved' && (
        <section className="audit-cards-stack" role="tabpanel">
          {resolvedCards.map((card) => (
            <article key={card.id} className="audit-card audit-card-resolved">
              <header className="audit-card-header">
                <span className="badge-mint">Resolved</span>
                <span className="audit-card-amount tabular-nums">
                  {formatEuro(card.amount)}
                </span>
              </header>
              <div className="audit-card-copy">
                <h2 className="audit-card-title">{card.title}</h2>
                <p className="audit-card-desc">
                  {card.resolvedSummary ?? card.description}
                </p>
              </div>
              {card.resolvedDate && (
                <div className="resolved-meta">Reviewed · {card.resolvedDate}</div>
              )}
            </article>
          ))}
        </section>
      )}
    </main>
  );
}
