import argparse
import json
import logging
import os
import sys
import threading
import time
from importlib.metadata import version
from pathlib import Path

from serial.tools import list_ports

from .bridge import Bridge, SerialWorker, State
from .config import Config
from .speech import Budget, Lemonade, Pipeline, SpeechError


def ports():
    return sorted(list_ports.comports())


def doctor(config, pipeline):
    print(f"Python {sys.version.split()[0]} ({sys.executable})")
    print(f"pyserial {version('pyserial')}, FastAPI {version('fastapi')}, Uvicorn {version('uvicorn')}")
    present = any(p.device.casefold() == config.port.casefold() for p in ports())
    print(f"Serial: {config.port} @ {config.baud}, 8N1, no flow control — "
          f"{'listed (not opened)' if present else 'not listed'}")
    print(f"Pipeline: {pipeline.label}")
    if pipeline.mode == "google":
        print("Google Cloud credentials present in environment; no remote check or audio upload performed.")
        return present
    if pipeline.mode == "mock":
        return present

    lemonade = Lemonade(config)
    budget = Budget(time.monotonic() + 8, threading.Event())
    print(f"Lemonade: {lemonade.base} (read-only metadata checks)")
    ready = True
    try:
        health = lemonade.get(budget, "/health")
        print(f"  Version: {health.get('version', '?')}; status: {health.get('status', '?')}")
        max_models = health.get("max_models") or {}
        if isinstance(max_models, dict) and max_models:
            t_max = max_models.get("transcription")
            l_max = max_models.get("llm")
            if t_max == -1 and l_max == -1:
                print("  Slots: unlimited (transcription=-1, llm=-1)")
            else:
                print(f"  Slots: transcription={t_max}, llm={l_max}")
        loaded = [
            f"{m.get('model_name', '?')} ({m.get('status', '?')}{', pinned' if m.get('pinned') else ''})"
            for m in health.get("all_models_loaded", []) if isinstance(m, dict)
        ]
        print(f"  Loaded: {', '.join(loaded) if loaded else 'none (cold)'}")
        system = lemonade.get(budget, "/system-info")
        models = [(config.stt_model, "transcription", {"flm", "whispercpp", "moonshine"}, True),
                  (config.tts_model, "tts", {"kokoro"}, config.tts == "kokoro"),
                  (config.translation_model, "chat", {"flm"}, config.translation == "lemonade")]
        for name, feature, allowed, selected in models:
            try:
                model = lemonade.model(budget, name)
                ok = lemonade.ready(model, system, name, feature, allowed)
                recipe = system.get("recipes", {}).get(model.get("recipe"), {})
                default = recipe.get("default_backend", "?")
                backend = recipe.get("backends", {}).get(default, {})
                print(f"  {name}: {ok}; {model.get('recipe', '?')}/{default} "
                      f"{backend.get('state', '?')} {backend.get('version', '')}"
                      f"{' (not selected)' if not selected else ''}")
                ready &= not selected or ok == "downloaded"
            except SpeechError as exc:
                print(f"  {name}: {exc}")
                ready &= not selected
    except (SpeechError, AttributeError, TypeError) as exc:
        print(f"  Unavailable: {exc if isinstance(exc, SpeechError) else type(exc).__name__}")
        ready = False
    if config.tts == "sapi":
        ps = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        installed = os.name == "nt" and ps.is_file()
        print(f"SAPI: {'Windows PowerShell found (voice not exercised)' if installed else 'Windows PowerShell not found'}")
        ready &= installed
    return present and ready


def main(argv=None):
    parser = argparse.ArgumentParser(description="VoiceBridge Windows serial host")
    modes = parser.add_argument_group("Commands (choose one)")
    modes.add_argument("--start", action="store_true", help="Run the serial host and loopback dashboard")
    modes.add_argument("--cli", action="store_true", help="Run in the terminal without the dashboard (prints turn text)")
    parser.add_argument("--watch-stdin", action="store_true", help="Stop cleanly when stdin closes (for GUI wrappers)")
    modes.add_argument("--doctor", action="store_true", help="Check dependencies, serial enumeration, and model readiness without inference")
    modes.add_argument("--warmup", action="store_true", help="Preload and pin downloaded local Lemonade models and warm SAPI without opening serial")
    modes.add_argument("--ports", action="store_true", help="List serial ports without opening them")
    parser.add_argument("--no-pin", action="store_true", help="With --warmup, load models without pinning them against eviction")
    parser.add_argument("command", nargs="?", choices=("ports",), help="Alias for --ports")
    parser.add_argument("--port", help="Override the serial device (default COM5)")
    parser.add_argument("--baud", type=int, help="Override the baud rate (default 921600)")
    parser.add_argument("--backend", choices=("local", "google", "mock"), default="local",
                        help="Google uploads audio/text only when explicitly selected; mock is test-only")
    args = parser.parse_args(argv)
    args.ports |= args.command == "ports"
    # --start --cli is accepted as an explicit dashboard-off override.
    if sum((args.start or args.cli, args.doctor, args.warmup, args.ports)) > 1:
        parser.error("Choose --start/--cli, --doctor, --warmup, or --ports")
    if args.ports:
        found = ports()
        for p in found:
            print(f"{p.device}\t{p.description}")
        if not found:
            print("No serial ports found.")
        return 0
    if not (args.start or args.cli or args.doctor or args.warmup):
        parser.print_help()
        return 0

    try:
        config = Config.load(port=args.port, baud=args.baud)
        pipeline = Pipeline(config, args.backend)
    except ValueError as exc:
        parser.error(str(exc))
    if args.doctor:
        return 0 if doctor(config, pipeline) else 1
    if args.warmup:
        if pipeline.mode != "local":
            print(f"Warmup skipped: backend is {pipeline.mode} (local only).")
            return 0
        pin = not args.no_pin
        print(f"Preloading local models ({'pinned' if pin else 'unpinned'}) for: {pipeline.label}")
        try:
            pipeline.preload(Budget(time.monotonic() + 180, threading.Event()),
                             report=lambda name, ms: print(f"  {name}: ready ({ms} ms)"),
                             pin=pin)
            return 0
        except SpeechError as exc:
            print(f"Warmup failed: {exc}", file=sys.stderr)
            return 1
        finally:
            pipeline.close()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if args.backend == "google":
        logging.warning("GOOGLE CLOUD ENABLED: recordings and text will leave this computer.")
    elif args.backend == "mock":
        logging.warning("MOCK: synthetic silence only; no speech recognition or translation.")
    elif config.translation != "lemonade":
        logging.warning(
            "Local translation is set to '%s' (echo mode, NOT translating). "
            "Set VOICEBRIDGE_TRANSLATION=lemonade for Vietnamese -> English.",
            config.translation,
        )
    stop = threading.Event()
    state = State(config, pipeline.label)
    worker = SerialWorker(config, Bridge(config, pipeline, state), stop)
    if not args.cli:
        import uvicorn

        from .dashboard import HOST, create_app

        app = create_app(state)
    try:
        pipeline.warmup()
    except SpeechError as exc:
        logging.warning("SAPI warmup failed: %s", exc)
    if args.cli and args.watch_stdin:
        def watch_parent():
            try:
                while sys.stdin.buffer.read(1):
                    pass
            except OSError:
                pass
            stop.set()

        threading.Thread(target=watch_parent, name="voicebridge-stdin-watch", daemon=True).start()
    worker.start()
    try:
        if args.cli:
            last = None
            while not stop.is_set():
                latest = state.snapshot()
                if latest != last:
                    last = latest
                    print(json.dumps(latest, ensure_ascii=False), flush=True)
                stop.wait(0.15)
        else:
            uvicorn.run(app, host=HOST, port=config.dashboard_port, access_log=False,
                        proxy_headers=False, ws="none")
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        worker.join(timeout=2)
        pipeline.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
