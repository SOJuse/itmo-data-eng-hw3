# ДЗ3 - MapReduce и DuckDB, вариант 8 (Frontend)

Ларкин Григорий, ИИИ-3-ИнжДан-1-5

Отчёт: `report/DZ3_Larkin.pdf` (исходник `report/DZ3_Larkin.html`, сборка `uv run report/build.py report/DZ3_Larkin.html`)

Вариант: роль «Программист, разработчик» и в названии frontend, либо React/Vue/Angular без мобильных, fullstack и бэкенд-маркеров (`hhmr/variant.py`, в SQL - `hhmr/duck.py`, проверка правил - `hhmr/variant_check.py`)

## Запуск

```bash
uv sync
uv run playwright install chromium                      # для скриншотов консоли и сборки PDF
DATA_DIR=data uv run scripts/download_data.py           # CSV вакансий в data/
DATA_DIR=data bash scripts/run_all.sh                   # всё по порядку, журналы в logs/
```

`run_all.sh` начинает с `docker compose down -v`: тома RustFS пересоздаются, всё из бакета стирается

По шагам

```bash
uv run python scripts/load_s3.py                        # CSV в s3://hh-lake/raw/
uv run python -m hhmr.variant_check                     # сколько вакансий даёт каждое правило варианта
uv run python -m hhmr.mapreduce --workers 4             # свой MapReduce -> results/mapreduce/{skills_k1,pairs_k2,triples_k3}.csv
uv run python -m hhmr.mapreduce --fail-map 7            # то же с отказом первой попытки маппера 7
uv run python -m hhmr.duck                              # SQL в DuckDB -> results/duckdb/
uv run python -m hhmr.verify                            # построчная сверка MapReduce и DuckDB
uv run python -m hhmr.analysis                          # зарплаты, пары/тройки выше и ниже медианы, 3 региона
uv run python scripts/to_parquet.py                     # бонус: CSV -> Parquet в S3
bash scripts/profile_all.sh                             # время и пик памяти, по 3 запуска
uv run python scripts/screenshots.py raw/ results/mapreduce/ results/duckdb/   # report/img/s3_<папка>.png
```

## Что где

- `hhmr/mapreduce.py` - split по 32 МиБ, map с range-GET и combiner, shuffle через S3 по crc32, reduce, перезапуск упавших map
- `hhmr/duck.py` - тот же подсчёт на SQL
- `hhmr/verify.py`, `hhmr/analysis.py`, `hhmr/naive_pandas.py` - сверка, аналитика, наивный вариант для сравнения
- `scripts/profile.py` - время и пик RSS дерева процессов
- `logs/` - журналы прогона 24.11.2026, `report/img/crop_s3_*.png` - скриншоты консоли RustFS из того же прогона
