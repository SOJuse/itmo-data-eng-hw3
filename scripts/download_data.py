# /// script
# requires-python = ">=3.11"
# ///
"""Скачивает датасет вакансий и архив JSON с Google Drive в DATA_DIR"""
import hashlib
import os
import sys
import urllib.request
from pathlib import Path

FILES = {
    "it_vacancies_2024.csv": "1rLEu3N2isIBhAkK1EcSJ2482ouOPAots",
    "hh.zip": "1ABEMVb1pbkCfn2fTq5OcFAV2B5dCHqEC",
}
URL = "https://drive.usercontent.google.com/download?id={}&export=download&confirm=t"

data_dir = Path(os.environ.get("DATA_DIR", "data"))
data_dir.mkdir(parents=True, exist_ok=True)

for name, file_id in FILES.items():
    path = data_dir / name
    if not path.exists():
        print(f"download {name}", file=sys.stderr)
        urllib.request.urlretrieve(URL.format(file_id), path)
    with path.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    print(f"{name} {path.stat().st_size} bytes sha256={digest}")
