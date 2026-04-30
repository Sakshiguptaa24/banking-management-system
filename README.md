# Banking Management System

A secure, fully functional web-based banking application built with Python (Flask) and vanilla web technologies (HTML, CSS, JavaScript). It utilizes SQLite as a lightweight relational database to store user accounts and transaction histories safely.

## Features

- **Authentication System:** Secure login and account registration pages.
- **Dynamic Dashboard:** A modern, light-themed "Trustworthy Bank" UI showing real-time account balances and statistics.
- **Deposit & Withdraw:** Users can instantly add or deduct funds from their account, with safeguards preventing negative balances.
- **Money Transfers:** Seamlessly send money to other registered accounts.
- **Transaction History:** A scrollable, dynamically updating audit log of all account activities (deposits, withdrawals, and transfers).
- **Responsive Design:** Clean, card-based interface that works beautifully on both desktop and mobile devices.

## Tech Stack

- **Backend:** Python, Flask
- **Database:** SQLite3
- **Frontend:** HTML5, CSS3 (Custom Design System), JavaScript (Fetch API)

## Prerequisites

- [Python 3.x](https://www.python.org/downloads/) installed on your machine.

## How to Run Locally

1. **Clone the repository:**
   ```bash
   git clone <your-repository-url>
   cd "Banking project"
   ```

2. **Install dependencies:**
   The only external dependency required is `Flask`. You can install it via pip:
   ```bash
   pip install Flask
   ```

3. **Start the application:**
   Run the `app.py` file to start the Flask development server.
   ```bash
   python app.py
   ```

4. **Access the application:**
   Open your web browser and navigate to:
   ```
   http://127.0.0.1:5000
   ```

## Database Initialization
The SQLite database (`bank.db`) is automatically generated the first time you run `app.py`. It includes two main tables:
1. `Users` - Stores `account_id`, `password`, and `balance`.
2. `Transactions` - Stores `transaction_id`, `account_id`, `type`, `amount`, and `timestamp`.

*(Note: The database file is intentionally ignored by git to protect local data).*
