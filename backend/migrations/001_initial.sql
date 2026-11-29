CREATE TABLE IF NOT EXISTS schema_migrations (
    version TEXT PRIMARY KEY,
    applied_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE TABLE IF NOT EXISTS imports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    filename TEXT NOT NULL,
    stored_path TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    size_bytes INTEGER NOT NULL,
    imported_by TEXT NOT NULL,
    imported_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    account_count INTEGER NOT NULL DEFAULT 0,
    transaction_count INTEGER NOT NULL DEFAULT 0,
    bill_count INTEGER NOT NULL DEFAULT 0,
    budget_count INTEGER NOT NULL DEFAULT 0,
    is_active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS accounts (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    type TEXT NOT NULL,
    balance REAL NOT NULL DEFAULT 0.0,
    cleared_balance REAL NOT NULL DEFAULT 0.0,
    transaction_count INTEGER NOT NULL DEFAULT 0,
    first_date TEXT,
    last_date TEXT,
    file_path TEXT
);

CREATE TABLE IF NOT EXISTS transactions (
    id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    account_name TEXT NOT NULL,
    date_iso TEXT NOT NULL,
    date_string TEXT NOT NULL,
    check_number TEXT NOT NULL DEFAULT '',
    payee TEXT NOT NULL DEFAULT '',
    memo TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL DEFAULT '',
    amount REAL NOT NULL DEFAULT 0.0,
    cleared_status TEXT NOT NULL DEFAULT '',
    running_balance REAL NOT NULL DEFAULT 0.0,
    sort_order INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_tx_account_date ON transactions(account_id, date_string, sort_order);
CREATE INDEX IF NOT EXISTS idx_tx_date ON transactions(date_string);
CREATE INDEX IF NOT EXISTS idx_tx_category ON transactions(category);
CREATE INDEX IF NOT EXISTS idx_tx_payee ON transactions(payee);

CREATE TABLE IF NOT EXISTS transaction_splits (
    id TEXT PRIMARY KEY,
    transaction_id TEXT NOT NULL REFERENCES transactions(id) ON DELETE CASCADE,
    category TEXT NOT NULL DEFAULT '',
    memo TEXT NOT NULL DEFAULT '',
    amount REAL NOT NULL DEFAULT 0.0,
    sort_order INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_splits_tx ON transaction_splits(transaction_id);

CREATE TABLE IF NOT EXISTS scheduled_bills (
    id TEXT PRIMARY KEY,
    payee TEXT NOT NULL,
    amount REAL NOT NULL DEFAULT 0.0,
    frequency TEXT NOT NULL DEFAULT 'Monthly',
    next_due_date TEXT NOT NULL,
    account_name TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL DEFAULT '',
    memo TEXT NOT NULL DEFAULT '',
    is_auto_pay INTEGER NOT NULL DEFAULT 0,
    is_paid INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS budget_categories (
    id TEXT PRIMARY KEY,
    category_name TEXT NOT NULL,
    is_income INTEGER NOT NULL DEFAULT 0,
    monthly_budget REAL NOT NULL DEFAULT 0.0
);
