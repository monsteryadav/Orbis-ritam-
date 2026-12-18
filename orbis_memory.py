"""Durable, thread-safe JSON memory for Orbis Ritam.

The existing append-only JSON history format is preserved. Writes are atomic so
an interrupted process cannot leave a half-written memory file.
"""
from __future__ import annotations
import json, os, tempfile, threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_LOCK = threading.RLock()
DEFAULT_MEMORY_FILE = os.getenv("ORBIS_MEMORY_FILE", ".orbis-memory.json")


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


class OrbisMemory:
    def __init__(self, path: str | os.PathLike | None = None):
        self.path = Path(path or DEFAULT_MEMORY_FILE).expanduser().resolve()

    def load(self) -> list[dict[str, Any]]:
        with _LOCK:
            if not self.path.exists():
                return []
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                raise RuntimeError(f"Cannot read Orbis memory at {self.path}: {exc}") from exc
            if not isinstance(data, list):
                raise RuntimeError("Orbis memory must be a JSON array of records")
            return [x for x in data if isinstance(x, dict)]

    def append(self, entry: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(entry, dict):
            raise TypeError("Memory entry must be an object")
        with _LOCK:
            history = self.load()
            record = {"timestamp": _utc_now(), **entry}
            history.append(record)
            self._atomic_write(history)
            return record

    def search(self, query: str, limit: int = 20) -> list[dict[str, Any]]:
        terms = [t for t in query.casefold().split() if t]
        if not terms:
            return self.load()[-max(1, min(limit, 100)):]
        matches = []
        for item in reversed(self.load()):
            haystack = json.dumps(item, ensure_ascii=False).casefold()
            if all(term in haystack for term in terms):
                matches.append(item)
                if len(matches) >= max(1, min(limit, 100)):
                    break
        return list(reversed(matches))

    def _atomic_write(self, data: list[dict[str, Any]]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=self.path.name + ".", suffix=".tmp", dir=str(self.path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(data, stream, ensure_ascii=False, indent=2)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(tmp, self.path)
        finally:
            try:
                if os.path.exists(tmp): os.unlink(tmp)
            except OSError:
                pass


memory = OrbisMemory()

def load_memory(): return memory.load()
def save_memory(entry): return memory.append(entry)
def search_memory(query, limit=20): return memory.search(query, limit)
