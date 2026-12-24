import threading
import unittest
from collections import deque
from dataclasses import replace

import serial

from server.bridge import Bridge, SerialWorker, State, lcd_bytes
from server.config import Config
from server.protocol import Frame, Kind, encode, READ_SIZE
from server.speech import FAULTY_LCD_TEXT, FAULTY_NOTICE, FAULTY_SILENCE_PCM


class FakePipeline:
    def __init__(self):
        self.captures = []
        self.audio = b"\x12\x34" * 800

    def run(self, pcm, budget, publish):
        self.captures.append((pcm, budget.cancelled.is_set()))
        publish(transcript="Tiếng Việt <b>", output="Tiếng Việt")
        return "Tiếng Việt", self.audio


class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.now = 1.0
        self.pending = []
        self.sent = []
        self.config = replace(Config(), port="COM5", inference_timeout=2)
        self.pipeline = FakePipeline()
        self.state = State(self.config, "fake")
        self.bridge = Bridge(self.config, self.pipeline, self.state, lambda: self.now, self.pending.append)
        self.bridge.connect(self.sent.append)
        self.bridge.tick()  # sends initial SET_MODE
        self.sent.clear()

    def receive(self, kind, seq=0, payload=b"", turn=42):
        self.bridge.receive(Frame(kind, turn, seq, payload))

    def record(self):
        self.receive(Kind.REC_START)
        self.receive(Kind.REC_PCM, 1, b"\x01\x02")
        self.receive(Kind.REC_PCM, 1, b"\x03\x04")  # stale duplicate
        self.receive(Kind.REC_PCM, 2, b"\x05\x06", turn=41)
        self.receive(Kind.REC_END, 2)
        self.assertEqual(self.bridge.phase, "inference")

    def test_complete_with_stale_frames_and_long_playback(self):
        self.record()
        self.receive(Kind.ACK, 1)
        self.receive(Kind.REC_START, turn=41)
        self.bridge.tick()
        self.assertEqual(self.sent, [])
        self.pending.pop()()
        self.bridge.tick()
        self.assertEqual(self.pipeline.captures, [(b"\x01\x02", False)])
        self.assertEqual(self.sent[:2], [Frame(Kind.LCD_TEXT, 42, 0, b"Tieng Viet"),
                                         Frame(Kind.PLAY_PCM, 42, 1, self.pipeline.audio[:512])])
        for turn, seq, payload in [(41, 1, b""), (42, 9, b""), (42, 1, b"!")]:
            self.receive(Kind.ACK, seq, payload, turn)
            self.bridge.tick()
            self.assertEqual(len(self.sent), 2)
        self.receive(Kind.PLAY_STARTED)  # invalid before 512 samples are sent
        for seq in (1, 2, 3, 4):
            self.now += 0.01
            self.receive(Kind.ACK, seq)
            self.bridge.tick()
            if seq == 1:
                self.receive(Kind.PLAY_STARTED)
            self.assertEqual(self.sent[-1].seq, seq + 1)
        self.assertEqual(self.sent[-1], Frame(Kind.PLAY_END, 42, 5))
        self.assertEqual(b"".join(f.payload for f in self.sent if f.kind == Kind.PLAY_PCM), self.pipeline.audio)
        self.receive(Kind.ACK, 5)
        status = self.state.snapshot()
        self.assertEqual(status["phase"], "draining")
        self.assertEqual(status["transcript"], "Tiếng Việt <b>")
        self.assertEqual(status["lcd_text"], "Tieng Viet")
        self.assertEqual(status["timings_ms"]["rec_end_to_play_started_ms"], 10)
        self.receive(Kind.REC_START)  # followed by actual next turn
        self.assertEqual(self.bridge.phase, "draining")
        self.receive(Kind.REC_START, turn=43)
        self.assertEqual(self.bridge.phase, "recording")

    def test_short_play_started_after_end_ack(self):
        self.pipeline.audio = b"\x00\x00" * 80
        self.record()
        self.pending.pop()()
        self.bridge.tick()
        self.receive(Kind.ACK, 1)
        self.bridge.tick()
        self.assertEqual(self.sent[-1], Frame(Kind.PLAY_END, 42, 2))
        self.receive(Kind.ACK, 2)
        self.now += 0.02
        self.receive(Kind.PLAY_STARTED)
        self.assertIn("rec_end_to_play_started_ms", self.state.snapshot()["timings_ms"])
        self.now += 1
        self.bridge.tick()
        self.assertEqual(self.bridge.phase, "idle")

    def test_same_id_start_after_rec_end_retires_inference(self):
        self.record()
        self.receive(Kind.REC_START)
        self.assertEqual(self.bridge.phase, "recording")
        self.receive(Kind.REC_PCM, 1, b"\x12\x34")
        self.receive(Kind.REC_END, 2)
        self.assertEqual(self.bridge.phase, "inference")
        self.assertEqual(len(self.pending), 1)
        self.pending.pop()()
        self.bridge.tick()
        self.assertTrue(self.pipeline.captures[-1][1])
        self.assertEqual(self.sent, [])
        self.pending.pop()()
        self.bridge.tick()
        self.assertEqual(self.pipeline.captures[-1], (b"\x12\x34", False))
        self.assertEqual(self.bridge.phase, "playing")

    def test_new_turn_after_lost_play_end_ack(self):
        self.pipeline.audio = b"\0\0" * 80
        self.record()
        self.pending.pop()()
        self.bridge.tick()
        self.receive(Kind.ACK, 1)
        self.bridge.tick()
        self.assertEqual(self.sent[-1], Frame(Kind.PLAY_END, 42, 2))
        self.receive(Kind.REC_START, turn=43)
        self.receive(Kind.ACK, 2)  # old turn's late final ACK
        self.bridge.tick()
        self.assertEqual(self.bridge.phase, "recording")
        self.assertEqual(len(self.sent), 3)

    def test_sustained_25ms_ack_cadence(self):
        self.pipeline.audio = b"\0\0" * (20 * 16000)
        self.record()
        self.pending.pop()()
        self.bridge.tick()
        for seq in range(1, 1252):
            self.now += 0.025
            self.receive(Kind.ACK, seq)
            self.bridge.tick()
        self.assertEqual(self.sent[-1], Frame(Kind.PLAY_END, 42, 1251))
        self.assertEqual(self.bridge.phase, "draining")

    def test_ack_timeout_never_retries_even_when_late_ack_arrives(self):
        self.record()
        self.pending.pop()()
        self.bridge.tick()
        self.now += 1.01
        self.receive(Kind.ACK, 1)
        self.bridge.tick()
        self.assertEqual([f.kind for f in self.sent], [Kind.LCD_TEXT, Kind.PLAY_PCM, Kind.ABORT])
        self.assertEqual(self.sent[-1], Frame(Kind.ABORT, 42, 0))
        self.assertIn("ACK timed out", self.state.snapshot()["error"])

    def test_rejects_bad_recording_and_expires_missing_end(self):
        for turn, seq, payload in [(42, 2, b"\0\0"), (43, 1, b"\x01"), (44, 1, b"")]:
            self.receive(Kind.REC_START, turn=turn)
            self.receive(Kind.REC_PCM, seq, payload, turn)
            self.assertEqual(self.sent[-1], Frame(Kind.ABORT, turn, 0))
        self.receive(Kind.REC_START, turn=45)
        self.now += 0.76
        self.bridge.tick()
        self.assertEqual(self.sent[-1], Frame(Kind.ABORT, 45, 0))
        self.assertEqual(self.pending, [])

    def test_inference_timeout_fault_and_disconnect_drop_late_result(self):
        for action in ("timeout", "local fault", "disconnect"):
            with self.subTest(action=action):
                self.bridge.connect(self.sent.append)
                self.bridge.tick()
                self.sent.clear()
                self.record()
                if action == "timeout":
                    self.now += 2.01
                elif action == "local fault":
                    self.receive(Kind.ERROR, payload=b"\x03")
                else:
                    self.bridge.disconnect("unplugged")
                self.bridge.tick()
                self.pending.pop()()
                self.bridge.tick()
                self.assertTrue(self.pipeline.captures[-1][1])
                self.assertEqual(self.sent, [Frame(Kind.ABORT, 42, 0)] if action == "timeout" else [])
                self.assertEqual(self.state.snapshot()["transcript"], "")

    def test_lcd_is_limited_printable_ascii(self):
        self.assertEqual(lcd_bytes("Điện\n thoại \x00 東京"), b"Dien thoai ? ??")
        self.assertEqual(len(lcd_bytes("x" * 200)), 192)
        self.assertEqual(
            lcd_bytes("VI: Xin chao    EN: Hello       ", preserve_spaces=True),
            b"VI: Xin chao    EN: Hello       ",
        )

    def test_faulty_recording_mutes_and_preserves_replay_state(self):
        class FaultyPipeline:
            def __init__(self, result, publish_fields):
                self.result = result
                self.publish_fields = publish_fields
                self.capture_mode = "ptt"

            def run(self, _pcm, _budget, publish):
                publish(**self.publish_fields)
                return self.result

        # Faulty first turn: sends FAULTY LCD, streams zero PCM, keeps error, has_replay stays False.
        self.bridge.pipeline = FaultyPipeline(
            (FAULTY_LCD_TEXT, FAULTY_SILENCE_PCM),
            {"transcript": "", "output": "FAULTY RECORDINGS!!!", "error": FAULTY_NOTICE, "faulty_recording": True},
        )
        self.record()
        self.pending.pop()()
        self.bridge.tick()
        self.assertEqual(self.sent[0], Frame(Kind.LCD_TEXT, 42, 0, b"FAULTY          RECORDINGS!!!   "))
        self.assertEqual(self.sent[1], Frame(Kind.PLAY_PCM, 42, 1, FAULTY_SILENCE_PCM))
        snap = self.state.snapshot()
        self.assertEqual(snap["stage"], "faulty")
        self.assertEqual(snap["error"], FAULTY_NOTICE)
        self.assertFalse(snap["has_replay"])
        self.assertIsNone(self.bridge.last_replay)

        # Drain turn 42 back to idle, then complete a good turn 43 to cache last_replay.
        self.receive(Kind.ACK, 1)
        self.bridge.tick()
        self.receive(Kind.ACK, 2)
        self.now += 1.0
        self.bridge.tick()
        self.sent.clear()
        good_audio = b"\x12\x34" * 80
        self.bridge.pipeline = FaultyPipeline(("Good turn", good_audio), {"transcript": "Xin chao", "output": "Hello"})
        self.receive(Kind.REC_START, turn=43)
        self.receive(Kind.REC_PCM, 1, b"\x01\x02", turn=43)
        self.receive(Kind.REC_END, 2, turn=43)
        self.pending.pop()()
        self.bridge.tick()
        self.assertTrue(self.state.snapshot()["has_replay"])
        self.assertEqual(self.bridge.last_replay, ("Good turn", good_audio))

        # Subsequent faulty turn 44 must not overwrite the cached good replay.
        self.receive(Kind.ACK, 1, turn=43)
        self.bridge.tick()
        self.receive(Kind.ACK, 2, turn=43)
        self.now += 1.0
        self.bridge.tick()
        self.bridge.pipeline = FaultyPipeline(
            (FAULTY_LCD_TEXT, FAULTY_SILENCE_PCM),
            {"transcript": "", "output": "FAULTY RECORDINGS!!!", "error": FAULTY_NOTICE, "faulty_recording": True},
        )
        self.receive(Kind.REC_START, turn=44)
        self.receive(Kind.REC_PCM, 1, b"\x01\x02", turn=44)
        self.receive(Kind.REC_END, 2, turn=44)
        self.pending.pop()()
        self.bridge.tick()
        self.assertEqual(self.bridge.last_replay, ("Good turn", good_audio))
        self.assertTrue(self.state.snapshot()["has_replay"])

        # set_capture_mode propagates to pipeline.capture_mode.
        self.bridge.set_capture_mode("auto")
        self.assertEqual(self.bridge.pipeline.capture_mode, "auto")

    def test_warmup_and_replay_flow(self):
        # Mode switch sends SET_MODE 0x03 (auto) while idle.
        self.bridge.set_capture_mode("auto")
        self.bridge.tick()
        self.assertEqual(self.sent[-1], Frame(Kind.SET_MODE, 0, 0, b"\x03"))
        self.sent.clear()

        # WARMUP_START transitions to warming; timeout returns cleanly to idle.
        self.receive(Kind.WARMUP_START, turn=10)
        self.assertEqual(self.bridge.phase, "warming")
        self.now += 2.6
        self.bridge.tick()
        self.assertEqual(self.bridge.phase, "idle")

        # Complete a turn so replay audio is cached.
        self.record()
        self.pending.pop()()
        self.bridge.tick()
        self.assertTrue(self.state.snapshot()["has_replay"])
        while self.bridge.phase == "playing":
            turn = self.bridge.turn
            seq = turn.play_seq
            self.bridge.tick()
            self.receive(Kind.ACK, seq)
        self.now += 1.0
        self.bridge.tick()
        self.assertEqual(self.bridge.phase, "idle")
        self.sent.clear()

        # Physical REPLAY_REQ triggers PLAY_START -> ACK seq 0 -> LCD_TEXT -> PLAY_PCM.
        self.receive(Kind.REPLAY_REQ, turn=0)
        self.bridge.tick()
        self.assertEqual(self.sent[0].kind, Kind.PLAY_START)
        replay_turn = self.sent[0].turn
        self.receive(Kind.ACK, seq=0, turn=replay_turn)
        self.assertEqual(self.sent[1].kind, Kind.LCD_TEXT)
        self.bridge.tick()
        self.assertEqual(self.sent[2].kind, Kind.PLAY_PCM)

    def test_reconnect_discards_partial_frames_and_reopens_same_turn_id(self):
        class Stop(threading.Event):
            def wait(self, timeout=None):
                return self.is_set()  # No delay between fake reconnects.

        stop = Stop()
        opens = []
        reset_count = []
        reads = []
        payloads = deque([encode(Frame(Kind.REC_START, 1, 0)) + b"\xa5\x5a\x02", None,
                          b"\x01\x01\x00" + encode(Frame(Kind.REC_START, 1, 0)), None])
        bridge = self.bridge

        class Port:
            in_waiting = 100_000

            def __enter__(self):
                return self

            def __exit__(self, *args):
                pass

            def reset_input_buffer(self):
                reset_count.append(1)

            def read(self, size):
                reads.append(size)
                item = payloads.popleft()
                if item is None:
                    if len(opens) == 1:
                        raise serial.SerialException("unplugged")
                    self_phase = bridge.phase
                    stop.set()
                    final.append(self_phase)
                    return b""
                return item

            def write(self, data):
                return len(data)

        final = []

        def open_serial(**kwargs):
            opens.append(kwargs)
            return Port()

        SerialWorker(self.config, self.bridge, stop, open_serial).run()
        self.assertEqual(len(reset_count), 2)
        self.assertTrue(all(n <= READ_SIZE for n in reads))
        self.assertEqual(opens[0]["baudrate"], 921600)
        self.assertFalse(opens[0]["rtscts"])
        self.assertEqual(final, ["recording"])
        self.assertEqual(self.bridge.phase, "disconnected")

    def test_serial_worker_autoconnect_and_fallback_port(self):
        class Stop(threading.Event):
            def wait(self, timeout=None):
                return self.is_set()

        class FakePort:
            in_waiting = 0

            def __init__(self, on_read):
                self.on_read = on_read

            def __enter__(self):
                return self

            def __exit__(self, *args):
                pass

            def reset_input_buffer(self):
                pass

            def read(self, _size):
                self.on_read()
                return b""

            def write(self, data):
                return len(data)

        # Case 1: Auto-connect opens detected COM7 and updates State["port"].
        stop1 = Stop()
        opened1 = []
        state1 = State(Config(), "fake")
        bridge1 = Bridge(Config(), self.pipeline, state1, lambda: self.now, self.pending.append)

        def open1(**kwargs):
            opened1.append(kwargs["port"])
            return FakePort(stop1.set)

        SerialWorker(
            Config(),
            bridge1,
            stop1,
            open1,
            port_resolver=lambda cfg, fallback_port="": ([("COM7", "auto-detected"), ("COM5", "fallback")], ""),
        ).run()
        self.assertEqual(opened1, ["COM7"])
        self.assertEqual(state1.snapshot()["port"], "COM7")

        # Case 2: Auto-detected COM7 fails to open -> immediately falls back to COM5.
        stop2 = Stop()
        opened2 = []
        cfg2 = replace(Config(), port="auto", fallback_port="COM5")
        state2 = State(cfg2, "fake")
        bridge2 = Bridge(cfg2, self.pipeline, state2, lambda: self.now, self.pending.append)

        def open2(**kwargs):
            opened2.append(kwargs["port"])
            if kwargs["port"] == "COM7":
                raise serial.SerialException("busy")
            return FakePort(stop2.set)

        SerialWorker(
            cfg2,
            bridge2,
            stop2,
            open2,
            port_resolver=lambda cfg, fallback_port="": ([("COM7", "auto-detected"), ("COM5", "fallback")], ""),
        ).run()
        self.assertEqual(opened2, ["COM7", "COM5"])
        self.assertEqual(state2.snapshot()["port"], "COM5")
