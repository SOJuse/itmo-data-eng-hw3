"""Сверка результатов MapReduce и DuckDB из S3 построчно + рост числа сочетаний"""
import argparse
import os
import sys

from hhmr import s3
from hhmr.duck import connect, variant_sql

NAMES = {1: "skills_k1", 2: "pairs_k2", 3: "triples_k3"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mr", default="results/mapreduce")
    ap.add_argument("--duck", default="results/duckdb")
    args = ap.parse_args()
    print(f"s3://{s3.BUCKET}/{args.mr} vs s3://{s3.BUCKET}/{args.duck}")

    con = connect()
    ok = True
    for k, name in NAMES.items():
        cols = [f"skill{i}" for i in range(1, k + 1)]
        on = " AND ".join(f"m.{c} = d.{c}" for c in cols)
        for src, prefix in (("mapreduce", args.mr), ("duckdb", args.duck)):
            con.sql(f"""CREATE OR REPLACE TABLE {src} AS SELECT * FROM read_csv(
                's3://{s3.BUCKET}/{prefix}/{name}.csv', header = true,
                delim = ',', quote = '"', escape = '"',
                columns = {{{", ".join(f"'{c}': 'VARCHAR'" for c in cols)}, 'n': 'BIGINT'}})""")
        rows_m, sum_m = con.sql("SELECT count(*), sum(n) FROM mapreduce").fetchall()[0]
        rows_d, sum_d = con.sql("SELECT count(*), sum(n) FROM duckdb").fetchall()[0]
        diff = con.sql(f"""SELECT count(*) FROM mapreduce m FULL JOIN duckdb d ON {on}
                           WHERE m.n IS DISTINCT FROM d.n""").fetchall()[0][0]
        ok &= diff == 0
        print(f"k={k} {name}: mapreduce rows={rows_m} sum={sum_m} | duckdb rows={rows_d} sum={sum_d} "
              f"| mismatched keys={diff}")
        top = con.sql(f"""SELECT m.*, d.n AS n_duckdb FROM mapreduce m JOIN duckdb d ON {on}
                          ORDER BY m.n DESC, {", ".join("m." + c for c in cols)} LIMIT 10""").fetchall()
        for row in top:
            print(f"   mr={row[-2]:5d} duck={row[-1]:5d}  {' + '.join(row[:k])}")

    con.sql(variant_sql())
    print("рост числа сочетаний: вакансия с n навыками даёт C(n,2) пар и C(n,3) троек")
    print(con.sql("""
        WITH per AS (SELECT vacancy_id, count(*) AS n FROM vs GROUP BY ALL)
        SELECT count(*) AS vacancies, sum(n) AS sum_c1, sum(n * (n - 1) // 2) AS sum_c2,
               sum(n * (n - 1) * (n - 2) // 6) AS sum_c3, round(avg(n), 2) AS avg_n,
               median(n) AS median_n, max(n) AS max_n
        FROM per"""))
    print(con.sql("""
        WITH per AS (SELECT vacancy_id, count(*) AS n FROM vs GROUP BY ALL)
        SELECT CASE WHEN n <= 5 THEN '1-5' WHEN n <= 10 THEN '6-10' WHEN n <= 15 THEN '11-15'
                    WHEN n <= 20 THEN '16-20' ELSE '21+' END AS skills_per_vacancy,
               count(*) AS vacancies, sum(n * (n - 1) // 2) AS pairs, sum(n * (n - 1) * (n - 2) // 6) AS triples
        FROM per GROUP BY ALL ORDER BY min(n)"""))
    print("RESULT:", "MapReduce == DuckDB" if ok else "MISMATCH")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    os.environ.setdefault("NO_PROXY", "*")
    main()
