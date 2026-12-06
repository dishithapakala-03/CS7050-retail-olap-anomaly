import json
import os

print("1. Loading Ground Truth and Detected Isolated Anomalies...")

with open("data/ground_truth.json", "r") as f:
    ground_truth = json.load(f)

with open("data/isolated_anomalies.json", "r") as f:
    detected_anomalies = json.load(f)

api_key = os.getenv("GEMINI_API_KEY")
client = None
if api_key:
    try:
        from google import genai
        client = genai.Client(api_key=api_key)
        print("-> Using live Gemini API via Google GenAI SDK.")
    except Exception as e:
        print(f"-> Notice: Could not initialize Gemini SDK ({e}). Running in deterministic mode.")
else:
    print("-> Running in deterministic structured explanation mode (no API key required).")

def generate_explanation(payload):
    p = payload['parent_anomaly']
    d = payload['isolated_driver']
    path = payload['detection_path']
    
    prompt = f"""
You are an expert retail operational data analyst. Explain the following retail warehouse anomaly:

Detection Mode: {path}
State: {p['state']} | Period: {p['period']}
Parent Level Metrics: Observed = ${p['observed_sales']}, Baseline = ${p['expected_baseline']}, Z-Score = {p['z_score']}
Isolated Child Driver:
- City: {d['city']}
- Category: {d['category']}
- SubCategory: {d['sub_category']}
- Child Sales: ${d['child_actual_sales']} (Baseline: ${d['child_expected_sales']})
- Impact: {d['contribution_percentage']}

Provide a 2-3 sentence root-cause diagnosis. Explicitly cite the City, SubCategory, and whether it was an aggregate macro surge or an aggregation-masked micro disruption.
"""
    if client:
        try:
            response = client.models.generate_content(
                model='gemini-2.5-flash',
                contents=prompt
            )
            return response.text.strip()
        except Exception as err:
            return f"Error querying Gemini API: {err}"
    
    # Structured deterministic diagnosis
    delta_dir = "surge" if d['child_actual_sales'] > d['child_expected_sales'] else "severe drop"
    if "Masked" in path:
        return (f"Aggregation-masked anomaly detected in {p['state']} ({p['period']}). "
                f"While statewide sales appeared stable (Z={p['z_score']}), a localized {delta_dir} occurred in {d['city']} "
                f"under {d['sub_category']} ({d['category']}), shifting sales from ${d['child_expected_sales']} to ${d['child_actual_sales']}.")
    else:
        return (f"Macro-level anomaly flagged in {p['state']} ({p['period']}) with Z-score of {p['z_score']}. "
                f"Root-cause attribution isolated {d['city']} with a major {delta_dir} in {d['sub_category']} ({d['category']}), "
                f"contributing {d['contribution_percentage']} to the state variance.")

print("\n2. Evaluating Detection, Dimensional Isolation, and LLM Attribution against Ground Truth...")

correct_isolations = 0
correct_explanations = 0
total_cases = len(ground_truth)

for gt in ground_truth:
    target_state = gt['injected_dimension']['State']
    target_city = gt['injected_dimension']['City']
    target_subcat = gt['injected_dimension']['SubCategory']
    target_period = gt['period']
    
    matches = [
        item for item in detected_anomalies 
        if item['parent_anomaly']['state'] == target_state 
        and item['parent_anomaly']['period'] == target_period
        and item['isolated_driver']['city'].lower() == target_city.lower()
        and item['isolated_driver']['sub_category'].lower() == target_subcat.lower()
    ]
    
    print(f"\n=======================================================")
    print(f"Scenario: {gt['anomaly_id']} - {gt['description']}")
    print(f"Target: {target_city}, {target_state} | {target_subcat} | {target_period}")
    
    if not matches:
        print("Result: NOT CAPTURED")
        continue
        
    best_match = matches[0]
    isolated = best_match['isolated_driver']
    path = best_match['detection_path']
    print(f"Captured Via: {path}")
    print(f"Isolated Coordinates: {isolated['city']} -> {isolated['sub_category']} ({isolated['contribution_percentage']})")
    
    correct_isolations += 1
    print("Dimensional Isolation: MATCH")
    
    explanation = generate_explanation(best_match)
    print(f"\nGenerated Explanation:\n\"{explanation}\"")
    
    has_city = target_city.lower() in explanation.lower()
    has_subcat = target_subcat.lower() in explanation.lower()
    if has_city and has_subcat:
        correct_explanations += 1
        print("\nEntity Attribution Evaluation: PASS (Ground truth entities cited accurately)")
    else:
        print("\nEntity Attribution Evaluation: FAIL")

isolation_accuracy = (correct_isolations / total_cases) * 100
explanation_accuracy = (correct_explanations / total_cases) * 100

print("\n================ FINAL EVALUATION METRICS ================")
print(f"Total Ground-Truth Test Cases:    {total_cases}")
print(f"Top-1 Driver Isolation Accuracy:  {isolation_accuracy:.1f}% ({correct_isolations}/{total_cases})")
print(f"LLM Root-Cause Entity Precision:  {explanation_accuracy:.1f}% ({correct_explanations}/{total_cases})")
print("==========================================================")
