"""
Banking Management System - Flask Backend
==========================================
Serves the login page, manages a SQLite database with user accounts,
and handles login authentication requests.
"""

from flask import Flask, request, jsonify, send_from_directory, redirect, url_for, session
import sqlite3
import os

app = Flask(__name__, static_folder='.', static_url_path='')
app.secret_key = 'banking-system-secret-key-change-in-production'

DB_NAME = 'bank.db'


def get_db_connection():
    """Create and return a database connection with row factory."""
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Initialize the database: create the Users table and insert a dummy user."""
    conn = get_db_connection()
    cursor = conn.cursor()

    # Create the Users table if it doesn't exist
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS Users (
            account_id TEXT PRIMARY KEY,
            password   TEXT NOT NULL,
            balance    REAL NOT NULL DEFAULT 0
        )
    ''')

    # Create the Transactions table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS Transactions (
            transaction_id INTEGER PRIMARY KEY AUTOINCREMENT,
            account_id TEXT NOT NULL,
            type TEXT NOT NULL,
            amount REAL NOT NULL,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(account_id) REFERENCES Users(account_id)
        )
    ''')

    # Insert a dummy user for testing (ignore if already exists)
    cursor.execute('''
        INSERT OR IGNORE INTO Users (account_id, password, balance)
        VALUES (?, ?, ?)
    ''', ('12345', 'password123', 5000))

    conn.commit()
    conn.close()
    print(f"[OK] Database '{DB_NAME}' initialized with Users table.")


# --------------- Routes ---------------

@app.route('/')
def serve_index():
    """Serve the main login page."""
    return send_from_directory('.', 'index.html')


@app.route('/login', methods=['POST'])
def login():
    """
    Handle login requests.
    Expects JSON body: { "account_id": "...", "password": "..." }
    Returns JSON with success status. On success, the frontend redirects to /dashboard.
    """
    data = request.get_json()

    if not data:
        return jsonify({'success': False, 'message': 'No data provided.'}), 400

    account_id = data.get('account_id', '').strip()
    password = data.get('password', '').strip()

    if not account_id or not password:
        return jsonify({'success': False, 'message': 'Account ID and Password are required.'}), 400

    conn = get_db_connection()
    user = conn.execute(
        'SELECT * FROM Users WHERE account_id = ? AND password = ?',
        (account_id, password)
    ).fetchone()
    conn.close()

    if user:
        # Store user info in session
        session['account_id'] = user['account_id']
        session['balance'] = user['balance']

        return jsonify({
            'success': True,
            'message': 'Login successful!',
            'redirect': f"/dashboard?account_id={user['account_id']}&balance={user['balance']}"
        })
    else:
        return jsonify({
            'success': False,
            'message': 'Invalid Account ID or Password.'
        }), 401


@app.route('/dashboard')
def dashboard():
    """Serve the dashboard page."""
    return send_from_directory('.', 'dashboard.html')


@app.route('/register', methods=['GET'])
def serve_register():
    """Serve the registration page."""
    return send_from_directory('.', 'register.html')


@app.route('/register', methods=['POST'])
def register():
    """
    Handle new account registration.
    Expects JSON body: { "account_id": "...", "password": "...", "initial_deposit": ... }
    Creates a new user in the database.
    """
    data = request.get_json()

    if not data:
        return jsonify({'success': False, 'message': 'No data provided.'}), 400

    account_id = data.get('account_id', '').strip()
    password = data.get('password', '').strip()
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

    # Check if account already exists
    existing = conn.execute('SELECT account_id FROM Users WHERE account_id = ?', (account_id,)).fetchone()
    if existing:
        conn.close()
        return jsonify({'success': False, 'message': 'An account with this ID already exists.'}), 409

    conn.execute(
        'INSERT INTO Users (account_id, password, balance) VALUES (?, ?, ?)',
        (account_id, password, initial_deposit)
    )
    conn.commit()
    conn.close()

    return jsonify({
        'success': True,
        'message': 'Account created successfully!'
    })


@app.route('/logout')
def logout():
    """Clear the session and redirect back to the login page."""
    session.clear()
    return redirect('/')


@app.route('/deposit', methods=['POST'])
def deposit():
    """
    Handle deposit requests.
    Expects JSON body: { "account_id": "...", "amount": ... }
    Adds the amount to the user's balance and returns the new total.
    """
    data = request.get_json()

    if not data:
        return jsonify({'success': False, 'message': 'No data provided.'}), 400

    account_id = data.get('account_id', '').strip()
    amount = data.get('amount', 0)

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

    return jsonify({
        'success': True,
        'message': 'Deposit successful!',
        'new_balance': new_balance
    })


@app.route('/withdraw', methods=['POST'])
def withdraw():
    """
    Handle withdrawal requests.
    Expects JSON body: { "account_id": "...", "amount": ... }
    Subtracts the amount from the user's balance if sufficient funds exist.
    """
    data = request.get_json()

    if not data:
        return jsonify({'success': False, 'message': 'No data provided.'}), 400

    account_id = data.get('account_id', '').strip()
    amount = data.get('amount', 0)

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

    return jsonify({
        'success': True,
        'message': 'Withdrawal successful!',
        'new_balance': new_balance
    })


@app.route('/transfer', methods=['POST'])
def transfer():
    """
    Handle transfer requests between accounts.
    Expects JSON body: { "account_id": "...", "recipient_id": "...", "amount": ... }
    """
    data = request.get_json()

    if not data:
        return jsonify({'success': False, 'message': 'No data provided.'}), 400

    sender_id = data.get('account_id', '').strip()
    recipient_id = data.get('recipient_id', '').strip()
    amount = data.get('amount', 0)

    try:
        amount = float(amount)
    except (ValueError, TypeError):
        return jsonify({'success': False, 'message': 'Invalid amount.'}), 400

    if amount <= 0:
        return jsonify({'success': False, 'message': 'Amount must be greater than zero.'}), 400
        
    if sender_id == recipient_id:
        return jsonify({'success': False, 'message': 'Cannot transfer to yourself.'}), 400

    conn = get_db_connection()
    sender = conn.execute('SELECT * FROM Users WHERE account_id = ?', (sender_id,)).fetchone()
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

    # Atomic transfer
    new_sender_balance = sender['balance'] - amount
    new_recipient_balance = recipient['balance'] + amount
    
    conn.execute('UPDATE Users SET balance = ? WHERE account_id = ?', (new_sender_balance, sender_id))
    conn.execute('UPDATE Users SET balance = ? WHERE account_id = ?', (new_recipient_balance, recipient_id))
    
    # Log transactions
    conn.execute('INSERT INTO Transactions (account_id, type, amount) VALUES (?, ?, ?)', (sender_id, 'transfer_out', amount))
    conn.execute('INSERT INTO Transactions (account_id, type, amount) VALUES (?, ?, ?)', (recipient_id, 'transfer_in', amount))
    
    conn.commit()
    conn.close()

    return jsonify({
        'success': True,
        'message': 'Transfer successful!',
        'new_balance': new_sender_balance
    })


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

    return jsonify({
        'success': True,
        'transactions': [dict(t) for t in transactions]
    })


# --------------- Entry Point ---------------

if __name__ == '__main__':
    init_db()
    print("[OK] Flask server starting on http://127.0.0.1:5000")
    app.run(debug=True, port=5000)
