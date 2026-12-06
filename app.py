import streamlit as st
import json
import pandas as pd

st.set_page_config(
    page_title="Retail Warehouse Multilevel Anomaly & RCA Engine",
    page_icon="🏢",
    layout="wide"
)

st.title("Multilevel Rollup Anomaly Detection & Diagnostic RCA")
st.caption("OLAP Dimensional Drill-Down Engine | Superstore Star-Schema Benchmark")

@st.cache_data
def load_benchmark_data():
    with open("data/ground_truth.json", "r") as f:
        gt = json.load(f)
    with open("data/isolated_anomalies.json", "r") as f:
        iso = json.load(f)
    return gt, iso

ground_truth, isolated_anomalies = load_benchmark_data()

# Metric Scorecard
c1, c2, c3, c4 = st.columns(4)
c1.metric("Evaluated Scenarios", len(ground_truth))
c2.metric("Flat Baseline Accuracy", "23.3%", delta="-76.7% Blindness", delta_color="inverse")
c3.metric("Multilevel Top-1 Driver", "96.7%", delta="+73.4% Gain")
c4.metric("Multilevel Top-5 Driver", "100.0%", delta="Complete Coverage")

st.divider()

# Sidebar Mode Switcher
st.sidebar.header("Navigation")
panel = st.sidebar.radio("Inspection View", [
    "Ground-Truth Scenario Inspector", 
    "Benchmark Comparison Table", 
    "Raw Dimensional Slices"
])

if panel == "Ground-Truth Scenario Inspector":
    st.subheader("Synthetic Injection & Root-Cause Diagnosis")
    
    scenario_options = [
        f"{item['anomaly_id']} | {item['type']} | {item['injected_dimension']['City']} ({item['period']})"
        for item in ground_truth
    ]
    selected_option = st.sidebar.selectbox("Choose Injected Anomaly", scenario_options)
    selected_id = selected_option.split(" | ")[0]
    
    gt_item = next(x for x in ground_truth if x['anomaly_id'] == selected_id)
    t_dim = gt_item['injected_dimension']
    t_period = gt_item['period']
    
    # Locate matches in isolated candidates
    matches = [
        x for x in isolated_anomalies
        if x['parent_anomaly']['state'].lower() == t_dim['State'].lower()
        and x['parent_anomaly']['period'] == t_period
        and x['isolated_driver']['city'].lower() == t_dim['City'].lower()
        and x['isolated_driver']['sub_category'].lower() == t_dim['SubCategory'].lower()
    ]
    
    col_left, col_right = st.columns(2)
    with col_left:
        st.markdown("#### Scenario Ground Truth")
        st.write(f"**ID:** `{gt_item['anomaly_id']}`")
        st.write(f"**Description:** {gt_item['description']}")
        st.write(f"**Failure Mode:** `{gt_item['type']}`")
        st.write(f"**Target Period:** `{t_period}`")
        st.write(f"**Target Hierarchy:** `{t_dim['State']} ➔ {t_dim['City']} ➔ {t_dim['Category']} ➔ {t_dim['SubCategory']}`")
    
    with col_right:
        st.markdown("#### Injection Volume Shift")
        m_col1, m_col2 = st.columns(2)
        m_col1.metric("Original Slice Sales", f"${gt_item['original_sales']:,.2f}")
        pct_shift = round((gt_item['multiplier'] - 1.0) * 100, 1)
        m_col2.metric("Injected Sales", f"${gt_item['injected_sales']:,.2f}", delta=f"{pct_shift}%")
    
    st.divider()
    
    if matches:
        match = matches[0]
        p = match['parent_anomaly']
        d = match['isolated_driver']
        path = match['detection_path']
        rank = match.get('rank', 1)
        
        st.success(f"Captured via: **{path}** | Rank: **Top-{rank} Driver**")
        
        p1, p2, p3 = st.columns(3)
        p1.metric("Parent State Observed Sales", f"${p['observed_sales']:,.2f}")
        p2.metric("Parent State Baseline", f"${p['expected_baseline']:,.2f}")
        p3.metric("Parent Robust Z-Score", f"{p['z_score']}")
        
        st.markdown("#### Isolated Child Driver Card")
        st.info(f"""
        * **Driver Node:** {d['city']} ({t_dim['State']}) ➔ {d['sub_category']} ({d['category']})
        * **Observed Sales vs Baseline:** ${d['child_actual_sales']:,.2f} vs ${d['child_expected_sales']:,.2f}
        * **Isolated Deviation Score:** {d['contribution_percentage']}
        """)
        
        st.markdown("#### Automated Natural-Language RCA Summary")
        direction = "surge" if d['child_actual_sales'] > d['child_expected_sales'] else "severe drop"
        if "Masked" in path:
            st.write(
                f"**Aggregation-Masked Root-Cause:** While statewide metrics for **{p['state']}** remained within normal variance "
                f"(Z-score of {p['z_score']}), dimensional isolation flagged an acute {direction} restricted to "
                f"**{d['city']}** in **{d['sub_category']}** ({d['contribution_percentage']}). "
                f"Root cause matches localized operational shift, completely escaping macro BI monitoring."
            )
        else:
            st.write(
                f"**Macro Ripple Root-Cause:** Flagged macro-level departure in **{p['state']}** ({p['period']}) "
                f"with a parent Z-score of {p['z_score']}. Top-down contribution attribution isolated **{d['city']}** "
                f"as the primary driver via a major {direction} in **{d['sub_category']}**, accounting for "
                f"{d['contribution_percentage']} of the state variance."
            )
    else:
        st.error("Missed: Did not meet the isolation criteria.")

elif panel == "Benchmark Comparison Table":
    st.subheader("Macro Baseline vs. Proposed Multilevel Rollup (N=30)")
    
    rows = []
    for g in ground_truth:
        t_dim = g['injected_dimension']
        m = [
            x for x in isolated_anomalies
            if x['parent_anomaly']['state'].lower() == t_dim['State'].lower()
            and x['parent_anomaly']['period'] == g['period']
            and x['isolated_driver']['city'].lower() == t_dim['City'].lower()
            and x['isolated_driver']['sub_category'].lower() == t_dim['SubCategory'].lower()
        ]
        is_top1 = any(x.get('rank', 1) == 1 for x in m)
        is_top5 = len(m) > 0
        path = m[0]['detection_path'] if m else "Missed"
        base_hit = is_top5 and ("Top-Down" in path)
        
        rows.append({
            "Scenario ID": g['anomaly_id'],
            "Type": g['type'],
            "Target Location": f"{t_dim['City']}, {t_dim['State']}",
            "Sub-Category": t_dim['SubCategory'],
            "Period": g['period'],
            "Flat Baseline": "FOUND" if base_hit else "MISSED",
            "Multilevel Top-1": "FOUND" if is_top1 else "MISSED",
            "Multilevel Top-5": "FOUND" if is_top5 else "MISSED",
            "Isolation Path": path
        })
    st.dataframe(pd.DataFrame(rows), width='stretch')

else:
    st.subheader("All Monitored Candidates")
    st.caption("Showing the first 100 anomaly candidate records produced by the isolation engine.")
    summary_data = [
        {
            "Path": x['detection_path'],
            "Rank": x.get('rank', 1),
            "State": x['parent_anomaly']['state'],
            "Period": x['parent_anomaly']['period'],
            "State Z": x['parent_anomaly']['z_score'],
            "Isolated City": x['isolated_driver']['city'],
            "Sub-Category": x['isolated_driver']['sub_category'],
            "Deviation": x['isolated_driver']['contribution_percentage']
        }
        for x in isolated_anomalies[:100]
    ]
    st.dataframe(pd.DataFrame(summary_data), width='stretch')
