"""Время и пик памяти (сумма RSS процесса и всех его детей) за N запусков

usage: uv run python scripts/profile.py <label> <runs> -- <command ...>
"""
import statistics
import subprocess
import sys
import time

import psutil

label, runs = sys.argv[1], int(sys.argv[2])
cmd = sys.argv[sys.argv.index("--") + 1:]


def tree_rss(proc):
    total = 0
    for p in [proc, *proc.children(recursive=True)]:
        try:
            total += p.memory_info().rss
        except psutil.Error:
            pass
    return total


times, peaks = [], []
for i in range(1, runs + 1):
    t0 = time.perf_counter()
    child = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    proc = psutil.Process(child.pid)
    peak = 0
    while child.poll() is None:
        try:
            peak = max(peak, tree_rss(proc))
        except psutil.Error:
            pass
        time.sleep(0.02)
    dt = time.perf_counter() - t0
    err = child.stderr.read().decode(errors="replace")
    if child.returncode != 0:
        sys.exit(f"{label}: run {i} failed with {child.returncode}\n{err[-2000:]}")
    times.append(dt)
    peaks.append(peak / 2**20)
    print(f"{label} run {i}: {dt:6.2f} s, peak RSS {peak / 2**20:7.1f} MiB", flush=True)

print(f"{label} SUMMARY: time mean {statistics.mean(times):.2f} s "
      f"(min {min(times):.2f}, max {max(times):.2f}), "
      f"peak RSS mean {statistics.mean(peaks):.1f} MiB (min {min(peaks):.1f}, max {max(peaks):.1f})")
