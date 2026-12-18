import json, os, tempfile, unittest
import Orbis
from orbis_memory import OrbisMemory
from orbis_automation import AgentRegistry, WorkflowQueue

class TestCompanyAndExecutionHooks(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.orig = (Orbis.DATA_FILE, Orbis.orbis_memory, Orbis.agent_registry, Orbis.workflow_queue)
        Orbis.DATA_FILE = os.path.join(self.tmp.name, "users.json")
        Orbis.orbis_memory = OrbisMemory(os.path.join(self.tmp.name, "mem.json"))
        Orbis.agent_registry = AgentRegistry(os.path.join(self.tmp.name, "agents.json"))
        Orbis.workflow_queue = WorkflowQueue(os.path.join(self.tmp.name, "wf.json"))
        users = {
            "emp@test.com": {"name": "Emp", "role": "employee", "is_admin": False},
            "usr@test.com": {"name": "Usr", "role": "user", "is_admin": False},
        }
        open(Orbis.DATA_FILE, "w", encoding="utf-8").write(json.dumps(users))
        self.client = Orbis.app.test_client()

    def tearDown(self):
        Orbis.DATA_FILE, Orbis.orbis_memory, Orbis.agent_registry, Orbis.workflow_queue = self.orig
        self.tmp.cleanup()

    def _login(self, email, is_admin=False):
        with self.client.session_transaction() as s:
            s["user"] = email
            s["is_admin"] = is_admin

    def test_company_page_role_views(self):
        self.assertEqual(self.client.get("/company").status_code, 302)

        self._login("usr@test.com", False)
        html_u = self.client.get("/company").get_data(as_text=True)
        self.assertIn("ROLE: USER", html_u)
        self.assertNotIn("Knowledge Brain", html_u)
        self.assertNotIn("Users &amp; Roles", html_u)

        self._login(Orbis.ADMIN_EMAIL, True)
        html_a = self.client.get("/company").get_data(as_text=True)
        self.assertIn("ROLE: ADMIN", html_a)
        self.assertIn("Users &amp; Roles", html_a)

    def test_users_role_endpoint(self):
        self._login("emp@test.com", False)
        r_forbid = self.client.post("/api/v1/users/role", json={"email": "usr@test.com", "role": "employee"})
        self.assertEqual(r_forbid.status_code, 403)

        self._login(Orbis.ADMIN_EMAIL, True)
        r_bad = self.client.post("/api/v1/users/role", json={"email": "usr@test.com", "role": "invalid"})
        self.assertEqual(r_bad.status_code, 400)

        r_ok = self.client.post("/api/v1/users/role", json={"email": "usr@test.com", "role": "employee"})
        self.assertEqual(r_ok.status_code, 200)
        saved = json.load(open(Orbis.DATA_FILE, encoding="utf-8"))
        self.assertEqual(saved["usr@test.com"]["role"], "employee")

    def test_workflow_execution_hook_and_traversal_guard(self):
        self._login("emp@test.com", False)
        wf_ok = self.client.post("/api/v1/workflows", json={"title": "Run Hello", "target": "hello.py"}).get_json()
        wf_bad = self.client.post("/api/v1/workflows", json={"title": "Escape", "target": "../Orbis.py"}).get_json()
        self.assertEqual(self.client.post(f"/api/v1/workflows/{wf_ok['id']}/decision", json={"decision": "approved"}).status_code, 403)

        self._login(Orbis.ADMIN_EMAIL, True)
        res_ok = self.client.post(f"/api/v1/workflows/{wf_ok['id']}/decision", json={"decision": "approved"}).get_json()
        self.assertEqual(res_ok["status"], "approved")
        self.assertTrue(res_ok["execution"]["ok"])

        res_bad = self.client.post(f"/api/v1/workflows/{wf_bad['id']}/decision", json={"decision": "approved"}).get_json()
        self.assertFalse(res_bad["execution"]["ok"])
        self.assertTrue(any(m.get("type") == "CYCLE" for m in Orbis.orbis_memory.load()))

if __name__ == "__main__":
    unittest.main()
