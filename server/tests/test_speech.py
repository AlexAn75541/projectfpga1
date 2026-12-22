import asyncio
import base64
import io
import json
import os
import struct
import threading
import time
import unittest
import wave
from dataclasses import replace
from unittest.mock import patch

import httpx

from server.config import Config
from server.speech import Budget, Lemonade, Pipeline, SpeechError, format_screen_text, pcm_as_wav, wave_to_pcm


def budget(seconds: float = 10):
    return Budget(time.monotonic() + seconds, threading.Event())


class SpeechTests(unittest.TestCase):
    def test_pcm16_wav_round_trip_and_stereo_resampling(self):
        mono = b"\x00\x80\xff\x7f"
        self.assertEqual(wave_to_pcm(pcm_as_wav(mono)), mono)
        buf = io.BytesIO()
        with wave.open(buf, "wb") as writer:
            writer.setparams((2, 2, 24000, 0, "NONE", "not compressed"))
            writer.writeframes(struct.pack("<hhhhhh", 100, 300, 200, 400, 300, 500))
        self.assertEqual(struct.unpack("<hh", wave_to_pcm(buf.getvalue())), (233, 366))
        for bad in (b"NOT WAV", pcm_as_wav(b""), pcm_as_wav(mono)[:-1]):
            with self.assertRaises(SpeechError):
                wave_to_pcm(bad)

    def run_with_transport(self, handler):
        def streamed(request):
            response = handler(request)
            return httpx.Response(response.status_code, headers=response.headers,
                                  stream=httpx.ByteStream(response.content))

        return patch("server.speech.client_with", side_effect=lambda headers: httpx.AsyncClient(
            headers=headers, transport=httpx.MockTransport(streamed), trust_env=False, follow_redirects=False))

    def test_lemonade_stays_loopback_uses_documented_audio_shapes(self):
        calls = []

        def handler(req):
            self.assertEqual(req.url.host, "127.0.0.1")
            self.assertEqual(req.url.port, 13305)
            calls.append((req.method, req.url.path))
            if req.url.path.endswith("/system-info"):
                return httpx.Response(200, json={"recipes": {
                    "flm": {"default_backend": "npu", "backends": {"npu": {"state": "installed"}}},
                    "kokoro": {"default_backend": "cpu", "backends": {"cpu": {"state": "installed"}}}}})
            if req.url.path.endswith("/whisper-v3-turbo-FLM"):
                return httpx.Response(200, json={"downloaded": True, "recipe": "flm", "labels": ["transcription"]})
            if req.url.path.endswith("/kokoro-v1"):
                return httpx.Response(200, json={"downloaded": True, "recipe": "kokoro", "labels": ["tts"]})
            if req.url.path.endswith("/audio/transcriptions"):
                self.assertIn("multipart/form-data", req.headers["Content-Type"])
                self.assertIn(b'filename="capture.wav"', req.content)
                self.assertIn(pcm_as_wav(b"\x01\x02"), req.content)
                return httpx.Response(200, json={"text": "Tiếng Việt"})
            if req.url.path.endswith("/audio/speech"):
                self.assertEqual(json.loads(req.content), {"model": "kokoro-v1", "input": "Tiếng Việt",
                                                          "response_format": "wav", "voice": "af_sky"})
                return httpx.Response(200, content=pcm_as_wav(b"\x03\x04"))
            self.fail(f"Unexpected request: {req.url.path}")

        config = replace(Config(), tts="kokoro", kokoro_voice="af_sky")
        updates = []
        with self.run_with_transport(handler):
            result = Pipeline(config, "local").run(b"\x01\x02", budget(), lambda **x: updates.append(x))
        self.assertEqual(result, ("UNTRANSLATED: Tiếng Việt", b"\x03\x04"))
        self.assertNotIn({"stage": "translation"}, updates)
        self.assertTrue(any(u.get("timing", (None,))[0] == "pipeline_ms" for u in updates))
        self.assertEqual([path for method, path in calls if method == "POST"],
                         ["/api/v1/audio/transcriptions", "/api/v1/audio/speech"])

    def test_preload_checks_readiness_and_refuses_missing_model(self):
        loaded = []
        downloaded = True

        def handler(req):
            if req.url.path.endswith("/system-info"):
                return httpx.Response(200, json={"recipes": {
                    "flm": {"default_backend": "npu", "backends": {"npu": {"state": "installed"}}}}})
            if req.method == "GET":
                return httpx.Response(200, json={"downloaded": downloaded, "recipe": "flm", "labels": ["transcription", "chat"]})
            if req.url.path.endswith("/load"):
                body = json.loads(req.content)
                loaded.append((body["model_name"], body.get("pinned", False)))
                return httpx.Response(200, json={"status": "success"})
            self.fail(f"Unexpected request: {req.method} {req.url.path}")

        cfg = replace(Config(), translation="lemonade", translation_model="demo-local-flm", tts="sapi")
        pipe = Pipeline(cfg, "local")
        with self.run_with_transport(handler), patch.object(pipe, "warmup") as warm:
            pipe.preload(budget())
            self.assertEqual(loaded, [(cfg.stt_model, True), ("demo-local-flm", True)])
            warm.assert_called_once()

        loaded.clear()
        pipe_unpinned = Pipeline(cfg, "local")
        with self.run_with_transport(handler), patch.object(pipe_unpinned, "warmup"):
            pipe_unpinned.preload(budget(), pin=False)
            self.assertEqual(loaded, [(cfg.stt_model, False), ("demo-local-flm", False)])

        loaded.clear()
        downloaded = False
        pipe2 = Pipeline(cfg, "local")
        with self.run_with_transport(handler), self.assertRaises(SpeechError):
            pipe2.preload(budget())
        self.assertEqual(loaded, [])

    def test_local_flm_translation_sends_only_complete_translation_to_tts(self):
        defaults = Config()
        self.assertEqual((defaults.source_language, defaults.target_language), ("vi-VN", "en-US"))
        self.assertEqual(defaults.translation, "placeholder")
        config = replace(defaults, translation="lemonade", translation_model="demo-local-flm").validate()
        transcript, english = "Xin chào!", "Hello!"
        for finish in ("stop", "length"):
            calls = []

            def handler(request):
                self.assertEqual(request.url.host, "127.0.0.1")
                path = request.url.path
                if path.endswith("/system-info"):
                    return httpx.Response(200, json={"recipes": {"flm": {
                        "default_backend": "npu", "backends": {"npu": {"state": "installed"}}}}})
                if path.endswith("/models/demo-local-flm"):
                    return httpx.Response(200, json={"recipe": "flm", "downloaded": True, "labels": ["chat"]})
                self.assertEqual(path, "/api/v1/chat/completions")
                payload = json.loads(request.content)
                self.assertEqual(payload["model"], config.translation_model)
                self.assertEqual(payload["messages"][1], {"role": "user", "content": transcript})
                self.assertIn("English", payload["messages"][0]["content"])
                self.assertNotIn("tools", payload)
                self.assertFalse(payload["stream"])
                calls.append(path)
                return httpx.Response(200, json={"choices": [{"finish_reason": finish,
                                                              "message": {"content": english}}]})

            pcm = b"\x01\x02"
            pipeline = Pipeline(config, "local")
            limit = budget()
            with self.run_with_transport(handler), patch.object(pipeline.engine, "transcribe", return_value=transcript), \
                 patch.object(pipeline.engine, "synthesize", return_value=pcm_as_wav(pcm)) as tts:
                if finish == "stop":
                    self.assertEqual(pipeline.run(pcm, limit, lambda **_: None), ("IN: Xin chao! | OUT: Hello!", pcm))
                    tts.assert_called_once_with(limit, english)
                else:
                    with self.assertRaises(SpeechError):
                        pipeline.run(pcm, limit, lambda **_: None)
                    tts.assert_not_called()
            self.assertEqual(calls, ["/api/v1/chat/completions"])

    def test_missing_models_cloud_catalog_and_redirect_never_post_audio(self):
        system = {"recipes": {"flm": {"default_backend": "npu", "backends": {"npu": {"state": "installed"}}}}}
        for response in (
            httpx.Response(200, json={"downloaded": False, "recipe": "flm", "labels": ["transcription"]}),
            httpx.Response(200, json={"downloaded": True, "recipe": "cloud", "labels": ["transcription"]}),
            httpx.Response(307, headers={"Location": "https://invalid.example/models"}),
        ):
            def handler(req):
                self.assertEqual(req.url.host, "127.0.0.1")
                self.assertEqual(req.method, "GET")
                return httpx.Response(200, json=system) if req.url.path.endswith("/system-info") else response

            with self.run_with_transport(handler), self.assertRaises(SpeechError):
                Lemonade(Config()).transcribe(budget(), b"\0\0")

    def test_http_cancelled_while_waiting_for_headers(self):
        started = threading.Event()
        left = threading.Event()
        limit = budget()

        async def handler(_):
            started.set()
            try:
                await asyncio.sleep(9)
            finally:
                left.set()

        def cancel():
            if started.wait(1):
                limit.cancelled.set()

        cancel_thread = threading.Thread(target=cancel)
        cancel_thread.start()
        try:
            with patch("server.speech.client_with", side_effect=lambda _: httpx.AsyncClient(
                    transport=httpx.MockTransport(handler))):
                with self.assertRaisesRegex(SpeechError, "cancelled"):
                    Lemonade(Config()).get(limit, "/health")
            self.assertTrue(left.is_set())
            self.assertGreater(limit.deadline - time.monotonic(), 7)
        finally:
            cancel_thread.join()

    def test_google_opt_in_request_shapes(self):
        with patch.dict(os.environ, {"GOOGLE_CLOUD_ACCESS_TOKEN": ""}):
            with self.assertRaisesRegex(ValueError, "GOOGLE_CLOUD_ACCESS_TOKEN"):
                Pipeline(Config(), "google")
        hosts = []
        audio = b"\x11\x22"

        def handler(req):
            hosts.append(req.url.host)
            self.assertEqual(req.headers["Authorization"], "Bearer test-token")
            self.assertEqual(req.headers["x-goog-user-project"], "quota-project")
            body = json.loads(req.content)
            if req.url.host == "speech.googleapis.com":
                self.assertEqual(base64.b64decode(body["audio"]["content"]), audio)
                self.assertEqual(body["config"]["sampleRateHertz"], 16000)
                self.assertEqual(body["config"]["languageCode"], "vi-VN")
                return httpx.Response(200, json={"results": [{"alternatives": [{"transcript": "Xin chào"}]}]})
            if req.url.host == "translation.googleapis.com":
                self.assertEqual(body, {"q": "Xin chào", "format": "text", "source": "vi", "target": "en"})
                return httpx.Response(200, json={"data": {"translations": [{"translatedText": "Hello"}]}})
            self.assertEqual(body["input"]["text"], "Hello")
            self.assertEqual(body["voice"]["languageCode"], "en-US")
            return httpx.Response(200, json={"audioContent": base64.b64encode(pcm_as_wav(audio)).decode()})

        with patch.dict(os.environ, {"GOOGLE_CLOUD_ACCESS_TOKEN": "test-token",
                                     "GOOGLE_CLOUD_QUOTA_PROJECT": "quota-project"}):
            with self.run_with_transport(handler):
                result = Pipeline(Config(), "google").run(audio, budget(), lambda **_: None)
        self.assertEqual(result, ("IN: Xin chao | OUT: Hello", audio))
        self.assertEqual(hosts, ["speech.googleapis.com", "translation.googleapis.com", "texttospeech.googleapis.com"])

    def test_screen_text_orders_input_and_output_and_preserves_both_when_long(self):
        self.assertEqual(format_screen_text("Đã nghe rõ!", "Heard you clearly!"), "IN: Da nghe ro! | OUT: Heard you clearly!")
        self.assertEqual(format_screen_text("Xin chào!", "Hello!", mode="output"), "Hello!")

        long_in = " ".join(["tieng"] * 50)
        short_out = "Done."
        formatted = format_screen_text(long_in, short_out, mode="both", limit=192)
        self.assertLessEqual(len(formatted), 192)
        self.assertTrue(formatted.startswith("IN: "))
        self.assertIn("... | OUT: Done.", formatted)
        self.assertLess(formatted.index("IN: "), formatted.index(" | OUT: "))
        self.assertTrue(all(32 <= ord(ch) <= 126 for ch in formatted))

        both_long = format_screen_text("a " * 120, "b " * 120, mode="both", limit=192)
        self.assertLessEqual(len(both_long), 192)
        self.assertIn("... | OUT: ", both_long)
        self.assertTrue(both_long.endswith("..."))

    def test_lemonade_caches_readiness_and_invalidates_on_post_error(self):
        meta_calls = 0
        fail_next = False

        def handler(req):
            nonlocal meta_calls
            if req.method == "GET":
                meta_calls += 1
                if req.url.path.endswith("/system-info"):
                    return httpx.Response(200, json={"recipes": {
                        "flm": {"default_backend": "npu", "backends": {"npu": {"state": "installed"}}}}})
                return httpx.Response(200, json={"downloaded": True, "recipe": "flm", "labels": ["transcription"]})
            if fail_next:
                return httpx.Response(503, json={"error": "reloading"})
            return httpx.Response(200, json={"text": "Xin chào"})

        engine = Lemonade(Config())
        with self.run_with_transport(handler):
            self.assertEqual(engine.transcribe(budget(), b"\x01\x02"), "Xin chào")
            self.assertEqual(meta_calls, 2)
            self.assertEqual(engine.transcribe(budget(), b"\x01\x02"), "Xin chào")
            self.assertEqual(meta_calls, 2)
            fail_next = True
            with self.assertRaises(SpeechError):
                engine.transcribe(budget(), b"\x01\x02")
            fail_next = False
            self.assertEqual(engine.transcribe(budget(), b"\x01\x02"), "Xin chào")
            self.assertEqual(meta_calls, 4)

    @unittest.skipUnless(os.name == "nt", "requires Windows SAPI")
    def test_sapi_synthetic_text_to_pcm_without_playback(self):
        from server import speech

        try:
            first = speech.sapi_wave("VoiceBridge: Tiếng Việt", "", budget(30))
            pid1 = speech._sapi_worker.proc.pid
            second = speech.sapi_wave("Hello from persistent SAPI.", "", budget())
            pid2 = speech._sapi_worker.proc.pid
            self.assertEqual(pid1, pid2)
            for raw in (first, second):
                with wave.open(io.BytesIO(raw), "rb") as wav:
                    self.assertEqual((wav.getnchannels(), wav.getsampwidth(), wav.getframerate()), (1, 2, 16000))
                self.assertTrue(wave_to_pcm(raw))
            cancelled = Budget(time.monotonic() + 10, threading.Event())
            cancelled.cancelled.set()
            with self.assertRaisesRegex(SpeechError, "cancelled"):
                speech.sapi_wave("Should not run", "", cancelled)
        finally:
            speech.close_sapi_worker()
            self.assertIsNone(speech._sapi_worker)
