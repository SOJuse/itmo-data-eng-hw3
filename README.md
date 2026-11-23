# ДЗ3 - MapReduce и DuckDB, вариант 8 (Frontend)

Ларкин Григорий, ИИИ-3-ИнжДан-1-5

Отчёт: `report/DZ3_Larkin.pdf` (исходник `report/DZ3_Larkin.html`)

Вариант: `role = 'Программист, разработчик'` и frontend в названии вакансии (`hhmr/variant.py`, в SQL - `hhmr/duck.py`)

## Запуск

```bash
docker compose up -d                              # RustFS из ДЗ2, 4 папки-диска
DATA_DIR=data uv run scripts/download_data.py     # CSV вакансий в data/
uv sync
DATA_DIR=data bash scripts/run_all.sh             # всё ниже по порядку с журналами в logs/
```

По шагам

```bash
python scripts/load_s3.py                         # CSV в s3://hh-lake/raw/
python -m hhmr.mapreduce --workers 4              # свой MapReduce -> results/mapreduce/{skills_k1,pairs_k2,triples_k3}.csv
python -m hhmr.mapreduce --fail-map 7             # то же с отказом первой попытки маппера 7
python -m hhmr.duck                               # SQL в DuckDB -> results/duckdb/
python -m hhmr.verify                             # построчная сверка MapReduce и DuckDB
python -m hhmr.analysis                           # зарплаты, пары/тройки выше и ниже медианы, 3 региона
bash scripts/profile_all.sh                       # время и пик памяти, по 3 запуска
python scripts/to_parquet.py                      # бонус: CSV -> Parquet в S3
```

## Что где

- `hhmr/mapreduce.py` - split по 32 МиБ, map с range-GET и combiner, shuffle через S3 по crc32, reduce, перезапуск упавших map
- `hhmr/duck.py` - тот же подсчёт на SQL
- `hhmr/verify.py`, `hhmr/analysis.py`, `hhmr/naive_pandas.py` - сверка, аналитика, наивный вариант для сравнения
- `scripts/profile.py` - время и пик RSS дерева процессов
- `logs/` - журналы запусков 23.11.2026
