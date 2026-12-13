import {
  useCallback,
  useEffect,
  useRef,
  useState,
  useSyncExternalStore,
} from 'react';
import { Navigate, Route, Routes, useMatch, useNavigate } from 'react-router';
import { AppShell } from './components/AppShell';
import { AuditInboxView } from './components/AuditInboxView';
import { CategoryDrawer } from './components/CategoryDrawer';
import { DashboardView } from './components/DashboardView';
import { LoginView } from './components/LoginView';
import { SettingsView } from './components/SettingsView';
import { TransactionsView } from './components/TransactionsView';
import { UploadCsvModal } from './components/UploadCsvModal';
import { useAuth } from './context/useAuth';
import {
  apiClient,
  clearDataFetchErrors,
  getErrorMessage,
  getHasDataFetchError,
  isAbortError,
  subscribeDataFetchError,
} from './lib/apiClient';
import type {
  AccountProfile,
  CategoriesCatalogResponse,
  DeleteCategoryResponse,
  IsoMonth,
  PdfImportResponse,
} from './types/api';
import './App.css';

interface MonthsFetchState {
  settledKey: string | null;
  error: string | null;
}

interface CategoriesFetchState {
  settledKey: string | null;
  catalog: CategoriesCatalogResponse | null;
}

interface AuthenticatedAppProps {
  account: AccountProfile;
  onRefreshProfile: () => Promise<unknown>;
  onSignOut: () => Promise<void>;
  toastMessage: string | null;
  showToast: (msg: string) => void;
}

function formatImportToast(result: PdfImportResponse): string {
  const { importedExpenses, excludedItems, skippedDuplicates } = result.summary;

  if (importedExpenses === 0 && excludedItems === 0 && skippedDuplicates > 0) {
    return `No new transactions · ${skippedDuplicates} ${skippedDuplicates === 1 ? 'duplicate' : 'duplicates'} skipped`;
  }

  const parts = [
    `Imported ${importedExpenses} ${importedExpenses === 1 ? 'expense' : 'expenses'}`,
    `${excludedItems} excluded`,
  ];
  if (skippedDuplicates > 0) {
    parts.push(
      `${skippedDuplicates} ${skippedDuplicates === 1 ? 'duplicate' : 'duplicates'} skipped`,
    );
  }
  return parts.join(' · ');
}

function AuthenticatedApp({
  account,
  onRefreshProfile,
  onSignOut,
  toastMessage,
  showToast,
}: AuthenticatedAppProps) {
  const navigate = useNavigate();
  const isDashboardRoute = Boolean(useMatch('/dashboard'));

  // Shared months state (initialized from GET /api/months -> defaultMonth)
  const [activeMonth, setActiveMonth] = useState<IsoMonth | null>(null);
  const [monthsReloadNonce, setMonthsReloadNonce] = useState(0);
  const [monthsState, setMonthsState] = useState<MonthsFetchState>({
    settledKey: null,
    error: null,
  });

  // Shared categories catalog (used by CategoryDrawer and SettingsView)
  const [refreshTrigger, setRefreshTrigger] = useState(0);
  const [categoriesState, setCategoriesState] = useState<CategoriesFetchState>({
    settledKey: null,
    catalog: null,
  });

  // Overlays & filters
  const [drawerCategoryId, setDrawerCategoryId] = useState<string | null>(null);
  const [txCategoryFilter, setTxCategoryFilter] = useState<string>('all');
  const [isMobileSettingsOpen, setIsMobileSettingsOpen] = useState(false);
  const [isUploadOpen, setIsUploadOpen] = useState(false);

  const visibleDrawerCategoryId = isDashboardRoute ? drawerCategoryId : null;

  const monthsRequestKey = String(monthsReloadNonce);
  useEffect(() => {
    const controller = new AbortController();

    apiClient
      .getMonths(controller.signal)
      .then((response) => {
        if (controller.signal.aborted) return;
        setActiveMonth((current) => {
          if (current && response.months.some((m) => m.month === current)) {
            return current;
          }
          return response.defaultMonth;
        });
        setMonthsState({ settledKey: monthsRequestKey, error: null });
      })
      .catch((error: unknown) => {
        if (isAbortError(error) || controller.signal.aborted) return;
        setMonthsState({
          settledKey: monthsRequestKey,
          error: getErrorMessage(error, 'Unable to load available months.'),
        });
      });

    return () => {
      controller.abort();
    };
  }, [monthsRequestKey]);

  const categoriesRequestKey = String(refreshTrigger);
  useEffect(() => {
    const controller = new AbortController();

    apiClient
      .getCategories(controller.signal)
      .then((catalog) => {
        if (controller.signal.aborted) return;
        setCategoriesState({ settledKey: categoriesRequestKey, catalog });
      })
      .catch((error: unknown) => {
        if (isAbortError(error) || controller.signal.aborted) return;
        setCategoriesState((prev) => ({
          settledKey: categoriesRequestKey,
          catalog: prev.catalog,
        }));
      });

    return () => {
      controller.abort();
    };
  }, [categoriesRequestKey]);

  // Silently retry loading months & categories on tab focus if backend was unreachable
  useEffect(() => {
    if (!monthsState.error && categoriesState.catalog !== null) return;
    const handleFocus = () => {
      if (monthsState.error) {
        setMonthsReloadNonce((n) => n + 1);
      }
      if (categoriesState.catalog === null) {
        setRefreshTrigger((n) => n + 1);
      }
    };
    window.addEventListener('focus', handleFocus);
    return () => window.removeEventListener('focus', handleFocus);
  }, [monthsState.error, categoriesState.catalog]);

  const handleDataMutated = useCallback(() => {
    setRefreshTrigger((n) => n + 1);
  }, []);

  const handleProfileSaved = useCallback(() => {
    setRefreshTrigger((n) => n + 1);
    setMonthsReloadNonce((n) => n + 1);
  }, []);

  const handleImportCompleted = useCallback(
    (result: PdfImportResponse) => {
      setIsUploadOpen(false);
      if (result.latestMonth) {
        setActiveMonth(result.latestMonth);
      }
      setMonthsReloadNonce((n) => n + 1);
      setRefreshTrigger((n) => n + 1);
      void onRefreshProfile();
      showToast(formatImportToast(result));
    },
    [onRefreshProfile, showToast],
  );

  const handleCategoryDeleted = useCallback(
    (result: DeleteCategoryResponse, categoryName: string) => {
      setTxCategoryFilter((cur) =>
        cur === result.deletedCategoryId ? 'all' : cur,
      );
      setDrawerCategoryId((cur) =>
        cur === result.deletedCategoryId ? null : cur,
      );
      setRefreshTrigger((n) => n + 1);

      if (result.reassignedTransactionCount > 0) {
        const count = result.reassignedTransactionCount;
        showToast(
          `Removed "${categoryName}" · ${count} ${count === 1 ? 'transaction' : 'transactions'} reassigned`,
        );
      } else {
        showToast(`Removed custom category "${categoryName}"`);
      }
    },
    [showToast],
  );

  const handleOpenFullTransactionsFromDrawer = useCallback(
    (categoryId: string) => {
      setDrawerCategoryId(null);
      setTxCategoryFilter(categoryId);
      navigate('/transactions');
    },
    [navigate],
  );

  const handleSignOutFromShell = useCallback(async () => {
    setIsMobileSettingsOpen(false);
    setDrawerCategoryId(null);
    await onSignOut();
  }, [onSignOut]);

  const isMonthsLoading = monthsState.settledKey !== monthsRequestKey;
  const isCategoriesLoading =
    categoriesState.settledKey !== categoriesRequestKey;
  const hasDataFetchError = useSyncExternalStore(
    subscribeDataFetchError,
    getHasDataFetchError,
  );

  return (
    <>
      <AppShell
        openAuditCount={0}
        account={account}
        hasDataFetchError={hasDataFetchError}
        onOpenUpload={() => setIsUploadOpen(true)}
        onOpenMobileSettings={() => setIsMobileSettingsOpen(true)}
        isDimmed={Boolean(visibleDrawerCategoryId) || isMobileSettingsOpen}
      >
        <Routes>
          <Route path="/login" element={<Navigate to="/dashboard" replace />} />
          <Route path="/" element={<Navigate to="/dashboard" replace />} />
          <Route
            path="/dashboard"
            element={
              <DashboardView
                activeMonth={activeMonth}
                onChangeMonth={setActiveMonth}
                isMonthsLoading={isMonthsLoading}
                monthsError={monthsState.error}
                refreshTrigger={refreshTrigger}
                onOpenAuditInbox={() => navigate('/audit')}
                onOpenCategoryDrawer={(catId) => setDrawerCategoryId(catId)}
                onOpenUpload={() => setIsUploadOpen(true)}
              />
            }
          />
          <Route
            path="/transactions"
            element={
              <TransactionsView
                activeMonth={activeMonth}
                isMonthsLoading={isMonthsLoading}
                monthsError={monthsState.error}
                categoryFilter={txCategoryFilter}
                onChangeCategoryFilter={setTxCategoryFilter}
                refreshTrigger={refreshTrigger}
                onDataMutated={handleDataMutated}
                onOpenUpload={() => setIsUploadOpen(true)}
                onShowToast={showToast}
              />
            }
          />
          <Route path="/audit" element={<AuditInboxView />} />
          <Route
            path="/settings"
            element={
              <SettingsView
                activeMonth={activeMonth}
                categoriesCatalog={categoriesState.catalog}
                isCategoriesLoading={isCategoriesLoading}
                onProfileSaved={handleProfileSaved}
                onCategoryDeleted={handleCategoryDeleted}
                onSignOut={handleSignOutFromShell}
                onShowToast={showToast}
              />
            }
          />
          <Route path="*" element={<Navigate to="/dashboard" replace />} />
        </Routes>
      </AppShell>

      <CategoryDrawer
        categoryId={visibleDrawerCategoryId}
        monthKey={activeMonth}
        categoriesCatalog={categoriesState.catalog}
        onClose={() => setDrawerCategoryId(null)}
        onTransactionUpdated={handleDataMutated}
        onOpenFullTransactions={handleOpenFullTransactionsFromDrawer}
        onShowToast={showToast}
      />

      {isMobileSettingsOpen && (
        <SettingsView
          activeMonth={activeMonth}
          categoriesCatalog={categoriesState.catalog}
          isCategoriesLoading={isCategoriesLoading}
          onProfileSaved={handleProfileSaved}
          onCategoryDeleted={handleCategoryDeleted}
          onSignOut={handleSignOutFromShell}
          onShowToast={showToast}
          isModal
          onCloseModal={() => setIsMobileSettingsOpen(false)}
        />
      )}

      <UploadCsvModal
        isOpen={isUploadOpen}
        onClose={() => setIsUploadOpen(false)}
        onImportCompleted={handleImportCompleted}
      />

      {toastMessage && (
        <div className="ledger-toast" role="status" aria-live="polite">
          {toastMessage}
        </div>
      )}
    </>
  );
}

export default function App() {
  const navigate = useNavigate();
  const {
    session,
    account,
    isLoading: isAuthLoading,
    refreshProfile,
    signOut,
  } = useAuth();

  const [toastMessage, setToastMessage] = useState<string | null>(null);
  const toastTimerRef = useRef<number | null>(null);

  const showToast = useCallback((msg: string) => {
    setToastMessage(msg);
    if (toastTimerRef.current !== null) {
      window.clearTimeout(toastTimerRef.current);
    }
    toastTimerRef.current = window.setTimeout(() => {
      setToastMessage(null);
      toastTimerRef.current = null;
    }, 3200);
  }, []);

  useEffect(() => {
    return () => {
      if (toastTimerRef.current !== null) {
        window.clearTimeout(toastTimerRef.current);
      }
    };
  }, []);

  const handleSignOut = useCallback(async () => {
    try {
      clearDataFetchErrors();
      await signOut();
      navigate('/login', { replace: true });
    } catch {
      showToast('Unable to sign out. Please try again.');
    }
  }, [navigate, showToast, signOut]);

  if (isAuthLoading) {
    return (
      <div className="auth-loading-screen" role="status" aria-live="polite">
        Loading Ledgerly...
      </div>
    );
  }

  if (!session || !account) {
    return (
      <Routes>
        <Route path="/login" element={<LoginView />} />
        <Route path="*" element={<Navigate to="/login" replace />} />
      </Routes>
    );
  }

  return (
    <AuthenticatedApp
      key={session.user.id}
      account={account}
      onRefreshProfile={refreshProfile}
      onSignOut={handleSignOut}
      toastMessage={toastMessage}
      showToast={showToast}
    />
  );
}
