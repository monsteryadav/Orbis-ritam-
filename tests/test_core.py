import json
import tempfile
import unittest
from pathlib import Path
from orbis_memory import OrbisMemory
from orbis_automation import AgentRegistry, WorkflowQueue

class MemoryTests(unittest.TestCase):
    def test_preserves_existing_records_and_appends_atomically(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'memory.json'
            p.write_text(json.dumps([{'type': 'CHAT_FACT', 'content': 'existing'}]), encoding='utf-8')
            store = OrbisMemory(p)
            rec = store.append({'type': 'CHAT_FACT', 'content': 'new fact'})
            self.assertEqual(len(store.load()), 2)
            self.assertEqual(store.search('new fact')[0]['timestamp'], rec['timestamp'])

    def test_rejects_non_array_memory(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'memory.json'; p.write_text('{}', encoding='utf-8')
            with self.assertRaises(RuntimeError): OrbisMemory(p).load()

class AutomationTests(unittest.TestCase):
    def test_agent_registry_and_workflow_approval(self):
        with tempfile.TemporaryDirectory() as d:
            registry = AgentRegistry(Path(d) / 'agents.json')
            agent = registry.create('Invoice Auditor', skills=['parse'])
            self.assertTrue(registry.update(agent['id'], enabled=True)['enabled'])
            queue = WorkflowQueue(Path(d) / 'workflows.json')
            workflow = queue.submit('Review invoice')
            self.assertEqual(workflow['status'], 'pending_approval')
            decision = queue.decide(workflow['id'], True, 'admin', 'Verified')
            self.assertEqual(decision['status'], 'approved')
            with self.assertRaises(ValueError): queue.decide(workflow['id'], True, 'admin')

if __name__ == '__main__': unittest.main()
