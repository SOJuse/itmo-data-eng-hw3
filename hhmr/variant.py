"""Вариант 8: Программист, разработчик Frontend"""
import re

ROLE = "Программист, разработчик"
# frontend, front-end, front end, фронтенд, фронт-энд
# пробелы перечислены явно: \s в Python шире, чем в RE2 у DuckDB
NAME_RE = re.compile(r"front[ \t\-–_]*end|фронт[ \t\-–]*[еэ]нд")
_WS = re.compile(r"[ \t\n\r\f\v]+")


def is_variant(role: str, name: str) -> bool:
    return role == ROLE and NAME_RE.search(name.lower()) is not None


def parse_skills(raw: str) -> list[str]:
    """'React; TypeScript; react' -> ['react', 'typescript'], без дублей, по алфавиту"""
    skills = {_WS.sub(" ", s).strip(" ").lower() for s in raw.split(";")}
    skills.discard("")
    return sorted(skills)
