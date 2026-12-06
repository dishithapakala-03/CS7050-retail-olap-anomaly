import duckdb
import pandas as pd
import json

db_path = "data/retail_dw.duckdb"
con = duckdb.connect(db_path)

print("1. Creating Fact_Sales_Eval as clean clone...")
con.execute("DROP TABLE IF EXISTS Fact_Sales_Eval;")
con.execute("CREATE TABLE Fact_Sales_Eval AS SELECT * FROM Fact_Sales;")

# Standard ground truth benchmark suite
injection_scenarios = [
    {
        "anomaly_id": "INJ-001",
        "description": "Severe sales drop due to regional supplier failure",
        "target_state": "California",
        "target_city": "Los Angeles",
        "target_category": "Furniture",
        "target_sub_category": "Furnishings",
        "year": 2016,
        "month": 11,
        "multiplier": 0.01,  # 99% drop (near-total stockout)
        "type": "drop"
    },
    {
        "anomaly_id": "INJ-002",
        "description": "Massive localized sales spike due to viral flash sale",
        "target_state": "New York",
        "target_city": "New York City",
        "target_category": "Furniture",
        "target_sub_category": "Chairs",
        "year": 2017,
        "month": 9,
        "multiplier": 4.50,  # 350% surge
        "type": "spike"
    },
    {
        "anomaly_id": "INJ-003",
        "description": "Cancellation masking: spike in Binders in Houston",
        "target_state": "Texas",
        "target_city": "Houston",
        "target_category": "Office Supplies",
        "target_sub_category": "Binders",
        "year": 2016,
        "month": 6,
        "multiplier": 3.5,
        "type": "spike"
    }
]

print("2. Injecting synthetic ground-truth anomalies...")

ground_truth_records = []

for sc in injection_scenarios:
    select_query = f"""
        SELECT f.sale_id, f.sales_amount
        FROM Fact_Sales_Eval f
        JOIN Dim_Date d ON f.date_key = d.date_key
        JOIN Dim_Location l ON f.location_key = l.location_key
        JOIN Dim_Product p ON f.product_key = p.product_key
        WHERE l.state = '{sc["target_state"]}'
          AND l.city = '{sc["target_city"]}'
          AND p.sub_category = '{sc["target_sub_category"]}'
          AND d.year = {sc["year"]}
          AND d.month = {sc["month"]};
    """
    targets = con.execute(select_query).fetchall()
    if not targets:
        continue

    original_sum = sum([row[1] for row in targets])
    
    update_query = f"""
        UPDATE Fact_Sales_Eval
        SET sales_amount = sales_amount * {sc["multiplier"]}
        WHERE sale_id IN (
            SELECT f.sale_id
            FROM Fact_Sales_Eval f
            JOIN Dim_Date d ON f.date_key = d.date_key
            JOIN Dim_Location l ON f.location_key = l.location_key
            JOIN Dim_Product p ON f.product_key = p.product_key
            WHERE l.state = '{sc["target_state"]}'
              AND l.city = '{sc["target_city"]}'
              AND p.sub_category = '{sc["target_sub_category"]}'
              AND d.year = {sc["year"]}
              AND d.month = {sc["month"]}
        );
    """
    con.execute(update_query)
    
    new_sum = original_sum * sc["multiplier"]
    
    gt_entry = {
        "anomaly_id": sc["anomaly_id"],
        "description": sc["description"],
        "injected_dimension": {
            "State": sc["target_state"],
            "City": sc["target_city"],
            "Category": sc["target_category"],
            "SubCategory": sc["target_sub_category"]
        },
        "period": f"{sc['year']}-{sc['month']:02d}",
        "original_sales": round(original_sum, 2),
        "injected_sales": round(new_sum, 2),
        "delta": round(new_sum - original_sum, 2),
        "impact_type": sc["type"]
    }
    ground_truth_records.append(gt_entry)
    print(f"-> Injected {sc['anomaly_id']}: {len(targets)} rows in {sc['target_city']} ({sc['target_sub_category']})")

with open("data/ground_truth.json", "w") as f:
    json.dump(ground_truth_records, f, indent=2)

print(f"Successfully logged {len(ground_truth_records)} benchmarks to data/ground_truth.json")
con.close()
