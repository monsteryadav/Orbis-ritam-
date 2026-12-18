"""Persistent agent registry and human-in-the-loop workflow state machine.

This module stores definitions and approval state. It deliberately does not
pretend to execute external business actions; adapters can be attached later.
"""
from __future__ import annotations
from orbis_memory import OrbisMemory
import json, os, tempfile, threading, uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_LOCK = threading.RLock()
AGENTS_FILE = Path(os.getenv("ORBIS_AGENTS_FILE", "orbis_agents.json"))
WORKFLOWS_FILE = Path(os.getenv("ORBIS_WORKFLOWS_FILE", "orbis_workflows.json"))


def _now(): return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

def _read(path):
    with _LOCK:
        if not path.exists(): return []
        try: data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc: raise RuntimeError(f"Cannot read {path}: {exc}") from exc
        if not isinstance(data, list): raise RuntimeError(f"{path} must contain a JSON array")
        return [x for x in data if isinstance(x, dict)]

def _write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2); f.flush(); os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

class AgentRegistry:
    def __init__(self, path=AGENTS_FILE): self.path = Path(path)
    def list(self): return _read(self.path)
    def create(self, name, description="", category="general", skills=None):
        name = str(name).strip()
        if not name or len(name) > 100: raise ValueError("Agent name must be 1-100 characters")
        skills = skills or []
        if not isinstance(skills, list) or len(skills) > 30: raise ValueError("skills must be a list of at most 30 items")
        record = {"id": uuid.uuid4().hex, "name": name, "description": str(description)[:2000],
                  "category": str(category)[:60], "skills": [str(s)[:80] for s in skills],
                  "enabled": False, "created_at": _now(), "updated_at": _now()}
        with _LOCK:
            items = self.list(); items.append(record); _write(self.path, items)
        OrbisMemory().append({"type": "AUTOMATION", "id": record.get("id", ""), "status": record.get("status", "active")})
        return record
    def update(self, agent_id, **changes):
        allowed = {"name", "description", "category", "skills", "enabled"}
        if set(changes) - allowed: raise ValueError("Unsupported agent fields")
        with _LOCK:
            items = self.list(); found = None
            for item in items:
                if item.get("id") == agent_id:
                    for key, value in changes.items():
                        if key == "enabled": value = bool(value)
                        elif key == "skills":
                            if not isinstance(value, list) or len(value) > 30: raise ValueError("skills must be a list of at most 30 items")
                            value = [str(s)[:80] for s in value]
                        elif key == "name":
                            value = str(value).strip()
                            if not value or len(value) > 100: raise ValueError("Invalid agent name")
                        else: value = str(value)[:2000]
                        item[key] = value
                    item["updated_at"] = _now(); found = item; break
            if found is None: return None
            _write(self.path, items); OrbisMemory().append({"type": "AGENT_UPDATE", "id": agent_id}); return found

class WorkflowQueue:
    def __init__(self, path=WORKFLOWS_FILE): self.path = Path(path)
    def list(self, status=None):
        items = _read(self.path)
        return [x for x in items if not status or x.get("status") == status]
    def submit(self, title, payload=None, requested_by="unknown", requires_approval=True):
        title = str(title).strip()
        if not title or len(title) > 160: raise ValueError("Workflow title must be 1-160 characters")
        item = {"id": uuid.uuid4().hex, "title": title, "payload": payload if isinstance(payload, dict) else {},
                "requested_by": str(requested_by)[:200], "status": "pending_approval" if requires_approval else "queued",
                "created_at": _now(), "updated_at": _now(), "decision": None}
        with _LOCK:
            items = self.list(); items.append(item); _write(self.path, items)
        OrbisMemory().append({"type": "WORKFLOW", "id": item["id"], "status": item["status"], "title": title})
        return item
    def decide(self, workflow_id, approved, reviewer, reason=""):
        with _LOCK:
            items = self.list(); found = None
            for item in items:
                if item.get("id") == workflow_id:
                    if item.get("status") != "pending_approval": raise ValueError("Only pending workflows can be reviewed")
                    item["status"] = "approved" if approved else "rejected"
                    item["decision"] = {"reviewer": str(reviewer)[:200], "reason": str(reason)[:2000], "decided_at": _now()}
                    item["updated_at"] = _now(); found = item; break
            if found is None: return None
            _write(self.path, items); OrbisMemory().append({"type": "DECISION", "id": workflow_id, "status": found["status"], "reviewer": reviewer}); return found

agents = AgentRegistry()
workflows = WorkflowQueue()
