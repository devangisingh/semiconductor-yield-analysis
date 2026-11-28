"""Runs the full analysis: database -> yield -> sensor screening -> SPC and window -> Excel -> notebook."""

import subprocess
import sys

STEPS = [
    "src/01_build_database.py",
    "src/02_yield_analysis.py",
    "src/03_sensor_screening.py",
    "src/04_spc_and_business_case.py",
    "src/05_excel_report.py",
]
for s in STEPS:
    print(f"\n=== {s} ===")
    subprocess.run([sys.executable, s], check=True)

print("\n=== notebook ===")
subprocess.run(["jupyter", "nbconvert", "--to", "notebook", "--execute", "--inplace",
                "SECOM_yield_investigation.ipynb"], check=True, cwd="notebooks")
print("\nDone. See reports/, figures/ and notebooks/.")
