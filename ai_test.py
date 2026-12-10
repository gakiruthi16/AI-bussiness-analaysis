
import json
import urllib.request

url = "http://localhost:11434/api/generate"

prompt = """
Write a PostgreSQL query to calculate total revenue
from the order_payments table using payment_value.
Return only SQL.
"""

data = {
    "model": "sqlcoder:7b",
    "prompt": prompt,
    "stream": False
}

request = urllib.request.Request(
    url,
    data=json.dumps(data).encode("utf-8"),
    headers={"Content-Type": "application/json"}
)

response = urllib.request.urlopen(request)
result = json.loads(response.read())

print("Generated SQL:")
print(result["response"])
