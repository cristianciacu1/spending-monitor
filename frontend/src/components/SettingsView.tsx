import { useEffect, useState } from 'react';
import { icons } from '../assets/icons';
import type {
  AdvisorMemoryItem,
  Category,
  FinancialProfile,
} from '../types/ledger';
import './SettingsView.css';

interface SettingsViewProps {
  profile: FinancialProfile;
  categories: Category[];
  advisorMemories: AdvisorMemoryItem[];
  onSaveProfile: (
    monthlyTarget: number,
    advisorTone: FinancialProfile['advisorTone'],
  ) => void;
  onRemoveCustomCategory: (categoryId: string) => void;
  onDeleteMemory: (memoryId: string) => void;
  onSignOut: () => Promise<void> | void;
  isModal?: boolean;
  onCloseModal?: () => void;
}

export function SettingsView({
  profile,
  categories,
  advisorMemories,
  onSaveProfile,
  onRemoveCustomCategory,
  onDeleteMemory,
  onSignOut,
  isModal = false,
  onCloseModal,
}: SettingsViewProps) {
  const [targetInput, setTargetInput] = useState(
    `€${profile.monthlyTarget.toLocaleString('en-US')}`,
  );
  const [tone, setTone] = useState<FinancialProfile['advisorTone']>(
    profile.advisorTone,
  );
  const [savedNotice, setSavedNotice] = useState(false);
  const [isSigningOut, setIsSigningOut] = useState(false);

  useEffect(() => {
    if (!isModal || !onCloseModal) return;
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onCloseModal();
    };
    window.addEventListener('keydown', handleKey);
    return () => window.removeEventListener('keydown', handleKey);
  }, [isModal, onCloseModal]);

  const customCategories = categories.filter((c) => c.isCustom);

  const handleSave = () => {
    const numeric = Number(targetInput.replace(/[^0-9.]/g, ''));
    const validTarget =
      Number.isFinite(numeric) && numeric > 0 ? Math.round(numeric) : 1500;
    onSaveProfile(validTarget, tone);
    setTargetInput(`€${validTarget.toLocaleString('en-US')}`);
    setSavedNotice(true);
    window.setTimeout(() => setSavedNotice(false), 2200);
  };

  const content = (
    <div className="settings-sections">
      {/* 1. Account Card */}
      <section className="settings-card settings-account-card" aria-label="Account">
        <div className="settings-account-left">
          <div className="settings-avatar">{profile.initials}</div>
          <div className="settings-account-copy">
            <div className="settings-account-name">{profile.name}</div>
            <div className="settings-account-email">{profile.email}</div>
          </div>
        </div>

        <button
          type="button"
          className="btn-outline settings-signout-btn"
          disabled={isSigningOut}
          onClick={async () => {
            setIsSigningOut(true);
            try {
              await onSignOut();
            } catch {
              setIsSigningOut(false);
            }
          }}
        >
          {isSigningOut ? 'Signing out...' : 'Sign out'}
        </button>
      </section>

      {/* 2. Financial Profile */}
      <section className="settings-card" aria-label="Financial Profile">
        <div className="settings-card-top">
          <h2 className="card-title">Financial Profile</h2>
          <span className="settings-ai-context">AI context</span>
        </div>

        <div className="settings-profile-inputs">
          <label className="settings-field">
            <span className="settings-field-label">Monthly target</span>
            <input
              type="text"
              className="settings-input tabular-nums"
              value={targetInput}
              onChange={(e) => setTargetInput(e.target.value)}
            />
          </label>

          <label className="settings-field">
            <span className="settings-field-label">Advisor tone</span>
            <div className="settings-select-wrap">
              <select
                className="settings-select"
                value={tone}
                onChange={(e) =>
                  setTone(e.target.value as FinancialProfile['advisorTone'])
                }
              >
                <option value="Direct">Direct</option>
                <option value="Supportive">Supportive</option>
                <option value="Analytical">Analytical</option>
              </select>
              <img
                src={icons.selectChevron21}
                alt=""
                width={21}
                height={21}
                className="settings-select-chevron icon-img"
              />
            </div>
          </label>
        </div>

        <div className="settings-profile-footer">
          <span className="settings-location">
            {savedNotice ? 'Profile saved & target updated' : profile.locationContext}
          </span>
          <button
            type="button"
            className="btn-primary settings-save-btn"
            onClick={handleSave}
          >
            {savedNotice ? 'Saved' : 'Save'}
          </button>
        </div>
      </section>

      {/* 3. Saved Custom Categories */}
      <section className="settings-card" aria-label="Your custom categories">
        <h2 className="card-title">Your custom categories</h2>

        {customCategories.length === 0 ? (
          <p className="settings-empty-copy">
            No custom categories saved yet. Create one from any transaction&apos;s
            category picker.
          </p>
        ) : (
          <div className="custom-categories-wrap">
            {customCategories.map((cat) => (
              <span key={cat.id} className="custom-category-pill">
                <span
                  className="category-dot"
                  style={{ width: 8, height: 8, backgroundColor: cat.color }}
                />
                <span>{cat.name}</span>
                <button
                  type="button"
                  className="remove-chip-btn"
                  onClick={() => onRemoveCustomCategory(cat.id)}
                  aria-label={`Remove ${cat.name}`}
                >
                  <img
                    src={icons.removeChipIcon}
                    alt=""
                    width={14}
                    height={14}
                    className="icon-img"
                  />
                </button>
              </span>
            ))}
          </div>
        )}
      </section>

      {/* 4. Advisor Memory */}
      <section className="settings-card" aria-label="Advisor Memory">
        <h2 className="card-title">Advisor Memory</h2>

        {advisorMemories.length === 0 ? (
          <p className="settings-empty-copy">
            No advisor memories stored yet. Respond to items in Audit Inbox to
            teach Ledgerly your preferences.
          </p>
        ) : (
          <div className="memory-list">
            {advisorMemories.map((mem) => (
              <div key={mem.id} className="memory-row">
                <div className="memory-copy">
                  <span className="memory-title">{mem.title}</span>
                  <span className="memory-subtitle">{mem.subtitle}</span>
                </div>
                <button
                  type="button"
                  className="memory-delete-btn"
                  onClick={() => onDeleteMemory(mem.id)}
                  aria-label={`Delete memory ${mem.title}`}
                >
                  <img
                    src={icons.trashIcon}
                    alt=""
                    width={18}
                    height={18}
                    className="icon-img"
                  />
                </button>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );

  if (isModal) {
    return (
      <div className="settings-modal-scrim" role="presentation">
        <div
          className="settings-modal-dialog"
          role="dialog"
          aria-modal="true"
          aria-labelledby="settings-modal-title"
        >
          <header className="settings-modal-header">
            <h1 id="settings-modal-title" className="card-title">
              Settings
            </h1>
            <button
              type="button"
              className="settings-modal-close"
              onClick={onCloseModal}
              aria-label="Close Settings"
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

          <div className="settings-modal-body">{content}</div>
        </div>
      </div>
    );
  }

  return (
    <main className="settings-page-main">
      <header className="settings-page-header">
        <h1 className="page-title">Settings</h1>
        <p className="settings-page-subtitle">
          Manage your monthly target, custom categories, and Advisor Memory
        </p>
      </header>
      {content}
    </main>
  );
}
