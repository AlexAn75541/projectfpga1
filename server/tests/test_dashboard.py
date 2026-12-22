import unittest

import httpx

from server.bridge import State
from server.config import Config
from server.dashboard import create_app


class DashboardTests(unittest.IsolatedAsyncioTestCase):
    async def test_read_only_unicode_status_and_browser_rendering(self):
        state = State(Config(), "test")
        payload = "Tiếng Việt <script>alert(1)</script>"
        state.update(transcript=payload, timing=("stt_ms", 12))
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(state)),
                                     base_url="http://127.0.0.1:8765") as client:
            response = await client.get("/api/state")
            self.assertEqual(response.json()["transcript"], payload)
            self.assertEqual(response.json()["timings_ms"], {"stt_ms": 12})
            self.assertEqual(response.headers["cache-control"], "no-store")
            self.assertNotIn(payload, (await client.get("/")).text)
            js = (await client.get("/dashboard.js")).text
            self.assertIn("el.textContent = value", js)
            self.assertIn("pipeline_ms", js)
            self.assertIn("names[key] || key", js)
            self.assertEqual((await client.post("/api/state")).status_code, 405)
            self.assertEqual((await client.get("/docs")).status_code, 404)
            self.assertEqual((await client.get("/api/state", headers={"host": "outside.example"})).status_code, 400)
