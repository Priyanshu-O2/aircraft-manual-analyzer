import json
import hashlib
from pathlib import Path
from app.core.config import settings


# Cache directory inside data folder
CACHE_DIR = settings.BASE_DIR / "data" / "cache"
CACHE_DIR.mkdir(parents=True, exist_ok=True)


def get_file_hash(file_path: str) -> str:
    """
    Generates a unique hash for a file based on its contents.
    If the file changes, the hash changes and cache is invalidated.

    Args:
        file_path: path to the file

    Returns:
        MD5 hash string of the file contents
    """
    hasher = hashlib.md5()

    with open(file_path, "rb") as f:
        # Read in chunks to handle large files
        while chunk := f.read(8192):
            hasher.update(chunk)

    return hasher.hexdigest()


def get_cache_path(file_path: str, parser_type: str) -> Path:
    """
    Returns the cache file path for a given document.

    Args:
        file_path: path to the original PDF
        parser_type: "ipc" or "item"

    Returns:
        Path to the cache JSON file
    """
    file_hash = get_file_hash(file_path)
    cache_filename = f"{parser_type}_{file_hash}.json"
    return CACHE_DIR / cache_filename


def load_cache(file_path: str, parser_type: str) -> dict | None:
    """
    Loads cached result for a document if it exists.

    Args:
        file_path: path to the original PDF
        parser_type: "ipc" or "item"

    Returns:
        Cached result dict if found, None if not cached
    """
    cache_path = get_cache_path(file_path, parser_type)

    if cache_path.exists():
        print(f"  Cache hit! Loading from {cache_path.name}")
        with open(cache_path, "r", encoding="utf-8") as f:
            return json.load(f)

    return None


def save_cache(file_path: str, parser_type: str, result: dict) -> None:
    """
    Saves parsed result to cache.

    Args:
        file_path: path to the original PDF
        parser_type: "ipc" or "item"
        result: the parsed result to cache
    """
    cache_path = get_cache_path(file_path, parser_type)

    with open(cache_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(f"  Saved to cache: {cache_path.name}")