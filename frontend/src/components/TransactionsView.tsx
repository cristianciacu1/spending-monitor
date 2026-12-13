import { useEffect, useRef, useState } from 'react';
import { icons } from '../assets/icons';
import { formatEuro, MONTHS } from '../data/mockData';
import type { TransactionRecord } from '../data/mockData';
import type { Category, MonthKey } from '../types/ledger';
import './TransactionsView.css';

interface TransactionsViewProps {
  monthKey: MonthKey;
  categories: Category[];
  transactions: TransactionRecord[];
  initialCategoryFilter: string;
  onChangeCategoryFilter: (categoryId: string) => void;
  onChangeTransactionCategory: (txId: string, newCategoryId: string) => void;
  onCreateCustomCategory: (name: string, assignToTxId?: string) => void;
}

export function TransactionsView({
  monthKey,
  categories,
  transactions,
  initialCategoryFilter,
  onChangeCategoryFilter,
  onChangeTransactionCategory,
  onCreateCustomCategory,
}: TransactionsViewProps) {
  const [searchQuery, setSearchQuery] = useState('');
  const [openPickerTxId, setOpenPickerTxId] = useState<string | null>(null);
  const [newCategoryName, setNewCategoryName] = useState('');
  const popoverRef = useRef<HTMLDivElement | null>(null);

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

  const monthInfo =
    MONTHS.find((m) => m.key === monthKey) ?? MONTHS[MONTHS.length - 1];

  const monthTransactions = transactions.filter((t) => t.month === monthKey);
  const baseCount = monthTransactions.filter((t) => !t.excludeFromBaseChart).length;
  const displayTotalCount = baseCount > 0 ? baseCount : monthTransactions.length;

  const customCategories = categories.filter((c) => c.isCustom);
  const predefinedCategories = categories.filter((c) => !c.isCustom);

  const filteredTransactions = monthTransactions.filter((tx) => {
    if (
      initialCategoryFilter !== 'all' &&
      tx.categoryId !== initialCategoryFilter
    ) {
      return false;
    }
    if (searchQuery.trim()) {
      const q = searchQuery.trim().toLowerCase();
      const cat = categories.find((c) => c.id === tx.categoryId);
      const matchesMerchant = tx.merchant.toLowerCase().includes(q);
      const matchesReason = tx.aiReasoning.toLowerCase().includes(q);
      const matchesCat = cat?.name.toLowerCase().includes(q) ?? false;
      return matchesMerchant || matchesReason || matchesCat;
    }
    return true;
  });

  const handleSaveNewCategory = (txId: string) => {
    const trimmed = newCategoryName.trim();
    if (!trimmed) return;
    onCreateCustomCategory(trimmed, txId);
    setNewCategoryName('');
    setOpenPickerTxId(null);
  };

  const renderCategoryPickerPopover = (tx: TransactionRecord) => (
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
            const isSelected = tx.categoryId === cat.id;
            return (
              <button
                key={cat.id}
                type="button"
                className={`picker-option-btn${isSelected ? ' is-selected' : ''}`}
                onClick={() => {
                  onChangeTransactionCategory(tx.id, cat.id);
                  setOpenPickerTxId(null);
                }}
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
          const isSelected = tx.categoryId === cat.id;
          return (
            <button
              key={cat.id}
              type="button"
              className={`picker-option-btn${isSelected ? ' is-selected' : ''}`}
              onClick={() => {
                onChangeTransactionCategory(tx.id, cat.id);
                setOpenPickerTxId(null);
              }}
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
            onChange={(e) => setNewCategoryName(e.target.value)}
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
            disabled={!newCategoryName.trim()}
          >
            Save
          </button>
        </div>
      </div>
    </div>
  );

  // Mobile quick filter chips (All + Custom + Predefined)
  const mobileChips = [
    { id: 'all', label: `All (${displayTotalCount})` },
    ...customCategories.map((c) => ({ id: c.id, label: `${c.name} · Custom` })),
    ...predefinedCategories.map((c) => ({ id: c.id, label: c.shortName })),
  ];

  return (
    <main className="transactions-main">
      {/* Page Header & Controls */}
      <header className="tx-page-header">
        <div className="tx-header-title-block">
          <h1 className="page-title">Transactions</h1>
          <p className="tx-subtitle desktop-only">
            {monthInfo.label} · {displayTotalCount} expenses with AI
            categorization reasoning
          </p>
          <p className="tx-subtitle mobile-only">
            {monthInfo.label} · {displayTotalCount} items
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
              value={initialCategoryFilter}
              onChange={(e) => onChangeCategoryFilter(e.target.value)}
            >
              <option value="all">All categories ({displayTotalCount})</option>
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

        <div className="tx-filter-chips" role="tablist" aria-label="Category filters">
          {mobileChips.map((chip) => {
            const isActive = initialCategoryFilter === chip.id;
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
      <section className="tx-table-card desktop-only" aria-label="Transactions list">
        <div className="tx-table-header">
          <div className="tx-col-merchant">Merchant &amp; AI reasoning</div>
          <div className="tx-col-date">Date</div>
          <div className="tx-col-category">Category</div>
          <div className="tx-col-amount">Amount</div>
        </div>

        <div className="tx-table-body">
          {filteredTransactions.length === 0 ? (
            <div className="tx-empty-state">
              No transactions match your current filter.
            </div>
          ) : (
            filteredTransactions.map((tx) => {
              const cat = categories.find((c) => c.id === tx.categoryId) ?? {
                id: tx.categoryId,
                name: tx.categoryId,
                shortName: tx.categoryId,
                color: '#546e7a',
              };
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

                  <div className="tx-col-date">{tx.date}</div>

                  <div className="tx-col-category">
                    <div className="tx-picker-anchor">
                      <button
                        type="button"
                        className={`tx-category-pill${isPickerOpen ? ' is-open' : ''}`}
                        aria-expanded={isPickerOpen}
                        onClick={() => {
                          setNewCategoryName('');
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
                    {formatEuro(tx.amount)}
                  </div>
                </div>
              );
            })
          )}
        </div>
      </section>

      {/* Mobile Cards */}
      <section className="tx-mobile-list mobile-only" aria-label="Transactions list">
        {filteredTransactions.length === 0 ? (
          <div className="tx-mobile-card tx-empty-state">
            No transactions match your current filter.
          </div>
        ) : (
          filteredTransactions.map((tx) => {
            const cat = categories.find((c) => c.id === tx.categoryId) ?? {
              id: tx.categoryId,
              name: tx.categoryId,
              shortName: tx.categoryId,
              color: '#546e7a',
            };
            const isPickerOpen = openPickerTxId === tx.id;

            return (
              <article key={tx.id} className="tx-mobile-card">
                <div className="tx-mobile-card-top">
                  <div className="tx-mobile-card-info">
                    <div className="tx-merchant-line">
                      <span className="tx-merchant-name">{tx.merchant}</span>
                      {tx.isAuditFlagged && (
                        <span className="audit-dot" aria-label="Audit flagged" />
                      )}
                    </div>
                    <span className="tx-mobile-date">
                      {tx.date}
                      {tx.isCustomRule ? ' · Saved custom rule' : ''}
                    </span>
                  </div>
                  <span className="tx-mobile-amount tabular-nums">
                    {formatEuro(tx.amount)}
                  </span>
                </div>

                <div className="tx-mobile-reasoning-box">
                  AI reasoning: {tx.aiReasoning}
                </div>

                <div className="tx-mobile-card-footer">
                  <div className="tx-picker-anchor">
                    <button
                      type="button"
                      className={`tx-category-pill tx-category-pill-mobile${isPickerOpen ? ' is-open' : ''}`}
                      aria-expanded={isPickerOpen}
                      onClick={() => {
                        setNewCategoryName('');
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
                    onClick={() => {
                      setNewCategoryName('');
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
