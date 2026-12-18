import glob, os, py_compile, subprocess, tempfile, unittest
import Orbis, orbis_servers, primary_memory
from orbis_memory import OrbisMemory
from orbis_automation import AgentRegistry, WorkflowQueue
from orbis_sdk import OrbisRitamSDK

class TestFullProjectEndToEnd(unittest.TestCase):
    def test_01_all_python_and_js_syntax(self):
        for py_file in glob.glob("*.py") + glob.glob("tests/*.py"):
            py_compile.compile(py_file, doraise=True)
        for js_file in ("orbis-ritam.js", "sdk/index.js", "sdk/ui.js"):
            r = subprocess.run(["node", "--check", js_file], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)

    def test_02_servers_2515_security_and_1525_sandbox(self):
        c2515 = orbis_servers.app_2515.test_client()
        self.assertEqual(c2515.get("/.env").status_code, 403)
        self.assertEqual(c2515.get("/users.json").status_code, 403)
        self.assertEqual(c2515.get("/").status_code, 200)

        c1525 = orbis_servers.app_1525.test_client()
        orbis_servers.set_sandbox_html("<h1>Full Project Test 1525</h1>")
        self.assertIn("Full Project Test 1525", c1525.get("/").get_data(as_text=True))

    def test_03_sdk_and_routes_health(self):
        with tempfile.TemporaryDirectory() as d:
            sdk = OrbisRitamSDK(os.path.join(d, "sdk_mem.json"))
            sdk.note("Full project check")
            self.assertEqual(len(sdk.ask("project")), 1)
        c = Orbis.app.test_client()
        self.assertEqual(c.get("/").status_code, 200)
        self.assertEqual(c.get("/api/v1/health").status_code, 200)
        self.assertEqual(c.get("/servers").status_code, 302)

if __name__ == "__main__":
    unittest.main()
