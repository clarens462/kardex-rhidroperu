"""Private file storage root.

KARDEX_STORAGE_ROOT selects an installation's private folder (for example the isolated pilot, outside the repository).
Unset keeps the historical backend/storage location, so existing installations and stored relative paths are unchanged.
"""
import os
from pathlib import Path

_DEFAULT_ROOT = Path(__file__).resolve().parents[2] / 'storage'


def storage_root() -> Path:
    value = os.environ.get('KARDEX_STORAGE_ROOT', '').strip()
    return Path(value).resolve() if value else _DEFAULT_ROOT
