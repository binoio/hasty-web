import React, { useEffect, useState } from 'react';
import {
  Account,
  CategoryOption,
  TransactionsResponse,
  api,
  IS_DEMO_MODE,
  apiUrl,
  formatCurrency,
} from '../api';
import { downloadDemoCsv } from '../pyodide/bridge';

interface Props {
  accounts: Account[];
  selectedAccountId: string | null;
  onSelectAccount: (accountId: string | null) => void;
}

const PAGE_SIZE = 150;

export const RegisterView: React.FC<Props> = ({
  accounts,
  selectedAccountId,
  onSelectAccount,
}) => {
  const [q, setQ] = useState('');
  const [category, setCategory] = useState('');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [cleared, setCleared] = useState('');
  const [txType, setTxType] = useState('');
  const [sort, setSort] = useState('date_desc');
  const [offset, setOffset] = useState(0);

  const [categories, setCategories] = useState<CategoryOption[]>([]);
  const [data, setData] = useState<TransactionsResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [expandedSplits, setExpandedSplits] = useState<Record<string, boolean>>({});

  useEffect(() => {
    api.categories().then(setCategories).catch(() => {});
  }, [accounts]);

  useEffect(() => {
    setOffset(0);
  }, [selectedAccountId, q, category, dateFrom, dateTo, cleared, txType, sort]);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError('');
    const timer = window.setTimeout(() => {
      api
        .transactions({
          account_id: selectedAccountId ?? undefined,
          q: q.trim() || undefined,
          category: category || undefined,
          date_from: dateFrom || undefined,
          date_to: dateTo || undefined,
          cleared: cleared || undefined,
          type: txType || undefined,
          sort,
          limit: PAGE_SIZE,
          offset,
        })
        .then((res) => {
          if (!cancelled) setData(res);
        })
        .catch((err: Error) => {
          if (!cancelled) setError(err.message);
        })
        .finally(() => {
          if (!cancelled) setLoading(false);
        });
    }, 150);

    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [selectedAccountId, q, category, dateFrom, dateTo, cleared, txType, sort, offset]);

  const activeAccount = accounts.find((a) => a.id === selectedAccountId) ?? null;

  const csvParams = {
    account_id: selectedAccountId ?? undefined,
    q: q.trim() || undefined,
    category: category || undefined,
    date_from: dateFrom || undefined,
    date_to: dateTo || undefined,
    cleared: cleared || undefined,
    type: txType || undefined,
  };
  const csvHref = apiUrl('api/export/csv', csvParams);

  const resetFilters = () => {
    setQ('');
    setCategory('');
    setDateFrom('');
    setDateTo('');
    setCleared('');
    setTxType('');
    setSort('date_desc');
    setOffset(0);
  };

  return (
    <div>
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'baseline',
          marginBottom: 10,
          flexWrap: 'wrap',
          gap: 10,
        }}
      >
        <div>
          <h2 style={{ margin: 0 }}>
            {activeAccount ? activeAccount.name : 'All Accounts Register'}
          </h2>
          <div style={{ fontSize: 12, color: 'var(--muted)', marginTop: 2 }}>
            {activeAccount
              ? `${activeAccount.type} • Balance ${formatCurrency(activeAccount.balance)} • Cleared ${formatCurrency(activeAccount.cleared_balance)}`
              : `${accounts.length} accounts combined`}
          </div>
        </div>
        <div style={{ display: 'flex', gap: 8 }}>
          {IS_DEMO_MODE ? (
            <button className="btn" onClick={() => void downloadDemoCsv(csvParams)}>
              Export CSV
            </button>
          ) : (
            <a className="btn" href={csvHref} download="hasty-export.csv" style={{ textDecoration: 'none' }}>
              Export CSV
            </a>
          )}
        </div>
      </div>

      <div className="filter-bar">
        <input
          type="search"
          placeholder="Search payee, memo, category, check #..."
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
        <select
          value={selectedAccountId ?? ''}
          onChange={(e) => onSelectAccount(e.target.value || null)}
          aria-label="Account"
        >
          <option value="">All Accounts</option>
          {accounts.map((a) => (
            <option key={a.id} value={a.id}>
              {a.name} ({a.type})
            </option>
          ))}
        </select>
        <select
          value={category}
          onChange={(e) => setCategory(e.target.value)}
          aria-label="Category"
        >
          <option value="">All Categories</option>
          {categories.map((c) => (
            <option key={c.value || '__uncat__'} value={c.value || '__uncategorized__'}>
              {c.label} ({c.count})
            </option>
          ))}
        </select>
        <select value={txType} onChange={(e) => setTxType(e.target.value)} aria-label="Type">
          <option value="">Payments &amp; Deposits</option>
          <option value="payment">Payments Only</option>
          <option value="deposit">Deposits Only</option>
        </select>
        <select value={cleared} onChange={(e) => setCleared(e.target.value)} aria-label="Cleared">
          <option value="">Any Status</option>
          <option value="reconciled">Reconciled (R/X)</option>
          <option value="cleared">Cleared (c/*/R/X)</option>
          <option value="uncleared">Uncleared</option>
        </select>
        <input
          type="date"
          value={dateFrom}
          onChange={(e) => setDateFrom(e.target.value)}
          title="From date"
        />
        <input
          type="date"
          value={dateTo}
          onChange={(e) => setDateTo(e.target.value)}
          title="To date"
        />
        <select value={sort} onChange={(e) => setSort(e.target.value)} aria-label="Sort">
          <option value="date_desc">Newest First</option>
          <option value="date_asc">Oldest First</option>
          <option value="amount_asc">Largest Payment</option>
          <option value="amount_desc">Largest Deposit</option>
          <option value="payee_asc">Payee A–Z</option>
        </select>
        <button className="btn" onClick={resetFilters}>
          Reset
        </button>
      </div>

      {error && <div className="banner-info banner-err">{error}</div>}

      {data && (
        <div
          style={{
            display: 'flex',
            gap: 18,
            fontSize: 12,
            color: 'var(--muted)',
            marginBottom: 8,
            flexWrap: 'wrap',
          }}
        >
          <span>
            Matching: <strong>{data.total.toLocaleString()}</strong>
          </span>
          <span>
            Deposits: <strong className="amt-pos mono">{formatCurrency(data.total_deposits)}</strong>
          </span>
          <span>
            Payments: <strong className="amt-neg mono">{formatCurrency(data.total_payments)}</strong>
          </span>
          <span>
            Net:{' '}
            <strong className={`mono ${data.net_amount < 0 ? 'amt-neg' : 'amt-pos'}`}>
              {formatCurrency(data.net_amount)}
            </strong>
          </span>
          {loading && <span>Refreshing...</span>}
        </div>
      )}

      <div className="table-wrap">
        <table className="ledger">
          <thead>
            <tr>
              <th>Date</th>
              {!activeAccount && <th>Account</th>}
              <th>Num</th>
              <th>Payee / Memo</th>
              <th>Category</th>
              <th>Clr</th>
              <th className="num">Payment</th>
              <th className="num">Deposit</th>
              <th className="num">Balance</th>
            </tr>
          </thead>
          <tbody>
            {!data || data.items.length === 0 ? (
              <tr>
                <td colSpan={activeAccount ? 8 : 9} style={{ textAlign: 'center', padding: 24, color: 'var(--muted)' }}>
                  {loading ? 'Loading register...' : 'No transactions match the current filter.'}
                </td>
              </tr>
            ) : (
              data.items.map((tx) => {
                const isPayment = tx.amount < 0;
                const isDeposit = tx.amount > 0;
                const isReconciled = ['R', 'X'].includes(tx.cleared_status.toUpperCase());
                const hasSplits = tx.splits && tx.splits.length > 0;
                const isExpanded = !!expandedSplits[tx.id];

                return (
                  <React.Fragment key={tx.id}>
                    <tr>
                      <td className="mono" style={{ whiteSpace: 'nowrap' }}>
                        {tx.date_string || '—'}
                      </td>
                      {!activeAccount && (
                        <td style={{ whiteSpace: 'nowrap', fontSize: 12 }}>{tx.account_name}</td>
                      )}
                      <td className="mono" style={{ fontSize: 12 }}>
                        {tx.check_number}
                      </td>
                      <td>
                        <div className="payee-main">{tx.payee || '(No Payee)'}</div>
                        {tx.memo && <div className="payee-memo">{tx.memo}</div>}
                        {hasSplits && (
                          <button
                            className="split-toggle"
                            onClick={() =>
                              setExpandedSplits((prev) => ({ ...prev, [tx.id]: !prev[tx.id] }))
                            }
                          >
                            {isExpanded ? 'Hide' : 'Show'} {tx.splits.length} splits
                          </button>
                        )}
                      </td>
                      <td style={{ fontSize: 12 }}>
                        {tx.category || (hasSplits ? '--Split--' : '')}
                      </td>
                      <td>
                        {tx.cleared_status && (
                          <span className={`clr-badge ${isReconciled ? 'reconciled' : ''}`}>
                            {tx.cleared_status}
                          </span>
                        )}
                      </td>
                      <td className="num amt-neg">
                        {isPayment ? formatCurrency(Math.abs(tx.amount)) : ''}
                      </td>
                      <td className="num amt-pos">
                        {isDeposit ? formatCurrency(tx.amount) : ''}
                      </td>
                      <td className={`num ${tx.running_balance < 0 ? 'amt-neg' : ''}`}>
                        {formatCurrency(tx.running_balance)}
                      </td>
                    </tr>
                    {hasSplits &&
                      isExpanded &&
                      tx.splits.map((sp) => (
                        <tr key={sp.id} className="split-row">
                          <td colSpan={activeAccount ? 3 : 4}>Split</td>
                          <td colSpan={2}>
                            <strong>{sp.category || '(Uncategorized)'}</strong>
                            {sp.memo ? ` — ${sp.memo}` : ''}
                          </td>
                          <td className="num amt-neg">
                            {sp.amount < 0 ? formatCurrency(Math.abs(sp.amount)) : ''}
                          </td>
                          <td className="num amt-pos">
                            {sp.amount > 0 ? formatCurrency(sp.amount) : ''}
                          </td>
                          <td />
                        </tr>
                      ))}
                  </React.Fragment>
                );
              })
            )}
          </tbody>
        </table>

        {data && data.total > 0 && (
          <div className="pagination">
            <span>
              Showing {offset + 1}–{Math.min(offset + data.items.length, data.total)} of{' '}
              {data.total.toLocaleString()}
            </span>
            <div style={{ display: 'flex', gap: 8 }}>
              <button
                className="btn"
                disabled={offset === 0}
                onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
              >
                Previous
              </button>
              <button
                className="btn"
                disabled={offset + PAGE_SIZE >= data.total}
                onClick={() => setOffset(offset + PAGE_SIZE)}
              >
                Next
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
