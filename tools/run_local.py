"""Run the attrition notebook with plain Python on the CSV exports in data/gold.
Usage (from the repository root):  python tools/run_local.py"""
from pathlib import Path
code = Path("src/04_attrition_risk_workforce_plan.py").read_text().replace('SOURCE = "lakehouse"', 'SOURCE = "csv"')
exec(compile(code, "04_attrition_risk_workforce_plan.py", "exec"), {"__name__": "__main__"})
