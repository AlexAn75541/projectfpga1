# `server/dashboard.py`

**Source:** [server/dashboard.py](../../../server/dashboard.py) · **Index:** [docs/code/README.md](../README.md)

## Purpose

Optional read-only, loopback-only (`127.0.0.1`) FastAPI status page used **only** when launching `program.cmd --start`. (Not used by `--cli` or the native Rust GUI `gui.cmd`.)

## Key Routes & Security

| Item | Behavior |
|---|---|
| `GET /` | Minimal HTML status page (no external assets) |
| `GET /dashboard.js` | Polls `/api/state` every 500 ms and writes via `textContent` (XSS-safe) |
| `GET /api/state` | Returns `State.snapshot()` JSON with Unicode preserved (`Cache-Control: no-store`) |
| Security | `TrustedHostMiddleware(allowed_hosts=["127.0.0.1"])`, strict CSP, `POST` rejected (`405`), `/docs` disabled |

## Notes

- Formats `pipeline_ms` as `Host pipeline total` and falls back to `names[key] || key` for unknown timing labels.
- Never writes transcripts or audio to disk.

## Related & Verification

- Verified by `test_dashboard.py` in [tests.md](tests.md).
