import unittest

from server.protocol import Frame, Kind, Parser, crc16, encode


class ProtocolTests(unittest.TestCase):
    def test_golden_frames(self):
        self.assertEqual(crc16(b"123456789"), 0x29B1)
        for frame, wire in [
            (Frame(Kind.REC_START, 0x2A, 0), "A5 5A 01 2A 00 00 00 00 AA 05"),
            (Frame(Kind.REC_PCM, 0x2A, 1, b"\x34\x12\x00\x80"),
             "A5 5A 02 2A 01 00 04 00 34 12 00 80 36 6C"),
            (Frame(Kind.ACK, 0x2A, 1), "A5 5A 05 2A 01 00 00 00 BF 75"),
            (Frame(Kind.LCD_TEXT, 0x2A, 0, b"Hello"),
             "A5 5A 11 2A 00 00 05 00 48 65 6C 6C 6F C6 46"),
        ]:
            raw = bytes.fromhex(wire)
            self.assertEqual(encode(frame), raw)
            parser = Parser(0.25)
            self.assertEqual([f for b in raw for f in parser.feed(bytes([b]), 0)], [frame])

    def test_resync_noise_crc_oversize_and_partial(self):
        parser = Parser(0.25)
        good = Frame(Kind.REC_PCM, 1, 1, b"\xa5\x5a" * 256)
        bad = bytearray(encode(Frame(Kind.ACK, 1, 9)))
        bad[-1] ^= 0x80
        oversized = bytes.fromhex("a55a 0201 0100 0102")
        self.assertEqual(parser.feed(b"noise\xa5" + bad + oversized + encode(good), 0), [good])
        stale = bytes.fromhex("a55a 0201 0100 0002")
        small = Frame(Kind.REC_START, 2, 0)
        self.assertEqual(parser.feed(stale + encode(small), 1), [])
        self.assertEqual(parser.feed(b"", 1.26), [small])
        self.assertGreaterEqual(parser.discarded, 3)

    def test_size_ceiling(self):
        with self.assertRaises(ValueError):
            encode(Frame(Kind.PLAY_PCM, 1, 1, b"0" * 513))
