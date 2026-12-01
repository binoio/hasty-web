import { pyodideRpc } from './pyodide/bridge';

export interface ImportRecord {
  id: number;
  filename: string;
  stored_path: string;
  sha256: string;
  size_bytes: number;
  imported_by: string;
  imported_at: string;
  account_count: number;
  transaction_count: number;
  bill_count: number;
  budget_count: number;
  is_active: boolean;
}

export interface MeResponse {
  email: string;
  display_name: string;
  roles: string[];
  primary_role: string;
  can_view: boolean;
  can_import: boolean;
  auth_mode: string;
  app_title: string;
  active_import: ImportRecord | null;
}

export interface Account {
  id: string;
  name: string;
  type: string;
  balance: number;
  cleared_balance: number;
  transaction_count: number;
  first_date: string | null;
  last_date: string | null;
}

export interface SummaryResponse {
  net_worth: number;
  assets: number;
  liabilities: number;
  account_count: number;
  transaction_count: number;
  first_date: string | null;
  last_date: string | null;
  total_inflow: number;
  total_outflow: number;
  bill_count: number;
  budget_count: number;
  by_type: { type: string; count: number; balance: number }[];
  accounts: Account[];
  active_import: ImportRecord | null;
}

export interface SplitItem {
  id: string;
  transaction_id: string;
  category: string;
  memo: string;
  amount: number;
}

export interface Transaction {
  id: string;
  account_id: string;
  account_name: string;
  date_iso: string;
  date_string: string;
  check_number: string;
  payee: string;
  memo: string;
  category: string;
  amount: number;
  cleared_status: string;
  running_balance: number;
  splits: SplitItem[];
}

export interface TransactionsResponse {
  total: number;
  net_amount: number;
  total_deposits: number;
  total_payments: number;
  limit: number;
  offset: number;
  items: Transaction[];
}

export interface CategoryOption {
  label: string;
  value: string;
  count: number;
  net_amount: number;
}

export interface CategoryReportItem {
  category: string;
  count: number;
  income: number;
  expense: number;
  net: number;
}

export interface CategoryReportResponse {
  total_income: number;
  total_expense: number;
  net: number;
  items: CategoryReportItem[];
}

export interface CashflowItem {
  period: string;
  count: number;
  income: number;
  expense: number;
  net: number;
}

export interface ScheduledBill {
  id: string;
  payee: string;
  amount: number;
  frequency: string;
  next_due_date: string;
  account_name: string;
  category: string;
  memo: string;
  is_auto_pay: boolean;
  is_paid: boolean;
}

export interface BudgetCategory {
  id: string;
  category_name: string;
  is_income: boolean;
  monthly_budget: number;
}

export function apiUrl(path: string, params?: Record<string, string | number | boolean | undefined | null>): string {
  const clean = path.replace(/^\/+/, '');
  const qs = new URLSearchParams();
  if (params) {
    for (const [k, v] of Object.entries(params)) {
      if (v !== undefined && v !== null && v !== '') {
        qs.set(k, String(v));
      }
    }
  }
  const suffix = qs.toString() ? `?${qs.toString()}` : '';
  return `./${clean}${suffix}`;
}

async function fetchJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, { credentials: 'same-origin', ...init });
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (body?.detail) msg = String(body.detail);
    } catch {
      // ignore
    }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

export const IS_DEMO_MODE = import.meta.env.VITE_DEMO_MODE === 'pyodide';

type Params = Record<string, string | number | boolean | undefined>;

/** Server request, or the same call answered in-browser by the Pyodide demo. */
function call<T>(method: string, path: string, params?: Params): Promise<T> {
  return IS_DEMO_MODE ? pyodideRpc<T>(method, params ?? {}) : fetchJson<T>(apiUrl(path, params));
}

export const api = {
  me: () => call<MeResponse>('me', 'api/me'),
  summary: () => call<SummaryResponse>('summary', 'api/summary'),
  categories: () => call<CategoryOption[]>('categories', 'api/categories'),
  transactions: (params: Record<string, string | number | undefined>) =>
    call<TransactionsResponse>('transactions', 'api/transactions', params),
  categoryReport: (params: Record<string, string | boolean | undefined>) =>
    call<CategoryReportResponse>('categoryReport', 'api/reports/categories', params),
  cashflowReport: (params: Record<string, string | boolean | undefined>) =>
    call<CashflowItem[]>('cashflowReport', 'api/reports/cashflow', params),
  bills: () => call<ScheduledBill[]>('bills', 'api/bills'),
  budgets: () => call<BudgetCategory[]>('budgets', 'api/budgets'),
  imports: () => call<ImportRecord[]>('imports', 'api/imports'),
  uploadImport: async (file: File): Promise<ImportRecord> => {
    if (IS_DEMO_MODE) throw new Error('This demo is read-only.');
    const form = new FormData();
    form.append('file', file);
    return fetchJson<ImportRecord>(apiUrl('api/imports'), {
      method: 'POST',
      body: form,
    });
  },
  activateImport: (id: number) => {
    if (IS_DEMO_MODE) return Promise.reject(new Error('This demo is read-only.'));
    return fetchJson<ImportRecord>(apiUrl(`api/imports/${id}/activate`), { method: 'POST' });
  },
};

export function formatCurrency(amount: number): string {
  const abs = Math.abs(amount).toLocaleString('en-US', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  return amount < 0 ? `-$${abs}` : `$${abs}`;
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}
