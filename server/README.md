# projectfpga1 Windows host

Run from the project root in Windows PowerShell (Python 3.14 and the `py` launcher):

```powershell
py -3.14 -m venv server\.venv
.\server\.venv\Scripts\python.exe -m pip install -r server\requirements.txt
.\program --ports
.\program --doctor
.\program --start
```

The same `program --start` works in CMD. The launcher uses `server\.venv` if present, otherwise `py -3.14`; it does not install anything. Open **http://127.0.0.1:8765/** (use the literal address). `--cli` runs without the dashboard and prints snapshots including turn text. `--doctor` reports serial enumeration and local model/backend readiness without opening the COM port, doing inference, or downloading anything. It exits 1 if a selected prerequisite is missing. `ports` is an alias for `--ports`. Stop with Ctrl+C.

The default wire settings are **COM5, 921600 baud, 8N1, no flow control**, mono **16 kHz signed PCM16 little-endian**. Load the projectfpga1 bitstream and close any other serial application. Adjust the port with `--port COM6`; override the baud only if the bitstream uses the same setting. Copy `server/.env.example` to `server/.env` only to change defaults; process environment variables take precedence. The dashboard and `/api/state` are read-only and loopback-only. They show the most recent turn, with Unicode preserved, and do not save audio or text to disk. Other programs on this computer can read the dashboard while it is running.

## Local speech (default)

- STT: local Windows Lemonade at `127.0.0.1:13305/api/v1`, model **`whisper-v3-turbo-FLM`**, source **`vi-VN`**. The model must already be downloaded and its local backend installed. The host refuses cloud-backed Lemonade models and does not request a model download or follow redirects. If the server requires a key, set `LEMONADE_API_KEY` in the process environment.
- Translation: `PROJECTFPGA1_TRANSLATION=placeholder` **does not translate**. The source transcript is spoken back; the LCD prefixes it with `UNTRANSLATED:` and the dashboard shows “Local · no translation.” `off` uses the `SOURCE:` prefix. Set `PROJECTFPGA1_TRANSLATION=lemonade` to send the recognized text to a downloaded local FLM chat model (`PROJECTFPGA1_TRANSLATION_MODEL`, default `hy-mt3-flash-1.8b-FLM`; `nemotron3.5-bolt-e4b-FLM` optional fallback). Only a complete model response proceeds to TTS. The LCD receives at most 192 printable ASCII bytes; the dashboard keeps the Unicode text.
- TTS: Windows SAPI through `System.Speech` writes a WAV to memory without PC playback. Set `PROJECTFPGA1_SAPI_VOICE` to the exact name of an installed desktop voice, especially if the Windows default doesn't support your source language. Alternatively set `PROJECTFPGA1_TTS=kokoro`; this needs the downloaded **`kokoro-v1`** model, an installed backend and a voice suitable for the input language. Kokoro's bundled voices do not cover all languages, including Vietnamese. Both produce raw 16 kHz mono PCM for FPGA playback.
- `--backend mock` is **test only**: it sends synthetic silence and a mock label, not recognition or translation. It doesn't call speech services.

## Optional Google Cloud (Vietnamese → English)

Only `--backend google` selects this pipeline and sends recorded audio and text to Google. There is no automatic fallback to it. Enable Speech-to-Text, Cloud Translation (Basic v2), and Text-to-Speech on a Google Cloud project with billing and grant the caller access. Supply an OAuth 2.0 access token with appropriate scope (e.g. `cloud-platform`) as `GOOGLE_CLOUD_ACCESS_TOKEN` in the process environment. Set `GOOGLE_CLOUD_QUOTA_PROJECT` there too if your credentials require a billing/quota project. Do not place either in `.env`. Example after authorizing Google ADC:

```powershell
$env:GOOGLE_CLOUD_ACCESS_TOKEN = (gcloud auth application-default print-access-token)
$env:GOOGLE_CLOUD_QUOTA_PROJECT = 'your-billing-project'
.\program --start --backend google
```

This uses the same Python requirements (`httpx` REST, no Google SDK). The host reads credentials at startup; restart with a fresh token on expiry. Doctor in Google mode does not contact Google. Source/target locales are configurable; Google Translation uses their base language codes.

## Protocol and testing

The serial worker keeps reading while inference runs and waits for each matching playback ACK before sending the next packet. The FPGA ACKs after it commits the data, applying FIFO backpressure. No automatic retransmissions: gaps, malformed current-turn capture, timeout, or pipeline failure discard that turn. On a disconnect the host drops the turn, resets framing on reopen, and waits for a fresh start; the board watchdog clears interrupted reply/playback when the host cannot send ABORT. The 50-second default inference budget leaves margin before this bitstream's 60-second initial reply watchdog. A new start after `REC_END` can retire an interrupted reply, including after a lost final ACK. The locked wire format has no reset marker: an in-place hardware reset that reuses the previous turn ID while the host is recording, idle, or draining can look like a duplicate. Restart the host or reconnect USB to reset deduplication.

Dashboard `REC_END → PLAY_STARTED` is a digital timing marker, not speech-to-speaker latency. `PLAY_END` ACK indicates acceptance, not confirmed speaker completion.

```powershell
.\server\.venv\Scripts\python.exe -X utf8 -B -m unittest discover -s server/tests -v
```

Tests use protocol golden frames, simulated serial turns, mocked speech APIs, and a Windows-only offline SAPI WAV smoke test. No live model downloads or external audio calls are needed to run them.

API references: [Lemonade 2026.51.5](https://github.com/lemonade-sdk/lemonade/blob/v2026.51.5/docs/api/openai.md), [Google STT](https://cloud.google.com/speech-to-text/docs/reference/rest/v1/speech/recognize), [Translation](https://cloud.google.com/translate/docs/reference/rest/v2/translate), [TTS](https://cloud.google.com/text-to-speech/docs/reference/rest/v1/text/synthesize).
