import json
import os
import urllib.request

import pandas as pd
import psycopg2
import streamlit as st

from ai_business_analyst import (
    OLLAMA_URL,
    execute_sql,
    generate_sql,
    is_safe,
    validate_sql,
)

# Model used to write the short business insight.
# Default is the same small model you already run in Ollama.
INSIGHT_MODEL = os.getenv("INSIGHT_MODEL", "qwen2.5-coder:3b")

st.set_page_config(page_title="AI Business Analyst", page_icon="📊", layout="wide")
st.title("📊 AI Business Analyst")
st.caption("Ask a question about the Olist e-commerce data in plain English.")


@st.cache_resource
def get_connection(password):
    conn = psycopg2.connect(
        host="localhost",
        database="olist",
        user="postgres",
        password="heesung1#",
        port="5432",
    )
    conn.set_session(readonly=True)
    return conn


def write_insight(question, sql, df):
    preview = df.head(15).to_string(index=False)
    prompt = (
        "You are a business analyst for an e-commerce company (Olist, Brazil).\n\n"
        f"Question asked: {question}\n"
        f"SQL used: {sql}\n"
        f"Result:\n{preview}\n\n"
        "Write 2-3 sentences of business insight:\n"
        "- State the key number(s) from the result, using the exact values.\n"
        "- Say what it means for the business in plain language.\n"
        "- End with one practical suggestion or follow-up question worth checking.\n"
        "Use only the result above. Do not invent data.\n\nInsight:"
    )
    data = {
        "model": INSIGHT_MODEL,
        "prompt": prompt,
        "stream": False,
        "options": {"temperature": 0.1, "num_predict": 200, "num_ctx": 4096},
    }
    request = urllib.request.Request(
        OLLAMA_URL,
        data=json.dumps(data).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    response = urllib.request.urlopen(request, timeout=300)
    return json.loads(response.read())["response"].strip()


def safe_rollback(conn):
    # A failed query leaves the cached connection in an error state.
    # Rolling back makes it usable again for the next question.
    try:
        conn.rollback()
    except Exception:
        pass


password = st.sidebar.text_input(
    "PostgreSQL password", type="heesung1#", value=os.getenv("PGPASSWORD", "")
)
st.sidebar.markdown(
    "**Try:**\n"
    "- Which product categories generate the highest revenue\n"
    "- How many orders are there for each order status\n"
    "- Which states have the most customers"
)

question = st.text_input("Ask your business question")

if st.button("Ask", type="primary") and question.strip():
    if not password:
        st.warning("Enter the PostgreSQL password in the sidebar first.")
        st.stop()

    try:
        conn = get_connection(password)
    except Exception as e:
        st.error(f"Could not connect to PostgreSQL: {e}")
        st.stop()

    with st.spinner("Generating SQL..."):
        try:
            sql = generate_sql(question)
        except Exception as e:
            st.error(f"Could not get SQL from Ollama: {e}")
            st.stop()

    st.subheader("Generated SQL")
    st.code(sql, language="sql")

    if not is_safe(sql):
        st.error("Blocked: unsafe or invalid SQL generated.")
        st.stop()

    ok, message = validate_sql(sql, conn)
    if not ok:
        safe_rollback(conn)
        st.error(f"Validation failed: {message}")
        st.stop()

    columns, rows = execute_sql(sql, conn)
    if columns is None:
        safe_rollback(conn)
        st.error(f"Execution error: {rows}")
        st.stop()

    df = pd.DataFrame(rows, columns=columns)

    if df.empty:
        st.warning("The query ran but returned no rows.")
        st.stop()

    left, right = st.columns(2)

    with left:
        st.subheader("Results")
        st.dataframe(df, use_container_width=True)

    with right:
        st.subheader("Chart")
        numeric_cols = df.select_dtypes("number").columns

        if df.shape == (1, 1):
            # Single number, e.g. total revenue
            st.metric(df.columns[0], f"{df.iloc[0, 0]:,}")
        elif len(df.columns) >= 2 and len(numeric_cols) >= 1:
            y = numeric_cols[0]
            x = [c for c in df.columns if c != y][0]
            chart_df = df.set_index(x)[y]
            if pd.api.types.is_datetime64_any_dtype(df[x]):
                st.line_chart(chart_df)
            else:
                st.bar_chart(chart_df)
        else:
            st.info("Nothing to chart for this result.")

    st.subheader("Business insight")
    with st.spinner("Writing insight..."):
        try:
            st.write(write_insight(question, sql, df))
        except Exception as e:
            st.info(f"Insight not available: {e}")