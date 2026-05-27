"""
Banking Management System - Flask Backend
==========================================
Serves the login page, manages a SQLite database with user accounts,
transactions, loans, branches, and an audit log.
Includes an Admin SQL Console for raw query execution.
"""

from flask import Flask, request, jsonify, render_template, redirect, url_for, session
import sqlite3
import os
import random

app = Flask(__name__)
app.secret_key = 'banking-system-secret-key-change-in-production'

DB_NAME = 'bank.db'


def get_db_connection():
    """Create and return a database connection with row factory."""
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    """Initialize the database with all required tables, trigger, and view."""
    conn = get_db_connection()
    cursor = conn.cursor()

    # --- Branches Table ---
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS Branches (
            branch_id   INTEGER PRIMARY KEY AUTOINCREMENT,
            branch_name TEXT NOT NULL,
            city        TEXT NOT NULL
        )
    ''')

    # Seed sample branches if empty
    existing_branches = cursor.execute('SELECT COUNT(*) FROM Branches').fetchone()[0]
    if existing_branches == 0:
        cursor.executemany(
            'INSERT INTO Branches (branch_name, city) VALUES (?, ?)',
            [
                ('Main Street Branch',  'Mumbai'),
                ('Park Avenue Branch',  'Delhi'),
                ('Tech Park Branch',    'Bangalore'),
                ('Harbour View Branch', 'Chennai'),
                ('Salt Lake Branch',    'Kolkata'),
            ]
        )

    # --- Users Table (with branch_id FK) ---
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS Users (
            account_id TEXT PRIMARY KEY,
            password   TEXT NOT NULL,
            balance    REAL NOT NULL DEFAULT 0,
            branch_id  INTEGER REFERENCES Branches(branch_id)
        )
    ''')

    # Add branch_id column to existing Users table if it doesn't already exist
    try:
        cursor.execute('ALTER TABLE Users ADD COLUMN branch_id INTEGER REFERENCES Branches(branch_id)')
    except sqlite3.OperationalError:
        pass  # Column already exists — safe to ignore

    # --- Transactions Table ---
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS Transactions (
            transaction_id INTEGER PRIMARY KEY AUTOINCREMENT,
            account_id     TEXT NOT NULL,
            type           TEXT NOT NULL,
            amount         REAL NOT NULL,
            timestamp      DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(account_id) REFERENCES Users(account_id)
        )
    ''')

    # --- Loans Table ---
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS Loans (
            loan_id       INTEGER PRIMARY KEY AUTOINCREMENT,
            account_id    TEXT NOT NULL,
            amount        REAL NOT NULL,
            interest_rate REAL NOT NULL DEFAULT 8.5,
            status        TEXT NOT NULL DEFAULT 'pending'
                          CHECK(status IN ('pending', 'approved', 'paid')),
            applied_at    DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(account_id) REFERENCES Users(account_id)
        )
    ''')

    # --- Audit Log Table ---
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS Audit_Log (
            log_id     INTEGER PRIMARY KEY AUTOINCREMENT,
            account_id TEXT,
            action     TEXT NOT NULL,
            details    TEXT,
            timestamp  DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    # Seed a dummy user with a random branch if not already present
    existing_user = cursor.execute(
        'SELECT account_id FROM Users WHERE account_id = ?', ('12345',)
    ).fetchone()
    if not existing_user:
        branch_count = cursor.execute('SELECT COUNT(*) FROM Branches').fetchone()[0]
        rand_branch = random.randint(1, branch_count)
        cursor.execute(
            'INSERT OR IGNORE INTO Users (account_id, password, balance, branch_id) VALUES (?, ?, ?, ?)',
            ('12345', 'password123', 5000, rand_branch)
        )
    else:
        # Assign a branch to the dummy user if they don't have one
        cursor.execute('''
            UPDATE Users SET branch_id = 1
            WHERE account_id = '12345' AND branch_id IS NULL
        ''')

    # --- TRIGGER: auto-audit every new transaction ---
    cursor.execute('DROP TRIGGER IF EXISTS trg_audit_transaction')
    cursor.execute('''
        CREATE TRIGGER trg_audit_transaction
        AFTER INSERT ON Transactions
        FOR EACH ROW
        BEGIN
            INSERT INTO Audit_Log (account_id, action, details, timestamp)
            VALUES (
                NEW.account_id,
                'TXN_' || UPPER(NEW.type),
                'Auto-logged: ' || NEW.type || ' of ' || NEW.amount || ' on account ' || NEW.account_id,
                CURRENT_TIMESTAMP
            );
        END
    ''')

    # --- VIEW: Account_Summary_View (JOIN of Users + Branches + Loans + Transactions) ---
    cursor.execute('DROP VIEW IF EXISTS Account_Summary_View')
    cursor.execute('''
        CREATE VIEW Account_Summary_View AS
        SELECT
            u.account_id,
            u.balance,
            b.branch_id,
            b.branch_name,
            b.city,
            COUNT(DISTINCT t.transaction_id)  AS total_transactions,
            COALESCE(SUM(CASE WHEN t.type = \'deposit\'      THEN t.amount ELSE 0 END), 0) AS total_deposited,
            COALESCE(SUM(CASE WHEN t.type = \'withdraw\'     THEN t.amount ELSE 0 END), 0) AS total_withdrawn,
            COALESCE(SUM(CASE WHEN t.type = \'transfer_out\' THEN t.amount ELSE 0 END), 0) AS total_transferred_out,
            COUNT(DISTINCT l.loan_id)         AS total_loans,
            COALESCE(SUM(l.amount), 0)        AS total_loan_amount,
            MAX(l.status)                     AS latest_loan_status
        FROM Users u
        LEFT JOIN Branches b     ON u.branch_id    = b.branch_id
        LEFT JOIN Transactions t ON u.account_id   = t.account_id
        LEFT JOIN Loans l        ON u.account_id   = l.account_id
        GROUP BY u.account_id, u.balance, b.branch_id, b.branch_name, b.city
    ''')

    conn.commit()
    conn.close()
    print(f"[OK] Database '{DB_NAME}' initialized with all tables, trigger, and view.")


def log_audit(conn, account_id, action, details):
    """Insert a record into the Audit_Log table."""
    conn.execute(
        'INSERT INTO Audit_Log (account_id, action, details) VALUES (?, ?, ?)',
        (account_id, action, details)
    )


# ─────────────────────────────────────────────
#  Auth Routes
# ─────────────────────────────────────────────

@app.route('/')
def serve_index():
    """Serve the main login page."""
    return render_template('index.html')


@app.route('/login', methods=['POST'])
def login():
    """
    Handle login requests.
    Expects JSON body: { "account_id": "...", "password": "..." }
    """
    data = request.get_json()

    if not data:
        return jsonify({'success': False, 'message': 'No data provided.'}), 400

    account_id = data.get('account_id', '').strip()
    password   = data.get('password', '').strip()

    if not account_id or not password:
        return jsonify({'success': False, 'message': 'Account ID and Password are required.'}), 400

    conn = get_db_connection()
    user = conn.execute(
        'SELECT * FROM Users WHERE account_id = ? AND password = ?',
        (account_id, password)
    ).fetchone()
    conn.close()

    if user:
        session['account_id'] = user['account_id']
        session['balance']    = user['balance']
        return jsonify({
            'success': True,
            'message': 'Login successful!',
            'redirect': f"/dashboard?account_id={user['account_id']}&balance={user['balance']}"
        })
    else:
        return jsonify({'success': False, 'message': 'Invalid Account ID or Password.'}), 401


@app.route('/dashboard')
def dashboard():
    """Serve the dashboard page."""
    return render_template('dashboard.html')


@app.route('/register', methods=['GET'])
def serve_register():
    """Serve the registration page."""
    return render_template('register.html')


@app.route('/register', methods=['POST'])
def register():
    """
    Handle new account registration.
    Expects JSON body: { "account_id": "...", "password": "...", "initial_deposit": ... }
    Randomly assigns the new user to a branch.
    """
    data = request.get_json()

    if not data:
        return jsonify({'success': False, 'message': 'No data provided.'}), 400

    account_id      = data.get('account_id', '').strip()
    password        = data.get('password', '').strip()
    initial_deposit = data.get('initial_deposit', 0)

    if not account_id or not password:
        return jsonify({'success': False, 'message': 'Account ID and Password are required.'}), 400

    try:
        initial_deposit = float(initial_deposit)
    except (ValueError, TypeError):
        return jsonify({'success': False, 'message': 'Invalid deposit amount.'}), 400

    if initial_deposit < 0:
        return jsonify({'success': False, 'message': 'Initial deposit cannot be negative.'}), 400

    conn = get_db_connection()

    existing = conn.execute('SELECT account_id FROM Users WHERE account_id = ?', (account_id,)).fetchone()
    if existing:
        conn.close()
        return jsonify({'success': False, 'message': 'An account with this ID already exists.'}), 409

    # Randomly assign a branch
    branch_count = conn.execute('SELECT COUNT(*) FROM Branches').fetchone()[0]
    rand_branch  = random.randint(1, branch_count) if branch_count > 0 else None

    conn.execute(
        'INSERT INTO Users (account_id, password, balance, branch_id) VALUES (?, ?, ?, ?)',
        (account_id, password, initial_deposit, rand_branch)
    )
    conn.commit()
    conn.close()

    return jsonify({'success': True, 'message': 'Account created successfully!'})


@app.route('/logout')
def logout():
    """Clear the session and redirect back to the login page."""
    session.clear()
    return redirect('/')


# ─────────────────────────────────────────────
#  Transaction Routes
# ─────────────────────────────────────────────

@app.route('/deposit', methods=['POST'])
def deposit():
    """Handle deposit requests."""
    data = request.get_json()
    if not data:
        return jsonify({'success': False, 'message': 'No data provided.'}), 400

    account_id = data.get('account_id', '').strip()
    amount     = data.get('amount', 0)

    try:
        amount = float(amount)
    except (ValueError, TypeError):
        return jsonify({'success': False, 'message': 'Invalid amount.'}), 400

    if amount <= 0:
        return jsonify({'success': False, 'message': 'Amount must be greater than zero.'}), 400

    conn = get_db_connection()
    user = conn.execute('SELECT * FROM Users WHERE account_id = ?', (account_id,)).fetchone()

    if not user:
        conn.close()
        return jsonify({'success': False, 'message': 'Account not found.'}), 404

    new_balance = user['balance'] + amount
    conn.execute('UPDATE Users SET balance = ? WHERE account_id = ?', (new_balance, account_id))
    conn.execute('INSERT INTO Transactions (account_id, type, amount) VALUES (?, ?, ?)', (account_id, 'deposit', amount))
    conn.commit()
    conn.close()

    return jsonify({'success': True, 'message': 'Deposit successful!', 'new_balance': new_balance})


@app.route('/withdraw', methods=['POST'])
def withdraw():
    """Handle withdrawal requests."""
    data = request.get_json()
    if not data:
        return jsonify({'success': False, 'message': 'No data provided.'}), 400

    account_id = data.get('account_id', '').strip()
    amount     = data.get('amount', 0)

    try:
        amount = float(amount)
    except (ValueError, TypeError):
        return jsonify({'success': False, 'message': 'Invalid amount.'}), 400

    if amount <= 0:
        return jsonify({'success': False, 'message': 'Amount must be greater than zero.'}), 400

    conn = get_db_connection()
    user = conn.execute('SELECT * FROM Users WHERE account_id = ?', (account_id,)).fetchone()

    if not user:
        conn.close()
        return jsonify({'success': False, 'message': 'Account not found.'}), 404

    if amount > user['balance']:
        conn.close()
        return jsonify({'success': False, 'message': 'Insufficient funds.'}), 400

    new_balance = user['balance'] - amount
    conn.execute('UPDATE Users SET balance = ? WHERE account_id = ?', (new_balance, account_id))
    conn.execute('INSERT INTO Transactions (account_id, type, amount) VALUES (?, ?, ?)', (account_id, 'withdraw', amount))
    conn.commit()
    conn.close()

    return jsonify({'success': True, 'message': 'Withdrawal successful!', 'new_balance': new_balance})


@app.route('/transfer', methods=['POST'])
def transfer():
    """
    Handle transfer requests between accounts.
    Logs large transfers (≥ ₹10,000) to the Audit_Log.
    """
    data = request.get_json()
    if not data:
        return jsonify({'success': False, 'message': 'No data provided.'}), 400

    sender_id    = data.get('account_id', '').strip()
    recipient_id = data.get('recipient_id', '').strip()
    amount       = data.get('amount', 0)

    try:
        amount = float(amount)
    except (ValueError, TypeError):
        return jsonify({'success': False, 'message': 'Invalid amount.'}), 400

    if amount <= 0:
        return jsonify({'success': False, 'message': 'Amount must be greater than zero.'}), 400

    if sender_id == recipient_id:
        return jsonify({'success': False, 'message': 'Cannot transfer to yourself.'}), 400

    conn = get_db_connection()
    sender    = conn.execute('SELECT * FROM Users WHERE account_id = ?', (sender_id,)).fetchone()
    recipient = conn.execute('SELECT * FROM Users WHERE account_id = ?', (recipient_id,)).fetchone()

    if not sender:
        conn.close()
        return jsonify({'success': False, 'message': 'Sender account not found.'}), 404

    if not recipient:
        conn.close()
        return jsonify({'success': False, 'message': 'Recipient account not found.'}), 404

    if amount > sender['balance']:
        conn.close()
        return jsonify({'success': False, 'message': 'Insufficient funds.'}), 400

    new_sender_balance    = sender['balance'] - amount
    new_recipient_balance = recipient['balance'] + amount

    conn.execute('UPDATE Users SET balance = ? WHERE account_id = ?', (new_sender_balance, sender_id))
    conn.execute('UPDATE Users SET balance = ? WHERE account_id = ?', (new_recipient_balance, recipient_id))
    conn.execute('INSERT INTO Transactions (account_id, type, amount) VALUES (?, ?, ?)', (sender_id,    'transfer_out', amount))
    conn.execute('INSERT INTO Transactions (account_id, type, amount) VALUES (?, ?, ?)', (recipient_id, 'transfer_in',  amount))

    # Audit large transfers
    if amount >= 10000:
        log_audit(conn, sender_id, 'LARGE_TRANSFER',
                  f'Transferred ₹{amount:,.2f} to account {recipient_id}')

    conn.commit()
    conn.close()

    return jsonify({'success': True, 'message': 'Transfer successful!', 'new_balance': new_sender_balance})


@app.route('/transactions', methods=['GET'])
def get_transactions():
    """Fetch the transaction history for a user."""
    account_id = request.args.get('account_id')
    if not account_id:
        return jsonify({'success': False, 'message': 'Account ID is required.'}), 400

    conn = get_db_connection()
    transactions = conn.execute(
        'SELECT * FROM Transactions WHERE account_id = ? ORDER BY timestamp DESC LIMIT 50',
        (account_id,)
    ).fetchall()
    conn.close()

    return jsonify({'success': True, 'transactions': [dict(t) for t in transactions]})


@app.route('/account-summary', methods=['GET'])
def account_summary():
    """
    Return rich account summary using Account_Summary_View.
    Replaces raw JOIN in Python with the DB view.
    """
    account_id = request.args.get('account_id')
    if not account_id:
        return jsonify({'success': False, 'message': 'Account ID is required.'}), 400

    conn = get_db_connection()
    row = conn.execute(
        'SELECT * FROM Account_Summary_View WHERE account_id = ?',
        (account_id,)
    ).fetchone()
    conn.close()

    if not row:
        return jsonify({'success': False, 'message': 'Account not found in summary view.'}), 404

    return jsonify({'success': True, 'summary': dict(row)})


@app.route('/analytics', methods=['GET'])
def analytics():
    """
    Return transaction analytics for Chart.js visualisation.
    Aggregates daily net balance movement over the last 60 days.
    """
    account_id = request.args.get('account_id')
    if not account_id:
        return jsonify({'success': False, 'message': 'Account ID is required.'}), 400

    conn = get_db_connection()

    # Daily aggregates: date, deposits, withdrawals, transfers_out
    rows = conn.execute('''
        SELECT
            DATE(timestamp) AS day,
            COALESCE(SUM(CASE WHEN type = \'deposit\'      THEN amount ELSE 0 END), 0) AS deposited,
            COALESCE(SUM(CASE WHEN type = \'withdraw\'     THEN amount ELSE 0 END), 0) AS withdrawn,
            COALESCE(SUM(CASE WHEN type = \'transfer_out\' THEN amount ELSE 0 END), 0) AS transferred_out,
            COALESCE(SUM(CASE WHEN type = \'transfer_in\'  THEN amount ELSE 0 END), 0) AS transferred_in,
            COUNT(*) AS count
        FROM Transactions
        WHERE account_id = ?
          AND timestamp >= DATE(\'now\', \'-60 days\')
        GROUP BY DATE(timestamp)
        ORDER BY day ASC
    ''', (account_id,)).fetchall()

    # Type breakdown for doughnut chart
    breakdown = conn.execute('''
        SELECT type, COUNT(*) AS cnt, SUM(amount) AS total
        FROM Transactions
        WHERE account_id = ?
        GROUP BY type
    ''', (account_id,)).fetchall()

    conn.close()

    return jsonify({
        'success':   True,
        'daily':     [dict(r) for r in rows],
        'breakdown': [dict(r) for r in breakdown]
    })


# ─────────────────────────────────────────────
#  Branch Routes
# ─────────────────────────────────────────────

@app.route('/branch', methods=['GET'])
def get_branch():
    """Return branch info for a given account_id."""
    account_id = request.args.get('account_id')
    if not account_id:
        return jsonify({'success': False, 'message': 'Account ID is required.'}), 400

    conn = get_db_connection()
    result = conn.execute('''
        SELECT b.branch_id, b.branch_name, b.city
        FROM Users u
        JOIN Branches b ON u.branch_id = b.branch_id
        WHERE u.account_id = ?
    ''', (account_id,)).fetchone()
    conn.close()

    if not result:
        return jsonify({'success': False, 'message': 'Branch not assigned or account not found.'}), 404

    return jsonify({'success': True, 'branch': dict(result)})


# ─────────────────────────────────────────────
#  Loan Routes
# ─────────────────────────────────────────────

@app.route('/apply_loan', methods=['POST'])
@app.route('/loan/apply', methods=['POST'])
def loan_apply():
    """
    Apply for a loan.
    Expects JSON body: { "account_id": "...", "amount": ... }
    """
    data = request.get_json()
    if not data:
        return jsonify({'success': False, 'message': 'No data provided.'}), 400

    account_id = data.get('account_id', '').strip()
    amount     = data.get('amount', 0)

    try:
        amount = float(amount)
    except (ValueError, TypeError):
        return jsonify({'success': False, 'message': 'Invalid loan amount.'}), 400

    if amount <= 0:
        return jsonify({'success': False, 'message': 'Loan amount must be greater than zero.'}), 400

    if amount > 10_000_000:
        return jsonify({'success': False, 'message': 'Loan amount exceeds the maximum limit of ₹1,00,00,000.'}), 400

    conn = get_db_connection()
    user = conn.execute('SELECT account_id FROM Users WHERE account_id = ?', (account_id,)).fetchone()
    if not user:
        conn.close()
        return jsonify({'success': False, 'message': 'Account not found.'}), 404

    # Check for existing pending loan
    pending = conn.execute(
        "SELECT loan_id FROM Loans WHERE account_id = ? AND status = 'pending'",
        (account_id,)
    ).fetchone()
    if pending:
        conn.close()
        return jsonify({'success': False, 'message': 'You already have a pending loan application.'}), 409

    conn.execute(
        'INSERT INTO Loans (account_id, amount, interest_rate, status) VALUES (?, ?, ?, ?)',
        (account_id, amount, 8.5, 'pending')
    )
    log_audit(conn, account_id, 'LOAN_APPLICATION', f'Applied for loan of ₹{amount:,.2f}')
    conn.commit()
    conn.close()

    return jsonify({'success': True, 'message': f'Loan application for ₹{amount:,.2f} submitted successfully!'})


@app.route('/loan/status', methods=['GET'])
def loan_status():
    """Return all loans for a given account_id."""
    account_id = request.args.get('account_id')
    if not account_id:
        return jsonify({'success': False, 'message': 'Account ID is required.'}), 400

    conn = get_db_connection()
    loans = conn.execute(
        'SELECT * FROM Loans WHERE account_id = ? ORDER BY applied_at DESC',
        (account_id,)
    ).fetchall()
    conn.close()

    return jsonify({'success': True, 'loans': [dict(l) for l in loans]})


# ─────────────────────────────────────────────
#  Admin Routes
# ─────────────────────────────────────────────

@app.route('/admin')
def admin_page():
    """Serve the Admin SQL Console page."""
    return render_template('admin.html')


@app.route('/admin/sql', methods=['POST'])
def admin_sql():
    """
    Execute a raw SQL query submitted from the Admin Console.
    - SELECT queries return fetched rows as JSON.
    - DML/DDL queries (INSERT, UPDATE, DELETE, CREATE, DROP, ALTER) commit and return success.
    - SQLite errors are caught and returned gracefully.
    """
    data = request.get_json()
    if not data or not data.get('query', '').strip():
        return jsonify({'success': False, 'message': 'No SQL query provided.'}), 400

    query = data['query'].strip()

    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(query)

        # Determine if it's a read or write operation
        query_upper = query.upper().lstrip()
        if query_upper.startswith('SELECT') or query_upper.startswith('PRAGMA') or query_upper.startswith('EXPLAIN'):
            rows    = cursor.fetchall()
            columns = [description[0] for description in cursor.description] if cursor.description else []
            conn.close()

            # Log admin SELECT queries to the audit log
            audit_conn = get_db_connection()
            log_audit(audit_conn, 'ADMIN', 'SQL_SELECT', query[:200])
            audit_conn.commit()
            audit_conn.close()

            return jsonify({
                'success': True,
                'type':    'select',
                'columns': columns,
                'rows':    [list(row) for row in rows],
                'count':   len(rows)
            })
        else:
            conn.commit()

            # Determine action keyword for audit logging
            first_word = query_upper.split()[0] if query_upper.split() else 'UNKNOWN'
            conn.close()

            audit_conn = get_db_connection()
            log_audit(audit_conn, 'ADMIN', f'SQL_{first_word}', query[:200])
            audit_conn.commit()
            audit_conn.close()

            return jsonify({
                'success':       True,
                'type':          'dml',
                'message':       f'Query executed successfully. Rows affected: {cursor.rowcount}',
                'rows_affected': cursor.rowcount
            })

    except sqlite3.Error as e:
        conn.close()
        return jsonify({
            'success': False,
            'type':    'error',
            'message': str(e)
        }), 400


@app.route('/admin/audit-log', methods=['GET'])
def get_audit_log():
    """Return the most recent 100 audit log entries."""
    conn = get_db_connection()
    logs = conn.execute(
        'SELECT * FROM Audit_Log ORDER BY timestamp DESC LIMIT 100'
    ).fetchall()
    conn.close()
    return jsonify({'success': True, 'logs': [dict(l) for l in logs]})


# ─────────────────────────────────────────────
#  Entry Point
# ─────────────────────────────────────────────

if __name__ == '__main__':
    init_db()
    print("[OK] Flask server starting on http://127.0.0.1:5001")
    app.run(debug=True, port=5001)
