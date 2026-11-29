import React, { useEffect, useState } from 'react';
import { BudgetCategory, ScheduledBill, api, formatCurrency } from '../api';

export const BillsBudgetsView: React.FC = () => {
  const [bills, setBills] = useState<ScheduledBill[]>([]);
  const [budgets, setBudgets] = useState<BudgetCategory[]>([]);
  const [error, setError] = useState('');

  useEffect(() => {
    Promise.all([api.bills(), api.budgets()])
      .then(([b, bg]) => {
        setBills(b);
        setBudgets(bg);
      })
      .catch((err: Error) => setError(err.message));
  }, []);

  return (
    <div>
      {error && <div className="banner-info banner-err">{error}</div>}

      <div className="card" style={{ marginBottom: 18 }}>
        <h3>Scheduled Bills &amp; Reminders ({bills.length})</h3>
        {bills.length === 0 ? (
          <div style={{ color: 'var(--muted)' }}>
            No scheduled bills in the active backup.
          </div>
        ) : (
          <div className="table-wrap" style={{ border: 'none' }}>
            <table className="ledger">
              <thead>
                <tr>
                  <th>Next Due</th>
                  <th>Payee</th>
                  <th>Account</th>
                  <th>Category</th>
                  <th>Frequency</th>
                  <th>Flags</th>
                  <th className="num">Amount</th>
                </tr>
              </thead>
              <tbody>
                {bills.map((bill) => (
                  <tr key={bill.id}>
                    <td className="mono">{bill.next_due_date.slice(0, 10) || '—'}</td>
                    <td>
                      <div className="payee-main">{bill.payee}</div>
                      {bill.memo && <div className="payee-memo">{bill.memo}</div>}
                    </td>
                    <td>{bill.account_name || '—'}</td>
                    <td>{bill.category || '—'}</td>
                    <td>{bill.frequency}</td>
                    <td>
                      {bill.is_auto_pay && <span className="clr-badge">AutoPay</span>}{' '}
                      {bill.is_paid && <span className="clr-badge reconciled">Paid</span>}
                    </td>
                    <td className="num">{formatCurrency(bill.amount)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <div className="card">
        <h3>Budget Categories ({budgets.length})</h3>
        {budgets.length === 0 ? (
          <div style={{ color: 'var(--muted)' }}>
            No budget categories in the active backup.
          </div>
        ) : (
          <div className="table-wrap" style={{ border: 'none' }}>
            <table className="ledger">
              <thead>
                <tr>
                  <th>Category</th>
                  <th>Type</th>
                  <th className="num">Monthly Budget</th>
                </tr>
              </thead>
              <tbody>
                {budgets.map((b) => (
                  <tr key={b.id}>
                    <td className="payee-main">{b.category_name}</td>
                    <td>{b.is_income ? 'Income' : 'Expense'}</td>
                    <td className="num">{formatCurrency(b.monthly_budget)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};
