#!/usr/bin/env bash
# полный прогон ДЗ3 с журналами в logs/
# внимание: начинает с docker compose down -v - тома RustFS пересоздаются с нуля
set -euo pipefail
export NO_PROXY='*' PYTHONUTF8=1
PY=.venv/Scripts/python.exe
[ -x "$PY" ] || PY=.venv/bin/python

run() {
  local log=$1; shift
  { echo "\$ $*"; echo "# $(date -Iseconds)"; "$@"; } 2>&1 | tee "logs/$log"
}

storage() {
  docker compose down -v
  docker compose up -d
  until curl -s -m 2 http://127.0.0.1:9000/health >/dev/null; do sleep 1; done
  sleep 3
  docker compose ps
}

run 00_storage.log storage
run 01_load_s3.log "$PY" scripts/load_s3.py
run 01b_variant.log "$PY" -m hhmr.variant_check
run 02_mapreduce.log "$PY" -m hhmr.mapreduce --workers 4 --chunk-mb 32 --reducers 4
run 03_duckdb.log "$PY" -m hhmr.duck
run 04_verify.log "$PY" -m hhmr.verify
run 05_mapreduce_fail_mapper.log "$PY" -m hhmr.mapreduce --workers 4 --chunk-mb 32 --reducers 4 --fail-map 7
run 06_verify_after_fail.log "$PY" -m hhmr.verify
run 07_analysis.log "$PY" -m hhmr.analysis

run 09_to_parquet.log "$PY" scripts/to_parquet.py
bash scripts/profile_all.sh
run 10_verify_parquet.log "$PY" -m hhmr.verify --duck results/profile/duckdb_parquet
