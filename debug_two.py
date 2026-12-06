import duckdb
import pandas as pd
import numpy as np

con = duckdb.connect("data/retail_dw.duckdb")

query = """
SELECT l.city, l.state, p.sub_category, strftime(d.full_date, '%Y-%m') AS period, SUM(f.sales_amount) as sales
FROM Fact_Sales_Eval f
JOIN Dim_Date d ON f.date_key = d.date_key
JOIN Dim_Location l ON f.location_key = l.location_key
JOIN Dim_Product p ON f.product_key = p.product_key
WHERE (l.city = 'New York City' AND p.sub_category = 'Furnishings')
   OR (l.city = 'Los Angeles' AND p.sub_category = 'Binders')
GROUP BY 1,2,3,4
ORDER BY 1, 3, 4;
"""
df = con.execute(query).df()

for (city, subcat), grp in df.groupby(['city', 'sub_category']):
    target_period = '2015-08' if city == 'New York City' else '2015-11'
    target_row = grp[grp['period'] == target_period]
    other = grp[grp['period'] != target_period]
    med = other['sales'].median()
    mean = other['sales'].mean()
    actual = target_row['sales'].values[0] if not target_row.empty else 0
    pct_median = ((actual - med) / med) * 100
    pct_mean = ((actual - mean) / mean) * 100
    print(f"[{city} - {subcat} ({target_period})]")
    print(f"  Actual: ${actual:.2f} | Historical Median: ${med:.2f} | Historical Mean: ${mean:.2f}")
    print(f"  Shift vs Median: {pct_median:+.1f}% | Shift vs Mean: {pct_mean:+.1f}%")
