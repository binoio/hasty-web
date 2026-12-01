import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Account, IS_DEMO_MODE, MeResponse, SummaryResponse, api, formatCurrency } from './api';
import { BillsBudgetsView } from './components/BillsBudgetsView';
import { DashboardView } from './components/DashboardView';
import { ImportView } from './components/ImportView';
import { RegisterView } from './components/RegisterView';
import { ReportsView } from './components/ReportsView';

type Tab = 'dashboard' | 'register' | 'reports' | 'bills' | 'import';

export const App: React.FC = () => {
  const [tab, setTab] = useState<Tab>('dashboard');
  const [me, setMe] = useState<MeResponse | null>(null);
  const [summary, setSummary] = useState<SummaryResponse | null>(null);
  const [selectedAccountId, setSelectedAccountId] = useState<string | null>(null);
  const [error, setError] = useState('');

  const loadCore = useCallback(async () => {
    try {
      setError('');
      const [meRes, sumRes] = await Promise.all([api.me(), api.summary()]);
      setMe(meRes);
      setSummary(sumRes);
      document.title = `${meRes.app_title} — Personal Finance Viewer`;
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load Hasty Web.');
    }
  }, []);

  useEffect(() => {
    void loadCore();
  }, [loadCore]);

  const accounts: Account[] = summary?.accounts ?? [];

  const groupedAccounts = useMemo(() => {
    const groups = new Map<string, Account[]>();
    for (const acct of accounts) {
      const list = groups.get(acct.type) ?? [];
      list.push(acct);
      groups.set(acct.type, list);
    }
    return Array.from(groups.entries());
  }, [accounts]);

  const openAccountRegister = (accountId: string | null) => {
    setSelectedAccountId(accountId);
    setTab('register');
  };

  return (
    <div className="app-shell">
      <header className="header-banner">
        <div className="header-left">
          <div className="brand">
            <span className="brand-mark">H</span>
            <span>{me?.app_title ?? 'Hasty'}</span>
          </div>
          <nav className="nav-tabs" aria-label="Primary">
            <button
              className={`nav-tab ${tab === 'dashboard' ? 'active' : ''}`}
              onClick={() => setTab('dashboard')}
            >
              Dashboard
            </button>
            <button
              className={`nav-tab ${tab === 'register' ? 'active' : ''}`}
              onClick={() => setTab('register')}
            >
              Register
            </button>
            <button
              className={`nav-tab ${tab === 'reports' ? 'active' : ''}`}
              onClick={() => setTab('reports')}
            >
              Reports
            </button>
            <button
              className={`nav-tab ${tab === 'bills' ? 'active' : ''}`}
              onClick={() => setTab('bills')}
            >
              Bills &amp; Budgets
            </button>
            <button
              className={`nav-tab ${tab === 'import' ? 'active' : ''}`}
              onClick={() => setTab('import')}
            >
              Import
            </button>
          </nav>
        </div>

        <div className="header-right">
          {summary && (
            <div className="net-worth-box">
              <div className="net-worth-label">Net Worth</div>
              <div className="net-worth-value">{formatCurrency(summary.net_worth)}</div>
            </div>
          )}
          {me && (
            <div className="user-pill" title={me.email}>
              <span>{me.display_name}</span>
              <span className="role-tag">{me.primary_role}</span>
            </div>
          )}
        </div>
      </header>

      <div className="workspace">
        <aside className="sidebar">
          <button
            className={`account-item ${tab === 'register' && selectedAccountId === null ? 'active' : ''}`}
            onClick={() => openAccountRegister(null)}
          >
            <div>
              <div className="acct-name">All Accounts</div>
              <div className="acct-meta">
                {summary ? `${summary.transaction_count.toLocaleString()} txns` : '—'}
              </div>
            </div>
            <span className="acct-bal">{summary ? formatCurrency(summary.net_worth) : ''}</span>
          </button>

          {groupedAccounts.map(([type, accts]) => {
            const groupTotal = accts.reduce((acc, a) => acc + a.balance, 0);
            return (
              <div key={type}>
                <div className="sidebar-section-title">
                  <span>{type}</span>
                  <span className="mono">{formatCurrency(groupTotal)}</span>
                </div>
                {accts.map((a) => (
                  <button
                    key={a.id}
                    className={`account-item ${tab === 'register' && selectedAccountId === a.id ? 'active' : ''}`}
                    onClick={() => openAccountRegister(a.id)}
                  >
                    <div style={{ minWidth: 0 }}>
                      <div className="acct-name" title={a.name}>
                        {a.name}
                      </div>
                      <div className="acct-meta">{a.transaction_count.toLocaleString()} txns</div>
                    </div>
                    <span className={`acct-bal ${a.balance < 0 ? 'amt-neg' : 'amt-pos'}`}>
                      {formatCurrency(a.balance)}
                    </span>
                  </button>
                ))}
              </div>
            );
          })}
        </aside>

        <main className="main-content">
          {IS_DEMO_MODE && (
            <div className="banner-info banner-warn">
              <strong>Read-only demo.</strong> Hasty Web is running entirely in your browser
              (Python in WebAssembly via Pyodide) with a fictional household&rsquo;s Haste backup.
              Nothing is uploaded or saved.{' '}
              <a href="https://github.com/binoio/hasty-web">Source on GitHub</a>
            </div>
          )}
          {error && <div className="banner-info banner-err">{error}</div>}
          {IS_DEMO_MODE && !summary && !error ? (
            <div className="card" style={{ color: 'var(--muted)' }}>
              Starting Hasty in your browser (Pyodide)&hellip; the first load downloads the Python
              runtime and can take a few seconds.
            </div>
          ) : (
          <>

          {tab === 'dashboard' && (
            <DashboardView
              summary={summary}
              onSelectAccount={(id) => openAccountRegister(id)}
              onGoImport={() => setTab('import')}
              canImport={!!me?.can_import}
            />
          )}
          {tab === 'register' && (
            <RegisterView
              accounts={accounts}
              selectedAccountId={selectedAccountId}
              onSelectAccount={setSelectedAccountId}
            />
          )}
          {tab === 'reports' && (
            <ReportsView accounts={accounts} selectedAccountId={selectedAccountId} />
          )}
          {tab === 'bills' && <BillsBudgetsView />}
          {tab === 'import' && (
            <ImportView canImport={!!me?.can_import} onImported={() => void loadCore()} />
          )}
          </>
          )}
        </main>
      </div>
    </div>
  );
};
