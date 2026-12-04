"""Control experiment: measure the paired protocol's bias with no useful index.

Runs three configurations through the same paired baseline/indexed protocol
used by the strategy, scale and selectivity experiments:

- empty_control: savepoint and rollback only; no index is created.
- placebo_index: a B-tree on a column the workload never filters, joins,
  sorts or groups on. It is checked to be unused in the diagnostic plans.
- advisor_selected: the previously selected index, measured in the same
  session as the controls for direct comparison.

If the protocol is unbiased, both controls should measure close to 0%.
"""

import hashlib
import json
import platform
import random
import statistics
from datetime import datetime, timezone

from backend.db import PROJECT_ROOT, get_connection
from backend.index_advisor import generate_candidates
from backend.metadata_analyzer import get_metadata
from backend.recommendations import load_latest_recommendations
from backend.workload_analyzer import analyze_workload
from experiments.compare_indexes import index_layout
from experiments.compare_strategies import (
    REPEATS, SEED, WARMUPS, evaluate_configuration, identity, query_signature,
)

TRIALS = 5
PLACEBO = ("benchmark", "orders", "total_amount")


def placebo_index(workload, metadata):
    """Build the placebo candidate and confirm the workload cannot use it."""
    schema, table_name, column = PLACEBO
    tables = {t["table_name"]: t for t in metadata["tables"]}
    if metadata["schema"] != schema or table_name not in tables:
        raise RuntimeError("The placebo table is missing from the metadata.")
    table = tables[table_name]
    if column not in {c["column_name"] for c in table["columns"]}:
        raise RuntimeError("The placebo column is missing from the metadata.")
    if any(index["key_columns"] and index["key_columns"][0] == column
           for index in table["indexes"]):
        raise RuntimeError("An existing index already leads with the placebo column.")
    for query in workload["queries"]:
        for role, refs in query["features"].items():
            if any((r["table"], r["column"]) == (table_name, column) for r in refs):
                raise RuntimeError(
                    f"{query['id']} uses the placebo column in {role}; choose another column."
                )
    key = json.dumps([schema, table_name, column], separators=(",", ":"))
    name = "imx_placebo_" + hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]
    return {"index_name": name, "schema": schema, "table": table_name, "columns": [column]}


def summarize_controls(results, configurations):
    summaries = []
    for name, candidates in configurations.items():
        trials = sorted((r for r in results if r["configuration"] == name),
                        key=lambda r: r["trial"])
        if len(trials) != TRIALS:
            raise RuntimeError(f"Incomplete trials for {name}.")
        baseline = [t["baseline"]["weighted_mean_of_medians_ms"] for t in trials]
        indexed = [t["indexed"]["weighted_mean_of_medians_ms"] for t in trials]
        gains = [t["improvement_pct"] for t in trials]

        per_query = {}
        for trial in trials:
            before = {q["id"]: q for q in trial["baseline"]["queries"]}
            for query in trial["indexed"]["queries"]:
                base_ms = before[query["id"]]["median_ms"]
                per_query.setdefault(query["id"], []).append(
                    100 * (base_ms - query["median_ms"]) / base_ms
                )

        used = {
            candidate["index_name"]: sorted({
                query_id
                for trial in trials
                for query_id in trial["queries_using_added_indexes"][candidate["index_name"]]
            })
            for candidate in candidates
        }
        summaries.append({
            "configuration": name,
            "added_index_count": len(candidates),
            "baseline_ms_by_trial": baseline,
            "indexed_ms_by_trial": indexed,
            "improvement_pct_by_trial": gains,
            "median_baseline_ms": statistics.median(baseline),
            "median_indexed_ms": statistics.median(indexed),
            "median_paired_improvement_pct": statistics.median(gains),
            "min_paired_improvement_pct": min(gains),
            "max_paired_improvement_pct": max(gains),
            "trials_with_positive_gain": sum(gain > 0 for gain in gains),
            "median_paired_improvement_pct_by_query": {
                query_id: statistics.median(values)
                for query_id, values in sorted(per_query.items())
            },
            "diagnostic_queries_using_added_indexes": used,
            "added_index_bytes_by_trial": [t["total_added_index_bytes"] for t in trials],
        })
    return summaries


def main():
    results_dir = PROJECT_ROOT / "results"
    metadata = get_metadata()
    entries = json.loads((PROJECT_ROOT / "data" / "workload.json").read_text(encoding="utf-8"))
    workload = analyze_workload(entries, metadata)
    recommendations = load_latest_recommendations(results_dir)
    selected = recommendations["selected_index"]
    if selected is None:
        raise RuntimeError("No selected read candidate is available.")

    advisor = next((c for c in generate_candidates(workload, metadata)
                    if identity(c) == identity(selected)), None)
    if advisor is None:
        raise RuntimeError("The previous recommendation is no longer a new candidate.")
    original = json.loads((results_dir / recommendations["source_report"]).read_text(encoding="utf-8"))
    selected_run = next(r for r in original["results"]
                        if identity(r["candidate"]) == identity(selected))
    if query_signature(workload["queries"]) != query_signature(selected_run["baseline"]["queries"]):
        raise RuntimeError("The workload changed since index selection. "
                           "Run experiments.compare_indexes again first.")

    placebo = placebo_index(workload, metadata)
    configurations = {
        "empty_control": [],
        "placebo_index": [placebo],
        "advisor_selected": [advisor],
    }

    now = datetime.now(timezone.utc)
    stamp = now.strftime("%Y%m%dT%H%M%S%fZ")
    output = results_dir / f"control_comparison_{stamp}.json"
    report = {
        "experiment": "measurement_control_comparison",
        "recorded_at_utc": now.isoformat(),
        "source_read_report": recommendations["source_report"],
        "selection_dataset_estimated_rows": recommendations["dataset_estimated_rows"],
        "status": "incomplete", "cleanup_verified": False,
        "client": {"python": platform.python_version(), "os": platform.platform()},
        "metadata_before": metadata,
        "configurations": configurations,
        "protocol": {
            "purpose": "Estimate the paired protocol's bias when no useful index is added",
            "paired_trials_per_configuration": TRIALS,
            "warmup_rounds_per_phase": WARMUPS,
            "measured_rounds_per_phase": REPEATS,
            "shuffle_seed": SEED,
            "empty_control": "Savepoint and rollback with no index created",
            "placebo_index": "B-tree on orders(total_amount); not in any WHERE, JOIN, "
                             "ORDER BY or GROUP BY; usage checked in diagnostic plans",
            "advisor_selected": "Previously selected index, measured in the same session",
            "measurement": "Frequency-weighted mean of per-query client execute + fetchall medians",
            "phase_order": "Baseline first in odd trials; indexed first in even trials",
            "configuration_order": "Shuffled within each trial",
            "summary": "Median across trials; improvement is the median of paired percentages",
            "cache_policy": "Warmups; no forced cache clearing",
            "isolation": "One REPEATABLE READ transaction for all measured configurations",
            "cleanup": "Savepoint rollback per configuration and full rollback at the end",
        },
        "results": [],
    }

    def save():
        temporary = output.with_suffix(".tmp")
        temporary.write_text(json.dumps(report, indent=2), encoding="utf-8")
        temporary.replace(output)

    save()
    print(f"Results file: {output}", flush=True)
    for name, indexes in configurations.items():
        labels = [f"{c['table']}({', '.join(c['columns'])})" for c in indexes] or ["no index"]
        print(f"{name}: {' + '.join(labels)}", flush=True)

    try:
        rng = random.Random(SEED)
        with get_connection() as conn:
            try:
                with conn.cursor() as cur:
                    cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ WRITE")
                    cur.execute("SELECT pg_try_advisory_xact_lock(510, 1)")
                    if not cur.fetchone()[0]:
                        raise RuntimeError("Another IndexMaxxer experiment is running.")
                for trial in range(1, TRIALS + 1):
                    order = list(configurations)
                    rng.shuffle(order)
                    for name in order:
                        print(f"\nTrial {trial}/{TRIALS}: {name}", flush=True)
                        result = evaluate_configuration(
                            conn, workload, configurations[name], trial % 2 == 1, SEED + trial,
                        )
                        result.update({"trial": trial, "configuration": name})
                        report["results"].append(result)
                        save()
                        before = result["baseline"]["weighted_mean_of_medians_ms"]
                        after = result["indexed"]["weighted_mean_of_medians_ms"]
                        print(f"Baseline={before:.3f} ms | Indexed={after:.3f} ms | "
                              f"Gain={result['improvement_pct']:+.1f}%", flush=True)
            finally:
                conn.rollback()

        report["metadata_after"] = get_metadata()
        report["cleanup_verified"] = index_layout(metadata) == index_layout(report["metadata_after"])
        if not report["cleanup_verified"]:
            raise RuntimeError("The original index layout was not restored; inspect the report.")
        report["summary"] = summarize_controls(report["results"], configurations)
        placebo_use = next(s for s in report["summary"] if s["configuration"] == "placebo_index")
        report["placebo_unused_in_all_plans"] = not placebo_use[
            "diagnostic_queries_using_added_indexes"][placebo["index_name"]]
        report["status"] = "complete"
        save()
    except BaseException as exc:
        report["status"] = "failed"
        report["error"] = f"{type(exc).__name__}: {exc}"
        try:
            report["metadata_after"] = get_metadata()
            report["cleanup_verified"] = index_layout(metadata) == index_layout(report["metadata_after"])
        except Exception as cleanup_error:
            report["cleanup_check_error"] = str(cleanup_error)
        save()
        raise

    print(f"\nSummary: medians across {TRIALS} paired trials")
    for result in report["summary"]:
        print(f"{result['configuration']}: "
              f"baseline={result['median_baseline_ms']:.3f} ms | "
              f"indexed={result['median_indexed_ms']:.3f} ms | "
              f"paired gain={result['median_paired_improvement_pct']:+.1f}% "
              f"(range {result['min_paired_improvement_pct']:+.1f} to "
              f"{result['max_paired_improvement_pct']:+.1f}%, "
              f"{result['trials_with_positive_gain']}/{TRIALS} trials positive)")
    if not report["placebo_unused_in_all_plans"]:
        print("WARNING: the placebo index appeared in a diagnostic plan; it is not a clean control.")
    print("Controls near 0% support the protocol; consistent control gains indicate measurement bias.")
    print("Completed. Original index layout restored.")
    print(f"Saved to: {output}")


if __name__ == "__main__":
    main()
