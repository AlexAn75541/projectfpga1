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
from server.speech import (
    Budget,
    FAULTY_LCD_TEXT,
    FAULTY_NOTICE,
    FAULTY_SILENCE_PCM,
    Lemonade,
    Pipeline,
    SpeechError,
    format_screen_text,
    pcm_as_wav,
    wave_to_pcm,
)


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
            if req.url.path.endswith("/hy-mt3-flash-1.8b-FLM"):
                return httpx.Response(200, json={"downloaded": True, "recipe": "flm", "labels": ["chat"]})
            if req.url.path.endswith("/kokoro-v1"):
                return httpx.Response(200, json={"downloaded": True, "recipe": "kokoro", "labels": ["tts"]})
            if req.url.path.endswith("/audio/transcriptions"):
                self.assertIn("multipart/form-data", req.headers["Content-Type"])
                self.assertIn(b'filename="capture.wav"', req.content)
                self.assertIn(pcm_as_wav(b"\x01\x02"), req.content)
                return httpx.Response(200, json={"text": "Tiếng Việt"})
            if req.url.path.endswith("/chat/completions"):
                return httpx.Response(200, json={"choices": [{"finish_reason": "stop", "message": {"content": "Vietnamese"}}]})
            if req.url.path.endswith("/audio/speech"):
                self.assertEqual(json.loads(req.content), {"model": "kokoro-v1", "input": "Vietnamese",
                                                          "response_format": "pcm", "voice": "af_sky"})
                return httpx.Response(200, content=b"\x03\x04\x05\x06\x07\x08")
            self.fail(f"Unexpected request: {req.url.path}")

        config = replace(Config(), tts="kokoro", kokoro_voice="af_sky", lemonade_startup="asis")
        updates = []
        with self.run_with_transport(handler):
            result = Pipeline(config, "local").run(b"\x01\x02", budget(), lambda **x: updates.append(x))
        self.assertEqual(result, ("VI: Tieng Viet  EN: Vietnamese  ", b"\xae\x04[\x07"))
        self.assertIn({"stage": "translation"}, updates)
        self.assertTrue(any(u.get("timing", (None,))[0] == "pipeline_ms" for u in updates))
        self.assertEqual([path for method, path in calls if method == "POST"],
                         ["/api/v1/audio/transcriptions", "/api/v1/chat/completions", "/api/v1/audio/speech"])

    def test_preload_checks_readiness_and_startup_modes(self):
        loaded = []
        downloaded = True

        def handler(req):
            if req.url.path.endswith("/system-info"):
                return httpx.Response(200, json={"recipes": {
                    "flm": {"default_backend": "npu", "backends": {"npu": {"state": "installed"}}}}})
            if req.method == "GET":
                return httpx.Response(200, json={"downloaded": downloaded, "recipe": "flm", "labels": ["transcription", "chat"]})
            if req.url.path.endswith("/load"):
                loaded.append(json.loads(req.content))
                return httpx.Response(200, json={"status": "success"})
            self.fail(f"Unexpected request: {req.method} {req.url.path}")

        # Auto mode: pinned=True, ctx_size=2048 on chat, flm_args="--pmode turbo"
        cfg_auto = replace(Config(), translation_model="demo-local-flm", tts="sapi", lemonade_startup="auto")
        pipe_auto = Pipeline(cfg_auto, "local")
        with self.run_with_transport(handler), patch.object(pipe_auto, "warmup") as warm:
            pipe_auto.preload(budget())
            self.assertEqual(loaded, [
                {"model_name": cfg_auto.stt_model, "pinned": True, "flm_args": "--pmode turbo"},
                {"model_name": "demo-local-flm", "pinned": True, "ctx_size": 2048, "flm_args": "--pmode turbo"},
            ])
            warm.assert_called_once()

        # As-is mode: bare model_name only
        loaded.clear()
        cfg_asis = replace(Config(), translation_model="demo-local-flm", tts="sapi", lemonade_startup="asis")
        pipe_asis = Pipeline(cfg_asis, "local")
        with self.run_with_transport(handler), patch.object(pipe_asis, "warmup"):
            pipe_asis.preload(budget())
            self.assertEqual(loaded, [
                {"model_name": cfg_asis.stt_model},
                {"model_name": "demo-local-flm"},
            ])

        # Custom mode with explicit ctx_size, flm_args, pin=False, save_options=True
        loaded.clear()
        cfg_custom = replace(
            Config(),
            translation_model="demo-local-flm",
            tts="sapi",
            lemonade_startup="custom",
            lemonade_ctx_size=4096,
            lemonade_flm_args="--pmode balanced --q-len 8",
            lemonade_pin=False,
            lemonade_save_options=True,
        )
        pipe_custom = Pipeline(cfg_custom, "local")
        with self.run_with_transport(handler), patch.object(pipe_custom, "warmup"):
            pipe_custom.preload(budget())
            self.assertEqual(loaded, [
                {"model_name": cfg_custom.stt_model, "pinned": False, "flm_args": "--pmode balanced --q-len 8", "save_options": True},
                {"model_name": "demo-local-flm", "pinned": False, "ctx_size": 4096, "flm_args": "--pmode balanced --q-len 8", "save_options": True},
            ])

        # Missing model refuses to load
        loaded.clear()
        downloaded = False
        pipe2 = Pipeline(cfg_auto, "local")
        with self.run_with_transport(handler), self.assertRaises(SpeechError):
            pipe2.preload(budget())
        self.assertEqual(loaded, [])

    def test_local_flm_translation_sends_only_complete_translation_to_tts(self):
        defaults = Config()
        self.assertEqual((defaults.source_language, defaults.target_language), ("vi-VN", "en-US"))
        self.assertEqual(defaults.translation, "lemonade")
        self.assertEqual(defaults.direction, "vi-en")
        config = replace(defaults, translation_model="demo-local-flm", lemonade_startup="asis").validate()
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
                    self.assertEqual(pipeline.run(pcm, limit, lambda **_: None), ("VI: Xin chao!   EN: Hello!      ", pcm))
                    tts.assert_called_once_with(limit, english)
                else:
                    with self.assertRaises(SpeechError):
                        pipeline.run(pcm, limit, lambda **_: None)
                    tts.assert_not_called()
            self.assertEqual(calls, ["/api/v1/chat/completions"])

    def test_direction_en_to_vi_and_config_validation(self):
        cfg = Config.load(direction="en-vi")
        self.assertEqual((cfg.direction, cfg.source_language, cfg.target_language), ("en-vi", "en-US", "vi-VN"))

        with self.assertRaises(ValueError):
            replace(Config(), translation="placeholder").validate()
        with self.assertRaises(ValueError):
            replace(Config(), translation="off").validate()
        with self.assertRaises(ValueError):
            replace(Config(), direction="fr-de").validate()
        with self.assertRaises(ValueError):
            replace(Config(), lemonade_startup="invalid").validate()
        with self.assertRaises(ValueError):
            replace(Config(), lemonade_flm_args="--evil 1").validate()
        with self.assertRaises(ValueError):
            replace(Config(), lemonade_flm_args="--pmode turbo; calc").validate()
        self.assertEqual(
            replace(Config(), lemonade_flm_args="--pmode turbo --q-len 10").validate().lemonade_flm_args,
            "--pmode turbo --q-len 10",
        )

        # Verify EN -> VI sends language=en to STT and English -> Vietnamese prompt to translation
        seen = {}

        def handler(req):
            if req.url.path.endswith("/system-info"):
                return httpx.Response(200, json={"recipes": {"flm": {
                    "default_backend": "npu", "backends": {"npu": {"state": "installed"}}}}})
            if req.method == "GET":
                return httpx.Response(200, json={"recipe": "flm", "downloaded": True, "labels": ["transcription", "chat"]})
            if req.url.path.endswith("/audio/transcriptions"):
                seen["stt_has_en"] = b'name="language"\r\n\r\nen' in req.content
                return httpx.Response(200, json={"text": "Hello"})
            if req.url.path.endswith("/chat/completions"):
                seen["prompt"] = json.loads(req.content)["messages"][0]["content"]
                return httpx.Response(200, json={"choices": [{"finish_reason": "stop", "message": {"content": "Xin chào"}}]})
            self.fail(f"Unexpected request: {req.url.path}")

        cfg_envi = replace(cfg, lemonade_startup="asis")
        pipe = Pipeline(cfg_envi, "local")
        with self.run_with_transport(handler), patch.object(pipe.engine, "synthesize", return_value=pcm_as_wav(b"\x01\x02")):
            display, _ = pipe.run(b"\x01\x02", budget(), lambda **_: None)
        self.assertTrue(seen["stt_has_en"])
        self.assertIn("from English into natural Vietnamese", seen["prompt"])
        self.assertEqual(display, "EN: Hello       VI: Xin chao    ")

    def test_unload_targeted_preload_and_model_status(self):
        unloaded = []
        loaded = []

        def handler(req):
            if req.url.path.endswith("/health"):
                return httpx.Response(200, json={"all_models_loaded": [
                    {"model_name": Config().stt_model, "status": "ready", "pinned": True},
                ]})
            if req.url.path.endswith("/system-info"):
                return httpx.Response(200, json={"recipes": {"flm": {
                    "default_backend": "npu", "backends": {"npu": {"state": "installed"}}}}})
            if req.method == "GET":
                return httpx.Response(200, json={"recipe": "flm", "downloaded": True, "labels": ["transcription", "chat"]})
            if req.url.path.endswith("/load"):
                loaded.append(json.loads(req.content)["model_name"])
                return httpx.Response(200, json={"status": "success"})
            if req.url.path.endswith("/unload"):
                unloaded.append(json.loads(req.content)["model_name"])
                return httpx.Response(200, json={"status": "success"})
            self.fail(f"Unexpected request: {req.method} {req.url.path}")

        cfg = replace(Config(), lemonade_startup="asis")
        pipe = Pipeline(cfg, "local")
        with self.run_with_transport(handler):
            status = pipe.model_status(budget())
            self.assertTrue(status["available"])
            self.assertTrue(status["stt_loaded"])
            self.assertFalse(status["translation_loaded"])
            pipe.preload(budget(), target="translation")
            self.assertEqual(loaded, [cfg.translation_model])
            pipe.unload(budget(), target="translation")
            self.assertEqual(unloaded, [cfg.translation_model])
            pipe.unload(budget(), target="all")
            self.assertEqual(unloaded, [cfg.translation_model, cfg.stt_model, cfg.translation_model])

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
                Lemonade(replace(Config(), lemonade_startup="asis")).transcribe(budget(), b"\0\0")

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
        self.assertEqual(result, ("VI: Xin chao    EN: Hello       ", audio))
        self.assertEqual(hosts, ["speech.googleapis.com", "translation.googleapis.com", "texttospeech.googleapis.com"])

    def test_screen_text_orders_input_and_output_and_preserves_both_when_long(self):
        self.assertEqual(
            format_screen_text("Đã nghe rõ!", "Heard you clearly!", source_lang="VI", target_lang="EN"),
            "VI: Da nghe ro! EN: Heard you cl" + "                early!          ",
        )
        self.assertEqual(
            format_screen_text("Hello!", "Xin chào!", source_lang="en-US", target_lang="vi-VN"),
            "EN: Hello!      VI: Xin chao!   ",
        )
        self.assertEqual(format_screen_text("Xin chào!", "Hello!", mode="output"), "Hello!")

        long_in = " ".join(["tieng"] * 50)
        short_out = "Done."
        formatted = format_screen_text(long_in, short_out, mode="both", limit=192, source_lang="VI", target_lang="EN")
        self.assertEqual(len(formatted), 192)
        self.assertTrue(formatted.startswith("VI: "))
        self.assertEqual(formatted[16:32], "EN: Done.       ")
        row1 = "".join(formatted[i:i + 16] for i in range(0, len(formatted), 32))
        self.assertTrue(row1.endswith("..."))
        self.assertTrue(all(32 <= ord(ch) <= 126 for ch in formatted))

        both_long = format_screen_text("a " * 120, "b " * 120, mode="both", limit=192, source_lang="VI", target_lang="EN")
        self.assertEqual(len(both_long), 192)
        row1_both = "".join(both_long[i:i + 16] for i in range(0, len(both_long), 32))
        row2_both = "".join(both_long[i + 16:i + 32] for i in range(0, len(both_long), 32))
        self.assertTrue(row1_both.startswith("VI: ") and row1_both.endswith("..."))
        self.assertTrue(row2_both.startswith("EN: ") and row2_both.endswith("..."))

    def test_ptt_faulty_recording_hallucination_is_muted_and_flagged(self):
        # 1. STT match in PTT mode skips translate and TTS, returns muted silence and faulty LCD text.
        cfg_ptt = replace(Config(), capture_mode="ptt", lemonade_startup="asis")
        pipe_stt = Pipeline(cfg_ptt, "local")
        updates_stt = []
        with patch.object(pipe_stt.engine, "transcribe", return_value="Hãy subscribe cho kênh Ghiền Mì Gõ"), \
             patch.object(pipe_stt.engine, "translate") as translate, \
             patch.object(pipe_stt.engine, "synthesize") as tts:
            result = pipe_stt.run(b"\x01\x02", budget(), lambda **x: updates_stt.append(x))
        self.assertEqual(result, (FAULTY_LCD_TEXT, FAULTY_SILENCE_PCM))
        translate.assert_not_called()
        tts.assert_not_called()
        self.assertTrue(any(
            u.get("transcript") == "" and u.get("output") == "FAULTY RECORDINGS!!!"
            and u.get("error") == FAULTY_NOTICE and u.get("faulty_recording") is True
            for u in updates_stt
        ))

        # 2. Translation match in PTT mode skips TTS and returns the same faulty marker.
        pipe_tr = Pipeline(cfg_ptt, "local")
        updates_tr = []
        with patch.object(pipe_tr.engine, "transcribe", return_value="Xin chào"), \
             patch.object(pipe_tr.engine, "translate", return_value="Subscribe to the Ghiền Mì Gõ channel"), \
             patch.object(pipe_tr.engine, "synthesize") as tts:
            result = pipe_tr.run(b"\x01\x02", budget(), lambda **x: updates_tr.append(x))
        self.assertEqual(result, (FAULTY_LCD_TEXT, FAULTY_SILENCE_PCM))
        tts.assert_not_called()
        self.assertTrue(any(u.get("error") == FAULTY_NOTICE and u.get("faulty_recording") is True for u in updates_tr))

        # 3. Auto mode bypasses the PTT-only guard.
        cfg_auto = replace(Config(), capture_mode="auto", lemonade_startup="asis")
        pipe_auto = Pipeline(cfg_auto, "local")
        with patch.object(pipe_auto.engine, "transcribe", return_value="Hãy subscribe cho kênh Ghiền Mì Gõ"), \
             patch.object(pipe_auto.engine, "translate", return_value="Hello"), \
             patch.object(pipe_auto.engine, "synthesize", return_value=pcm_as_wav(b"\x01\x02")) as tts:
            display, audio = pipe_auto.run(b"\x01\x02", budget(), lambda **_: None)
        self.assertNotEqual(display, FAULTY_LCD_TEXT)
        self.assertEqual(audio, b"\x01\x02")
        tts.assert_called_once()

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

        engine = Lemonade(replace(Config(), lemonade_startup="asis"))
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
            first = speech.sapi_wave("projectfpga1: Tiếng Việt", "", budget(30))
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
