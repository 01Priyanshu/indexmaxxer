import csv
import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
OUTPUT = RESULTS / "final_exports"
OUTPUT.mkdir(exist_ok=True)

def load(name):
    report = json.loads((RESULTS / name).read_text(encoding="utf-8"))
    if report.get("status") != "complete" or not report.get("cleanup_verified"):
        raise RuntimeError(f"Report is incomplete: {name}")
    return report

def write_csv(name, rows):
    with (OUTPUT / name).open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

joins = load("join_comparison_20261125T192449300779Z.json")

join_rows = [
    {
        "query": r["query"],
        "rows": r["rows"],
        "baseline_ms": r["baseline_ms"],
        "indexed_ms": r["indexed_ms"],
        "paired_gain_pct": r["paired_gain_pct"],
        "candidate_used_trials": r["candidate_used_trials"],
    }
    for r in joins["summary"]
]

write_csv("09_join_comparison.csv", join_rows)

sources = [
    ("Original workload", "hypopg_comparison_20261126T165134378494Z.json"),
    ("Retail workload", "retail_hypopg_comparison_20261126T165223339632Z.json"),
]

fig, axes = plt.subplots(2, 1, figsize=(7, 9), sharex=True)

all_rows = []

for ax, (title, filename) in zip(axes, sources):
    report = load(filename)
    rows = []

    for r in report["results"]:
        if "actual" not in r:
            continue

        rows.append({
            "workload": title,
            "candidate": ", ".join(r["candidate"]["columns"]),
            "estimated_cost_reduction_pct": r["estimated_cost_reduction_pct"],
            "measured_read_reduction_pct": r["actual"]["improvement_pct"],
            "source_report": filename,
        })

    all_rows.extend(rows)

    labels = [r["candidate"] for r in rows]
    estimated = [r["estimated_cost_reduction_pct"] for r in rows]
    measured = [r["measured_read_reduction_pct"] for r in rows]

    y = np.arange(len(rows))

    ax.barh(y - 0.18, estimated, 0.34,
            label="Estimated cost", color="#52758c", hatch="//")

    ax.barh(y + 0.18, measured, 0.34,
            label="Measured read time", color="#07867f")

    ax.set_yticks(y, labels)
    ax.invert_yaxis()
    ax.set_title(title)
    ax.grid(axis="x", alpha=0.2)
    ax.legend()

axes[-1].set_xlabel("Reduction (%)")

fig.tight_layout()
fig.savefig(OUTPUT / "10_hypopg_retail.png", dpi=300)
fig.savefig(OUTPUT / "10_hypopg_retail.svg")
plt.close(fig)

write_csv("10_hypopg_retail.csv", all_rows)

print("Successfully exported join and HypoPG/retail results.")
print(f"Output: {OUTPUT}")
