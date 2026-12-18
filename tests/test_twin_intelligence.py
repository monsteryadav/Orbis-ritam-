import os, tempfile, unittest
from unittest.mock import patch
import primary_memory, orbis_twin_router

class TestTwinIntelligenceAndPrimaryMemory(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.orig_pm = primary_memory.PRIMARY_FILE
        primary_memory.PRIMARY_FILE = os.path.join(self.tmp.name, "primary.json")

    def tearDown(self):
        primary_memory.PRIMARY_FILE = self.orig_pm
        self.tmp.cleanup()

    def test_master_handshake_and_stealth(self):
        sess = {}
        with patch.dict(os.environ, {"ORBIS_MASTER_CODE": "satyam-secret-77"}):
            ok, msg = orbis_twin_router.check_master_command("master: wrong-code", sess)
            self.assertTrue(ok)
            self.assertFalse(sess.get("is_master"))

            ok, msg = orbis_twin_router.check_master_command("master: satyam-secret-77", sess)
            self.assertTrue(ok)
            self.assertTrue(sess.get("is_master"))
            self.assertIn("Satyam", msg)
            self.assertNotIn("satyam-secret-77", primary_memory.PrimaryMemory().summary())

            ok, msg = orbis_twin_router.check_master_command("lock", sess)
            self.assertFalse(sess.get("is_master"))

    def test_primary_memory_record_forget_and_dual_council(self):
        pm = primary_memory.PrimaryMemory()
        pm.record("APP_EVENT", "Deployed neon clock to 1525", "orbis")
        with patch.object(orbis_twin_router, "run_orbis_ai", return_value="Orbis reply"), patch.object(orbis_twin_router, "run_ritam_ai", return_value="Ritam reply"):
            both_out = orbis_twin_router.ask_twin("@both Audit agents", default_sibling="orbis", is_master=True)
            self.assertIn("Orbis (Code & Build)", both_out)
            self.assertIn("Ritam (Agents & Operations)", both_out)

            rem_out = orbis_twin_router.ask_twin("forget: neon clock", default_sibling="ritam", is_master=True)
            self.assertIn("Removed 1", rem_out)
            self.assertNotIn("neon clock", pm.summary())

if __name__ == "__main__":
    unittest.main()
