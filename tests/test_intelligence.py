import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import orbis_intelligence

class FakeResponse:
    def __init__(self, payload): self.payload = payload
    def __enter__(self): return self
    def __exit__(self, *args): return False
    def read(self): return json.dumps(self.payload).encode()

class IntelligenceTests(unittest.TestCase):
    def test_missing_key_fails_closed_without_fallback(self):
        with patch.dict(os.environ, {"GEMINI_API_KEY": "", "ORBIS_API_KEY": ""}, clear=False), patch.object(orbis_intelligence.urllib.request, 'urlopen') as call:
            result = orbis_intelligence.query_orbis('hello')
            self.assertIn('offline', result)
            call.assert_not_called()

    def test_system_instruction_and_project_memory_are_sent(self):
        with tempfile.TemporaryDirectory() as d:
            memory = Path(d) / '.orbis-memory.json'
            memory.write_text(json.dumps([{"type": "CHAT_FACT", "content": "Creator set in test"}]), encoding='utf-8')
            fake = FakeResponse({"candidates": [{"content": {"parts": [{"text": "Verified answer"}]}}]})
            with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}), patch.object(orbis_intelligence.urllib.request, 'urlopen', return_value=fake) as call:
                result = orbis_intelligence.query_orbis('Who created this?', memory_file=str(memory))
            self.assertEqual(result, 'Verified answer')
            request = call.call_args.args[0]
            body = json.loads(request.data)
            self.assertIn('created by', body['system_instruction']['parts'][0]['text'])
            self.assertIn('Creator set in test', body['contents'][0]['parts'][0]['text'])
            self.assertEqual(request.get_header('X-goog-api-key'), 'test-key')

if __name__ == '__main__': unittest.main()
