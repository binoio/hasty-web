import React, { useEffect, useState } from 'react';
import {
  Account,
  CashflowItem,
  CategoryReportResponse,
  api,
  formatCurrency,
} from '../api';

interface Props {
  accounts: Account[];
  selectedAccountId: string | null;
}

export const ReportsView: React.FC<Props> = ({ accounts, selectedAccountId }) => {
  const [accountId, setAccountId] = useState(selectedAccountId ?? '');
  const [granularity, setGranularity] = useState<'year' | 'month'>('year');
  const [excludeTransfers, setExcludeTransfers] = useState(true);
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');

  const [catReport, setCatReport] = useState<CategoryReportResponse | null>(null);
  const [cashflow, setCashflow] = useState<CashflowItem[]>([]);
  const [error, setError] = useState('');

  useEffect(() => {
    setAccountId(selectedAccountId ?? '');
  }, [selectedAccountId]);

  useEffect(() => {
    let cancelled = false;
    setError('');
    Promise.all([
      api.categoryReport({
        account_id: accountId || undefined,
        date_from: dateFrom || undefined,
        date_to: dateTo || undefined,
        exclude_transfers: excludeTransfers,
      }),
      api.cashflowReport({
        account_id: accountId || undefined,
        granularity,
        exclude_transfers: excludeTransfers,
      }),
    ])
      .then(([cats, cf]) => {
        if (!cancelled) {
          setCatReport(cats);
          setCashflow(cf);
        }
      })
      .catch((err: Error) => {
        if (!cancelled) setError(err.message);
      });
    return () => {
      cancelled = true;
    };
  }, [accountId, granularity, excludeTransfers, dateFrom, dateTo]);

  const maxCatMag = Math.max(
    1,
    ...(catReport?.items.map((i) => Math.max(i.income, i.expense)) ?? [1])
  );
  const maxCfMag = Math.max(
    1,
    ...cashflow.map((c) => Math.max(c.income, c.expense))
  );

  return (
    <div>
      <div className="filter-bar">
        <select value={accountId} onChange={(e) => setAccountId(e.target.value)}>
          <option value="">All Accounts</option>
          {accounts.map((a) => (
            <option key={a.id} value={a.id}>
              {a.name}
            </option>
          ))}
        </select>
        <select
          value={granularity}
          onChange={(e) => setGranularity(e.target.value as 'year' | 'month')}
        >
          <option value="year">Cash Flow: Yearly</option>
          <option value="month">Cash Flow: Monthly</option>
        </select>
        <input type="date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} />
        <input type="date" value={dateTo} onChange={(e) => setDateTo(e.target.value)} />
        <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 13 }}>
          <input
            type="checkbox"
            checked={excludeTransfers}
            onChange={(e) => setExcludeTransfers(e.target.checked)}
          />
          Exclude [Transfers]
        </label>
      </div>

      {error && <div className="banner-info banner-err">{error}</div>}

      {catReport && (
        <div className="kpi-grid">
          <div className="card">
            <div className="kpi-label">Total Income</div>
            <div className="kpi-value amt-pos">{formatCurrency(catReport.total_income)}</div>
          </div>
          <div className="card">
            <div className="kpi-label">Total Expenses</div>
            <div className="kpi-value amt-neg">{formatCurrency(catReport.total_expense)}</div>
          </div>
          <div className="card">
            <div className="kpi-label">Net Cash Flow</div>
            <div className={`kpi-value ${catReport.net < 0 ? 'amt-neg' : 'amt-pos'}`}>
              {formatCurrency(catReport.net)}
            </div>
          </div>
        </div>
      )}

      <div className="card" style={{ marginBottom: 18 }}>
        <h3>Cash Flow by {granularity === 'year' ? 'Year' : 'Month'}</h3>
        {cashflow.length === 0 ? (
          <div style={{ color: 'var(--muted)' }}>No cash flow data available.</div>
        ) : (
          <div className="table-wrap" style={{ border: 'none' }}>
            <table className="ledger">
              <thead>
                <tr>
                  <th>Period</th>
                  <th className="num">Txns</th>
                  <th className="num">Income</th>
                  <th className="num">Expense</th>
                  <th className="num">Net</th>
                  <th style={{ width: '30%' }}>Volume</th>
                </tr>
              </thead>
              <tbody>
                {cashflow.map((row) => (
                  <tr key={row.period}>
                    <td className="mono" style={{ fontWeight: 600 }}>
                      {row.period}
                    </td>
                    <td className="num">{row.count}</td>
                    <td className="num amt-pos">{formatCurrency(row.income)}</td>
                    <td className="num amt-neg">{formatCurrency(row.expense)}</td>
                    <td className={`num ${row.net < 0 ? 'amt-neg' : 'amt-pos'}`}>
                      {formatCurrency(row.net)}
                    </td>
                    <td>
                      <div style={{ display: 'flex', flexDirection: 'column', gap: 3 }}>
                        <div className="bar-track">
                          <div
                            className="bar-fill-income"
                            style={{ width: `${(row.income / maxCfMag) * 100}%` }}
                          />
                        </div>
                        <div className="bar-track">
                          <div
                            className="bar-fill-expense"
                            style={{ width: `${(row.expense / maxCfMag) * 100}%` }}
                          />
                        </div>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <div className="card">
        <h3>Category Breakdown</h3>
        {!catReport || catReport.items.length === 0 ? (
          <div style={{ color: 'var(--muted)' }}>No categories found.</div>
        ) : (
          <div className="table-wrap" style={{ border: 'none' }}>
            <table className="ledger">
              <thead>
                <tr>
                  <th>Category</th>
                  <th className="num">Txns</th>
                  <th className="num">Income</th>
                  <th className="num">Expense</th>
                  <th className="num">Net</th>
                  <th style={{ width: '28%' }}>Share</th>
                </tr>
              </thead>
              <tbody>
                {catReport.items.map((item) => {
                  const isExp = item.expense >= item.income;
                  const pct = (Math.max(item.expense, item.income) / maxCatMag) * 100;
                  return (
                    <tr key={item.category}>
                      <td style={{ fontWeight: 500 }}>{item.category}</td>
                      <td className="num">{item.count}</td>
                      <td className="num amt-pos">
                        {item.income > 0 ? formatCurrency(item.income) : '—'}
                      </td>
                      <td className="num amt-neg">
                        {item.expense > 0 ? formatCurrency(item.expense) : '—'}
                      </td>
                      <td className={`num ${item.net < 0 ? 'amt-neg' : 'amt-pos'}`}>
                        {formatCurrency(item.net)}
                      </td>
                      <td>
                        <div className="bar-track">
                          <div
                            className={isExp ? 'bar-fill-expense' : 'bar-fill-income'}
                            style={{ width: `${pct}%` }}
                          />
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};
