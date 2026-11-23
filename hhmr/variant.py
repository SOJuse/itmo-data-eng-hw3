"""Вариант 8: Программист, разработчик Frontend

роль «Программист, разработчик» и в названии
- frontend в любом написании, или
- React / Vue / Angular без признаков мобильной, fullstack или бэкенд-вакансии
"""
import re

ROLE = "Программист, разработчик"
# пробелы перечислены явно: \s в Python шире, чем в RE2 у DuckDB
FRONTEND_RE = re.compile(r"front[ \t\-–_]*end|фронт[ \t\-–]*[еэ]нд")
FRAMEWORK_RE = re.compile(r"react|vue|angular")
NOT_FRONTEND_RE = re.compile(
    r"native|mobile|мобильн|\bios\b|android|flutter|swift|kotlin"
    r"|full[ \t\-–_]*stack|фул+[ \t\-–]*стек"
    r"|back[ \t\-–_]*end|б[эе]к[ \t\-–]*[еэ]нд|node|nest"
    r"|python|django|php|laravel|symfony|\.net|\bnet\b|[cс]#|\bjava\b|golang|\bgo\b|ruby|rails|spring|1с|bitrix|битрикс",
    re.ASCII,  # \b по ASCII-буквам, как в RE2 у DuckDB
)
_WS = re.compile(r"[ \t\n\r\f\v]+")


def is_variant(role: str, name: str) -> bool:
    if role != ROLE:
        return False
    low = name.lower()
    if FRONTEND_RE.search(low):
        return True
    return FRAMEWORK_RE.search(low) is not None and NOT_FRONTEND_RE.search(low) is None


def parse_skills(raw: str) -> list[str]:
    """'React; TypeScript; react' -> ['react', 'typescript'], без дублей, по алфавиту"""
    skills = {_WS.sub(" ", s).strip(" ").lower() for s in raw.split(";")}
    skills.discard("")
    return sorted(skills)
