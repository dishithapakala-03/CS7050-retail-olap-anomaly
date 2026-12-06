import duckdb
import pandas as pd
import numpy as np
import json
import random

db_path = "data/retail_dw.duckdb"
con = duckdb.connect(db_path)

print("1. Cloning clean Fact_Sales into Fact_Sales_Eval...")
con.execute("DROP TABLE IF EXISTS Fact_Sales_Eval;")
con.execute("CREATE TABLE Fact_Sales_Eval AS SELECT * FROM Fact_Sales;")

# Query valid, dense dimensional coordinates
query_candidates = """
    SELECT 
        l.state, 
        l.city, 
        p.category, 
        p.sub_category, 
        d.year, 
        d.month,
        COUNT(f.sale_id) as tx_count,
        SUM(f.sales_amount) as total_sales
    FROM Fact_Sales f
    JOIN Dim_Date d ON f.date_key = d.date_key
    JOIN Dim_Location l ON f.location_key = l.location_key
    JOIN Dim_Product p ON f.product_key = p.product_key
    GROUP BY 1,2,3,4,5,6
    HAVING COUNT(f.sale_id) >= 2 AND SUM(f.sales_amount) >= 50.0;
"""
candidates = con.execute(query_candidates).df()
print(f"Discovered {len(candidates)} candidate active slices.")

# Sample 30 random scenarios across 3 distinct anomaly failure modes
random.seed(42)
sampled_df = candidates.sample(n=30, random_state=42).reset_index(drop=True)

ground_truth_suite = []

print("2. Injecting 30 ground-truth anomalies...")

for idx, row in sampled_df.iterrows():
    # Balance 3 types: 10 Drops, 10 Macro Spikes, 10 Masked Shifts
    if idx % 3 == 0:
        a_type = "severe_drop"
        multiplier = 0.01  # Near-total stockout
        desc = f"Supplier stockout in {row['city']} ({row['sub_category']})"
    elif idx % 3 == 1:
        a_type = "macro_spike"
        multiplier = 4.50  # Huge demand surge
        desc = f"Promotional surge in {row['city']} ({row['sub_category']})"
    else:
        a_type = "masked_shift"
        multiplier = 3.00  # Localized surge masked at parent state
        desc = f"Localized shift in {row['city']} ({row['sub_category']})"

    scenario_id = f"ANOM-BENCH-{idx+1:03d}"
    
    # Update sales in warehouse
    update_sql = f"""
        UPDATE Fact_Sales_Eval
        SET sales_amount = sales_amount * {multiplier}
        WHERE sale_id IN (
            SELECT f.sale_id
            FROM Fact_Sales_Eval f
            JOIN Dim_Date d ON f.date_key = d.date_key
            JOIN Dim_Location l ON f.location_key = l.location_key
            JOIN Dim_Product p ON f.product_key = p.product_key
            WHERE l.state = '{row["state"].replace("'", "''")}'
              AND l.city = '{row["city"].replace("'", "''")}'
              AND p.sub_category = '{row["sub_category"].replace("'", "''")}'
              AND d.year = {row["year"]}
              AND d.month = {row["month"]}
        );
    """
    con.execute(update_sql)
    
    ground_truth_suite.append({
        "anomaly_id": scenario_id,
        "description": desc,
        "injected_dimension": {
            "State": row["state"],
            "City": row["city"],
            "Category": row["category"],
            "SubCategory": row["sub_category"]
        },
        "period": f"{row['year']}-{row['month']:02d}",
        "original_sales": round(float(row["total_sales"]), 2),
        "injected_sales": round(float(row["total_sales"] * multiplier), 2),
        "multiplier": multiplier,
        "type": a_type
    })

with open("data/ground_truth.json", "w") as f:
    json.dump(ground_truth_suite, f, indent=2)

print(f"Benchmark setup complete. Injected 30 ground-truth anomalies to data/ground_truth.json")
con.close()
