"""Compare INNER and LEFT joins with and without an orders(customer_id) index."""
import json
from datetime import datetime, timezone
from statistics import median
from uuid import uuid4

from psycopg2 import sql

from backend.db import PROJECT_ROOT, get_connection
from experiments.compare_scales import CUSTOMERS, remove_owned_schema, seed_dataset
from experiments.compare_strategies import REPEATS, SEED, TRIALS, WARMUPS, evaluate_configuration

ORDERS = 100_000
EXTRA_CUSTOMERS = 1000


def main():
    schema = "imx_joins_" + uuid4().hex
    customers = sql.Identifier(schema, "customers")
    orders = sql.Identifier(schema, "orders")
    candidate = dict(schema=schema, table="orders", columns=["customer_id"],
                     index_name="imx_join_orders_customer_id")
    trials = []
    queries = []
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT pg_try_advisory_lock(510, 1)")
            if not cur.fetchone()[0]:
                raise RuntimeError("Another IndexMaxxer experiment is running.")
            cur.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        try:
            seed_dataset(conn, schema, ORDERS)
            with conn.cursor() as cur:
                cur.execute(sql.SQL("""
                    INSERT INTO {} (customer_id, customer_name, region)
                    SELECT id, 'Customer ' || id, 'North'
                    FROM generate_series(%s, %s) AS g(id)
                """).format(customers), (CUSTOMERS + 1, CUSTOMERS + EXTRA_CUSTOMERS))
                cur.execute(sql.SQL("ANALYZE {}").format(customers))
            conn.commit()
            # Narrow deliberately straddles the boundary between the original
            # customer IDs and the IDs we know have no orders.
            for scope, low, high in (
                ("narrow", CUSTOMERS - 49, CUSTOMERS + 50),
                ("all", 1, CUSTOMERS + EXTRA_CUSTOMERS),
            ):
                for join in ("INNER", "LEFT"):
                    statement = sql.SQL("""
                        SELECT c.customer_id, o.order_id, o.total_amount
                        FROM {} c {} JOIN {} o ON o.customer_id = c.customer_id
                        WHERE c.customer_id BETWEEN {} AND {}
                    """).format(customers, sql.SQL(join), orders, sql.Literal(low), sql.Literal(high))
                    queries.append(dict(id=f"{scope}_{join.lower()}", frequency=1,
                                        sql=statement.as_string(conn)))
            for i in range(TRIALS):
                print(f"Join benchmark: trial {i + 1}/{TRIALS}", flush=True)
                trials.append(evaluate_configuration(
                    conn, {"queries": queries}, [candidate], i % 2 == 0, SEED + i,
                ))
        finally:
            remove_owned_schema(conn, schema)

    summary = []
    for q in queries:
        key = q["id"]
        pairs = [
            [next(x for x in t[phase]["queries"] if x["id"] == key)
             for phase in ("baseline", "indexed")]
            for t in trials
        ]
        before = [a["median_ms"] for a, _ in pairs]
        after = [b["median_ms"] for _, b in pairs]
        summary.append(dict(
            query=key, rows=pairs[0][0]["row_count"],
            baseline_ms=median(before), indexed_ms=median(after),
            paired_gain_pct=median(100 * (a - b) / a for a, b in zip(before, after)),
            candidate_used_trials=sum(key in t["queries_using_added_indexes"][candidate["index_name"]]
                                      for t in trials),
            plans={phase: [
                [{k: n.get(k) for k in ("node_type", "join_type", "index")}
                 for n in pair[i]["plan_summary"]["nodes"]]
                for pair in pairs
            ] for i, phase in enumerate(("baseline", "indexed"))},
        ))
    for scope, minimum in (("narrow", 50), ("all", EXTRA_CUSTOMERS)):
        inner, left = [row["rows"] for row in summary if row["query"].startswith(scope)]
        if left - inner < minimum:
            raise RuntimeError(f"{scope}: missing expected unmatched customer rows.")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    output = PROJECT_ROOT / "results" / f"join_comparison_{stamp}.json"
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps(dict(
        experiment="inner_vs_left_join", status="complete", cleanup_verified=True,
        customers=CUSTOMERS + EXTRA_CUSTOMERS, orders=ORDERS,
        guaranteed_unmatched_customers=EXTRA_CUSTOMERS,
        warmups=WARMUPS, repeats=REPEATS, trials=trials, summary=summary,
    ), indent=2), encoding="utf-8")
    for r in summary:
        print(f"{r['query']}: {r['rows']:,} rows | {r['baseline_ms']:.3f} -> "
              f"{r['indexed_ms']:.3f} ms | paired gain {r['paired_gain_pct']:+.1f}% | "
              f"index used {r['candidate_used_trials']}/{TRIALS} trials")
    print(f"Saved to: {output}")


if __name__ == "__main__":
    main()
