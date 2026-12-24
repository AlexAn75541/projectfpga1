"""projectfpga1 serial framing; command validation belongs to the turn machine."""
from binascii import crc_hqx
from dataclasses import dataclass
from enum import IntEnum
from struct import Struct

SYNC = b"\xa5\x5a"
MAX_PAYLOAD = 512
READ_SIZE = 4096
HEADER = Struct("<BBHH")
CRC = Struct("<H")
PREFIX = len(SYNC) + HEADER.size
OVERHEAD = PREFIX + CRC.size


class Kind(IntEnum):
    REC_START = 0x01
    REC_PCM = 0x02
    REC_END = 0x03
    ERROR = 0x04
    ACK = 0x05
    PLAY_STARTED = 0x06
    WARMUP_START = 0x07
    REPLAY_REQ = 0x08
    LCD_TEXT = 0x11
    PLAY_PCM = 0x12
    PLAY_END = 0x13
    ABORT = 0x14
    SET_MODE = 0x15
    PLAY_START = 0x16


@dataclass(frozen=True, slots=True)
class Frame:
    kind: int
    turn: int
    seq: int
    payload: bytes = b""


def crc16(data: bytes) -> int:
    return crc_hqx(data, 0xFFFF)


def encode(frame: Frame) -> bytes:
    if len(frame.payload) > MAX_PAYLOAD:
        raise ValueError("payload exceeds 512 bytes")
    body = HEADER.pack(frame.kind, frame.turn, frame.seq, len(frame.payload)) + frame.payload
    return SYNC + body + CRC.pack(crc16(body))


class Parser:
    def __init__(self, timeout: float):
        self.timeout = timeout
        self.buffer = bytearray()
        self.pending_since = None
        self.discarded = 0

    def feed(self, data: bytes, now: float) -> list[Frame]:
        if len(data) > READ_SIZE:
            raise ValueError("read exceeds parser input limit")
        # Expire a previously partial candidate before accepting newly read bytes.
        if self.pending_since is not None and now - self.pending_since >= self.timeout:
            del self.buffer[:1]
            self.pending_since = None
            self.discarded += 1
        self.buffer.extend(data)
        frames = []
        while self.buffer:
            start = self.buffer.find(SYNC)
            if start < 0:
                keep = self.buffer[-1] == SYNC[0]
                if len(self.buffer) > keep:
                    del self.buffer[:len(self.buffer) - keep]
                    self.pending_since = None
                    self.discarded += 1
                if keep and self.pending_since is None:
                    self.pending_since = now
                break
            if start:
                del self.buffer[:start]
                self.pending_since = None
                self.discarded += 1
            if len(self.buffer) < PREFIX:
                if self.pending_since is None:
                    self.pending_since = now
                break
            kind, turn, seq, size = HEADER.unpack_from(self.buffer, len(SYNC))
            end = OVERHEAD + size
            if size <= MAX_PAYLOAD and len(self.buffer) < end:
                if self.pending_since is None:
                    self.pending_since = now
                break
            self.pending_since = None
            if size > MAX_PAYLOAD or crc16(self.buffer[2:end - 2]) != CRC.unpack_from(self.buffer, end - 2)[0]:
                del self.buffer[:1]
                self.discarded += 1
                continue
            frames.append(Frame(kind, turn, seq, bytes(self.buffer[PREFIX:end - 2])))
            del self.buffer[:end]
        return frames
