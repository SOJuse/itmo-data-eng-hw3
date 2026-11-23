"""MapReduce по чанкам CSV из S3: частоты навыков, пар и троек навыков варианта

map    - range-GET своего куска файла, фильтр варианта, сочетания навыков, локальный combiner,
         раскладка по R партициям (crc32 ключа), запись в tmp/ в S3
reduce - сумма своей партиции по всем успешным map-попыткам
master - режет файл на куски, перезапускает упавшие map-задачи, сливает результат в results/
"""
import argparse
import csv
import io
import itertools
import json
import os
import time
import zlib
from collections import Counter
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from math import comb

from hhmr import s3
from hhmr.variant import ROLE, is_variant, parse_skills

SEP = "\x1f"
MAX_ATTEMPTS = 3
NAMES = {1: "skills_k1", 2: "pairs_k2", 3: "triples_k3"}


def log(msg):
    print(f"{time.strftime('%H:%M:%S')} {msg}", flush=True)


def read_header(cli):
    head = cli.get_object(Bucket=s3.BUCKET, Key=s3.CSV_KEY, Range="bytes=0-65535")["Body"].read()
    first = head.split(b"\n", 1)[0].decode()
    return next(csv.reader([first]))


def read_chunk(cli, start, end, size):
    """Строки, чей первый байт лежит в [start, end); хвост последней строки дочитываем"""
    lo = max(start - 1, 0)
    data = cli.get_object(Bucket=s3.BUCKET, Key=s3.CSV_KEY, Range=f"bytes={lo}-{end - 1}")["Body"].read()
    pos = end
    while not data.endswith(b"\n") and pos < size:
        more = cli.get_object(Bucket=s3.BUCKET, Key=s3.CSV_KEY,
                              Range=f"bytes={pos}-{min(pos + 65535, size - 1)}")["Body"].read()
        nl = more.find(b"\n")
        data += more if nl < 0 else more[: nl + 1]
        pos += len(more)
    # первый кусок начинается с заголовка, остальные - с хвоста чужой строки
    # (если байт start-1 это \n, первая строка наша и split отрежет пустую строку)
    cut = data.find(b"\n") + 1
    return data[cut:], len(data)


def map_task(task_id, attempt, start, end, size, header, reducers, run_id, prefilter, fail_task):
    t0 = time.perf_counter()
    cli = s3.client()
    data, fetched = read_chunk(cli, start, end, size)
    # режем только по переводу строки: splitlines делит ещё по юникодным разделителям, DuckDB так не делает
    lines = data.decode("utf-8").split("\n")
    if lines and lines[-1] == "":
        lines.pop()

    if fail_task == task_id and attempt == 1:
        raise RuntimeError(f"injected failure in map {task_id} attempt {attempt}")

    i_role, i_name, i_skills = header.index("role"), header.index("name"), header.index("key_skills")
    counts = Counter()
    stats = Counter(lines=len(lines), bytes=fetched)
    rows = (ln for ln in lines if ROLE in ln) if prefilter else lines
    for row in csv.reader(rows):
        stats["parsed"] += 1
        if not is_variant(row[i_role], row[i_name]):
            continue
        stats["variant"] += 1
        skills = parse_skills(row[i_skills])
        if not skills:
            continue
        stats["with_skills"] += 1
        for k in (1, 2, 3):
            stats[f"emit_k{k}"] += comb(len(skills), k)
            for combo in itertools.combinations(skills, k):
                counts[f"{k}{SEP}{SEP.join(combo)}"] += 1

    parts = [{} for _ in range(reducers)]
    for key, n in counts.items():
        parts[zlib.crc32(key.encode()) % reducers][key] = n
    prefix = f"tmp/mr/{run_id}/map-{task_id:03d}/attempt-{attempt}"
    for r, part in enumerate(parts):
        cli.put_object(Bucket=s3.BUCKET, Key=f"{prefix}/part-{r}.json",
                       Body=json.dumps(part, ensure_ascii=False).encode())
    stats["distinct_keys"] = len(counts)
    return task_id, attempt, prefix, dict(stats), time.perf_counter() - t0


def reduce_task(r, prefixes):
    t0 = time.perf_counter()
    cli = s3.client()
    total = Counter()
    for prefix in prefixes:
        body = cli.get_object(Bucket=s3.BUCKET, Key=f"{prefix}/part-{r}.json")["Body"].read()
        total.update(json.loads(body))
    return r, total, time.perf_counter() - t0


def write_results(cli, totals, out_prefix):
    by_k = {1: [], 2: [], 3: []}
    for key, n in totals.items():
        k, *combo = key.split(SEP)
        by_k[int(k)].append((combo, n))
    for k, items in by_k.items():
        items.sort(key=lambda x: (-x[1], x[0]))
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\n")
        w.writerow([f"skill{i}" for i in range(1, k + 1)] + ["n"])
        for combo, n in items:
            w.writerow(combo + [n])
        key = f"{out_prefix}/{NAMES[k]}.csv"
        cli.put_object(Bucket=s3.BUCKET, Key=key, Body=buf.getvalue().encode())
        log(f"saved s3://{s3.BUCKET}/{key}: {len(items)} rows, sum n = {sum(n for _, n in items)}")
        for combo, n in items[:10]:
            log(f"  {n:6d}  {' + '.join(combo)}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--chunk-mb", type=int, default=32)
    ap.add_argument("--reducers", type=int, default=4)
    ap.add_argument("--no-prefilter", dest="prefilter", action="store_false")
    ap.add_argument("--fail-map", type=int, default=-1, help="уронить первую попытку map-задачи с этим номером")
    ap.add_argument("--out", default="results/mapreduce")
    args = ap.parse_args()

    t0 = time.perf_counter()
    cli = s3.client()
    size = cli.head_object(Bucket=s3.BUCKET, Key=s3.CSV_KEY)["ContentLength"]
    header = read_header(cli)
    chunk = args.chunk_mb * 2**20
    splits = [(i, off, min(off + chunk, size)) for i, off in enumerate(range(0, size, chunk))]
    run_id = time.strftime("%Y%m%d-%H%M%S")
    log(f"run {run_id}: s3://{s3.BUCKET}/{s3.CSV_KEY} {size} bytes, {len(splits)} map tasks "
        f"by {args.chunk_mb} MiB, {args.reducers} reducers, {args.workers} workers, prefilter={args.prefilter}")

    committed, stats = {}, Counter()
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        def submit(task, attempt):
            i, start, end = task
            return pool.submit(map_task, i, attempt, start, end, size, header, args.reducers,
                               run_id, args.prefilter, args.fail_map)

        running = {submit(t, 1): (t, 1) for t in splits}
        while running:
            done, _ = wait(running, return_when=FIRST_COMPLETED)
            for fut in done:
                task, attempt = running.pop(fut)
                try:
                    i, attempt, prefix, st, dt = fut.result()
                except Exception as e:
                    log(f"map {task[0]:3d} attempt {attempt} FAILED: {e}")
                    if attempt >= MAX_ATTEMPTS:
                        raise
                    running[submit(task, attempt + 1)] = (task, attempt + 1)
                    log(f"map {task[0]:3d} rescheduled, attempt {attempt + 1}")
                    continue
                committed[i] = prefix
                stats.update(st)
                log(f"map {i:3d} attempt {attempt} ok {dt:5.1f} s: lines={st['lines']} "
                    f"variant={st.get('variant', 0)} keys={st['distinct_keys']}")
        t_map = time.perf_counter() - t0

        prefixes = [committed[i] for i in sorted(committed)]
        totals = Counter()
        for r, part, dt in pool.map(reduce_task, range(args.reducers), [prefixes] * args.reducers):
            log(f"reduce {r} ok {dt:5.1f} s: {len(part)} keys")
            totals.update(part)
    t_reduce = time.perf_counter() - t0 - t_map

    log("counters: " + json.dumps({k: stats[k] for k in sorted(stats)}))
    write_results(cli, totals, args.out)

    tmp = [o["Key"] for page in cli.get_paginator("list_objects_v2").paginate(Bucket=s3.BUCKET, Prefix=f"tmp/mr/{run_id}/")
           for o in page.get("Contents", [])]
    for i in range(0, len(tmp), 1000):
        cli.delete_objects(Bucket=s3.BUCKET, Delete={"Objects": [{"Key": k} for k in tmp[i:i + 1000]]})
    log(f"done: map {t_map:.1f} s, reduce {t_reduce:.1f} s, total {time.perf_counter() - t0:.1f} s, "
        f"tmp objects removed {len(tmp)}")


if __name__ == "__main__":
    os.environ.setdefault("NO_PROXY", "*")
    main()
