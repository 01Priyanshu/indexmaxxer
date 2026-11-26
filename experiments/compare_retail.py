"""Apply the full advisor to analyst-designed queries over real retail transactions.

The data are UCI Online Retail transactions; the SQL and equal frequencies are
experimental, not captured production SQL. Requires openpyxl and HypoPG.
"""
import argparse
import csv
import hashlib
import io
import json
import tempfile
import zipfile
from pathlib import Path
from uuid import uuid4

from openpyxl import load_workbook
from psycopg2 import sql

from backend.db import get_connection
from experiments.compare_hypopg import run_analysis
from experiments.compare_scales import remove_owned_schema


SOURCE = "https://archive.ics.uci.edu/dataset/352/online+retail"
EXPECTED_HEADER = ("InvoiceNo", "StockCode", "Description", "Quantity",
                   "InvoiceDate", "UnitPrice", "CustomerID", "Country")


def read_workbook(file):
    if file.suffix.lower() == ".zip":
        with zipfile.ZipFile(file) as z:
            names = [name for name in z.namelist() if Path(name).name == "Online Retail.xlsx"]
            if len(names) != 1:
                raise ValueError("Expected the UCI Online Retail.xlsx workbook in the ZIP.")
            return z.read(names[0])
    return file.read_bytes()


def load_transactions(conn, schema, raw):
    table = sql.Identifier(schema, "transactions")
    wb = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    try:
        ws = wb.active
        rows = ws.iter_rows(values_only=True)
        header = tuple(next(rows))
        if header != EXPECTED_HEADER:
            raise ValueError(f"Unexpected UCI workbook headers: {header}")
        with tempfile.TemporaryDirectory(prefix="imx_retail_") as d:
            path = Path(d) / "transactions.csv"
            count = 0
            with path.open("w", encoding="utf-8", newline="") as f:
                writer = csv.writer(f, lineterminator="\n")
                for row in rows:
                    if all(x is None for x in row):
                        continue
                    invoice, stock, _, qty, date, price, customer, country = row
                    writer.writerow([invoice, stock, qty, date, price, customer, country])
                    count += 1
            if count != 541909:
                raise ValueError(f"Expected 541,909 UCI records, found {count:,}.")
            with conn.cursor() as cur:
                cur.execute("SET LOCAL statement_timeout = '300s'")
                cur.execute(sql.SQL("""
                    CREATE TABLE {} (
                        line_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                        invoice_no text, stock_code text, quantity integer,
                        invoice_date timestamp, unit_price numeric,
                        customer_id text, country text
                    ) WITH (autovacuum_enabled=false)
                """).format(table))
                with path.open("r", encoding="utf-8", newline="") as f:
                    cur.copy_expert(sql.SQL("COPY {} (invoice_no,stock_code,quantity,invoice_date,"
                                    "unit_price,customer_id,country) FROM STDIN WITH (FORMAT CSV)")
                                    .format(table).as_string(conn), f)
                cur.execute(sql.SQL("ANALYZE {}").format(table))
                cur.execute(sql.SQL("SELECT count(*), count(*) FILTER (WHERE customer_id IS NULL) "
                                    "FROM {}").format(table))
                loaded, no_customer = cur.fetchone()
                if loaded != count:
                    raise RuntimeError("Imported row count does not match workbook.")
            conn.commit()
            return {"rows": loaded, "missing_customer_id_rows": no_customer,
                    "dropped_columns": ["Description"], "workbook_sha256": hashlib.sha256(raw).hexdigest()}
    finally:
        wb.close()


def workload_entries(conn, schema):
    table = sql.Identifier(schema, "transactions")
    with conn.cursor() as cur:
        # Reproducible parameters selected from the data, no hand-picked speedups.
        cur.execute(sql.SQL("SELECT invoice_no FROM {} WHERE invoice_no IS NOT NULL "
                            "GROUP BY invoice_no ORDER BY invoice_no LIMIT 1").format(table))
        invoice = cur.fetchone()[0]
        cur.execute(sql.SQL("SELECT customer_id FROM {} WHERE customer_id IS NOT NULL "
                            "GROUP BY customer_id ORDER BY customer_id LIMIT 1").format(table))
        customer = cur.fetchone()[0]
        cur.execute(sql.SQL("SELECT stock_code FROM {} WHERE stock_code IS NOT NULL "
                            "GROUP BY stock_code ORDER BY stock_code LIMIT 1").format(table))
        stock = cur.fetchone()[0]
    statements = [
        ("R1_invoice_lookup", sql.SQL("SELECT invoice_no, stock_code, quantity, unit_price "
                                     "FROM {} WHERE invoice_no = {}").format(table, sql.Literal(invoice))),
        ("R2_customer_history", sql.SQL("SELECT invoice_no, invoice_date, quantity, unit_price "
                                       "FROM {} WHERE customer_id = {} ORDER BY invoice_date")
                                       .format(table, sql.Literal(customer))),
        ("R3_product_sales", sql.SQL("SELECT SUM(quantity * unit_price) AS net_sales "
                                     "FROM {} WHERE stock_code = {}").format(table, sql.Literal(stock))),
        ("R4_regional_sales", sql.SQL("SELECT SUM(quantity * unit_price) AS net_sales "
                                      "FROM {} WHERE country = 'France' AND invoice_date >= "
                                      "TIMESTAMP '2011-06-01' AND invoice_date < TIMESTAMP '2011-07-01'")
                                      .format(table)),
    ]
    return [{"id": name, "frequency": 1, "sql": statement.as_string(conn)}
            for name, statement in statements]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file", required=True, type=Path, help="UCI Online Retail ZIP or XLSX")
    parser.add_argument("--actual-limit", type=int, default=3)
    args = parser.parse_args()
    if args.actual_limit < 1:
        parser.error("--actual-limit must be positive.")
    raw = read_workbook(args.file)
    schema = "imx_retail_" + uuid4().hex
    created = False
    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("CREATE SCHEMA " + sql.Identifier(schema).as_string(conn))
            conn.commit()
            created = True
            info = load_transactions(conn, schema, raw)
            queries = workload_entries(conn, schema)
        print(f"Loaded {info['rows']:,} real retail records", flush=True)
        path = run_analysis(queries, schema, args.actual_limit,
                     "UCI Online Retail analyst-designed SELECT queries",
                     {"dataset": SOURCE, **info,
                      "query_provenance": "Analyst-designed queries on real transactions; not production query logs",
                      "frequency_note": "Equal experimental query weights"},
                     output_prefix="retail_hypopg_comparison")
    finally:
        if created:
            with get_connection() as conn:
                remove_owned_schema(conn, schema)
    report = json.loads(path.read_text(encoding="utf-8"))
    report["scratch_schema_removed"] = True
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(report, indent=2), encoding="utf-8")
    temp.replace(path)
    print("Retail experiment schema removed.", flush=True)


if __name__ == "__main__":
    main()
