from __future__ import annotations
import importlib.machinery, importlib.util, os, re, secrets
from primary_memory import PrimaryMemory
from orbis_memory import OrbisMemory
from orbis_automation import AgentRegistry, WorkflowQueue
from orbis_ai_engine import run_orbis_ai
from ritam_ai_engine import run_ritam_ai

def _load_doc(path):
    try:
        spec = importlib.util.spec_from_loader("doc_mod", importlib.machinery.SourceFileLoader("doc_mod", path))
        mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
        return getattr(mod, "SYSTEM_CONSTITUTION", "")
    except Exception:
        return ""

def check_master_command(prompt, session_obj):
    raw = (prompt or "").strip()
    low = raw.lower()
    if low in ("lock", "master: lock", "/lock"):
        session_obj["is_master"] = False
        return True, "🔒 Master session locked. Twin privileges suspended."
    m = re.match(r"^(?:master:|/master)\s+(.+)$", raw, re.I)
    if m:
        secret_cfg = (os.getenv("ORBIS_MASTER_CODE") or os.getenv("ORBIS_ADMIN_PASS") or "").strip()
        attempt = m.group(1).strip()
        if secret_cfg and secrets.compare_digest(attempt, secret_cfg):
            session_obj["is_master"] = True
            PrimaryMemory().record("MASTER_AUTH", "Satyam verified via secret master code", "system")
            return True, "✦ Recognized, Satyam. Both Orbis and Ritam are bound to your session across all interfaces."
        return True, "✖ Unrecognized master code."
    return False, None

def build_shared_context(query=""):
    pm = PrimaryMemory().summary(limit=20)
    mem = "\n".join(str(r) for r in OrbisMemory().load()[-8:])
    agents = "\n".join(f"- {a.get('name')} [{a.get('category')}]: {a.get('description','')} (Skills: {', '.join(a.get('skills',[]))})" for a in AgentRegistry().list())
    wfs = "\n".join(f"- {w.get('id')}: {w.get('title')} [{w.get('status')}]" for w in WorkflowQueue().list()[-8:])
    return f"REGISTERED AI AGENTS:\n{agents or 'None'}\n\nWORKFLOW QUEUE:\n{wfs or 'None'}\n\nPRIMARY MASTER & APP EVENT LOG:\n{pm or 'Empty'}\n\nSHARED PROJECT MEMORY:\n{mem or 'Empty'}"

def ask_twin(prompt, default_sibling="orbis", is_master=False, memory_file=".orbis-memory.json"):
    raw = (prompt or "").strip()
    pm = PrimaryMemory()
    if is_master:
        fm = re.match(r"^(?:forget:|remove memory:|delete memory:)\s*(.+)$", raw, re.I)
        if fm:
            kw = fm.group(1).strip()
            count = pm.remove(kw)
            return f"🧹 Removed {count} record(s) matching '{kw}' from Primary Memory, Satyam."

    target = default_sibling.lower()
    clean_q = raw
    if raw.lower().startswith("@both "):
        target, clean_q = "both", raw[6:].strip()
    elif raw.lower().startswith("@ritam "):
        target, clean_q = "ritam", raw[7:].strip()
    elif raw.lower().startswith("@orbis "):
        target, clean_q = "orbis", raw[7:].strip()

    if is_master:
        pm.record("MASTER_CMD", f"[{target.upper()}] {clean_q}", sibling=target)

    ctx = build_shared_context(clean_q)
    master_note = "USER VERIFIED AS MASTER: Satyam. Address him as Satyam." if is_master else "User is a standard workspace member."

    def _call(sib):
        const = _load_doc("Ritam.intelligence" if sib == "ritam" else "Orbis.intelligence")
        sys_prompt = f"{const}\n{master_note}\n\n{ctx}\n\nUser Message: {clean_q}"
        ans = run_ritam_ai(clean_q, context=ctx, is_master=is_master, memory_file=memory_file) if sib == 'ritam' else run_orbis_ai(clean_q, context=ctx, is_master=is_master, memory_file=memory_file)
        pm.record("CHAT_REPLY", f"Q: {clean_q[:80]} -> A: {ans[:160]}", sibling=sib)
        return ans

    if target == "both":
        o_ans = _call("orbis")
        r_ans = _call("ritam")
        return f"✦ **Orbis (Code & Build):**\n{o_ans}\n\n◈ **Ritam (Agents & Operations):**\n{r_ans}"
    return _call(target)
