#!/usr/bin/env bash
# профилирование: по 3 запуска каждого способа, время и пик RSS всего дерева процессов
set -euo pipefail
export NO_PROXY='*' PYTHONUTF8=1
PY="$(pwd -W 2>/dev/null || pwd)/.venv/Scripts/python.exe"
[ -f "$PY" ] || PY="$(pwd)/.venv/bin/python"
prof() { "$PY" scripts/profile.py "$@"; }

{
  echo "# $(date -Iseconds), $(nproc) logical CPU"
  prof naive_pandas 3 -- "$PY" -m hhmr.naive_pandas
  prof duckdb_sql 3 -- "$PY" -m hhmr.duck --out results/profile/duckdb
  prof duckdb_sql_parquet 3 -- "$PY" -m hhmr.duck --format parquet --out results/profile/duckdb_parquet
  for w in 1 4 8; do
    prof "mapreduce_w$w" 3 -- "$PY" -m hhmr.mapreduce --workers "$w" --out "results/profile/mr_w$w"
  done
  prof mapreduce_w4_no_prefilter 3 -- "$PY" -m hhmr.mapreduce --workers 4 --no-prefilter --out results/profile/mr_w4_nopf
} 2>&1 | tee logs/08_profile.log
