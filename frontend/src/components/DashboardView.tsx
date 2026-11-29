import React from 'react';
import { SummaryResponse, formatCurrency } from '../api';

interface Props {
  summary: SummaryResponse | null;
  onSelectAccount: (accountId: string) => void;
  onGoImport: () => void;
  canImport: boolean;
}

export const DashboardView: React.FC<Props> = ({
  summary,
  onSelectAccount,
  onGoImport,
  canImport,
}) => {
  if (!summary) {
    return <div className="card">Loading financial summary...</div>;
  }

  if (summary.account_count === 0) {
    return (
      <div className="card">
        <h2>No Haste Backup Loaded</h2>
        <p style={{ color: 'var(--muted)', lineHeight: 1.5 }}>
          Import a Haste JSON backup export to browse accounts, checkbook registers,
          category reports, and scheduled bills.
        </p>
        {canImport && (
          <button className="btn btn-primary" onClick={onGoImport}>
            Import Haste JSON Backup
          </button>
        )}
      </div>
    );
  }

  return (
    <div>
      {summary.active_import && (
        <div className="banner-info banner-ok">
          Active snapshot: <strong>{summary.active_import.filename}</strong> &bull; imported{' '}
          {summary.active_import.imported_at} by {summary.active_import.imported_by}
        </div>
      )}

      <div className="kpi-grid">
        <div className="card">
          <div className="kpi-label">Net Worth</div>
          <div className={`kpi-value ${summary.net_worth < 0 ? 'amt-neg' : 'amt-pos'}`}>
            {formatCurrency(summary.net_worth)}
          </div>
          <div className="kpi-sub">{summary.account_count} accounts</div>
        </div>
        <div className="card">
          <div className="kpi-label">Positive Balances</div>
          <div className="kpi-value amt-pos">{formatCurrency(summary.assets)}</div>
          <div className="kpi-sub">Total inflows: {formatCurrency(summary.total_inflow)}</div>
        </div>
        <div className="card">
          <div className="kpi-label">Negative Balances</div>
          <div className="kpi-value amt-neg">{formatCurrency(summary.liabilities)}</div>
          <div className="kpi-sub">Total outflows: {formatCurrency(summary.total_outflow)}</div>
        </div>
        <div className="card">
          <div className="kpi-label">Transactions</div>
          <div className="kpi-value">{summary.transaction_count.toLocaleString()}</div>
          <div className="kpi-sub">
            {summary.first_date && summary.last_date
              ? `${summary.first_date} to ${summary.last_date}`
              : 'No dated entries'}
          </div>
        </div>
      </div>

      <div className="card" style={{ marginBottom: 16 }}>
        <h3>Balances by Account Type</h3>
        <div className="kpi-grid" style={{ marginBottom: 0 }}>
          {summary.by_type.map((g) => (
            <div
              key={g.type}
              style={{
                border: '1px solid var(--border)',
                borderRadius: 6,
                padding: '10px 12px',
                background: 'var(--haste-green-bar)',
              }}
            >
              <div className="kpi-label">
                {g.type} ({g.count})
              </div>
              <div
                className={`mono ${g.balance < 0 ? 'amt-neg' : 'amt-pos'}`}
                style={{ fontSize: 16, fontWeight: 700, marginTop: 4 }}
              >
                {formatCurrency(g.balance)}
              </div>
            </div>
          ))}
        </div>
      </div>

      <div className="table-wrap">
        <table className="ledger">
          <thead>
            <tr>
              <th>Account</th>
              <th>Type</th>
              <th>Date Range</th>
              <th className="num">Transactions</th>
              <th className="num">Cleared Balance</th>
              <th className="num">Ending Balance</th>
            </tr>
          </thead>
          <tbody>
            {summary.accounts.map((a) => (
              <tr
                key={a.id}
                style={{ cursor: 'pointer' }}
                onClick={() => onSelectAccount(a.id)}
              >
                <td className="payee-main">{a.name}</td>
                <td>{a.type}</td>
                <td className="mono" style={{ fontSize: 12, color: 'var(--muted)' }}>
                  {a.first_date && a.last_date ? `${a.first_date} – ${a.last_date}` : '—'}
                </td>
                <td className="num">{a.transaction_count.toLocaleString()}</td>
                <td className={`num ${a.cleared_balance < 0 ? 'amt-neg' : ''}`}>
                  {formatCurrency(a.cleared_balance)}
                </td>
                <td
                  className={`num ${a.balance < 0 ? 'amt-neg' : 'amt-pos'}`}
                  style={{ fontWeight: 700 }}
                >
                  {formatCurrency(a.balance)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};
