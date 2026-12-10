import psycopg2

conn = psycopg2.connect(
    host="localhost",
    database="olist",
    user="postgres",
    password="heesung1#",
    port="5432"
)

print("PostgreSQL connected successfully!")

cur = conn.cursor()

cur.execute("""
SELECT order_status, COUNT(*)
FROM orders
GROUP BY order_status;
""")

results = cur.fetchall()

for row in results:
    print(row)

