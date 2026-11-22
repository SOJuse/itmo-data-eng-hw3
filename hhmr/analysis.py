"""Зарплата и навыки, сравнение трёх регионов (DuckDB по данным из S3)

Зарплата вакансии: только RUR, середина вилки или известная граница,
gross=true переводим в «на руки» * 0.87, отбрасываем < 15 тыс и > 1 млн
Прибавка пары = медиана пары - медиана более частого навыка пары
Прибавка тройки = медиана тройки - медиана самой частой пары внутри тройки
"""
import argparse
import os

from hhmr import s3
from hhmr.duck import connect, variant_sql

REGIONS = ("Москва", "Санкт-Петербург", "Екатеринбург")

SALARY_SQL = """
CREATE TABLE sal AS
SELECT vacancy_id, area, salary
FROM (
    SELECT vacancy_id, area, currency,
           (CASE WHEN f IS NOT NULL AND t IS NOT NULL THEN (f + t) / 2 ELSE coalesce(f, t) END)
           * (CASE WHEN gross = 'true' THEN 0.87 ELSE 1 END) AS salary
    FROM (SELECT *, TRY_CAST(salary_from AS DOUBLE) AS f, TRY_CAST(salary_to AS DOUBLE) AS t FROM fe)
)
WHERE currency = 'RUR' AND salary BETWEEN 15000 AND 1000000;

-- частоты по всем вакансиям варианта: по ним выбираем «базовый» навык/пару
CREATE TABLE freq1 AS SELECT skill, count(*) AS n FROM vs GROUP BY ALL;
CREATE TABLE freq2 AS
SELECT a.skill AS s1, b.skill AS s2, count(*) AS n
FROM vs a JOIN vs b ON a.vacancy_id = b.vacancy_id AND a.skill < b.skill GROUP BY ALL;

CREATE TABLE vss AS SELECT vs.vacancy_id, skill, salary FROM vs JOIN sal USING (vacancy_id);

CREATE TABLE med1 AS
SELECT skill, count(*) AS n_sal, median(salary) AS med FROM vss GROUP BY ALL;
CREATE TABLE med2 AS
SELECT a.skill AS s1, b.skill AS s2, count(*) AS n_sal, median(a.salary) AS med
FROM vss a JOIN vss b ON a.vacancy_id = b.vacancy_id AND a.skill < b.skill GROUP BY ALL;
CREATE TABLE med3 AS
SELECT a.skill AS s1, b.skill AS s2, c.skill AS s3, count(*) AS n_sal, median(a.salary) AS med
FROM vss a
JOIN vss b ON a.vacancy_id = b.vacancy_id AND a.skill < b.skill
JOIN vss c ON b.vacancy_id = c.vacancy_id AND b.skill < c.skill GROUP BY ALL;
"""

PAIR_UPLIFT = """
SELECT p.s1 || ' + ' || p.s2 AS pair, p.n_sal, round(p.med) AS median_pair,
       CASE WHEN f1.n >= f2.n THEN p.s1 ELSE p.s2 END AS base_skill,
       round(CASE WHEN f1.n >= f2.n THEN m1.med ELSE m2.med END) AS median_base,
       round(p.med - CASE WHEN f1.n >= f2.n THEN m1.med ELSE m2.med END) AS uplift
FROM med2 p
JOIN freq1 f1 ON f1.skill = p.s1 JOIN freq1 f2 ON f2.skill = p.s2
JOIN med1 m1 ON m1.skill = p.s1 JOIN med1 m2 ON m2.skill = p.s2
WHERE p.n_sal >= {min_n}
"""

TRIPLE_UPLIFT = """
WITH t AS (
    SELECT t.*, x.pair_n, x.base_pair, x.median_base
    FROM med3 t,
    LATERAL (
        SELECT f.n AS pair_n, f.s1 || ' + ' || f.s2 AS base_pair, m.med AS median_base
        FROM (VALUES (t.s1, t.s2), (t.s1, t.s3), (t.s2, t.s3)) v(a, b)
        JOIN freq2 f ON f.s1 = v.a AND f.s2 = v.b
        JOIN med2 m ON m.s1 = v.a AND m.s2 = v.b
        ORDER BY f.n DESC, base_pair LIMIT 1
    ) x
    WHERE t.n_sal >= {min_n}
)
SELECT s1 || ' + ' || s2 || ' + ' || s3 AS triple, n_sal, round(med) AS median_triple,
       base_pair, round(median_base) AS median_base, round(med - median_base) AS uplift
FROM t
"""


def show(con, title, sql, save=None):
    rel = con.sql(sql)
    print(f"\n## {title}")
    print(rel.df().to_string(index=False))
    if save:
        con.sql(f"COPY ({sql}) TO 's3://{s3.BUCKET}/results/analysis/{save}.csv' (HEADER)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-n", type=int, default=30, help="минимум вакансий с зарплатой у навыка/пары")
    ap.add_argument("--min-n3", type=int, default=25, help="то же для троек")
    args = ap.parse_args()

    con = connect()
    con.sql(variant_sql())
    con.sql(SALARY_SQL)

    show(con, "База", """
        SELECT (SELECT count(*) FROM fe) AS vacancies,
               (SELECT count(DISTINCT vacancy_id) FROM vs) AS with_skills,
               (SELECT count(*) FROM sal) AS with_salary_rur,
               (SELECT count(DISTINCT vacancy_id) FROM vss) AS with_salary_and_skills,
               (SELECT round(median(salary)) FROM sal) AS median_salary,
               (SELECT round(quantile_cont(salary, 0.25)) FROM sal) AS p25,
               (SELECT round(quantile_cont(salary, 0.75)) FROM sal) AS p75""")

    overall = "(SELECT median(salary) FROM sal)"
    for title, order, save in (("Навыки выше медианы варианта", "DESC", "skills_up"),
                               ("Навыки ниже медианы варианта", "ASC", "skills_down")):
        show(con, f"{title} (n_sal >= {args.min_n})", f"""
            SELECT skill, n_sal, round(med) AS median_skill, round(med - {overall}) AS delta_vs_all
            FROM med1 WHERE n_sal >= {args.min_n} ORDER BY delta_vs_all {order}, skill LIMIT 10""", save)

    pairs = PAIR_UPLIFT.format(min_n=args.min_n)
    show(con, f"Пары, которые сильнее всего повышают медиану (n_sal >= {args.min_n})",
         f"SELECT * FROM ({pairs}) ORDER BY uplift DESC, pair LIMIT 10", "pairs_up")
    show(con, "Пары, которые сильнее всего понижают медиану",
         f"SELECT * FROM ({pairs}) ORDER BY uplift ASC, pair LIMIT 10", "pairs_down")
    triples = TRIPLE_UPLIFT.format(min_n=args.min_n3)
    show(con, f"Тройки, которые сильнее всего повышают медиану (n_sal >= {args.min_n3})",
         f"SELECT * FROM ({triples}) ORDER BY uplift DESC, triple LIMIT 10", "triples_up")
    show(con, "Тройки, которые сильнее всего понижают медиану",
         f"SELECT * FROM ({triples}) ORDER BY uplift ASC, triple LIMIT 10", "triples_down")

    regions = ", ".join(f"'{r}'" for r in REGIONS)
    show(con, "Регионы: вакансии и зарплаты", f"""
        SELECT fe.area AS area, count(*) AS vacancies,
               count(s.salary) AS with_salary, round(100 * count(s.salary) / count(*), 1) AS salary_pct,
               round(median(s.salary)) AS median, round(quantile_cont(s.salary, 0.25)) AS p25,
               round(quantile_cont(s.salary, 0.75)) AS p75,
               round(100 * avg((schedule = 'Удаленная работа')::INT), 1) AS remote_pct,
               round(100 * avg((experience = 'Нет опыта')::INT), 1) AS no_exp_pct,
               round(100 * avg((experience = 'Более 6 лет')::INT), 1) AS exp6_pct,
               round(avg(ns.n), 1) AS skills_per_vacancy
        FROM fe LEFT JOIN sal s USING (vacancy_id)
        LEFT JOIN (SELECT vacancy_id, count(*) AS n FROM vs GROUP BY ALL) ns USING (vacancy_id)
        WHERE fe.area IN ({regions}) GROUP BY ALL ORDER BY vacancies DESC""", "regions_summary")

    con.sql(f"""CREATE TABLE rvs AS SELECT fe.area, vs.* FROM vs JOIN fe USING (vacancy_id)
                WHERE fe.area IN ({regions})""")
    con.sql("CREATE TABLE rtot AS SELECT area, count(DISTINCT vacancy_id) AS n FROM rvs GROUP BY ALL")
    show(con, "Регионы: топ-5 навыков (доля вакансий с навыками)", """
        SELECT area, skill, cnt, round(100 * cnt / t.n, 1) AS pct FROM (
            SELECT area, skill, count(*) AS cnt,
                   row_number() OVER (PARTITION BY area ORDER BY count(*) DESC, skill) AS rk
            FROM rvs GROUP BY area, skill) JOIN rtot t USING (area)
        WHERE rk <= 5 ORDER BY area, rk""", "regions_skills")
    show(con, "Регионы: топ-5 пар", """
        SELECT area, pair, cnt, round(100 * cnt / t.n, 1) AS pct FROM (
            SELECT a.area, a.skill || ' + ' || b.skill AS pair, count(*) AS cnt,
                   row_number() OVER (PARTITION BY a.area ORDER BY count(*) DESC, pair) AS rk
            FROM rvs a JOIN rvs b ON a.vacancy_id = b.vacancy_id AND a.skill < b.skill GROUP BY a.area, pair)
        JOIN rtot t USING (area) WHERE rk <= 5 ORDER BY area, rk""", "regions_pairs")
    show(con, "Регионы: топ-3 тройки", """
        SELECT area, triple, cnt, round(100 * cnt / t.n, 1) AS pct FROM (
            SELECT a.area, a.skill || ' + ' || b.skill || ' + ' || c.skill AS triple, count(*) AS cnt,
                   row_number() OVER (PARTITION BY a.area ORDER BY count(*) DESC, triple) AS rk
            FROM rvs a JOIN rvs b ON a.vacancy_id = b.vacancy_id AND a.skill < b.skill
            JOIN rvs c ON b.vacancy_id = c.vacancy_id AND b.skill < c.skill GROUP BY a.area, triple)
        JOIN rtot t USING (area) WHERE rk <= 3 ORDER BY area, rk""", "regions_triples")
    show(con, "Регионы: фреймворки и их медианы", f"""
        SELECT r.area, f.skill, count(*) AS cnt, round(100 * count(*) / any_value(t.n), 1) AS pct,
               round(median(s.salary)) AS median_salary, count(s.salary) AS n_sal
        FROM rvs r JOIN rtot t USING (area) LEFT JOIN sal s USING (vacancy_id)
        JOIN (VALUES ('react'), ('vue.js'), ('angular'), ('typescript'), ('next.js'), ('jquery')) f(skill)
          ON r.skill = f.skill
        GROUP BY ALL ORDER BY f.skill, r.area""", "regions_frameworks")


if __name__ == "__main__":
    os.environ.setdefault("NO_PROXY", "*")
    main()
