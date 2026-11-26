"""Compare HypoPG planner estimates to actual individual-index benchmarks.

Run only trusted SELECT workloads against a test database.
Hypothetical costs are dimensionless optimizer estimates, not milliseconds.
"""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter_ns

from psycopg2 import sql
from psycopg2.extensions import TRANSACTION_STATUS_INERROR

from backend.db import PROJECT_ROOT, get_connection
from backend.metadata_analyzer import get_metadata
from backend.workload_analyzer import analyze_workload
from backend.index_advisor import generate_candidates
from backend.candidate_evaluation import evaluate_candidate
from experiments.compare_indexes import index_layout


def index_sql(conn, candidate):
    return sql.SQL("CREATE INDEX ON {} USING btree ({})").format(
        sql.Identifier(candidate["schema"], candidate["table"]),
        sql.SQL(", ").join(sql.Identifier(x) for x in candidate["columns"]),
    ).as_string(conn)


def walk(node):
    yield node
    for child in node.get("Plans", []):
        yield from walk(child)


def plans(cur, workload):
    rows = []
    for query in workload["queries"]:
        cur.execute("EXPLAIN (FORMAT JSON) " + query["sql"])
        plan = cur.fetchone()[0][0]["Plan"]
        rows.append(dict(id=query["id"], frequency=query["frequency"],
                         total_cost=plan["Total Cost"], plan=plan))
    return rows


def weighted_cost(rows):
    return (sum(r["frequency"] * r["total_cost"] for r in rows)
            / sum(r["frequency"] for r in rows))


def predict(workload, candidates):
    estimates = []
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SET LOCAL statement_timeout = '60s'")
            cur.execute("SELECT extversion FROM pg_extension WHERE extname = 'hypopg'")
            version = cur.fetchone()
            if not version:
                raise RuntimeError("Install and enable the HypoPG extension in your test database first.")
            cur.execute("SELECT hypopg_reset()")
            baseline = plans(cur, workload)
            baseline_cost = weighted_cost(baseline)
            if baseline_cost <= 0:
                raise RuntimeError("Baseline planner cost is not positive.")
            for candidate in candidates:
                started = perf_counter_ns()
                try:
                    cur.execute("SELECT indexrelid, indexname FROM hypopg_create_index(%s)",
                                (index_sql(conn, candidate),))
                    oid, name = cur.fetchone()
                    hypothetical = plans(cur, workload)
                    improvement = 100 * (baseline_cost - weighted_cost(hypothetical)) / baseline_cost
                    used = [r["id"] for r in hypothetical
                            if any(n.get("Index Name") == name for n in walk(r["plan"]))]
                    estimates.append(dict(candidate=candidate, hypothetical_name=name,
                                          hypothetical_oid=oid,
                                          baseline_cost=baseline_cost,
                                          hypothetical_cost=weighted_cost(hypothetical),
                                          estimated_cost_reduction_pct=improvement,
                                          queries_using_hypothetical_index=used,
                                          hypothetical_plans=hypothetical,
                                          screening_ms=(perf_counter_ns()-started)/1e6))
                finally:
                    # A failed statement can abort the transaction. The session
                    # closes on error, which also discards hypothetical indexes.
                    if conn.get_transaction_status() != TRANSACTION_STATUS_INERROR:
                        cur.execute("SELECT hypopg_reset()")
            cur.execute("SELECT count(*) FROM hypopg_list_indexes")
            if cur.fetchone()[0]:
                raise RuntimeError("Hypothetical index reset failed.")
    return version[0], baseline, sorted(
        estimates, key=lambda r: (-r["estimated_cost_reduction_pct"],
                                  r["candidate"]["index_name"]))


def run_analysis(entries, schema, actual_limit, label, source, output_prefix="hypopg_comparison"):
    metadata = get_metadata(schema=schema)
    workload = analyze_workload(entries, metadata)
    candidates = generate_candidates(workload, metadata)
    if not candidates:
        raise RuntimeError("No index candidates generated.")
    now = datetime.now(timezone.utc)
    path = PROJECT_ROOT / "results" / f"{output_prefix}_{now.strftime('%Y%m%dT%H%M%S%fZ')}.json"
    path.parent.mkdir(exist_ok=True)
    report = dict(status="incomplete", recorded_at_utc=now.isoformat(),
                  workload_label=label, source=source, schema=schema, metadata_before=metadata,
                  workload=workload, candidate_count=len(candidates),
                  estimated_metric="frequency-weighted mean of EXPLAIN root Total Cost; not milliseconds",
                  actual_metric="frequency-weighted mean of median client execute + fetchall time (ms)",
                  actual_limit=actual_limit,
                  results=[])
    def save():
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
        temp.replace(path)
    save()
    version, baseline, estimates = predict(workload, candidates)
    report.update(hypopg_version=version, baseline_estimated_plans=baseline, results=estimates)
    save()
    print(f"Workload: {label} | {len(workload['queries'])} queries | {len(candidates)} candidates", flush=True)
    print("HypoPG ranking (estimated optimizer cost, NOT actual latency):", flush=True)
    for rank, row in enumerate(estimates, 1):
        row["estimated_rank"] = rank
        print(f"{rank}. {row['candidate']['table']}({', '.join(row['candidate']['columns'])}) "
              f"| estimated cost reduction {row['estimated_cost_reduction_pct']:+.1f}% "
              f"| hypothetical use: {len(row['queries_using_hypothetical_index'])} queries", flush=True)
    shortlist = estimates if actual_limit is None else estimates[:actual_limit]
    for row in shortlist:
        row["actual"] = evaluate_candidate(workload, row["candidate"])
        actual = row["actual"]
        row["actual_read_eligible"] = bool(
            actual["row_counts_match"] and actual["explain_queries_using_index"]
            and actual["improvement_pct"] >= 5
        )
        print(f"Actual {row['candidate']['table']}({', '.join(row['candidate']['columns'])}) "
              f"| latency reduction {actual['improvement_pct']:+.1f}% | "
              f"physical index used in {len(actual['explain_queries_using_index'])} queries", flush=True)
        save()
    ranked = sorted(shortlist, key=lambda r: (
        not r["actual_read_eligible"], -r["actual"]["improvement_pct"],
        r["actual"]["index_size_bytes"], r["candidate"]["index_name"]))
    if ranked:
        report["best_measured_eligible"] = (ranked[0]["candidate"]
                                             if ranked[0]["actual_read_eligible"] else None)
        report["actual_candidates_tested"] = len(ranked)
        report["actual_scope"] = ("all candidates" if len(ranked) == len(estimates)
                                    else "top estimated shortlist only")
    report["metadata_after"] = get_metadata(schema=schema)
    report["cleanup_verified"] = index_layout(metadata) == index_layout(report["metadata_after"])
    if not report["cleanup_verified"]:
        save()
        raise RuntimeError("Physical index layout changed unexpectedly.")
    report["status"] = "complete"
    save()
    print(f"Saved to: {path}", flush=True)
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workload", type=Path, default=PROJECT_ROOT / "data" / "workload.json")
    parser.add_argument("--schema", default="benchmark")
    parser.add_argument("--actual-limit", type=int, default=None,
                        help="Physically benchmark the top N estimated candidates; default all.")
    args = parser.parse_args()
    if args.actual_limit is not None and args.actual_limit < 1:
        parser.error("--actual-limit must be positive.")
    entries = json.loads(args.workload.read_text(encoding="utf-8"))
    run_analysis(entries, args.schema, args.actual_limit, args.workload.stem,
                 {"workload_file": str(args.workload),
                  "frequency_note": "weights supplied by the workload author"})


if __name__ == "__main__":
    main()
