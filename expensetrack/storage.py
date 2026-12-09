import sqlite3
import csv
import io
import hashlib
from datetime import datetime

DB_NAME = "expenses_web.db"

CATEGORIES = [
    "Food & Drinks",
    "Groceries",
    "Healthcare",
    "Entertainment",
    "Transportation",
    "Other"
]

DEFAULT_BUDGETS = {
    "Food & Drinks": 3000000,
    "Groceries": 2000000,
    "Healthcare": 1000000,
    "Entertainment": 1000000,
    "Transportation": 1000000,
    "Other": 1000000,
}


def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def get_conn(db_path=DB_NAME):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path=DB_NAME):
    conn = get_conn(db_path)
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            full_name TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS expenses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            store_name TEXT NOT NULL,
            date TEXT NOT NULL,
            amount REAL NOT NULL,
            category TEXT NOT NULL,
            note TEXT DEFAULT '',
            raw_text TEXT DEFAULT '',
            created_at TEXT NOT NULL,
            FOREIGN KEY(user_id) REFERENCES users(id)
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS budgets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            category TEXT NOT NULL,
            month TEXT NOT NULL,
            limit_amount REAL NOT NULL,
            UNIQUE(user_id, category, month),
            FOREIGN KEY(user_id) REFERENCES users(id)
        )
    """)

    cur.execute("SELECT id FROM users WHERE username = 'demo'")
    row = cur.fetchone()
    if not row:
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cur.execute(
            "INSERT INTO users (username, full_name, password_hash, created_at) VALUES (?, ?, ?, ?)",
            ("demo", "Demo Admin", hash_password("123456"), now)
        )
        demo_id = cur.lastrowid
        seed_demo_data(conn, demo_id)
    conn.commit()
    conn.close()


def ensure_budgets_for_month(conn, user_id: int, month: str):
    cur = conn.cursor()
    for cat, limit_val in DEFAULT_BUDGETS.items():
        cur.execute(
            "INSERT OR IGNORE INTO budgets (user_id, category, month, limit_amount) VALUES (?, ?, ?, ?)",
            (user_id, cat, month, limit_val)
        )


def seed_demo_data(conn, user_id: int):
    month = datetime.now().strftime("%Y-%m")
    ensure_budgets_for_month(conn, user_id, month)
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    samples = [
        ("Highlands Coffee", f"{month}-02", 125000, "Food & Drinks", "Iced Milk Coffee + Lotus Tea"),
        ("Co.opmart", f"{month}-05", 850000, "Groceries", "Rice, fresh milk, vegetables"),
        ("Pharmacity", f"{month}-12", 320000, "Healthcare", "Paracetamol + Vitamin C"),
        ("WinMart", f"{month}-16", 850000, "Groceries", "Household goods & week 3 groceries"),
        ("Lotte Cinema", f"{month}-19", 780000, "Entertainment", "4 2D tickets + Popcorn combo"),
        ("CGV Cinemas", f"{month}-23", 350000, "Entertainment", "2 weekend movie tickets"),
        ("GrabCar", f"{month}-25", 132000, "Transportation", "City ride"),
    ]
    cur = conn.cursor()
    for store, dt, amt, cat, note in samples:
        cur.execute(
            "INSERT INTO expenses (user_id, store_name, date, amount, category, note, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (user_id, store, dt, amt, cat, note, now)
        )


def create_user(username: str, full_name: str, password: str, db_path=DB_NAME):
    conn = get_conn(db_path)
    cur = conn.cursor()
    try:
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cur.execute(
            "INSERT INTO users (username, full_name, password_hash, created_at) VALUES (?, ?, ?, ?)",
            (username.strip().lower(), full_name.strip(), hash_password(password), now)
        )
        user_id = cur.lastrowid
        ensure_budgets_for_month(conn, user_id, datetime.now().strftime("%Y-%m"))
        conn.commit()
        return user_id, None
    except sqlite3.IntegrityError:
        return None, "Username already exists."
    finally:
        conn.close()


def authenticate_user(username: str, password: str, db_path=DB_NAME):
    conn = get_conn(db_path)
    cur = conn.cursor()
    cur.execute(
        "SELECT id, username, full_name FROM users WHERE username = ? AND password_hash = ?",
        (username.strip().lower(), hash_password(password))
    )
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def get_user_by_id(user_id: int, db_path=DB_NAME):
    conn = get_conn(db_path)
    cur = conn.cursor()
    cur.execute("SELECT id, username, full_name, created_at FROM users WHERE id = ?", (user_id,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def add_expense(user_id: int, store_name: str, date_str: str, amount: float, category: str, note="", raw_text="", db_path=DB_NAME):
    conn = get_conn(db_path)
    cur = conn.cursor()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    ensure_budgets_for_month(conn, user_id, date_str[:7])
    cur.execute(
        "INSERT INTO expenses (user_id, store_name, date, amount, category, note, raw_text, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (user_id, store_name, date_str, amount, category, note, raw_text, now)
    )
    expense_id = cur.lastrowid
    conn.commit()
    conn.close()
    return expense_id


def delete_expense(user_id: int, expense_id: int, db_path=DB_NAME):
    conn = get_conn(db_path)
    cur = conn.cursor()
    cur.execute("DELETE FROM expenses WHERE id = ? AND user_id = ?", (expense_id, user_id))
    conn.commit()
    conn.close()


def get_expenses(user_id: int, month=None, category=None, db_path=DB_NAME):
    conn = get_conn(db_path)
    cur = conn.cursor()
    query = "SELECT id, store_name, date, amount, category, note FROM expenses WHERE user_id = ?"
    params = [user_id]
    if month and month != "All":
        query += " AND strftime('%Y-%m', date) = ?"
        params.append(month)
    if category and category != "All":
        query += " AND category = ?"
        params.append(category)
    query += " ORDER BY date DESC, id DESC"
    cur.execute(query, params)
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


def set_budget(user_id: int, category: str, month: str, limit_amount: float, db_path=DB_NAME):
    conn = get_conn(db_path)
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO budgets (user_id, category, month, limit_amount)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(user_id, category, month) DO UPDATE SET limit_amount = excluded.limit_amount
    """, (user_id, category, month, limit_amount))
    conn.commit()
    conn.close()


def get_budget_status(user_id: int, month: str, db_path=DB_NAME):
    conn = get_conn(db_path)
    ensure_budgets_for_month(conn, user_id, month)
    conn.commit()
    cur = conn.cursor()
    results = []
    for cat in CATEGORIES:
        cur.execute(
            "SELECT COALESCE(SUM(amount), 0) FROM expenses WHERE user_id = ? AND category = ? AND strftime('%Y-%m', date) = ?",
            (user_id, cat, month)
        )
        spent = cur.fetchone()[0]
        cur.execute(
            "SELECT limit_amount FROM budgets WHERE user_id = ? AND category = ? AND month = ?",
            (user_id, cat, month)
        )
        row = cur.fetchone()
        limit_val = row[0] if row else 0
        percent = (spent / limit_val * 100) if limit_val > 0 else 0
        if percent >= 100:
            level = "danger"
            label = "DANGER (Exceeded)"
        elif percent >= 80:
            level = "warning"
            label = "WARNING (Near Limit)"
        else:
            level = "safe"
            label = "SAFE"
        results.append({
            "category": cat,
            "spent": spent,
            "limit": limit_val,
            "percent": round(percent, 1),
            "level": level,
            "label": label,
        })
    conn.close()
    return results


def get_weekly_spending(user_id: int, month: str, db_path=DB_NAME):
    conn = get_conn(db_path)
    cur = conn.cursor()
    cur.execute(
        "SELECT date, amount FROM expenses WHERE user_id = ? AND strftime('%Y-%m', date) = ?",
        (user_id, month)
    )
    rows = cur.fetchall()
    conn.close()
    weeks = {"Week 1": 0, "Week 2": 0, "Week 3": 0, "Week 4": 0}
    for r in rows:
        try:
            day = int(r["date"].split("-")[2])
            if day <= 7:
                weeks["Week 1"] += r["amount"]
            elif day <= 14:
                weeks["Week 2"] += r["amount"]
            elif day <= 21:
                weeks["Week 3"] += r["amount"]
            else:
                weeks["Week 4"] += r["amount"]
        except Exception:
            continue
    return weeks


def export_expenses_csv_string(user_id: int, month=None, db_path=DB_NAME) -> str:
    rows = get_expenses(user_id, month=month, db_path=db_path)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["ID", "Store Name", "Date", "Amount (VND)", "Category", "Note"])
    for r in rows:
        writer.writerow([r["id"], r["store_name"], r["date"], int(r["amount"]), r["category"], r["note"]])
    return "﻿" + buf.getvalue()
