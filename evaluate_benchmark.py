import json
import pandas as pd

with open("data/ground_truth.json", "r") as f:
    ground_truth = json.load(f)

with open("data/isolated_anomalies.json", "r") as f:
    detected_anomalies = json.load(f)

total_cases = len(ground_truth)

baseline_hits = 0
top1_hits = 0
top5_hits = 0
macro_captured = 0
masked_captured = 0

results_breakdown = []

for gt in ground_truth:
    t_state = gt['injected_dimension']['State']
    t_city = gt['injected_dimension']['City']
    t_subcat = gt['injected_dimension']['SubCategory']
    t_period = gt['period']
    a_type = gt['type']
    
    matches = [
        item for item in detected_anomalies 
        if item['parent_anomaly']['state'].lower() == t_state.lower()
        and item['parent_anomaly']['period'] == t_period
        and item['isolated_driver']['city'].lower() == t_city.lower()
        and item['isolated_driver']['sub_category'].lower() == t_subcat.lower()
    ]
    
    hit_top1 = any(m.get('rank', 1) == 1 for m in matches)
    hit_top5 = len(matches) > 0
    
    if hit_top1:
        top1_hits += 1
    if hit_top5:
        top5_hits += 1
        path = matches[0]['detection_path']
        if "Top-Down" in path:
            macro_captured += 1
        else:
            masked_captured += 1
    else:
        path = "Missed"

    baseline_hit = hit_top5 and ("Top-Down" in matches[0]['detection_path'])
    if baseline_hit:
        baseline_hits += 1

    results_breakdown.append({
        "ID": gt['anomaly_id'],
        "Type": a_type,
        "Target": f"{t_city}, {t_state}",
        "SubCat": t_subcat,
        "Period": t_period,
        "Baseline": "FOUND" if baseline_hit else "MISSED",
        "Top1": "FOUND" if hit_top1 else "MISSED",
        "Top5": "FOUND" if hit_top5 else "MISSED",
        "Path": path
    })

df_res = pd.DataFrame(results_breakdown)

b_acc = (baseline_hits / total_cases) * 100
t1_acc = (top1_hits / total_cases) * 100
t5_acc = (top5_hits / total_cases) * 100

print("\n================ BENCHMARK COMPARISON TABLE ================")
print(f"Total Ground-Truth Test Cases:                  {total_cases}")
print(f"Baseline (Flat Macro-Only Detection) Accuracy: {b_acc:.1f}% ({baseline_hits}/{total_cases})")
print(f"Proposed Multilevel (Top-1 Driver Accuracy):    {t1_acc:.1f}% ({top1_hits}/{total_cases})")
print(f"Proposed Multilevel (Top-5 Driver Accuracy):    {t5_acc:.1f}% ({top5_hits}/{total_cases})")
print(f"  └── Macro Anomalies Captured:                 {macro_captured}")
print(f"  └── Masked Anomalies Captured:                {masked_captured}")
print("============================================================")
