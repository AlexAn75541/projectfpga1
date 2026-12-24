"""One serial owner, one turn, and at most one in-flight speech job."""
from array import array
import logging
import math
import queue
import sys
import threading
import time
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timezone

import serial

from .ports import resolve_port_candidates
from .protocol import Frame, Kind, Parser, MAX_PAYLOAD, READ_SIZE, encode
from .speech import Budget, FAULTY_LCD_TEXT, MAX_AUDIO, RATE, SpeechError

LOG = logging.getLogger(__name__)
BYTES_PER_SECOND = RATE * 2
READ_TIMEOUT = 0.005
WRITE_TIMEOUT = 0.25
FRAME_TIMEOUT = 0.25
RECORD_GAP = 0.75


def _kind_name(kind: int) -> str:
    try:
        return Kind(kind).name
    except ValueError:
        return f"0x{kind:02X}"


def lcd_bytes(text, *, preserve_spaces: bool = False):
    text = unicodedata.normalize("NFKD", text.translate(str.maketrans("đĐ", "dD")))
    cleaned = "".join(" " if ch.isspace() else ch if " " <= ch <= "~" else "?"
                      for ch in text if not unicodedata.combining(ch))
    if preserve_spaces:
        result = cleaned[:192] if cleaned.strip() else "[no text]"
    else:
        result = " ".join(cleaned.split())[:192] or "[no text]"
    return result.encode("ascii")


class State:
    def __init__(self, config, backend):
        self.lock = threading.Lock()
        self.data = {"port": config.port, "baud": config.baud, "backend": backend, "connected": False,
                     "phase": "disconnected", "turn": None, "transcript": "", "output": "", "lcd_text": "",
                     "stage": "", "timings_ms": {}, "error": "", "frames_discarded": 0,
                     "capture_mode": config.capture_mode, "voice_isolation": config.voice_isolation,
                     "has_replay": False}

    def update(self, timing=None, **fields):
        with self.lock:
            self.data.update(fields, updated_at=datetime.now(timezone.utc).isoformat(timespec="milliseconds"))
            if timing:
                self.data["timings_ms"][timing[0]] = timing[1]

    def snapshot(self):
        with self.lock:
            return {**self.data, "timings_ms": self.data["timings_ms"].copy()}


@dataclass(slots=True)
class Job:
    budget: Budget
    events: queue.SimpleQueue = field(default_factory=queue.SimpleQueue)
    done: threading.Event = field(default_factory=threading.Event)


@dataclass(slots=True)
class Turn:
    id: int
    started: float
    last_pcm: float
    rec_seq: int = 1
    recording: bytearray = field(default_factory=bytearray)
    rec_end: float = 0.0
    job: Job | None = None
    audio: bytes = b""
    offset: int = 0
    play_seq: int = 1
    wait_until: float = 0.0
    play_deadline: float = 0.0
    waiting_end: bool = False
    waiting_play_start: bool = False
    replay_text: str = ""
    sent_samples: int = 0
    play_started: float | None = None
    drain_until: float = 0.0


class Bridge:
    def __init__(self, config, pipeline, state, clock=time.monotonic, launch=None):
        self.config = config
        self.pipeline = pipeline
        self.status = state
        self.clock = clock
        self.launch = launch or (lambda run: threading.Thread(target=run, daemon=True).start())
        self.send = None
        self.turn = None
        self.last_id = None
        self.phase = "disconnected"
        self.job = None
        self.max_bytes = int(config.max_record_seconds * RATE) * 2
        self.capture_mode = config.capture_mode
        self.last_replay: tuple[str, bytes] | None = None
        self._replay_requested = threading.Event()
        self._mode_dirty = threading.Event()
        self._warmup_deadline = 0.0

    def request_replay(self):
        self._replay_requested.set()
        LOG.debug("Replay requested (available=%s, phase=%s)", self.last_replay is not None, self.phase)

    def set_capture_mode(self, mode: str):
        if mode not in {"ptt", "auto"}:
            return
        self.capture_mode = mode
        self.pipeline.capture_mode = mode
        self.status.update(capture_mode=mode)
        self._mode_dirty.set()
        LOG.debug("Capture mode set to %s", mode)

    def set_voice_isolation(self, enabled: bool):
        self.pipeline.voice_isolation = bool(enabled)
        self.status.update(voice_isolation=bool(enabled))
        LOG.debug("Voice isolation set to %s", bool(enabled))

    def set_phase(self, phase, **fields):
        prev = self.phase
        self.phase = phase
        if prev != phase or fields.get("stage") or fields.get("error"):
            LOG.debug(
                "Phase %s -> %s turn=%s stage=%s error=%s",
                prev,
                phase,
                fields.get("turn", self.turn.id if self.turn else None),
                fields.get("stage", ""),
                fields.get("error", ""),
            )
        self.status.update(phase=phase, **fields)

    def connect(self, send, port=None):
        self.send = send
        self.last_id = None
        self._mode_dirty.set()
        fields = {"connected": True, "error": "", "frames_discarded": 0}
        if port:
            fields["port"] = port
        self.set_phase("idle", **fields)

    def disconnect(self, message):
        self.clear_turn()
        self.send = None
        self.set_phase("disconnected", connected=False, stage="", error=message)

    def clear_turn(self):
        if self.turn and self.turn.job:
            self.turn.job.budget.cancelled.set()
        self.turn = None

    def abort(self, message, notify=True):
        turn = self.turn
        self.clear_turn()
        self.set_phase("idle", stage="", error=message)
        LOG.warning("Turn %s: %s", turn.id if turn else "-", message)
        if turn and notify and self.send:
            self.send(Frame(Kind.ABORT, turn.id, 0))

    def receive(self, frame):
        now = self.clock()
        turn = self.turn
        LOG.debug("RX kind=%s turn=%d seq=%d len=%d", _kind_name(frame.kind), frame.turn, frame.seq, len(frame.payload))
        if frame.kind == Kind.WARMUP_START:
            if frame.seq or frame.payload or self.phase == "disconnected":
                return
            self._warmup_deadline = now + 2.5
            self.set_phase("warming", turn=frame.turn, stage="warmup", error="")
            if hasattr(self.pipeline, "prewarm_async"):
                self.pipeline.prewarm_async()
            return
        if frame.kind == Kind.REPLAY_REQ:
            if frame.seq or frame.payload or self.phase == "disconnected":
                return
            self.request_replay()
            return
        if frame.kind == Kind.REC_START:
            if frame.seq or frame.payload or self.phase == "disconnected":
                return
            if self.phase == "recording":
                return  # Never replace a partial capture with a duplicate start.
            if self.phase in {"inference", "playing"}:
                # Ordered UART and no board retransmit: a new start after REC_END
                # can follow a board reset, watchdog, or lost final ACK.
                if frame.turn not in {1, turn.id, (turn.id + 1) & 0xFF}:
                    return
                self.clear_turn()
            elif self.phase != "warming" and frame.turn == self.last_id:
                return
            self._warmup_deadline = 0.0
            self.turn = Turn(frame.turn, now, now)
            self.last_id = frame.turn
            self.set_phase("recording", turn=frame.turn, transcript="", output="", lcd_text="", stage="",
                           timings_ms={}, error="")
            return
        if not turn or frame.turn != turn.id:
            return
        if frame.kind == Kind.ERROR and frame.seq == 0 and len(frame.payload) == 1:
            self.abort(f"FPGA fault 0x{frame.payload[0]:02X}", notify=False)
        elif self.phase == "recording" and frame.kind in {Kind.REC_PCM, Kind.REC_END}:
            if self.record_expired(turn, now):
                self.abort("Recording timed out")
                return
            if frame.kind == Kind.REC_PCM and 1 <= frame.seq < turn.rec_seq:
                return  # Duplicate PCM does not extend the recording deadline.
            if frame.seq != turn.rec_seq:
                self.abort(f"Recording sequence {frame.seq}, expected {turn.rec_seq}")
            elif frame.kind == Kind.REC_PCM:
                size = len(frame.payload)
                if (not 2 <= size <= MAX_PAYLOAD or size % 2 or turn.rec_seq == 0xFFFF
                        or len(turn.recording) + size > self.max_bytes):
                    self.abort("Invalid recording payload size or recording limit exceeded")
                else:
                    turn.recording.extend(frame.payload)
                    turn.rec_seq += 1
                    turn.last_pcm = now
            elif frame.payload or not turn.recording:
                self.abort("Invalid recording end or empty recording")
            else:
                turn.rec_end = now
                self.status.update(timing=("capture_ms", round((now - turn.started) * 1000)))
                self.set_phase("inference", stage="queued")
                if self.job is None:
                    self.start_job(turn)
        elif self.phase in {"playing", "draining"}:
            if (self.phase == "playing" and turn.waiting_play_start and frame.kind == Kind.ACK
                    and not frame.seq and not frame.payload and min(turn.wait_until, turn.play_deadline) > now):
                turn.waiting_play_start = False
                turn.wait_until = 0
                lcd_payload = lcd_bytes(turn.replay_text, preserve_spaces=True)
                self.send(Frame(Kind.LCD_TEXT, turn.id, 0, lcd_payload))
                self.status.update(stage="replay", lcd_text=lcd_payload.decode("ascii"))
            elif (frame.kind == Kind.PLAY_STARTED and not frame.seq and not frame.payload
                    and turn.play_started is None and (turn.sent_samples >= 512 or turn.waiting_end)):
                turn.play_started = now
                self.status.update(timing=("rec_end_to_play_started_ms", round((now - turn.rec_end) * 1000)))
            elif (self.phase == "playing" and frame.kind == Kind.ACK and not frame.payload
                  and not turn.waiting_play_start
                  and min(turn.wait_until, turn.play_deadline) > now and frame.seq == turn.play_seq):
                turn.wait_until = 0
                if turn.waiting_end:
                    self.status.update(timing=("rec_end_to_play_end_ack_ms", round((now - turn.rec_end) * 1000)))
                    # ACK commits the end marker, not speaker completion. Accept a new board turn during this estimate.
                    start = turn.play_started if turn.play_started is not None else now
                    turn.drain_until = max(now, start + turn.sent_samples / RATE) + 0.1
                    self.set_phase("draining")
                else:
                    turn.play_seq += 1

    def record_expired(self, turn, now):
        return now - turn.last_pcm >= RECORD_GAP or now - turn.started >= self.config.max_record_seconds + RECORD_GAP

    def start_job(self, turn):
        job = self.job = turn.job = Job(Budget(turn.rec_end + self.config.inference_timeout, threading.Event()))
        pcm = bytes(turn.recording)
        turn.recording.clear()
        peak, rms = 0, 0
        if len(pcm) >= 2:
            samples = array("h", pcm[:len(pcm) - (len(pcm) % 2)])
            if sys.byteorder != "little":
                samples.byteswap()
            peak = max(abs(s) for s in samples)
            rms = math.isqrt(sum(s * s for s in samples) // len(samples))
        dur_ms = round(len(pcm) * 1000 / BYTES_PER_SECOND)
        LOG.debug("Job start turn=%d pcm_bytes=%d dur_ms=%d peak=%d rms=%d timeout=%.1fs",
                  turn.id, len(pcm), dur_ms, peak, rms, self.config.inference_timeout)

        def work():
            try:
                result = self.pipeline.run(pcm, job.budget, lambda **values: job.events.put(("update", values)))
                job.events.put(("result", result))
            except SpeechError as exc:
                job.events.put(("error", str(exc)))
            except Exception as exc:
                # Do not expose service response contents or credentials in UI/logs.
                job.events.put(("error", f"Speech pipeline error ({type(exc).__name__})"))
            finally:
                job.done.set()

        self.launch(work)

    def tick(self):
        now = self.clock()
        turn = self.turn
        if turn:
            if self.phase == "recording" and self.record_expired(turn, now):
                self.abort("Recording timed out")
            elif self.phase == "inference" and now >= turn.rec_end + self.config.inference_timeout:
                self.abort("Speech inference timed out")
            elif self.phase == "playing":
                if turn.wait_until and now >= turn.wait_until:
                    self.abort(f"Playback ACK timed out (seq {0 if turn.waiting_play_start else turn.play_seq})")
                elif now >= turn.play_deadline:
                    self.abort("Playback exceeded its time budget")
            elif self.phase == "draining" and now >= turn.drain_until:
                self.clear_turn()
                self.set_phase("idle")
        elif self.phase == "warming" and self._warmup_deadline and now >= self._warmup_deadline:
            self._warmup_deadline = 0.0
            self.set_phase("idle", stage="")

        while self.job is not None:
            try:
                kind, value = self.job.events.get_nowait()
            except queue.Empty:
                break
            current = self.turn and self.turn.job is self.job
            if kind != "update":
                self.job = None
            if not current:
                continue
            if kind == "update":
                self.status.update(**value)
            elif kind == "error":
                self.abort(value)
            else:
                text, audio = value
                LOG.debug("Job done turn=%d display_len=%d audio_bytes=%d", self.turn.id, len(text), len(audio))
                if not audio or len(audio) % 2 or len(audio) > MAX_AUDIO:
                    self.abort("Invalid playback PCM")
                    break
                self.turn.audio = audio
                is_faulty = text == FAULTY_LCD_TEXT
                # Bound the whole exchange while allowing mean ACK turnaround above one packet's audio duration.
                self.turn.play_deadline = self.clock() + 2 * len(audio) / BYTES_PER_SECOND + 5 + self.config.ack_timeout
                lcd_payload = lcd_bytes(text, preserve_spaces=True)
                self.send(Frame(Kind.LCD_TEXT, self.turn.id, 0, lcd_payload))
                fields = {"stage": "faulty" if is_faulty else "", "lcd_text": lcd_payload.decode("ascii")}
                if not is_faulty:
                    self.last_replay = (text, audio)
                    fields["has_replay"] = True
                self.set_phase("playing", **fields)

        if self.phase == "idle" and self.send and self._mode_dirty.is_set():
            self._mode_dirty.clear()
            mode_byte = 0x03 if self.capture_mode == "auto" else 0x02
            self.send(Frame(Kind.SET_MODE, 0, 0, bytes([mode_byte])))

        if self.phase == "idle" and self.send and self._replay_requested.is_set():
            self._replay_requested.clear()
            if self.last_replay is None:
                LOG.debug("Replay ignored: no completed turn audio cached yet")
            else:
                text, audio = self.last_replay
                replay_turn = ((self.last_id or 0) + 1) & 0xFF
                self.last_id = replay_turn
                now = self.clock()
                self.turn = Turn(
                    replay_turn,
                    now,
                    now,
                    rec_end=now,
                    audio=audio,
                    play_deadline=now + 2 * len(audio) / BYTES_PER_SECOND + 5 + self.config.ack_timeout,
                    waiting_play_start=True,
                    replay_text=text,
                    wait_until=now + self.config.ack_timeout,
                )
                self.send(Frame(Kind.PLAY_START, replay_turn, 0))
                self.set_phase("playing", turn=replay_turn, stage="replay", error="")

        turn = self.turn
        if turn and self.phase == "inference" and self.job is None and turn.job is None:
            self.start_job(turn)
        if turn and self.phase == "playing" and not turn.waiting_play_start and not turn.wait_until:
            # The board waits for FIFO room before ACKing; no speculative sends or retransmissions.
            chunk = turn.audio[turn.offset:turn.offset + MAX_PAYLOAD]
            turn.offset += len(chunk)
            turn.sent_samples += len(chunk) // 2
            turn.waiting_end = not chunk
            kind = Kind.PLAY_PCM if chunk else Kind.PLAY_END
            self.send(Frame(kind, turn.id, turn.play_seq, chunk))
            turn.wait_until = self.clock() + self.config.ack_timeout


class SerialWorker(threading.Thread):
    def __init__(self, config, bridge, stop, open_serial=serial.Serial, port_resolver=resolve_port_candidates):
        super().__init__(name="projectfpga1-serial", daemon=True)
        self.config = config
        self.bridge = bridge
        self.stop = stop
        self.open_serial = open_serial
        self.port_resolver = port_resolver

    def run(self):
        last_error = ""
        while not self.stop.is_set():
            candidates, resolve_err = self.port_resolver(
                self.config.port, fallback_port=self.config.fallback_port
            )
            if not candidates:
                self.bridge.disconnect(resolve_err)
                if resolve_err != last_error:
                    LOG.warning("%s; retrying", resolve_err)
                last_error = resolve_err
                self.stop.wait(1.0)
                continue

            connected_once = False
            attempt_error = ""
            for target_port, reason in candidates:
                if self.stop.is_set():
                    break
                try:
                    with self.open_serial(port=target_port, baudrate=self.config.baud, timeout=READ_TIMEOUT,
                                          write_timeout=WRITE_TIMEOUT, xonxoff=False, rtscts=False, dsrdtr=False) as port:
                        port.reset_input_buffer()
                        parser = Parser(FRAME_TIMEOUT)

                        def send(frame):
                            LOG.debug("TX kind=%s turn=%d seq=%d len=%d", _kind_name(frame.kind), frame.turn, frame.seq, len(frame.payload))
                            data = encode(frame)
                            if port.write(data) != len(data):
                                raise serial.SerialTimeoutException("Short serial write")
                            if hasattr(port, "flush"):
                                port.flush()

                        self.bridge.connect(send, port=target_port)
                        connected_once = True
                        LOG.info("Listening on %s at %d baud (%s)", target_port, self.config.baud, reason)
                        last_error = ""
                        while not self.stop.is_set():
                            data = port.read(min(READ_SIZE, max(1, port.in_waiting)))
                            prior = parser.discarded
                            frames = parser.feed(data, self.bridge.clock())
                            if parser.discarded != prior:
                                LOG.debug("UART parser discarded +%d bytes (total=%d)", parser.discarded - prior, parser.discarded)
                                self.bridge.status.update(frames_discarded=parser.discarded)
                            for frame in frames:
                                self.bridge.receive(frame)
                            self.bridge.tick()
                        if self.bridge.turn:
                            self.bridge.abort("Host stopped")
                        break
                except (OSError, ValueError) as exc:
                    attempt_error = f"Serial {target_port}: {type(exc).__name__}: {exc}"
                    self.bridge.disconnect(attempt_error)
                    if attempt_error != last_error:
                        LOG.warning("%s (%s); trying next candidate or reconnecting", attempt_error, reason)
            if not connected_once and attempt_error:
                last_error = attempt_error
            if not self.stop.is_set():
                self.stop.wait(1.0)
        self.bridge.disconnect("Host stopped")
        if self.bridge.job:
            self.bridge.job.done.wait(0.5)  # Briefly allow cancellation to close HTTP/SAPI resources.
