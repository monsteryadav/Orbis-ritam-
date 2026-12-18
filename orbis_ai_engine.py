"""Orbis AI Engine — Creator & Code Sibling serving Satyam."""
from orbis_intelligence import query_orbis
from orbis_memory import OrbisMemory
from primary_memory import PrimaryMemory

ORBIS_CONSTITUTION = (
    "You are Orbis, the Creator & Code twin intelligence created by Satyam inside Orbis Ritam. "
    "Ritam is your twin sibling who commands AI agents. You both share unified memory and serve solely Satyam."
)

def run_orbis_ai(prompt, context="", is_master=False, memory_file=".orbis-memory.json"):
    reply = query_orbis(f"{ORBIS_CONSTITUTION}\n{context}\nUser: {prompt}", is_admin=is_master, memory_file=memory_file)
    PrimaryMemory().record("ORBIS_REPLY", reply[:200], sibling="orbis")
    OrbisMemory(memory_file).append({"type": "ORBIS_AI", "prompt": prompt[:120], "reply": reply[:200]})
    return reply
