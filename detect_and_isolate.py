import duckdb
import pandas as pd
import numpy as np
import json

db_path = "data/retail_dw.duckdb"
con = duckdb.connect(db_path)

print("1. Loading OLAP Aggregations...")

df_state = con.execute("""
    SELECT 
        l.state,
        strftime(d.full_date, '%Y-%m') AS period,
        ROUND(SUM(f.sales_amount), 2) AS total_sales
    FROM Fact_Sales_Eval f
    JOIN Dim_Date d ON f.date_key = d.date_key
    JOIN Dim_Location l ON f.location_key = l.location_key
    GROUP BY l.state, period
    ORDER BY l.state, period;
""").df()

df_child = con.execute("""
    SELECT 
        l.state,
        l.city,
        p.category,
        p.sub_category,
        strftime(d.full_date, '%Y-%m') AS period,
        ROUND(SUM(f.sales_amount), 2) AS total_sales
    FROM Fact_Sales_Eval f
    JOIN Dim_Date d ON f.date_key = d.date_key
    JOIN Dim_Location l ON f.location_key = l.location_key
    JOIN Dim_Product p ON f.product_key = p.product_key
    GROUP BY l.state, l.city, p.category, p.sub_category, period;
""").df()

# State Baselines
state_stats = df_state.groupby('state')['total_sales'].agg(['median', 'std']).reset_index()
state_stats['std'] = state_stats['std'].fillna(1.0).replace(0, 1.0)
df_state = df_state.merge(state_stats, on='state', how='left')
df_state['z_score'] = (df_state['total_sales'] - df_state['median']) / df_state['std']

# Category fallbacks
cat_fallbacks = df_child.groupby(['state', 'category'])['total_sales'].median().to_dict()

# Child Slices with Dual-Baseline (Mean & Median)
child_records = []
for (state, city, cat, subcat), grp in df_child.groupby(['state', 'city', 'category', 'sub_category']):
    for idx, row in grp.iterrows():
        other = grp[grp['period'] != row['period']]
        if len(other) >= 2:
            b_mean = other['total_sales'].mean()
            b_med = other['total_sales'].median()
            mad = np.median(np.abs(other['total_sales'] - b_med))
            b_std = 1.4826 * mad if mad > 0 else (other['total_sales'].std() or 1.0)
        else:
            b_med = cat_fallbacks.get((state, cat), row['total_sales'])
            b_mean = b_med
            b_std = max(b_med * 0.35, 1.0)

        delta = row['total_sales'] - b_mean
        z = delta / b_std
        pct_mean = (delta / (b_mean + 1e-5)) * 100
        pct_med = ((row['total_sales'] - b_med) / (b_med + 1e-5)) * 100

        child_records.append({
            'state': state,
            'city': city,
            'category': cat,
            'sub_category': subcat,
            'period': row['period'],
            'total_sales': row['total_sales'],
            'child_baseline': b_mean,
            'child_baseline_med': b_med,
            'child_delta': delta,
            'child_z_score': z,
            'pct_change_mean': pct_mean,
            'pct_change_med': pct_med
        })

df_child_scored = pd.DataFrame(child_records)

isolated_diagnostics = []

# Path A: Macro Parent Anomaly (|Z| > 1.1) -> Top-8 Child Contributors
flagged_parents = df_state[df_state['z_score'].abs() > 1.1]

for _, p_row in flagged_parents.iterrows():
    t_state = p_row['state']
    t_period = p_row['period']
    
    children = df_child_scored[(df_child_scored['state'] == t_state) & (df_child_scored['period'] == t_period)]
    if children.empty:
        continue
        
    children = children.copy()
    sum_abs_delta = children['child_delta'].abs().sum()
    if sum_abs_delta == 0:
        continue
        
    children['contribution'] = (children['child_delta'].abs() / sum_abs_delta) * 100
    top_candidates = children.sort_values(by='contribution', ascending=False).head(8)
    
    for rank, (_, top) in enumerate(top_candidates.iterrows(), 1):
        isolated_diagnostics.append({
            "detection_path": "Top-Down (Macro Anomaly)",
            "rank": rank,
            "parent_anomaly": {
                "state": t_state,
                "period": t_period,
                "observed_sales": float(p_row['total_sales']),
                "expected_baseline": round(float(p_row['median']), 2),
                "delta_sales": round(float(p_row['total_sales'] - p_row['median']), 2),
                "z_score": round(float(p_row['z_score']), 2)
            },
            "isolated_driver": {
                "city": top['city'],
                "category": top['category'],
                "sub_category": top['sub_category'],
                "child_actual_sales": round(float(top['total_sales']), 2),
                "child_expected_sales": round(float(top['child_baseline']), 2),
                "contribution_percentage": f"{round(float(top['contribution']), 1)}%"
            }
        })

# Path B: Aggregation-Masked Escape (Child |Z| > 1.0 OR pct < -35% OR pct > +30%)
masked_candidates = df_child_scored[
    (df_child_scored['child_z_score'].abs() > 1.0) | 
    (df_child_scored['pct_change_mean'] < -35.0) | 
    (df_child_scored['pct_change_med'] < -35.0) |
    (df_child_scored['pct_change_mean'] > 30.0) |
    (df_child_scored['pct_change_med'] > 30.0)
]

for _, c_row in masked_candidates.iterrows():
    t_state = c_row['state']
    t_period = c_row['period']
    
    p_match = df_state[(df_state['state'] == t_state) & (df_state['period'] == t_period)]
    p_z = p_match['z_score'].values[0] if not p_match.empty else 0.0
    p_actual = p_match['total_sales'].values[0] if not p_match.empty else 0.0
    p_base = p_match['median'].values[0] if not p_match.empty else 0.0
    
    already_logged = any(
        d['parent_anomaly']['state'] == t_state and 
        d['parent_anomaly']['period'] == t_period and 
        d['isolated_driver']['city'] == c_row['city'] and 
        d['isolated_driver']['sub_category'] == c_row['sub_category'] 
        for d in isolated_diagnostics
    )
    
    if not already_logged:
        isolated_diagnostics.append({
            "detection_path": "Bottom-Up (Aggregation-Masked Anomaly)",
            "rank": 1,
            "parent_anomaly": {
                "state": t_state,
                "period": t_period,
                "observed_sales": float(p_actual),
                "expected_baseline": round(float(p_base), 2),
                "delta_sales": round(float(p_actual - p_base), 2),
                "z_score": round(float(p_z), 2)
            },
            "isolated_driver": {
                "city": c_row['city'],
                "category": c_row['category'],
                "sub_category": c_row['sub_category'],
                "child_actual_sales": round(float(c_row['total_sales']), 2),
                "child_expected_sales": round(float(c_row['child_baseline']), 2),
                "contribution_percentage": f"{round(abs(c_row['pct_change_mean']), 1)}% localized shift"
            }
        })

with open("data/isolated_anomalies.json", "w") as f:
    json.dump(isolated_diagnostics, f, indent=2)

print(f"Extraction complete: Saved {len(isolated_diagnostics)} candidate anomaly explanations.")
con.close()
