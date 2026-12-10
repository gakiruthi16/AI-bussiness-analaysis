# AI-Powered Business Analyst for Olist E-commerce Data

## Project Overview

The **AI-Powered Business Analyst** is an interactive data analytics application that allows users to explore Olist e-commerce data by asking questions in natural language.

Instead of manually writing SQL queries, users can enter business-related questions in plain English. The application uses a locally running AI model to generate SQL queries, validates them, executes them against a PostgreSQL database, and presents the results for business analysis.

The main goal of this project is to make data analysis more accessible by combining Artificial Intelligence, SQL, and interactive data visualization.

## Key Features

- **Natural Language to SQL:** Convert business questions into SQL queries using AI.
- **AI-Powered Analysis:** Uses the SQLCoder 7B model through Ollama.
- **SQL Validation:** Validates generated SQL queries before execution.
- **PostgreSQL Integration:** Connects directly to the Olist e-commerce database.
- **Read-Only Query Execution:** Prevents database modification through the application.
- **Data Visualization:** Displays query results using interactive charts.
- **Business Insights:** Helps users understand business performance through data-driven analysis.
- **Interactive Web Interface:** Built using Streamlit.

## Technologies Used

- Python
- PostgreSQL
- SQL
- Ollama
- SQLCoder 7B
- Streamlit
- Pandas
- Matplotlib

## Project Workflow

1. User enters a business question in natural language.
2. The AI model interprets the question.
3. SQLCoder generates the corresponding SQL query.
4. The application validates the generated query.
5. The validated query is executed against PostgreSQL.
6. Results are displayed through tables and visualizations.
7. Users can explore the data and understand business insights.

## Dataset

This project uses the **Brazilian E-Commerce Public Dataset by Olist**, which contains information about:

- Customers
- Orders
- Order Items
- Payments
- Reviews
- Products
- Sellers
- Geolocation
- Product Categories

## Project Objective

The objective is to demonstrate how AI can simplify traditional business analytics workflows by allowing users to interact with databases using natural language instead of writing SQL manually.

This project combines database management, AI-powered SQL generation, data analysis, and visualization into a single application.

## Future Improvements

- Improve SQL generation accuracy.
- Support more complex business questions.
- Generate automated business recommendations.
- Enhance interactive dashboards.
- Add more advanced analytical capabilities.

---

**Project Type:** AI-Powered Business Intelligence / Data Analytics

**Status:** In Progress / Development
