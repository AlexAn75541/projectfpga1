from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse, Response
from starlette.middleware.trustedhost import TrustedHostMiddleware

HOST = "127.0.0.1"
HEADERS = {
    "Cache-Control": "no-store",
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; connect-src 'self'; "
                               "style-src 'unsafe-inline'; base-uri 'none'; frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}
PAGE = """<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>projectfpga1 · Local dashboard</title>
<style>
  body { font: 1rem/1.55 system-ui, sans-serif; max-width: 50rem; margin: 2rem auto; padding: 0 1rem; background: #f4f6f8; color: #182333; }
  section { background: #fff; border: 1px solid #c9d4de; border-radius: .5rem; padding: .6rem 1rem; margin-block: .75rem; }
  h1, h2, p { margin-block: .45em; } h2 { font-size: 1.15rem; }
  .value { white-space: pre-wrap; overflow-wrap: anywhere; }
</style>
<script defer src="/dashboard.js"></script>
<main>
  <header><h1>projectfpga1</h1><p>Read-only dashboard · this computer only</p></header>
  <section><h2>Status</h2><p id="status" class="value" role="status">Connecting…</p></section>
  <section><h2>Transcript</h2><p id="transcript" class="value" dir="auto">—</p></section>
  <section><h2>Speech output</h2><p id="output" class="value" dir="auto">—</p></section>
  <section><h2>Host timings</h2><p id="timings" class="value">—</p>
    <p>PLAY_STARTED is a board marker, not measured speaker onset.</p></section>
</main>
</html>
"""
SCRIPT = """const put = (id, value) => {
  const el = document.getElementById(id);
  if (el.textContent !== value) el.textContent = value;
};
const names = {
  capture_ms: 'Capture (serial START → END)', stt_ms: 'Speech recognition',
  translation_ms: 'Translation', tts_ms: 'Speech synthesis + normalization',
  pipeline_ms: 'Host pipeline total',
  rec_end_to_play_started_ms: 'REC_END → PLAY_STARTED',
  rec_end_to_play_end_ack_ms: 'REC_END → PLAY_END ACK'
};
async function update() {
  try {
    const reply = await fetch('/api/state', {cache: 'no-store', signal: AbortSignal.timeout(3000)});
    if (!reply.ok) throw new Error('status unavailable');
    const s = await reply.json();
    put('status', [s.backend, `${s.port} @ ${s.baud} · ${s.connected ? 'connected' : 'disconnected'}`,
      `State: ${s.phase}${s.stage ? ' / ' + s.stage : ''} · turn ${s.turn ?? '—'}`,
      `Parser discards: ${s.frames_discarded}`, s.error, s.updated_at].filter(Boolean).join('\\n'));
    put('transcript', s.transcript || '—');
    put('output', s.output || '—');
    put('timings', Object.entries(s.timings_ms).map(([key, ms]) => `${names[key] || key}: ${ms} ms`).join('\\n') || '—');
  } catch {
    put('status', 'Dashboard disconnected; displayed transcript and timings may be stale.');
  } finally {
    setTimeout(update, 500);
  }
}
update();
"""


def create_app(state):
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=[HOST])

    @app.get("/")
    def home():
        return HTMLResponse(PAGE, headers=HEADERS)

    @app.get("/dashboard.js")
    def script():
        return Response(SCRIPT, media_type="text/javascript", headers=HEADERS)

    @app.get("/api/state")
    def status():
        return JSONResponse(state.snapshot(), headers=HEADERS)

    return app
