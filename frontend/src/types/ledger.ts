export type TabId = 'dashboard' | 'transactions' | 'audit' | 'settings';

export type MonthKey = '2026-10' | '2026-11' | '2026-12';

export interface Category {
  id: string;
  name: string;
  shortName: string;
  color: string;
  isCustom?: boolean;
}

export interface Transaction {
  id: string;
  month: MonthKey;
  merchant: string;
  date: string;
  amount: number;
  categoryId: string;
  aiReasoning: string;
  shortReasoning?: string;
  isAuditFlagged?: boolean;
  isCustomRule?: boolean;
}

export interface ExcludedItem {
  id: string;
  month: MonthKey;
  merchant: string;
  date: string;
  amount: number;
  type: 'Income' | 'Refund' | 'Internal transfer';
}

export interface AuditOption {
  id: string;
  label: string;
  mobileLabel?: string;
  hasCapInput?: boolean;
  defaultCap?: number;
  capLabel?: string;
  capHelperTemplate?: string;
  memoryKind?: 'Soft Cap' | 'Expected Recurring' | 'One-Time Context';
}

export interface AuditCardItem {
  id: string;
  month: MonthKey;
  badgeLabel: string;
  badgeTone: 'amber' | 'sage';
  amount: number;
  title: string;
  description: string;
  mobileDescription?: string;
  linkedMerchant?: string;
  linkedSummary?: string;
  mobileLinkedSummary?: string;
  categoryId: string;
  options: AuditOption[];
  defaultSelectedOptionId?: string;
  status: 'open' | 'resolved' | 'dismissed';
  resolvedSummary?: string;
  resolvedDate?: string;
}

export interface AdvisorMemoryItem {
  id: string;
  title: string;
  subtitle: string;
}

export interface FinancialProfile {
  name: string;
  firstName: string;
  initials: string;
  email: string;
  monthlyTarget: number;
  advisorTone: 'Direct' | 'Supportive' | 'Analytical';
  locationContext: string;
}

export interface MonthCategorySummary {
  categoryId: string;
  amount: number;
  transactionCount: number;
  hasAuditFlag?: boolean;
}
