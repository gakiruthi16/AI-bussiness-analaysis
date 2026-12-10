import getpass
import json
import os
import re
import urllib.request
import pandas as pd
from sqlalchemy import create_engine, text

import psycopg2

OLLAMA_URL = "http://localhost:11434/api/generate"
MODEL = "sqlcoder:7b"

SCHEMA = """
CREATE TABLE orders (
    order_id TEXT PRIMARY KEY,
    customer_id TEXT,
    order_status TEXT,
    order_purchase_timestamp TIMESTAMP,
    order_approved_at TIMESTAMP,
    order_delivered_carrier_date TIMESTAMP,
    order_delivered_customer_date TIMESTAMP,
    order_estimated_delivery_date TIMESTAMP
);

CREATE TABLE customers (
    customer_id TEXT PRIMARY KEY,
    customer_unique_id TEXT,
    customer_city TEXT,
    customer_state TEXT,
    customer_zip_code_prefix TEXT
);

CREATE TABLE order_items (
    order_id TEXT,
    order_item_id INT,
    product_id TEXT,
    seller_id TEXT,
    price NUMERIC,
    freight_value NUMERIC
);

CREATE TABLE order_payments (
    order_id TEXT,
    payment_type TEXT,
    payment_value NUMERIC
);

CREATE TABLE products (
    product_id TEXT PRIMARY KEY,
    product_category_name TEXT
);

CREATE TABLE product_category_name_translation (
    product_category_name TEXT,
    product_category_name_english TEXT
);

-- orders.customer_id joins customers.customer_id
-- orders.order_id joins order_items.order_id and order_payments.order_id
-- order_items.product_id joins products.product_id
-- products.product_category_name joins product_category_name_translation.product_category_name
-- Use product_category_name_english as the category name (LEFT JOIN the translation table).
-- Revenue = SUM(order_items.price). There is no total_price column.
-- Exclude orders with order_status = 'canceled' from revenue.
"""


def generate_sql(question):
    prompt = f"""### Task
Generate a SQL query to answer [QUESTION]{question}[/QUESTION]

### Database Schema
The query will run on a PostgreSQL database with the following schema:
{SCHEMA}

### Answer
Given the database schema, here is the SQL query that answers [QUESTION]{question}[/QUESTION]
[SQL]
SELECT"""

    data = {
        "model": MODEL,
        "prompt": prompt,
        "stream": False,
        "options": {
            "temperature": 0,
            "num_predict": 300,
            "stop": ["[/SQL]", ";", "###"],
        },
    }

    request = urllib.request.Request(
        OLLAMA_URL,
        data=json.dumps(data).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    response = urllib.request.urlopen(request, timeout=300)
    result = json.loads(response.read())

    # "SELECT" was pre-filled in the prompt, so add it back
    sql = "SELECT" + result["response"]
    return sql.strip().rstrip(";") + ";"


def is_safe(sql):
    if not sql.lower().startswith("select"):
        return False
    return not re.search(
        r"\b(insert|update|delete|drop|alter|truncate|create)\b", sql, re.I
    )


def validate_sql(query, conn):
    query = query.strip()
    if not query:
        return False, "Empty SQL query"
    try:
        cursor = conn.cursor()
        cursor.execute("EXPLAIN " + query)
        conn.rollback()
        cursor.close()
        return True, "SQL is valid and safe"
    except Exception as e:
        conn.rollback()
        return False, str(e)



def execute_sql(query, conn):
    cursor = conn.cursor()
    try:
        cursor.execute(query)
        rows = cursor.fetchall()
        columns = [desc[0] for desc in cursor.description]
        conn.rollback()
        cursor.close()
        return columns, rows
    except Exception as e:
        conn.rollback()
        cursor.close()
        return None, str(e)


def print_table(columns, rows, max_rows=20):
    shown = rows[:max_rows]
    widths = [
        max(len(str(c)), *(len(str(r[i])) for r in shown)) if shown else len(str(c))
        for i, c in enumerate(columns)
    ]
    print(" | ".join(str(c).ljust(w) for c, w in zip(columns, widths)))
    print("-+-".join("-" * w for w in widths))
    for r in shown:
        print(" | ".join(str(v).ljust(w) for v, w in zip(r, widths)))
    if len(rows) > max_rows:
        print(f"... {len(rows) - max_rows} more rows not shown")


def main():
    password = os.getenv("PGPASSWORD") or getpass.getpass("PostgreSQL password: ")
    conn = psycopg2.connect(
        host="localhost",
        database="olist",
        user="postgres",
        password=password,
        port="5432",
    )
    # Every query this app runs is read-only
    conn.set_session(readonly=True)

    while True:
        question = input("\nAsk your business question (or type exit): ").strip()
        if question.lower() in ("exit", "quit", ""):
            break

        try:
            sql = generate_sql(question)
        except Exception as e:
            print("Could not get SQL from Ollama:", e)
            continue

        print("\nGenerated SQL:")
        print(sql)

        if not is_safe(sql):
            print("Blocked: unsafe or invalid SQL generated.")
            continue

        is_valid, message = validate_sql(sql, conn)
        print("Validation status:", is_valid)
        print("Message:", message)
        if not is_valid:
            continue

        columns, rows = execute_sql(sql, conn)
        if columns is None:
            print("Execution error:", rows)
            continue

        print("\nResults:")
        print_table(columns, rows)

    conn.close()


# Use the same credentials as your db_test.py
engine = create_engine("postgresql+psycopg2://ai_reader:heesung1#@localhost:5432/olist")

def run_query(sql: str) -> pd.DataFrame:
    with engine.connect() as conn:
        conn.execute(text("SET statement_timeout = 10000"))  # stop queries after 10 s
        return pd.read_sql(text(sql), conn)
if __name__ == "__main__":
    main()