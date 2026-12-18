from __future__ import annotations
from orbis_memory import OrbisMemory
import json, os, tempfile, threading
from datetime import datetime, timezone
from pathlib import Path

_LOCK = threading.RLock()
PRIMARY_FILE = Path(os.getenv("ORBIS_PRIMARY_MEMORY_FILE", ".orbis-primary-memory.json"))

def _now(): return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

class PrimaryMemory:
    def __init__(self, path=PRIMARY_FILE): self.path = Path(path).expanduser().resolve()

    def load(self):
        with _LOCK:
            if not self.path.exists(): return []
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
                return [x for x in data if isinstance(x, dict)] if isinstance(data, list) else []
            except Exception:
                return []

    def _save(self, rows):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=self.path.name + ".", suffix=".tmp", dir=str(self.path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(rows[-500:], f, ensure_ascii=False, indent=2); f.flush(); os.fsync(f.fileno())
            os.replace(tmp, self.path)
        finally:
            if os.path.exists(tmp): os.unlink(tmp)

    def record(self, kind, detail, sibling="system", meta=None):
        with _LOCK:
            rows = self.load()
            rec = {"ts": _now(), "kind": kind, "sibling": sibling, "detail": str(detail)[:2000], "meta": meta or {}}
            rows.append(rec); self._save(rows); OrbisMemory().append({'type': kind, 'sibling': sibling, 'detail': str(detail)[:160]}); return rec

    def remove(self, query):
        q = str(query).strip().casefold()
        if not q: return 0
        with _LOCK:
            rows = self.load()
            kept = [r for r in rows if q not in json.dumps(r, ensure_ascii=False).casefold()]
            removed = len(rows) - len(kept)
            if removed: self._save(kept)
            return removed

    def summary(self, limit=25):
        return "\n".join(f"[{r.get('ts','')[:19]}] ({r.get('sibling')}/{r.get('kind')}) {r.get('detail','')}" for r in self.load()[-limit:])
