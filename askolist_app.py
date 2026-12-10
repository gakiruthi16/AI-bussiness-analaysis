import html
import os
import re

import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

# ---------------- SETTINGS (change these to match your PC) ----------------
DB_USER = os.getenv("DB_USER", "postgres")
DB_PASSWORD = os.getenv("DB_PASSWORD", "heesung1#")
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = int(os.getenv("DB_PORT", "5432"))
DB_NAME = os.getenv("DB_NAME", "olist")
OLLAMA_URL = "http://localhost:11434/api/generate"
MODEL = "qwen2.5-coder:3b"

PINK, BLUE = "#9f1239", "#7e22ce"
COLORS = ["#9f1239", "#7e22ce", "#be185d", "#b45309", "#4338ca", "#52525b"]
st.set_page_config(page_title="AskOlist", page_icon="📊", layout="wide")

st.markdown("""
<style>
.stApp {background:#0a0f24; color:#f2f4ff;}
header[data-testid="stHeader"] {background:transparent;}
.block-container {padding-top:2rem; max-width:1300px;}
section[data-testid="stSidebar"] {background:linear-gradient(180deg,#141a3d 65%,#3a1c5c);}
section[data-testid="stSidebar"] * {color:#f2f4ff;}
section[data-testid="stSidebar"] div[role="radiogroup"] label {
  width:100%; padding:10px 14px; border-radius:10px; margin-bottom:6px;}
section[data-testid="stSidebar"] div[role="radiogroup"] label:has(input:checked) {
  background:linear-gradient(90deg,#ec3c8f,#b92d86);}
.brand {font-size:2.4rem; font-weight:800; line-height:1.1; color:#fff;}
.brand span {color:#ec3c8f;}
.sub {color:#b9c0e0;}
.card {background:#151c3b; border:1px solid #28315c; border-radius:14px; padding:16px; min-height:112px;}
.card .t {font-size:.85rem; color:#c5cbea;}
.card .v {font-size:1.55rem; font-weight:700;}
.card .n {font-size:.8rem; color:#8f98c4;}
div[data-testid="stForm"], div[data-testid="stVerticalBlockBorderWrapper"]:has(.panel) {
  background:#121936; border:1px solid #28315c; border-radius:14px;}
div[data-testid="stTextInput"] input {background:#1b2347; color:#fff;}
div[data-testid="stFormSubmitButton"] button {
  background:linear-gradient(90deg,#ec3c8f,#c12e84); color:#fff; border:0; width:100%;}
.panel {font-size:1.1rem; font-weight:700;}
</style>
""", unsafe_allow_html=True)


# ---------------- DATABASE ----------------
@st.cache_resource
def get_engine():
    url = URL.create("postgresql+psycopg2", username=DB_USER, password=DB_PASSWORD,
                     host=DB_HOST, port=DB_PORT, database=DB_NAME)
    return create_engine(url, pool_pre_ping=True)


def run_query(sql):
    with get_engine().connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        return pd.read_sql(text(sql.replace(":", r"\:").replace(r"\:\:", "::")), conn)


@st.cache_data(ttl=600)
def get_schema():
    return run_query("""SELECT table_name, column_name, data_type
                        FROM information_schema.columns
                        WHERE table_schema='public'
                        ORDER BY table_name, ordinal_position""")


@st.cache_data(ttl=600)
def get_kpis():
    return run_query("""
        SELECT (SELECT COUNT(*) FROM orders) AS orders,
               (SELECT SUM(price + freight_value) FROM order_items) AS revenue,
               (SELECT COUNT(DISTINCT customer_unique_id) FROM customers) AS customers,
               (SELECT SUM(price + freight_value) / COUNT(DISTINCT order_id)
                  FROM order_items) AS aov""").iloc[0]


DEFAULT_QUESTION = "Which product categories generate the highest revenue?"
DEFAULT_SQL = """SELECT COALESCE(p.product_category_name, 'unknown') AS category,
       SUM(oi.price) AS revenue
FROM order_items oi
JOIN products p ON p.product_id = oi.product_id
GROUP BY 1
ORDER BY revenue DESC"""


# ---------------- AI ----------------
def ask_ollama(prompt):
    r = requests.post(OLLAMA_URL, json={"model": MODEL, "prompt": prompt, "stream": False,
                                        "options": {"temperature": 0}}, timeout=180)
    r.raise_for_status()
    return r.json()["response"].strip()


def clean_sql(raw):
    block = re.search(r"```(?:sql)?\s*(.*?)```", raw, re.S | re.I)
    return (block.group(1) if block else raw).strip().rstrip(";").strip()


def is_safe(sql):
    banned = r"\b(insert|update|delete|drop|alter|truncate|create|grant|revoke|copy)\b"
    return (re.match(r"(?is)^\s*(select|with)\b", sql) is not None
            and ";" not in sql and not re.search(banned, sql, re.I))


def analyze(question):
    schema = "\n".join(
        f"{t}({', '.join(g.column_name)})" for t, g in get_schema().groupby("table_name"))
    prompt = (f"You write PostgreSQL queries. Use only these tables and columns:\n{schema}\n\n"
              f"Question: {question}\nReturn only one SELECT query. "
              "Put the label column first and the numeric column second.")
    sql = clean_sql(ask_ollama(prompt))
    error = None
    for attempt in range(2):  # one automatic retry if the SQL fails
        if not is_safe(sql):
            raise ValueError("The generated query was blocked because it is not a safe SELECT.")
        try:
            return sql, run_query(sql)
        except Exception as e:
            error = e
            if attempt == 0:
                sql = clean_sql(ask_ollama(f"{prompt}\n\nThis query failed:\n{sql}\n"
                                           f"Error: {e}\nReturn only the corrected query."))
    raise error


def get_insight(question, df):
    raw = ask_ollama(
        f"Question: {question}\nResult (first rows):\n{df.head(10).to_string(index=False)}\n\n"
        "Using only these numbers, write a 2 sentence business insight. Then write the line "
        "RECOMMENDATIONS: followed by 3 short bullet points starting with '-'.")
    insight, _, recs = raw.partition("RECOMMENDATIONS:")
    return insight.strip(), [x.strip(" -*") for x in recs.splitlines() if x.strip(" -*")][:3]


# ---------------- CHARTS ----------------
def style(fig, height=340):
    fig.update_layout(height=height, margin=dict(l=0, r=10, t=10, b=0),
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      font=dict(color="#e6e9fb"))
    return fig


def short(n):
    for size, suffix in ((1e6, "M"), (1e3, "K")):
        if abs(n) >= size:
            return f"{n / size:.2f}{suffix}"
    return f"{n:,.0f}" if float(n).is_integer() else f"{n:,.2f}"


def show_charts(df):
    nums = df.select_dtypes("number").columns
    if len(df) < 2 or len(nums) == 0 or df.columns[0] == nums[-1]:
        st.dataframe(df, use_container_width=True, hide_index=True)
        return
    label, value = df.columns[0], nums[-1]
    data = df[[label, value]].dropna().copy()
    data[label] = data[label].astype(str)
    top = data.head(10)
    # a donut only makes sense for values that can be added together
    additive = (re.search("revenue|sales|total|count|orders", value, re.I)
                and (data[value] >= 0).all() and data[value].sum() > 0)
    left, right = st.columns([1.15, 1]) if additive else (st.container(), None)

    with left, st.container(border=True):
        st.markdown(f'<div class="panel">📊 Top {len(top)} by {html.escape(value)}</div>',
                    unsafe_allow_html=True)
        fig = go.Figure(go.Bar(
            x=top[value], y=top[label], orientation="h",
            marker_color=[PINK if i < 2 else BLUE for i in range(len(top))],
            text=[short(v) for v in top[value]], textposition="outside", cliponaxis=False))
        fig.update_yaxes(autorange="reversed", type="category")
        fig.update_xaxes(range=[min(0, top[value].min()), top[value].max() * 1.18],
                         gridcolor="#28315c")
        st.plotly_chart(style(fig), use_container_width=True)

    if right is not None:
        with right, st.container(border=True):
            st.markdown('<div class="panel">🥧 Share of total</div>', unsafe_allow_html=True)
            ordered = data.sort_values(value, ascending=False)
            pie = ordered.head(5)
            if len(ordered) > 5:
                rest = pd.DataFrame({label: ["Others"], value: [ordered[value].iloc[5:].sum()]})
                pie = pd.concat([pie, rest])
            fig = go.Figure(go.Pie(labels=pie[label], values=pie[value], hole=.62, sort=False,
                                   marker_colors=COLORS, textinfo="percent"))
            fig.add_annotation(text=f"<b>{short(data[value].sum())}</b><br>Total",
                               showarrow=False, font_size=18)
            fig.update_layout(legend=dict(orientation="h"))
            st.plotly_chart(style(fig), use_container_width=True)


# ---------------- LAYOUT ----------------
st.session_state.setdefault("history", [])
st.session_state.setdefault("result", None)

with st.sidebar:
    st.markdown('<div style="text-align:center;font-size:3rem">🛍️</div>'
                '<div class="brand" style="text-align:center;font-size:2rem">Ask<span>Olist</span></div>'
                '<p style="text-align:center"><b>AI Business Analyst</b><br><br>'
                'Turn your questions<br>into powerful insights</p>', unsafe_allow_html=True)
    page = st.radio("Menu", ["🏠 New Analysis", "🕘 Query History", "🗄️ Database Info", "ℹ️ About"],
                    label_visibility="collapsed")

try:
    get_schema()
    connected = True
except Exception as e:
    connected, db_error = False, e

head, status = st.columns([5, 1])
head.markdown('<div class="brand">📊 Ask<span>Olist</span></div>'
              '<div class="sub">AI-Powered Business Intelligence for Olist E-commerce Data</div>',
              unsafe_allow_html=True)
status.markdown("🟢 **Connected**" if connected else "🔴 **Not connected**")

if not connected:
    st.error(f"Could not connect to PostgreSQL. Check the settings at the top of the file.\n\n{db_error}")
    st.stop()

if "New Analysis" in page:
    with st.form("ask"):
        box, button = st.columns([6, 1])
        question = box.text_input("Question", DEFAULT_QUESTION, label_visibility="collapsed")
        clicked = button.form_submit_button("✨ Analyze")

    try:
        k = get_kpis()
        cards = [("🛍️", "Total Orders", f"{int(k.orders):,}", "All orders"),
                 ("💲", "Total Revenue", f"R$ {k.revenue / 1e6:.1f}M", "Items + freight"),
                 ("👥", "Unique Customers", f"{int(k.customers):,}", "Distinct people"),
                 ("⭐", "Average Order Value", f"R$ {k.aov:,.2f}", "Per order with items")]
        for col, (icon, title, val, note) in zip(st.columns(4), cards):
            col.markdown(f'<div class="card"><div class="t">{icon} {title}</div>'
                         f'<div class="v">{val}</div><div class="n">{note}</div></div>',
                         unsafe_allow_html=True)
    except Exception as e:
        st.warning(f"Could not load the summary cards: {e}")

    st.write("")
    if clicked and question.strip():
        try:
            with st.spinner("Analyzing..."):
                sql, df = analyze(question)
            try:
                with st.spinner("Writing insights..."):
                    insight, recs = get_insight(question, df) if len(df) else ("No rows found.", [])
            except Exception as e:
                insight, recs = f"Insight not available: {e}", []
            st.session_state.result = (question, sql, df, insight, recs)
            st.session_state.history.insert(0, (question, sql))
        except Exception as e:
            st.session_state.result = None
            st.error(f"Could not answer that question: {e}")
            st.stop()

    if st.session_state.result:
        question, sql, df, insight, recs = st.session_state.result
        st.caption(f"Results for: {question}")
        show_charts(df)
        with st.container(border=True):
            a, b = st.columns(2)
            a.markdown('<div class="panel">💡 AI Business Insights</div>', unsafe_allow_html=True)
            a.write(insight)
            b.markdown('<div class="panel">📈 Recommendations</div>', unsafe_allow_html=True)
            for r in recs:
                b.write(f"✅ {r}")
        with st.expander("View SQL and data"):
            st.code(sql, language="sql")
            st.dataframe(df, use_container_width=True, hide_index=True)
    else:
        try:
            show_charts(run_query(DEFAULT_SQL))
            st.info("Click Analyze to get AI insights and recommendations.")
        except Exception as e:
            st.warning(f"Could not load the default chart: {e}")

elif "History" in page:
    st.subheader("Query History")
    if not st.session_state.history:
        st.info("No questions asked yet.")
    for q, sql in st.session_state.history:
        with st.expander(q):
            st.code(sql, language="sql")

elif "Database" in page:
    st.subheader("Database Info")
    for table, group in get_schema().groupby("table_name"):
        with st.expander(table):
            st.dataframe(group[["column_name", "data_type"]], hide_index=True,
                         use_container_width=True)

else:
    st.subheader("About")
    st.write("AskOlist turns plain-English questions into SQL, runs it on the Olist "
             "PostgreSQL database, and shows charts and short insights. "
             f"Built with Streamlit, PostgreSQL and Ollama ({MODEL}).")