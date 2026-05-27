"""
seed_and_upgrade.py
====================
Runs all advanced DBMS upgrades on bank.db:
  1. Creates the AFTER INSERT trigger on Transactions
  2. Creates the Account_Summary_View
  3. Seeds 3+ branches, 15 users, 50 transactions, 5 loans
"""

import sqlite3
import random
from datetime import datetime, timedelta

DB = 'bank.db'

def run():
    conn = sqlite3.connect(DB)
    conn.execute("PRAGMA foreign_keys = ON")
    cur = conn.cursor()

    # ─────────────────────────────────────────────
    # 1. TRIGGER — auto-audit on every new transaction
    # ─────────────────────────────────────────────
    cur.execute("DROP TRIGGER IF EXISTS trg_audit_transaction")
    cur.execute("""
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
    """)
    print("[OK] Trigger 'trg_audit_transaction' created.")

    # ─────────────────────────────────────────────
    # 2. VIEW — Account_Summary_View
    # ─────────────────────────────────────────────
    cur.execute("DROP VIEW IF EXISTS Account_Summary_View")
    cur.execute("""
        CREATE VIEW Account_Summary_View AS
        SELECT
            u.account_id,
            u.balance,
            b.branch_id,
            b.branch_name,
            b.city,
            COUNT(DISTINCT t.transaction_id)  AS total_transactions,
            COALESCE(SUM(CASE WHEN t.type = 'deposit'      THEN t.amount ELSE 0 END), 0) AS total_deposited,
            COALESCE(SUM(CASE WHEN t.type = 'withdraw'     THEN t.amount ELSE 0 END), 0) AS total_withdrawn,
            COALESCE(SUM(CASE WHEN t.type = 'transfer_out' THEN t.amount ELSE 0 END), 0) AS total_transferred_out,
            COUNT(DISTINCT l.loan_id)         AS total_loans,
            COALESCE(SUM(l.amount), 0)        AS total_loan_amount,
            MAX(l.status)                     AS latest_loan_status
        FROM Users u
        LEFT JOIN Branches b     ON u.branch_id    = b.branch_id
        LEFT JOIN Transactions t ON u.account_id   = t.account_id
        LEFT JOIN Loans l        ON u.account_id   = l.account_id
        GROUP BY u.account_id, u.balance, b.branch_id, b.branch_name, b.city
    """)
    print("[OK] View 'Account_Summary_View' created.")

    # ─────────────────────────────────────────────
    # 3. SEED DATA
    # ─────────────────────────────────────────────

    # — Branches (add 3 more distinct ones, keeping existing 5) —
    new_branches = [
        ('Connaught Place Branch', 'New Delhi'),
        ('Bandra West Branch',     'Mumbai'),
        ('MG Road Branch',         'Pune'),
    ]
    for name, city in new_branches:
        cur.execute(
            "INSERT OR IGNORE INTO Branches (branch_name, city) VALUES (?, ?)",
            (name, city)
        )
    conn.commit()

    # Fetch all branch IDs
    cur.execute("SELECT branch_id FROM Branches")
    branch_ids = [r[0] for r in cur.fetchall()]
    print(f"[OK] Branches total: {len(branch_ids)}")

    # — 15 New Users —
    first_names = ['Aarav','Priya','Rahul','Sneha','Vikram','Ananya','Rohan',
                   'Kavya','Arjun','Neha','Karan','Pooja','Amit','Divya','Siddharth']
    last_names  = ['Sharma','Patel','Gupta','Singh','Verma','Joshi','Mehta',
                   'Rao','Nair','Reddy','Malhotra','Desai','Chauhan','Kumar','Bose']

    new_accounts = []
    for i, (fn, ln) in enumerate(zip(first_names, last_names)):
        acc_id  = f"ACC{10001 + i}"
        pwd     = f"pass{acc_id[-4:]}"
        balance = round(random.uniform(1000, 150000), 2)
        branch  = random.choice(branch_ids)
        cur.execute(
            "INSERT OR IGNORE INTO Users (account_id, password, balance, branch_id) VALUES (?, ?, ?, ?)",
            (acc_id, pwd, balance, branch)
        )
        new_accounts.append((acc_id, balance))
    conn.commit()
    print(f"[OK] Seeded up to 15 new users.")

    # Fetch all accounts for transaction seeding
    cur.execute("SELECT account_id, balance FROM Users")
    all_accounts = cur.fetchall()
    account_ids  = [r[0] for r in all_accounts]
    print(f"[OK] Total accounts: {len(account_ids)}")

    # — 50 Diverse Transactions (inserted directly, bypassing trigger for speed) —
    # NOTE: We disable the trigger temporarily by using direct INSERT with pre-built audit rows,
    # otherwise 50 triggers would fire → 50 auto-audit rows (which is actually fine and desired).
    tx_types = ['deposit', 'withdraw', 'deposit', 'deposit', 'withdraw', 'transfer_out', 'transfer_in']
    base_dt  = datetime.now() - timedelta(days=60)

    tx_count = 0
    for i in range(50):
        acc     = random.choice(account_ids)
        tx_type = random.choice(tx_types)
        amount  = round(random.uniform(500, 25000), 2)
        # stagger timestamps realistically over 60 days
        ts      = base_dt + timedelta(
            days=random.uniform(0, 60),
            hours=random.randint(0, 23),
            minutes=random.randint(0, 59)
        )
        ts_str  = ts.strftime('%Y-%m-%d %H:%M:%S')
        cur.execute(
            "INSERT INTO Transactions (account_id, type, amount, timestamp) VALUES (?, ?, ?, ?)",
            (acc, tx_type, amount, ts_str)
        )
        tx_count += 1
    conn.commit()
    print(f"[OK] Inserted {tx_count} transactions (trigger will auto-audit each).")

    # — 5 Loan records with varying statuses —
    loan_specs = [
        (account_ids[0],  50000,  8.5, 'pending'),
        (account_ids[1], 200000,  9.0, 'approved'),
        (account_ids[2], 100000,  7.5, 'paid'),
        (account_ids[3],  75000,  8.0, 'approved'),
        (account_ids[4],  30000, 10.0, 'pending'),
    ]
    for acc, amt, rate, status in loan_specs:
        cur.execute(
            "INSERT OR IGNORE INTO Loans (account_id, amount, interest_rate, status) VALUES (?, ?, ?, ?)",
            (acc, amt, rate, status)
        )
    conn.commit()
    print("[OK] Inserted 5 loan records.")

    # ─────────────────────────────────────────────
    # 4. Verify
    # ─────────────────────────────────────────────
    print("\n=== Final Counts ===")
    for tbl in ['Branches', 'Users', 'Transactions', 'Loans', 'Audit_Log']:
        cur.execute(f"SELECT COUNT(*) FROM {tbl}")
        print(f"  {tbl}: {cur.fetchone()[0]} rows")

    print("\n=== View Sample (Account_Summary_View) ===")
    cur.execute("SELECT account_id, balance, branch_name, city, total_transactions, total_loans FROM Account_Summary_View LIMIT 5")
    rows = cur.fetchall()
    for r in rows:
        print(f"  {r}")

    print("\n=== Triggers ===")
    cur.execute("SELECT name FROM sqlite_master WHERE type='trigger'")
    for r in cur.fetchall():
        print(f"  {r[0]}")

    print("\n=== Views ===")
    cur.execute("SELECT name FROM sqlite_master WHERE type='view'")
    for r in cur.fetchall():
        print(f"  {r[0]}")

    conn.close()
    print("\n[DONE] All upgrades applied successfully.")

if __name__ == '__main__':
    run()
