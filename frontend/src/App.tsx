import { useState } from 'react';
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
  CUSTOM_CATEGORY_PALETTE,
  INITIAL_ADVISOR_MEMORY,
  INITIAL_AUDIT_CARDS,
  INITIAL_CATEGORIES,
  INITIAL_EXCLUDED_ITEMS,
  INITIAL_PROFILE,
  INITIAL_TRANSACTIONS,
  type TransactionRecord,
} from './data/mockData';
import type {
  AdvisorMemoryItem,
  AuditCardItem,
  Category,
  FinancialProfile,
  MonthKey,
} from './types/ledger';
import './App.css';

export default function App() {
  const navigate = useNavigate();
  const isDashboardRoute = Boolean(useMatch('/dashboard'));
  const { session, account, isLoading: isAuthLoading, signOut } = useAuth();

  const [monthKey, setMonthKey] = useState<MonthKey>('2026-12');
  const [profile, setProfile] = useState<FinancialProfile>(INITIAL_PROFILE);
  const [categories, setCategories] = useState<Category[]>(INITIAL_CATEGORIES);
  const [transactions, setTransactions] =
    useState<TransactionRecord[]>(INITIAL_TRANSACTIONS);
  const [auditCards, setAuditCards] =
    useState<AuditCardItem[]>(INITIAL_AUDIT_CARDS);
  const [advisorMemories, setAdvisorMemories] = useState<AdvisorMemoryItem[]>(
    INITIAL_ADVISOR_MEMORY,
  );

  // Overlays & filters
  const [drawerCategoryId, setDrawerCategoryId] = useState<string | null>(null);
  const [txCategoryFilter, setTxCategoryFilter] = useState<string>('all');
  const [isMobileSettingsOpen, setIsMobileSettingsOpen] = useState(false);
  const [isUploadOpen, setIsUploadOpen] = useState(false);
  const [toastMessage, setToastMessage] = useState<string | null>(null);

  const visibleDrawerCategoryId = isDashboardRoute ? drawerCategoryId : null;

  const showToast = (msg: string) => {
    setToastMessage(msg);
    window.setTimeout(() => {
      setToastMessage((cur) => (cur === msg ? null : cur));
    }, 3200);
  };

  const openAuditCount = auditCards.filter((c) => c.status === 'open').length;

  const handleChangeTransactionCategory = (
    txId: string,
    newCategoryId: string,
  ) => {
    const targetCat = categories.find((c) => c.id === newCategoryId);
    setTransactions((prev) =>
      prev.map((tx) => {
        if (tx.id !== txId) return tx;
        return {
          ...tx,
          categoryId: newCategoryId,
          isCustomRule: Boolean(targetCat?.isCustom),
          aiReasoning: targetCat?.isCustom
            ? `Assigned to your saved custom category '${targetCat.name}'.`
            : `Updated to ${targetCat?.name ?? newCategoryId} by you.`,
          shortReasoning: targetCat?.isCustom
            ? 'Saved custom rule'
            : `Categorized as ${targetCat?.name ?? newCategoryId}`,
        };
      }),
    );
    if (targetCat) {
      showToast(`Moved transaction to ${targetCat.name}`);
    }
  };

  const handleCreateCustomCategory = (name: string, assignToTxId?: string) => {
    const slug =
      name
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, '-')
        .replace(/(^-|-$)/g, '') || `custom-${Date.now()}`;
    const existing = categories.find(
      (c) => c.name.toLowerCase() === name.toLowerCase(),
    );

    let categoryId = existing?.id ?? slug;
    if (!existing) {
      if (categories.some((c) => c.id === categoryId)) {
        categoryId = `${slug}-${Date.now()}`;
      }
      const customCount = categories.filter((c) => c.isCustom).length;
      const color =
        CUSTOM_CATEGORY_PALETTE[customCount % CUSTOM_CATEGORY_PALETTE.length];
      const newCat: Category = {
        id: categoryId,
        name,
        shortName: name,
        color,
        isCustom: true,
      };
      setCategories((prev) => [...prev, newCat]);
    }

    if (assignToTxId) {
      setTransactions((prev) =>
        prev.map((tx) =>
          tx.id === assignToTxId
            ? {
                ...tx,
                categoryId,
                isCustomRule: true,
                aiReasoning: `Assigned to your saved custom category '${name}'.`,
                shortReasoning: 'Saved custom rule',
              }
            : tx,
        ),
      );
    }

    showToast(`Saved custom category "${name}"`);
  };

  const handleRemoveCustomCategory = (categoryId: string) => {
    const target = categories.find((c) => c.id === categoryId);
    setCategories((prev) => prev.filter((c) => c.id !== categoryId));
    setTransactions((prev) =>
      prev.map((tx) =>
        tx.categoryId === categoryId
          ? {
              ...tx,
              categoryId: 'shopping',
              isCustomRule: false,
            }
          : tx,
      ),
    );
    if (txCategoryFilter === categoryId) {
      setTxCategoryFilter('all');
    }
    if (target) {
      showToast(`Removed custom category "${target.name}"`);
    }
  };

  const handleResolveAuditCard = (
    cardId: string,
    selectedOptionId: string,
    capAmount?: number,
  ) => {
    const card = auditCards.find((c) => c.id === cardId);
    if (!card) return;
    const option = card.options.find((o) => o.id === selectedOptionId);
    if (!option) return;

    const summary =
      option.hasCapInput && capAmount
        ? `Saved soft cap of €${capAmount}/mo (${option.label})`
        : `Response saved: ${option.label}`;

    setAuditCards((prev) =>
      prev.map((c) =>
        c.id === cardId
          ? {
              ...c,
              status: 'resolved',
              resolvedSummary: summary,
              resolvedDate: 'Just now',
            }
          : c,
      ),
    );

    if (option.hasCapInput && capAmount) {
      const cat = categories.find((c) => c.id === card.categoryId);
      const memTitle = `Soft cap: €${capAmount}/mo ${cat?.shortName ?? 'Spending'}`;
      setAdvisorMemories((prev) => [
        {
          id: `mem-${Date.now()}`,
          title: memTitle,
          subtitle: 'Soft Cap · Dec 2026',
        },
        ...prev.filter((m) => m.title !== memTitle),
      ]);
    } else if (option.memoryKind === 'Expected Recurring') {
      setAdvisorMemories((prev) => [
        {
          id: `mem-${Date.now()}`,
          title: card.title,
          subtitle: 'Expected Recurring',
        },
        ...prev,
      ]);
    }

    showToast('Audit response saved to Advisor Memory');
  };

  const handleDismissAuditCard = (cardId: string) => {
    setAuditCards((prev) =>
      prev.map((c) => (c.id === cardId ? { ...c, status: 'dismissed' } : c)),
    );
    showToast('Audit item dismissed');
  };

  const handleSaveProfile = (
    monthlyTarget: number,
    advisorTone: FinancialProfile['advisorTone'],
  ) => {
    setProfile((prev) => ({ ...prev, monthlyTarget, advisorTone }));
    showToast(
      `Monthly target updated to €${monthlyTarget.toLocaleString('en-US')}`,
    );
  };

  const handleDeleteMemory = (memoryId: string) => {
    setAdvisorMemories((prev) => prev.filter((m) => m.id !== memoryId));
    showToast('Removed Advisor Memory rule');
  };

  const handleImportSampleCsv = (fileName: string) => {
    const newTx: TransactionRecord = {
      id: `tx-csv-${Date.now()}`,
      month: '2026-12',
      merchant: 'BioLaden Prenzlauer Berg',
      date: 'Dec 12',
      amount: 18.6,
      categoryId: 'groceries',
      aiReasoning: `Imported from ${fileName} · Recognized as organic grocery store.`,
    };
    setTransactions((prev) => [newTx, ...prev]);
    setMonthKey('2026-12');
    showToast(`Imported 1 new transaction from ${fileName}`);
  };

  const handleOpenFullTransactionsFromDrawer = (categoryId: string) => {
    setDrawerCategoryId(null);
    setTxCategoryFilter(categoryId);
    navigate('/transactions');
  };

  const handleSignOut = async () => {
    try {
      await signOut();
      setIsMobileSettingsOpen(false);
      setDrawerCategoryId(null);
      navigate('/login', { replace: true });
    } catch {
      showToast('Unable to sign out. Please try again.');
    }
  };

  const effectiveProfile: FinancialProfile = account
    ? {
        ...profile,
        name: account.name,
        firstName: account.firstName,
        initials: account.initials,
        email: account.email,
      }
    : profile;

  if (isAuthLoading) {
    return (
      <div className="auth-loading-screen" role="status" aria-live="polite">
        Loading Ledgerly...
      </div>
    );
  }

  if (!session) {
    return (
      <Routes>
        <Route path="/login" element={<LoginView />} />
        <Route path="*" element={<Navigate to="/login" replace />} />
      </Routes>
    );
  }

  return (
    <>
      <AppShell
        openAuditCount={openAuditCount}
        profile={effectiveProfile}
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
                monthKey={monthKey}
                onChangeMonth={setMonthKey}
                monthlyTarget={effectiveProfile.monthlyTarget}
                categories={categories}
                transactions={transactions}
                excludedItems={INITIAL_EXCLUDED_ITEMS}
                openAuditCount={openAuditCount}
                onOpenAuditInbox={() => navigate('/audit')}
                onOpenCategoryDrawer={(catId) => setDrawerCategoryId(catId)}
              />
            }
          />
          <Route
            path="/transactions"
            element={
              <TransactionsView
                monthKey={monthKey}
                categories={categories}
                transactions={transactions}
                initialCategoryFilter={txCategoryFilter}
                onChangeCategoryFilter={setTxCategoryFilter}
                onChangeTransactionCategory={handleChangeTransactionCategory}
                onCreateCustomCategory={handleCreateCustomCategory}
              />
            }
          />
          <Route
            path="/audit"
            element={
              <AuditInboxView
                monthKey={monthKey}
                auditCards={auditCards}
                transactions={transactions}
                onResolveCard={handleResolveAuditCard}
                onDismissCard={handleDismissAuditCard}
              />
            }
          />
          <Route
            path="/settings"
            element={
              <SettingsView
                profile={effectiveProfile}
                categories={categories}
                advisorMemories={advisorMemories}
                onSaveProfile={handleSaveProfile}
                onRemoveCustomCategory={handleRemoveCustomCategory}
                onDeleteMemory={handleDeleteMemory}
                onSignOut={handleSignOut}
              />
            }
          />
          <Route path="*" element={<Navigate to="/dashboard" replace />} />
        </Routes>
      </AppShell>

      <CategoryDrawer
        categoryId={visibleDrawerCategoryId}
        monthKey={monthKey}
        categories={categories}
        transactions={transactions}
        onClose={() => setDrawerCategoryId(null)}
        onChangeTransactionCategory={handleChangeTransactionCategory}
        onOpenFullTransactions={handleOpenFullTransactionsFromDrawer}
      />

      {isMobileSettingsOpen && (
        <SettingsView
          profile={effectiveProfile}
          categories={categories}
          advisorMemories={advisorMemories}
          onSaveProfile={handleSaveProfile}
          onRemoveCustomCategory={handleRemoveCustomCategory}
          onDeleteMemory={handleDeleteMemory}
          onSignOut={handleSignOut}
          isModal
          onCloseModal={() => setIsMobileSettingsOpen(false)}
        />
      )}

      <UploadCsvModal
        isOpen={isUploadOpen}
        onClose={() => setIsUploadOpen(false)}
        onImportSample={handleImportSampleCsv}
      />

      {toastMessage && (
        <div className="ledger-toast" role="status" aria-live="polite">
          {toastMessage}
        </div>
      )}
    </>
  );
}
