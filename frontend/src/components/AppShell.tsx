import type { ReactNode } from 'react';
import { Link, NavLink } from 'react-router';
import { icons } from '../assets/icons';
import type { FinancialProfile } from '../types/ledger';
import './AppShell.css';

interface AppShellProps {
  openAuditCount: number;
  profile: FinancialProfile;
  onOpenUpload: () => void;
  onOpenMobileSettings: () => void;
  isDimmed?: boolean;
  children: ReactNode;
}

export function AppShell({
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
            <Link
              to="/dashboard"
              className="brand-link"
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
            </Link>

            <nav className="primary-nav" aria-label="Primary navigation">
              <NavLink
                to="/dashboard"
                className={({ isActive }) =>
                  `nav-link${isActive ? ' is-active' : ''}`
                }
              >
                Dashboard
              </NavLink>
              <NavLink
                to="/transactions"
                className={({ isActive }) =>
                  `nav-link${isActive ? ' is-active' : ''}`
                }
              >
                Transactions
              </NavLink>
              <NavLink
                to="/audit"
                className={({ isActive }) =>
                  `nav-link nav-link-with-badge${isActive ? ' is-active' : ''}`
                }
              >
                <span>Audit Inbox</span>
                {openAuditCount > 0 && (
                  <span className="badge-amber">{openAuditCount}</span>
                )}
              </NavLink>
              <NavLink
                to="/settings"
                className={({ isActive }) =>
                  `nav-link${isActive ? ' is-active' : ''}`
                }
              >
                Settings
              </NavLink>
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

            <Link
              to="/settings"
              className="account-pill"
              aria-label={`Account menu for ${profile.name}`}
            >
              <span className="account-avatar">{profile.initials}</span>
              <span className="account-name">{profile.firstName}</span>
            </Link>
          </div>
        </div>
      </header>

      {/* Mobile Top Header */}
      <header className={`mobile-header${isDimmed ? ' is-dimmed' : ''}`}>
        <div className="mobile-header-inner">
          <Link
            to="/dashboard"
            className="brand-link brand-link-mobile"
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
          </Link>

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
          <NavLink
            to="/dashboard"
            className={({ isActive }) =>
              `mobile-nav-item${isActive ? ' is-active' : ''}`
            }
          >
            {({ isActive }) => (
              <>
                <img
                  src={
                    isActive
                      ? icons.navDashboardActive
                      : icons.navDashboardInactive
                  }
                  alt=""
                  width={20}
                  height={20}
                  className="icon-img"
                />
                <span>Dashboard</span>
              </>
            )}
          </NavLink>

          <NavLink
            to="/transactions"
            className={({ isActive }) =>
              `mobile-nav-item${isActive ? ' is-active' : ''}`
            }
          >
            {({ isActive }) => (
              <>
                <img
                  src={
                    isActive
                      ? icons.navTransactionsActive
                      : icons.navTransactionsInactive
                  }
                  alt=""
                  width={20}
                  height={20}
                  className="icon-img"
                />
                <span>Transactions</span>
              </>
            )}
          </NavLink>

          <NavLink
            to="/audit"
            className={({ isActive }) =>
              `mobile-nav-item mobile-nav-item-audit${isActive ? ' is-active' : ''}`
            }
          >
            {({ isActive }) => (
              <>
                <img
                  src={isActive ? icons.navAuditActive : icons.navAuditInactive}
                  alt=""
                  width={20}
                  height={20}
                  className="icon-img"
                />
                <span>Audit</span>
                {openAuditCount > 0 && (
                  <span className="mobile-audit-badge">{openAuditCount}</span>
                )}
              </>
            )}
          </NavLink>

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
