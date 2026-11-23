"""Сколько вакансий даёт каждое правило варианта, что исключено, и нет ли переводов строк внутри полей"""
import os

from hhmr import s3
from hhmr.duck import CSV_SOURCE, connect

FRONTEND = r"front[ \t\-–_]*end|фронт[ \t\-–]*[еэ]нд"
FRAMEWORK = r"react|vue|angular"
MOBILE = r"native|mobile|мобильн|\bios\b|android|flutter|swift|kotlin"
FULLSTACK = r"full[ \t\-–_]*stack|фул+[ \t\-–]*стек"
BACKEND = (r"back[ \t\-–_]*end|б[эе]к[ \t\-–]*[еэ]нд|node|nest|python|django|php|laravel|symfony"
           r"|\.net|\bnet\b|[cс]#|\bjava\b|golang|\bgo\b|ruby|rails|spring|1с|bitrix|битрикс")
JS_TS = r"javascript|typescript|\bjs\b|\bts\b"
LAYOUT = r"верстальщ"


def m(pattern):
    return f"regexp_matches(lower(name), '{pattern}')"


def main():
    con = connect()
    src = CSV_SOURCE.format(bucket=s3.BUCKET, key=s3.CSV_KEY)
    con.sql(f"CREATE TABLE v AS SELECT * FROM {src}")
    newline = con.sql("SELECT count(*) FROM v WHERE " + " OR ".join(
        f"contains({c}, chr(10)) OR contains({c}, chr(13))" for c in ("name", "key_skills", "description"))).fetchall()[0][0]
    print(f"записей с переводом строки внутри name/key_skills/description: {newline}")
    con.sql("CREATE TABLE r AS SELECT * FROM v WHERE role = 'Программист, разработчик'")
    fw_only = f"{m(FRAMEWORK)} AND NOT {m(FRONTEND)}"
    not_fe = f"NOT ({m(MOBILE)} OR {m(FULLSTACK)} OR {m(BACKEND)})"
    rows = [
        ("весь CSV", "SELECT count(*), count(key_skills) FROM v"),
        ("role = Программист, разработчик", "SELECT count(*), count(key_skills) FROM r"),
        ("frontend в названии", f"SELECT count(*), count(key_skills) FROM r WHERE {m(FRONTEND)}"),
        ("React/Vue/Angular без frontend в названии", f"SELECT count(*), count(key_skills) FROM r WHERE {fw_only}"),
        ("  из них взято (нет мобильных/fullstack/бэкенд-маркеров)", f"SELECT count(*), count(key_skills) FROM r WHERE {fw_only} AND {not_fe}"),
        ("  исключено: мобильные (React Native и т.п.)", f"SELECT count(*), count(key_skills) FROM r WHERE {fw_only} AND {m(MOBILE)}"),
        ("  исключено: fullstack", f"SELECT count(*), count(key_skills) FROM r WHERE {fw_only} AND {m(FULLSTACK)}"),
        ("  исключено: бэкенд/Node/язык бэкенда", f"SELECT count(*), count(key_skills) FROM r WHERE {fw_only} AND {m(BACKEND)}"),
        ("не взято: JS/TS без frontend и фреймворка", f"SELECT count(*), count(key_skills) FROM r WHERE {m(JS_TS)} AND NOT ({m(FRONTEND)} OR {m(FRAMEWORK)})"),
        ("не взято: верстальщики", f"SELECT count(*), count(key_skills) FROM r WHERE {m(LAYOUT)} AND NOT ({m(FRONTEND)} OR {m(FRAMEWORK)})"),
        ("итого вариант 8", f"SELECT count(*), count(key_skills) FROM r WHERE {m(FRONTEND)} OR ({fw_only} AND {not_fe})"),
    ]
    print(f"{'правило':60s} {'вакансий':>9s} {'с навыками':>11s}")
    for title, q in rows:
        n, k = con.sql(q).fetchall()[0]
        print(f"{title:60s} {n:9d} {k:11d}")
    print("исключённые группы пересекаются, сумма больше общего числа")


if __name__ == "__main__":
    os.environ.setdefault("NO_PROXY", "*")
    main()
