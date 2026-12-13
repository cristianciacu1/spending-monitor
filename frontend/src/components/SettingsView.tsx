import { useEffect, useState } from 'react';
import { icons } from '../assets/icons';
import { useAuth } from '../context/useAuth';
import { apiClient, getErrorMessage } from '../lib/apiClient';
import { formatCurrency } from '../lib/formatters';
import type {
  AdvisorTone,
  CategoriesCatalogResponse,
  DeleteCategoryResponse,
  IsoMonth,
} from '../types/api';
import './SettingsView.css';

interface SettingsViewProps {
  activeMonth: IsoMonth | null;
  categoriesCatalog: CategoriesCatalogResponse | null;
  isCategoriesLoading: boolean;
  onProfileSaved: () => void;
  onCategoryDeleted: (
    result: DeleteCategoryResponse,
    categoryName: string,
  ) => void;
  onSignOut: () => Promise<void> | void;
  onShowToast: (msg: string) => void;
  isModal?: boolean;
  onCloseModal?: () => void;
}

function formatTargetForInput(amount: number, currency: string): string {
  return formatCurrency(amount, currency, {
    showDecimals: !Number.isInteger(amount),
  });
}

export function SettingsView({
  activeMonth,
  categoriesCatalog,
  isCategoriesLoading,
  onProfileSaved,
  onCategoryDeleted,
  onSignOut,
  onShowToast,
  isModal = false,
  onCloseModal,
}: SettingsViewProps) {
  const { account, profile, setProfile } = useAuth();

  const financialProfile = profile?.financialProfile ?? null;
  const currency = financialProfile?.currency ?? 'EUR';

  const [targetDraft, setTargetDraft] = useState<string | null>(null);
  const [toneDraft, setToneDraft] = useState<AdvisorTone | null>(null);
  const [isSaving, setIsSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [savedNotice, setSavedNotice] = useState(false);
  const [deletingCategoryId, setDeletingCategoryId] = useState<string | null>(
    null,
  );
  const [isSigningOut, setIsSigningOut] = useState(false);

  useEffect(() => {
    if (!isModal || !onCloseModal) return;
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onCloseModal();
    };
    window.addEventListener('keydown', handleKey);
    return () => window.removeEventListener('keydown', handleKey);
  }, [isModal, onCloseModal]);

  if (!account) {
    return null;
  }

  const targetInput =
    targetDraft ??
    (financialProfile
      ? formatTargetForInput(financialProfile.defaultMonthlyTarget, currency)
      : '');
  const tone = toneDraft ?? financialProfile?.advisorTone ?? 'Direct';
  const customCategories = categoriesCatalog?.custom ?? [];

  const handleSave = async () => {
    if (!financialProfile) return;
    const cleaned = targetInput.replace(/[^0-9.]/g, '');
    const numeric = Number(cleaned);
    if (!cleaned || !Number.isFinite(numeric) || numeric <= 0) {
      setSaveError('Enter a monthly target greater than 0.');
      return;
    }

    const roundedTarget = Math.round(numeric * 100) / 100;
    setIsSaving(true);
    setSaveError(null);

    try {
      const updated = await apiClient.updateProfile({
        defaultMonthlyTarget: roundedTarget,
        advisorTone: tone,
        ...(activeMonth ? { applyTargetToMonth: activeMonth } : {}),
      });
      setProfile(updated);
      setTargetDraft(null);
      setToneDraft(null);
      setSavedNotice(true);
      window.setTimeout(() => setSavedNotice(false), 2400);
      onProfileSaved();
      onShowToast(
        `Monthly target updated to ${formatCurrency(
          updated.financialProfile.defaultMonthlyTarget,
          updated.financialProfile.currency,
          { showDecimals: false },
        )}`,
      );
    } catch (error: unknown) {
      setSaveError(
        getErrorMessage(error, 'Unable to save profile settings.'),
      );
    } finally {
      setIsSaving(false);
    }
  };

  const handleDeleteCustomCategory = async (
    categoryId: string,
    categoryName: string,
  ) => {
    setDeletingCategoryId(categoryId);
    try {
      const result = await apiClient.deleteCategory(categoryId);
      onCategoryDeleted(result, categoryName);
    } catch (error: unknown) {
      onShowToast(
        getErrorMessage(error, 'Unable to remove custom category.'),
      );
    } finally {
      setDeletingCategoryId((cur) => (cur === categoryId ? null : cur));
    }
  };

  const content = (
    <div className="settings-sections">
      {/* 1. Account Card */}
      <section
        className="settings-card settings-account-card"
        aria-label="Account"
      >
        <div className="settings-account-left">
          <div className="settings-avatar">{account.initials}</div>
          <div className="settings-account-copy">
            <div className="settings-account-name">{account.name}</div>
            <div className="settings-account-email">{account.email}</div>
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

        {!financialProfile ? (
          <>
            <div className="settings-profile-inputs" aria-hidden="true">
              <div className="settings-field">
                <span className="settings-field-label">Monthly target</span>
                <span className="skeleton" style={{ width: '100%', height: 44 }} />
              </div>
              <div className="settings-field">
                <span className="settings-field-label">Advisor tone</span>
                <span className="skeleton" style={{ width: '100%', height: 44 }} />
              </div>
            </div>
            <div className="settings-profile-footer" aria-hidden="true">
              <span className="skeleton" style={{ width: 112, height: 16 }} />
              <span className="skeleton" style={{ width: 68, height: 40 }} />
            </div>
          </>
        ) : (
          <>
            <div className="settings-profile-inputs">
              <label className="settings-field">
                <span className="settings-field-label">Monthly target</span>
                <input
                  type="text"
                  className="settings-input tabular-nums"
                  value={targetInput}
                  disabled={isSaving}
                  onChange={(e) => {
                    setTargetDraft(e.target.value);
                    if (saveError) setSaveError(null);
                  }}
                />
              </label>

              <label className="settings-field">
                <span className="settings-field-label">Advisor tone</span>
                <div className="settings-select-wrap">
                  <select
                    className="settings-select"
                    value={tone}
                    disabled={isSaving}
                    onChange={(e) =>
                      setToneDraft(e.target.value as AdvisorTone)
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

            {saveError && (
              <p className="settings-inline-error" role="alert">
                {saveError}
              </p>
            )}

            <div className="settings-profile-footer">
              <span className="settings-location">
                {savedNotice
                  ? 'Profile saved & target updated'
                  : financialProfile.locationContext || `Currency: ${currency}`}
              </span>
              <button
                type="button"
                className="btn-primary settings-save-btn"
                disabled={isSaving}
                onClick={handleSave}
              >
                {isSaving ? 'Saving...' : savedNotice ? 'Saved' : 'Save'}
              </button>
            </div>
          </>
        )}
      </section>

      {/* 3. Saved Custom Categories */}
      <section className="settings-card" aria-label="Your custom categories">
        <h2 className="card-title">Your custom categories</h2>

        {!categoriesCatalog && (isCategoriesLoading || !financialProfile) ? (
          <div className="custom-categories-wrap" aria-hidden="true">
            <span
              className="skeleton skeleton-pill"
              style={{ width: 102, height: 32 }}
            />
            <span
              className="skeleton skeleton-pill"
              style={{ width: 124, height: 32 }}
            />
            <span
              className="skeleton skeleton-pill"
              style={{ width: 92, height: 32 }}
            />
          </div>
        ) : customCategories.length === 0 ? (
          <p className="settings-empty-copy">
            No custom categories saved yet. Create one from any
            transaction&apos;s category picker.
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
                  disabled={deletingCategoryId === cat.id}
                  onClick={() => handleDeleteCustomCategory(cat.id, cat.name)}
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

      {/* 4. Advisor Memory (v2) */}
      <section className="settings-card" aria-label="Advisor Memory">
        <div className="settings-card-top">
          <h2 className="card-title">Advisor Memory</h2>
          <span className="badge-sage">Coming soon</span>
        </div>
        <p className="settings-empty-copy">
          Soft caps and recurring expectations saved from Audit Inbox reviews
          will appear here in v2.
        </p>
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
          Manage your monthly target and custom categories
        </p>
      </header>
      {content}
    </main>
  );
}
