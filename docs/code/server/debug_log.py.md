# `server/debug_log.py`

**Source:** [server/debug_log.py](../../../server/debug_log.py) · **Index:** [docs/code/README.md](../README.md)

## Purpose

Configures verbose debug logging with immediate file flushing to `logs/projectfpga1-<timestamp>-<mode>.log` (gitignored) and automatic secret redaction.

## Key Symbols

| Symbol | Role |
|---|---|
| `_SecretRedactingFilter` | Redacts `Bearer ...`, `api_key=...`, `access_token=...`, and `authorization=...` values before stderr/file output |
| `_FlushingFileHandler` | Writes UTF-8 lines and calls `flush()` after every record so crashes never lose trace lines |
| `setup_logging(debug, mode, log_dir, log_file)` | Enables `DEBUG` level + `logs/` file tracing when `--debug`/`-v`/`--verbose` or `PROJECTFPGA1_DEBUG=1` is set |
| `log_startup_context(...)` | Logs non-secret config fields, PID, Python version, and secret presence (`present`/`absent`) |
| `close_logging()` | Flushes and closes managed file handlers on shutdown |

## Related & Verification

- Keeps `httpcore` at `WARNING` so raw auth headers are never logged; `server.speech` logs HTTP method, path, status, size, and latency safely.
- Verified by `server/tests/test_debug_log.py` in [tests.md](tests.md).
