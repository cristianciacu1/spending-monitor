import type { ReactNode } from 'react';
import { icons } from '../assets/icons';
import type { FinancialProfile, TabId } from '../types/ledger';
import './AppShell.css';

interface AppShellProps {
  activeTab: TabId;
  onSelectTab: (tab: TabId) => void;
  openAuditCount: number;
  profile: FinancialProfile;
  onOpenUpload: () => void;
  onOpenMobileSettings: () => void;
  isDimmed?: boolean;
  children: ReactNode;
}

export function AppShell({
  activeTab,
  onSelectTab,
  openAuditCount,
  profile,
  onOpenUpload,
  onOpenMobileSettings,
  isDimmed = false,
  children,
}: AppShellProps) {
  return (
    <div className="app-shell">
      {/* Desktop Top Navigation Shell */}
      <header className={`desktop-header${isDimmed ? ' is-dimmed' : ''}`}>
        <div className="desktop-header-inner">
          <div className="header-left">
            <button
              type="button"
              className="brand-link"
              onClick={() => onSelectTab('dashboard')}
              aria-label="Ledgerly home"
            >
              <span className="brand-icon-box">
                <img
                  src={icons.brandWalletDesktop}
                  alt=""
                  width={18}
                  height={18}
                  className="icon-img"
                />
              </span>
              <span className="brand-title">Ledgerly</span>
            </button>

            <nav className="primary-nav" aria-label="Primary navigation">
              <button
                type="button"
                className={`nav-link${activeTab === 'dashboard' ? ' is-active' : ''}`}
                onClick={() => onSelectTab('dashboard')}
              >
                Dashboard
              </button>
              <button
                type="button"
                className={`nav-link${activeTab === 'transactions' ? ' is-active' : ''}`}
                onClick={() => onSelectTab('transactions')}
              >
                Transactions
              </button>
              <button
                type="button"
                className={`nav-link nav-link-with-badge${activeTab === 'audit' ? ' is-active' : ''}`}
                onClick={() => onSelectTab('audit')}
              >
                <span>Audit Inbox</span>
                {openAuditCount > 0 && (
                  <span className="badge-amber">{openAuditCount}</span>
                )}
              </button>
              <button
                type="button"
                className={`nav-link${activeTab === 'settings' ? ' is-active' : ''}`}
                onClick={() => onSelectTab('settings')}
              >
                Settings
              </button>
            </nav>
          </div>

          <div className="header-right">
            <button
              type="button"
              className="btn-primary upload-csv-btn"
              onClick={onOpenUpload}
            >
              <img
                src={icons.uploadCsv}
                alt=""
                width={18}
                height={18}
                className="icon-img"
              />
              <span>Upload CSV</span>
            </button>

            <button
              type="button"
              className="account-pill"
              onClick={() => onSelectTab('settings')}
              aria-label={`Account menu for ${profile.name}`}
            >
              <span className="account-avatar">{profile.initials}</span>
              <span className="account-name">{profile.firstName}</span>
            </button>
          </div>
        </div>
      </header>

      {/* Mobile Top Header */}
      <header className={`mobile-header${isDimmed ? ' is-dimmed' : ''}`}>
        <div className="mobile-header-inner">
          <button
            type="button"
            className="brand-link brand-link-mobile"
            onClick={() => onSelectTab('dashboard')}
            aria-label="Ledgerly home"
          >
            <span className="brand-icon-box">
              <img
                src={icons.brandWalletMobile}
                alt=""
                width={16}
                height={16}
                className="icon-img"
              />
            </span>
            <span className="brand-title">Ledgerly</span>
          </button>

          <button
            type="button"
            className="mobile-avatar-btn"
            onClick={onOpenMobileSettings}
            aria-label={`Open Settings for ${profile.name}`}
          >
            {profile.initials}
          </button>
        </div>
      </header>

      {/* Main Content */}
      <div className="app-content">{children}</div>

      {/* Mobile Bottom Navigation */}
      <nav className="mobile-bottom-nav" aria-label="Mobile navigation">
        <div className="mobile-bottom-nav-inner">
          <button
            type="button"
            className={`mobile-nav-item${activeTab === 'dashboard' ? ' is-active' : ''}`}
            onClick={() => onSelectTab('dashboard')}
          >
            <img
              src={
                activeTab === 'dashboard'
                  ? icons.navDashboardActive
                  : icons.navDashboardInactive
              }
              alt=""
              width={20}
              height={20}
              className="icon-img"
            />
            <span>Dashboard</span>
          </button>

          <button
            type="button"
            className={`mobile-nav-item${activeTab === 'transactions' ? ' is-active' : ''}`}
            onClick={() => onSelectTab('transactions')}
          >
            <img
              src={
                activeTab === 'transactions'
                  ? icons.navTransactionsActive
                  : icons.navTransactionsInactive
              }
              alt=""
              width={20}
              height={20}
              className="icon-img"
            />
            <span>Transactions</span>
          </button>

          <button
            type="button"
            className={`mobile-nav-item mobile-nav-item-audit${activeTab === 'audit' ? ' is-active' : ''}`}
            onClick={() => onSelectTab('audit')}
          >
            <img
              src={
                activeTab === 'audit'
                  ? icons.navAuditActive
                  : icons.navAuditInactive
              }
              alt=""
              width={20}
              height={20}
              className="icon-img"
            />
            <span>Audit</span>
            {openAuditCount > 0 && (
              <span className="mobile-audit-badge">{openAuditCount}</span>
            )}
          </button>

          <button
            type="button"
            className="mobile-nav-item"
            onClick={onOpenUpload}
          >
            <img
              src={icons.navUpload}
              alt=""
              width={20}
              height={20}
              className="icon-img"
            />
            <span>Upload</span>
          </button>
        </div>
      </nav>
    </div>
  );
}
