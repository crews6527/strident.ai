"""Strident.AI: isolated task console release candidate."""
from pathlib import Path
import re

__version__ = "3.3.12"
_HEADING = re.compile(r"^## \[(\d+\.\d+\.\d+)\] - (\d{4}-\d{2}-\d{2})$", re.MULTILINE)


def changelog_entry(root=None):
    """Newest CHANGELOG.md release as (version, date); (None, None) when unreadable."""
    path = Path(root or Path(__file__).resolve().parent.parent) / "CHANGELOG.md"
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return None, None
    match = _HEADING.search(text)
    return (match.group(1), match.group(2)) if match else (None, None)
