import duckdb
import pandas as pd
import os

db_path = "data/retail_dw.duckdb"
if os.path.exists(db_path):
    os.remove(db_path)

print("1. Loading CSV with Pandas (handling encoding)...")
raw_df = pd.read_csv('data/superstore.csv', encoding='windows-1252')
print(f"Loaded {len(raw_df)} rows into memory.")

con = duckdb.connect(db_path)

print("2. Creating Star-Schema Tables...")

# 1. Dim_Date
con.execute("""
CREATE TABLE Dim_Date (
    date_key INTEGER PRIMARY KEY,
    full_date DATE,
    day INTEGER,
    month INTEGER,
    quarter INTEGER,
    year INTEGER
);
""")

# 2. Dim_Location
con.execute("""
CREATE TABLE Dim_Location (
    location_key INTEGER PRIMARY KEY,
    city VARCHAR,
    state VARCHAR,
    region VARCHAR,
    postal_code VARCHAR
);
""")

# 3. Dim_Product
con.execute("""
CREATE TABLE Dim_Product (
    product_key INTEGER PRIMARY KEY,
    product_id VARCHAR,
    product_name VARCHAR,
    category VARCHAR,
    sub_category VARCHAR
);
""")

# 4. Fact_Sales
con.execute("""
CREATE TABLE Fact_Sales (
    sale_id INTEGER PRIMARY KEY,
    order_id VARCHAR,
    date_key INTEGER REFERENCES Dim_Date(date_key),
    location_key INTEGER REFERENCES Dim_Location(location_key),
    product_key INTEGER REFERENCES Dim_Product(product_key),
    sales_amount DOUBLE,
    quantity INTEGER,
    discount DOUBLE,
    profit DOUBLE
);
""")

print("3. Staging and populating tables...")

# DuckDB can directly query Python pandas variables (raw_df)
con.register("staging_superstore", raw_df)

# Populate Dim_Date
con.execute("""
INSERT INTO Dim_Date
SELECT DISTINCT
    CAST(strftime(strptime("Order Date", '%m/%d/%Y'), '%Y%m%d') AS INTEGER) AS date_key,
    strptime("Order Date", '%m/%d/%Y')::DATE AS full_date,
    day(strptime("Order Date", '%m/%d/%Y')) AS day,
    month(strptime("Order Date", '%m/%d/%Y')) AS month,
    quarter(strptime("Order Date", '%m/%d/%Y')) AS quarter,
    year(strptime("Order Date", '%m/%d/%Y')) AS year
FROM staging_superstore;
""")

# Populate Dim_Location
con.execute("""
INSERT INTO Dim_Location
SELECT 
    row_number() OVER () AS location_key,
    "City",
    "State",
    "Region",
    COALESCE(CAST("Postal Code" AS VARCHAR), 'Unknown')
FROM (
    SELECT DISTINCT "City", "State", "Region", "Postal Code"
    FROM staging_superstore
);
""")

# Populate Dim_Product
con.execute("""
INSERT INTO Dim_Product
SELECT 
    row_number() OVER () AS product_key,
    "Product ID",
    "Product Name",
    "Category",
    "Sub-Category"
FROM (
    SELECT DISTINCT "Product ID", "Product Name", "Category", "Sub-Category"
    FROM staging_superstore
);
""")

# Populate Fact_Sales
con.execute("""
INSERT INTO Fact_Sales
SELECT 
    CAST(s."Row ID" AS INTEGER) AS sale_id,
    s."Order ID" AS order_id,
    d.date_key,
    l.location_key,
    p.product_key,
    CAST(s."Sales" AS DOUBLE),
    CAST(s."Quantity" AS INTEGER),
    CAST(s."Discount" AS DOUBLE),
    CAST(s."Profit" AS DOUBLE)
FROM staging_superstore s
JOIN Dim_Date d 
    ON d.full_date = strptime(s."Order Date", '%m/%d/%Y')::DATE
JOIN Dim_Location l 
    ON l.city = s."City" 
   AND l.state = s."State" 
   AND l.region = s."Region" 
   AND COALESCE(CAST(l.postal_code AS VARCHAR), 'Unknown') = COALESCE(CAST(s."Postal Code" AS VARCHAR), 'Unknown')
JOIN Dim_Product p 
    ON p.product_id = s."Product ID" 
   AND p.product_name = s."Product Name";
""")

print("\n--- Summary ---")
print("Star schema built successfully!")
print("Fact records loaded:", con.execute("SELECT COUNT(*) FROM Fact_Sales;").fetchone()[0])
print("Distinct dates:", con.execute("SELECT COUNT(*) FROM Dim_Date;").fetchone()[0])
print("Distinct locations:", con.execute("SELECT COUNT(*) FROM Dim_Location;").fetchone()[0])
print("Distinct products:", con.execute("SELECT COUNT(*) FROM Dim_Product;").fetchone()[0])

con.close()
