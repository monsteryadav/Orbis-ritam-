"""Ritam AI Engine — Agent Orchestrator & Commander Sibling serving Satyam."""
from orbis_intelligence import query_orbis
from orbis_memory import OrbisMemory
from primary_memory import PrimaryMemory
from orbis_automation import AgentRegistry, WorkflowQueue

RITAM_CONSTITUTION = (
    "You are Ritam, the Orchestrator & Agent Commander twin intelligence created by Satyam inside Orbis Ritam. "
    "You manage all registered AI agents, delegate tasks, and monitor workflows. Orbis is your code twin. Serve solely Satyam."
)

def run_ritam_ai(prompt, context="", is_master=False, memory_file=".orbis-memory.json"):
    agents = [a.get("name") for a in AgentRegistry().list()]
    wfs = [f"{w.get('title')}[{w.get('status')}]" for w in WorkflowQueue().list()[-5:]]
    full_ctx = f"{RITAM_CONSTITUTION}\nAgents: {agents}\nWorkflows: {wfs}\n{context}"
    reply = query_orbis(f"{full_ctx}\nUser: {prompt}", is_admin=is_master, memory_file=memory_file)
    PrimaryMemory().record("RITAM_REPLY", reply[:200], sibling="ritam")
    OrbisMemory(memory_file).append({"type": "RITAM_AI", "prompt": prompt[:120], "reply": reply[:200]})
    return reply
