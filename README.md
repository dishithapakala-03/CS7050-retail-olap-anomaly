# Multilevel Rollup Anomaly Detection & Root-Cause Analysis

CS 7050 final project. Detects localized sales anomalies that flat, macro-level monitoring misses, using a DuckDB star schema over the US Superstore dataset, dual-path (Top-Down / Bottom-Up) MAD-based isolation, and optional LLM explanations.

## Results (30 injected ground-truth scenarios)
| Method | Top-1 | Top-5 |
|---|---|---|
| Flat macro baseline | - | 23.3% (7/30) |
| Multilevel (proposed) | 96.7% (29/30) | 100% (30/30) |

## Project structure
```
build_warehouse.py        Build the DuckDB star schema from data/superstore.csv
benchmark_generator.py    Inject 30 ground-truth anomalies -> data/ground_truth.json
detect_and_isolate.py     Run dual-path detection -> data/isolated_anomalies.json
evaluate_benchmark.py     Print accuracy metrics
run_llm_evaluation.py     Generate explanations (Gemini if GEMINI_API_KEY is set)
app.py                    Streamlit dashboard
debug_two.py              Development helper: debugging individual scenarios
inject_anomalies.py       Development helper: standalone anomaly injection
inspect_missed.py         Development helper: inspect scenarios the detector missed
data/                     Input and benchmark data
```

## Setup
```bash
pip install -r requirements.txt
```

## Run (in this order)
```bash
python build_warehouse.py
python benchmark_generator.py
python detect_and_isolate.py
python evaluate_benchmark.py
python run_llm_evaluation.py     # optional
streamlit run app.py
```

The three helper scripts (`debug_two.py`, `inject_anomalies.py`, `inspect_missed.py`) are not needed to run the pipeline. Use them only for debugging and analysis after `build_warehouse.py` has run.

Note: `benchmark_generator.py` and `detect_and_isolate.py` read and write `data/retail_dw.duckdb`, which is created by `build_warehouse.py`. Run the scripts from the project root.

## LLM explanations (optional)
Set your key before running `run_llm_evaluation.py` to use Gemini 2.5 Flash:
```bash
export GEMINI_API_KEY=your_key_here        # macOS/Linux
set GEMINI_API_KEY=your_key_here           # Windows
```
Without a key, the script uses a deterministic template.
