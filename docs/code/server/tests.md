# `server/tests/` — Host Unit Tests

**Sources:** [test_protocol.py](../../../server/tests/test_protocol.py) · [test_bridge.py](../../../server/tests/test_bridge.py) · [test_speech.py](../../../server/tests/test_speech.py) · [test_dashboard.py](../../../server/tests/test_dashboard.py) · **Index:** [docs/code/README.md](../README.md)

## Test Suites (23 tests total)

| File | Coverage |
|---|---|
| `test_protocol.py` | Golden frames, CRC-16 check vector, noise resync, oversize rejection, partial expiry |
| `test_bridge.py` | Full turn flow, stale frames, 25 ms ACK cadence, timeouts, disconnect recovery, `lcd_bytes` |
| `test_speech.py` | WAV round-trip/resampling, Lemonade loopback shapes, readiness cache invalidation, `preload()` pinning & missing-model refusal, `pipeline_ms`, cancellation, opt-in Google shapes, persistent Windows SAPI worker reuse |
| `test_dashboard.py` | Read-only `/api/state`, Unicode/XSS safety, `pipeline_ms` JS label, Host header rejection (`400`), `POST` rejection (`405`) |

## Run Command

```powershell
.\server\.venv\Scripts\python.exe -X utf8 -B -m unittest discover -s server/tests -v
```
