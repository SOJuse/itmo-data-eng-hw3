"""Наивный вариант для сравнения: весь CSV из S3 в память pandas, дальше Counter"""
import io
import itertools
import os
import time
from collections import Counter

import pandas as pd

from hhmr import s3
from hhmr.variant import is_variant, parse_skills

t0 = time.perf_counter()
os.environ.setdefault("NO_PROXY", "*")
body = s3.client().get_object(Bucket=s3.BUCKET, Key=s3.CSV_KEY)["Body"].read()
df = pd.read_csv(io.BytesIO(body), dtype=str, keep_default_na=False)
del body
print(f"read {len(df)} rows in {time.perf_counter() - t0:.1f} s")

fe = df[[is_variant(r, n) for r, n in zip(df["role"], df["name"])]]
counts = {1: Counter(), 2: Counter(), 3: Counter()}
for raw in fe["key_skills"]:
    skills = parse_skills(raw)
    for k in (1, 2, 3):
        counts[k].update(itertools.combinations(skills, k))
for k, c in counts.items():
    top = c.most_common(1)[0]
    print(f"k={k}: {len(c)} keys, sum {sum(c.values())}, top {' + '.join(top[0])} = {top[1]}")
print(f"variant vacancies {len(fe)}, done {time.perf_counter() - t0:.1f} s")
