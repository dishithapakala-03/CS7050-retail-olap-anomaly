import json
from evaluate_benchmark import df_res

with open('data/ground_truth.json') as f:
    gt_map = {item['anomaly_id']: item for item in json.load(f)}

missed_df = df_res[df_res['Top5'] == 'MISSED']
print('=== REMAINING 2 MISSED CASES ===')
for _, row in missed_df.iterrows():
    case = gt_map[row['ID']]
    dim = case['injected_dimension']
    print(f"{row['ID']} | {case['type']} | {dim['City']}, {dim['State']} | {dim['SubCategory']} | Period: {case['period']} | Injected: {case['injected_sales']} (Orig: {case['original_sales']})")
