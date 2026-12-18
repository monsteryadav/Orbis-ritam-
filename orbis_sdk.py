"""Python SDK for Orbis Ritam's append-only project memory."""
import subprocess
from orbis_memory import OrbisMemory

class OrbisRitamSDK:
    def __init__(self, memory_file=".orbis-memory.json"):
        self.memory = OrbisMemory(memory_file)
        self.memory_file = str(self.memory.path)

    def get_git_context(self):
        def git(*args):
            return subprocess.check_output(["git", *args], stderr=subprocess.DEVNULL, text=True).strip()
        try:
            return {"branch": git("rev-parse", "--abbrev-ref", "HEAD"),
                    "commit": git("rev-parse", "--short", "HEAD"),
                    "dirty": bool(git("status", "--porcelain"))}
        except (OSError, subprocess.CalledProcessError):
            return {"branch": "no-git", "commit": "none", "dirty": False}

    def load(self): return self.memory.load()

    def record(self, entry):
        if not isinstance(entry, dict): raise TypeError("entry must be a dictionary")
        return self.memory.append({"git": self.get_git_context(), **entry})

    def note(self, content, source="python-sdk"):
        return self.record({"type": "CHAT_FACT", "source": source, "content": str(content)})

    def cycle(self, step, output, status="SUCCESS"):
        return self.record({"type": "CYCLE", "step": step, "status": status, "output": output})

    def ask(self, query, limit=20): return self.memory.search(query, limit)
