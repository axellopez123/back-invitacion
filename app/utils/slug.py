import re
import unicodedata


def slugify(value: str) -> str:
    """Converts a family name into a clean URL-safe slug (e.g. 'Familia Pérez' -> 'familia-perez')."""
    normalized = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "-", normalized.lower()).strip("-")
    return cleaned or "familia"
