"""Тот же подсчёт навыков, пар и троек одним SQL в DuckDB по CSV прямо из S3"""
import argparse
import os
import time

import duckdb

from hhmr import s3

CSV_SOURCE = "read_csv('s3://{bucket}/{key}', header = true, all_varchar = true)"
PARQUET_KEY = "curated/it_vacancies_2024.parquet"

VARIANT_SQL = r"""
CREATE TABLE fe AS
SELECT vacancy_id, name, area, key_skills, salary_from, salary_to, currency, gross, experience, schedule
FROM {source}
WHERE role = 'Программист, разработчик'
  AND (regexp_matches(lower(name), 'front[ \t\-–_]*end|фронт[ \t\-–]*[еэ]нд')
       OR (regexp_matches(lower(name), 'react|vue|angular')
           AND NOT regexp_matches(lower(name),
               'native|mobile|мобильн|\bios\b|android|flutter|swift|kotlin'
               || '|full[ \t\-–_]*stack|фул+[ \t\-–]*стек'
               || '|back[ \t\-–_]*end|б[эе]к[ \t\-–]*[еэ]нд|node|nest'
               || '|python|django|php|laravel|symfony|\.net|\bnet\b|[cс]#|\bjava\b|golang|\bgo\b|ruby|rails|spring|1с|bitrix|битрикс')));

CREATE TABLE vs AS
SELECT DISTINCT vacancy_id, skill
FROM (
    SELECT vacancy_id, lower(trim(regexp_replace(s, '[ \t\n\r\f\v]+', ' ', 'g'))) AS skill
    FROM fe, unnest(string_split(key_skills, ';')) AS t(s)
)
WHERE skill <> '';
"""

QUERIES = {
    "skills_k1": """
        SELECT skill AS skill1, count(*) AS n FROM vs GROUP BY ALL""",
    "pairs_k2": """
        SELECT a.skill AS skill1, b.skill AS skill2, count(*) AS n
        FROM vs a JOIN vs b ON a.vacancy_id = b.vacancy_id AND a.skill < b.skill
        GROUP BY ALL""",
    "triples_k3": """
        SELECT a.skill AS skill1, b.skill AS skill2, c.skill AS skill3, count(*) AS n
        FROM vs a
        JOIN vs b ON a.vacancy_id = b.vacancy_id AND a.skill < b.skill
        JOIN vs c ON b.vacancy_id = c.vacancy_id AND b.skill < c.skill
        GROUP BY ALL""",
}


def connect():
    con = duckdb.connect()
    con.sql("INSTALL httpfs; LOAD httpfs;")
    host = s3.ENDPOINT.split("://", 1)[1]
    con.sql(f"""CREATE SECRET (TYPE s3, KEY_ID '{s3.ACCESS_KEY}', SECRET '{s3.SECRET_KEY}',
                ENDPOINT '{host}', URL_STYLE 'path', USE_SSL false, REGION 'us-east-1')""")
    return con


def variant_sql(fmt="csv"):
    if fmt == "parquet":
        source = f"read_parquet('s3://{s3.BUCKET}/{PARQUET_KEY}')"
    else:
        source = CSV_SOURCE.format(bucket=s3.BUCKET, key=s3.CSV_KEY)
    return VARIANT_SQL.format(source=source)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="results/duckdb")
    ap.add_argument("--format", choices=["csv", "parquet"], default="csv")
    args = ap.parse_args()

    t0 = time.perf_counter()
    con = connect()
    con.sql(variant_sql(args.format))
    n_fe = con.sql("SELECT count(*) FROM fe").fetchall()[0][0]
    n_sk = con.sql("SELECT count(DISTINCT vacancy_id) FROM vs").fetchall()[0][0]
    print(f"variant vacancies: {n_fe}, with skills: {n_sk}, load {time.perf_counter() - t0:.1f} s")

    for name, q in QUERIES.items():
        t1 = time.perf_counter()
        k = int(name[-1])
        order = ", ".join(f"skill{i}" for i in range(1, k + 1))
        con.sql(f"CREATE TABLE {name} AS {q}")
        path = f"s3://{s3.BUCKET}/{args.out}/{name}.csv"
        con.sql(f"COPY (SELECT * FROM {name} ORDER BY n DESC, {order}) TO '{path}' (HEADER)")
        rows, total = con.sql(f"SELECT count(*), sum(n) FROM {name}").fetchall()[0]
        print(f"saved {path}: {rows} rows, sum n = {total}, {time.perf_counter() - t1:.1f} s")
        for row in con.sql(f"SELECT * FROM {name} ORDER BY n DESC, {order} LIMIT 10").fetchall():
            print(f"  {row[-1]:6d}  {' + '.join(row[:-1])}")
    print(f"done: total {time.perf_counter() - t0:.1f} s")


if __name__ == "__main__":
    os.environ.setdefault("NO_PROXY", "*")
    main()
