import argparse
import json
import logging
import os
import sys
import threading
import time
from importlib.metadata import version
from pathlib import Path

from .bridge import Bridge, SerialWorker, State
from .config import Config
from .debug_log import close_logging, log_startup_context, setup_logging
from .ports import (
    detect_fpga_port,
    format_connected_devices,
    list_connected_devices,
    list_serial_ports,
    resolve_port_candidates,
)
from .speech import Budget, Lemonade, Pipeline, SpeechError

LOG = logging.getLogger(__name__)


def ports():
    return list_serial_ports()


def doctor(config, pipeline):
    print(f"Python {sys.version.split()[0]} ({sys.executable})")
    print(f"pyserial {version('pyserial')}, FastAPI {version('fastapi')}, Uvicorn {version('uvicorn')}")
    found = ports()
    listed = {p.device.casefold() for p in found}
    if config.port.strip().casefold() == "auto":
        candidates, resolve_err = resolve_port_candidates("auto", fallback_port=config.fallback_port, ports=found)
        if candidates:
            desc = "; ".join(f"{dev} ({reason})" for dev, reason in candidates)
            present = any(dev.casefold() in listed for dev, _ in candidates)
            status_note = "ready (not opened)" if present else "fallback not listed"
            print(f"Serial: auto @ {config.baud}, 8N1, no flow control — {desc} [{status_note}]")
        else:
            present = False
            print(f"Serial: auto @ {config.baud}, 8N1, no flow control — {resolve_err}")
    else:
        present = config.port.strip().casefold() in listed
        print(f"Serial: {config.port.strip().upper()} @ {config.baud}, 8N1, no flow control — "
              f"{'listed (not opened)' if present else 'not listed'}")
    print(f"Pipeline: {pipeline.label}")
    print(f"Direction: {config.direction} ({config.source_language} -> {config.target_language})")
    if pipeline.mode == "local":
        if config.lemonade_startup == "auto":
            startup_desc = "auto (pinned, ctx_size=2048 on chat, --pmode turbo on FLM)"
        elif config.lemonade_startup == "asis":
            startup_desc = "asis (leave Lemonade server/model flags untouched)"
        else:
            startup_desc = (
                f"custom (ctx_size={config.lemonade_ctx_size}, "
                f"flm_args={config.lemonade_flm_args or '-'}, "
                f"pinned={config.lemonade_pin}, save_options={config.lemonade_save_options})"
            )
        print(f"Startup flags: {startup_desc}")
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
                  (config.translation_model, "chat", {"flm"}, True)]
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
    parser = argparse.ArgumentParser(description="projectfpga1 Windows serial host")
    modes = parser.add_argument_group("Commands (choose one)")
    modes.add_argument("--start", action="store_true", help="Run the serial host and loopback dashboard")
    modes.add_argument("--cli", action="store_true", help="Run in the terminal without the dashboard (prints turn text)")
    parser.add_argument("--watch-stdin", action="store_true", help="Stop cleanly when stdin closes (for GUI wrappers)")
    modes.add_argument("--doctor", action="store_true", help="Check dependencies, serial enumeration, and model readiness without inference")
    modes.add_argument("--warmup", action="store_true", help="Preload and pin downloaded local Lemonade models and warm SAPI without opening serial")
    modes.add_argument("--load-model", nargs="?", const="all", choices=("all", "stt", "translation", "tts"),
                       help="Load Lemonade model(s) using the selected startup flags (default: all)")
    modes.add_argument("--unload-model", nargs="?", const="all", choices=("all", "stt", "translation", "tts"),
                       help="Unload Lemonade model(s) from memory (default: all)")
    modes.add_argument("--model-status", action="store_true",
                       help="Print JSON loaded status of configured Lemonade models without opening serial")
    modes.add_argument("--ports", action="store_true", help="List serial ports without opening them")
    modes.add_argument("--devices", action="store_true", help="List connected serial and USB/FPGA devices without opening them")
    parser.add_argument("--json", action="store_true", help="With --devices or --ports, emit JSON output")
    parser.add_argument("--no-pin", action="store_true", help="With --warmup or custom load, do not pin models against eviction")
    parser.add_argument("--direction", choices=("vi-en", "en-vi"),
                        help="Translation direction: vi-en (VI->EN) or en-vi (EN->VI)")
    parser.add_argument("--mode", dest="capture_mode", choices=("ptt", "auto"),
                        help="Capture mode: ptt (1s warmup then hold BTNC) or auto (hands-free autonomous VAD)")
    iso_group = parser.add_mutually_exclusive_group()
    iso_group.add_argument("--voice-isolation", dest="voice_isolation", action="store_true", default=None,
                           help="Enable MMSE-STFT voice isolation DSP (default: enabled)")
    iso_group.add_argument("--no-voice-isolation", dest="voice_isolation", action="store_false", default=None,
                           help="Disable voice isolation DSP")
    parser.add_argument("--lemonade-startup", choices=("auto", "asis", "custom"),
                        help="Lemonade model startup flags: auto (optimized), asis (untouched), or custom")
    parser.add_argument("--lemonade-ctx-size", type=int,
                        help="Custom Lemonade ctx_size for translation model (-1 = server default)")
    parser.add_argument("--lemonade-flm-args",
                        help="Custom safe FLM serve args, e.g. '--pmode turbo --q-len 10'")
    parser.add_argument("--lemonade-save-options", action="store_true",
                        help="Save custom Lemonade model startup options on load")
    parser.add_argument("--debug", "-v", "--verbose", dest="debug", action="store_true",
                        help="Enable verbose debug tracing to stderr and logs/ folder")
    parser.add_argument("--log-dir", help="Directory for debug log files (default: logs/)")
    parser.add_argument("--log-file", help="Explicit debug log file path")
    parser.add_argument("command", nargs="?", choices=("ports", "devices"), help="Alias for --ports or --devices")
    parser.add_argument("--port", help="Serial device (default auto, or explicit e.g. COM5)")
    parser.add_argument("--fallback-port", help="Optional manual COM port used if --port auto cannot connect (e.g. COM5)")
    parser.add_argument("--auto-connect", action="store_true", help="Auto-detect the Basys 3 USB-UART port (same as --port auto)")
    parser.add_argument("--baud", type=int, help="Override the baud rate (default 921600)")
    parser.add_argument("--backend", choices=("local", "google", "mock"), default="local",
                        help="Google uploads audio/text only when explicitly selected; mock is test-only")
    args = parser.parse_args(argv)
    args.ports |= args.command == "ports"
    args.devices |= args.command == "devices"
    # --start --cli is accepted as an explicit dashboard-off override.
    mode_flags = (
        args.start or args.cli,
        args.doctor,
        args.warmup,
        args.load_model is not None,
        args.unload_model is not None,
        args.model_status,
        args.ports,
        args.devices,
    )
    if sum(mode_flags) > 1:
        parser.error("Choose one command: --start/--cli, --doctor, --warmup, --load-model, --unload-model, --model-status, --ports, or --devices")
    if args.devices:
        log_path = setup_logging(debug=args.debug, mode="devices", log_dir=args.log_dir, log_file=args.log_file)
        if log_path is not None:
            print(f"Debug log: {log_path}", file=sys.stderr)
        try:
            devices = list_connected_devices()
            if args.json:
                print(json.dumps([d.to_dict() for d in devices], ensure_ascii=False, indent=2))
            else:
                print(format_connected_devices(devices))
            return 0
        finally:
            close_logging()
    if args.ports:
        log_path = setup_logging(debug=args.debug, mode="ports", log_dir=args.log_dir, log_file=args.log_file)
        if log_path is not None:
            print(f"Debug log: {log_path}", file=sys.stderr)
        try:
            found = ports()
            if args.json:
                devices = list_connected_devices(include_usb=False, ports=found)
                print(json.dumps([d.to_dict() for d in devices], ensure_ascii=False, indent=2))
                return 0
            detected, reason = detect_fpga_port(found)
            LOG.debug("Ports listed count=%d detected=%s reason=%s", len(found), detected, reason)
            for p in found:
                if detected and p.device.casefold() == detected.casefold():
                    print(f"{p.device}\t{p.description}\tfpga\t{reason}")
                else:
                    print(f"{p.device}\t{p.description}")
            if not found:
                print("No serial ports found.")
            return 0
        finally:
            close_logging()
    if not (args.start or args.cli or args.doctor or args.warmup or args.load_model is not None or args.unload_model is not None or args.model_status):
        parser.print_help()
        return 0
    if args.auto_connect and args.port and args.port.strip().casefold() != "auto":
        parser.error("Cannot combine --auto-connect with an explicit --port")
    selected_port = "auto" if args.auto_connect else args.port

    mode_name = (
        "doctor" if args.doctor
        else "warmup" if args.warmup
        else "load" if args.load_model is not None
        else "unload" if args.unload_model is not None
        else "model-status" if args.model_status
        else "cli" if args.cli
        else "start"
    )
    log_path = setup_logging(debug=args.debug, mode=mode_name, log_dir=args.log_dir, log_file=args.log_file)
    if log_path is not None:
        print(f"Debug log: {log_path}", file=sys.stderr)

    try:
        config = Config.load(
            port=selected_port,
            baud=args.baud,
            fallback_port=args.fallback_port,
            direction=args.direction,
            capture_mode=args.capture_mode,
            voice_isolation=args.voice_isolation,
            lemonade_startup=args.lemonade_startup,
            lemonade_ctx_size=args.lemonade_ctx_size,
            lemonade_flm_args=args.lemonade_flm_args,
            lemonade_pin=False if args.no_pin else None,
            lemonade_save_options=True if args.lemonade_save_options else None,
        )
        pipeline = Pipeline(config, args.backend)
    except ValueError as exc:
        close_logging()
        parser.error(str(exc))
    log_startup_context(LOG, mode=mode_name, config=config, backend=args.backend, log_path=log_path)
    if args.model_status:
        try:
            status = pipeline.model_status(Budget(time.monotonic() + 8, threading.Event()))
            print(json.dumps(status, ensure_ascii=False))
            return 0
        except SpeechError as exc:
            print(json.dumps({"available": False, "stt_loaded": False, "translation_loaded": False, "loaded": [], "error": str(exc)}, ensure_ascii=False))
            return 1
        finally:
            close_logging()
    if args.doctor:
        try:
            ok = doctor(config, pipeline)
            LOG.debug("Doctor completed ok=%s", ok)
            return 0 if ok else 1
        finally:
            close_logging()
    if args.load_model is not None:
        if pipeline.mode != "local":
            print(f"Load skipped: backend is {pipeline.mode} (local only).")
            close_logging()
            return 0
        pin_override = False if args.no_pin else None
        print(f"Loading Lemonade model target={args.load_model} ({config.lemonade_startup})…")
        try:
            pipeline.preload(
                Budget(time.monotonic() + 180, threading.Event()),
                report=lambda name, ms: print(f"  {name}: loaded ({ms} ms)"),
                pin=pin_override,
                target=args.load_model,
            )
            return 0
        except SpeechError as exc:
            print(f"Load failed: {exc}", file=sys.stderr)
            return 1
        finally:
            pipeline.close()
            close_logging()
    if args.unload_model is not None:
        if pipeline.mode != "local":
            print(f"Unload skipped: backend is {pipeline.mode} (local only).")
            close_logging()
            return 0
        print(f"Unloading Lemonade model target={args.unload_model}…")
        try:
            pipeline.unload(
                Budget(time.monotonic() + 60, threading.Event()),
                report=lambda name, ms: print(f"  {name}: unloaded ({ms} ms)"),
                target=args.unload_model,
            )
            return 0
        except SpeechError as exc:
            print(f"Unload failed: {exc}", file=sys.stderr)
            return 1
        finally:
            close_logging()
    if args.warmup:
        if pipeline.mode != "local":
            print(f"Warmup skipped: backend is {pipeline.mode} (local only).")
            close_logging()
            return 0
        pin_override = False if args.no_pin else None
        mode_note = (
            "asis (untouched)" if config.lemonade_startup == "asis"
            else f"{config.lemonade_startup}, {'pinned' if (config.lemonade_pin if pin_override is None else pin_override) else 'unpinned'}"
        )
        print(f"Preloading local models ({mode_note}) for: {pipeline.label}")
        try:
            pipeline.preload(Budget(time.monotonic() + 180, threading.Event()),
                             report=lambda name, ms: print(f"  {name}: ready ({ms} ms)"),
                             pin=pin_override)
            LOG.debug("Warmup completed startup=%s pin_override=%s", config.lemonade_startup, pin_override)
            return 0
        except SpeechError as exc:
            LOG.debug("Warmup failed: %s", exc)
            print(f"Warmup failed: {exc}", file=sys.stderr)
            return 1
        finally:
            pipeline.close()
            close_logging()

    if args.backend == "google":
        logging.warning("GOOGLE CLOUD ENABLED: recordings and text will leave this computer.")
    elif args.backend == "mock":
        logging.warning("MOCK: synthetic silence only; no speech recognition or translation.")
    stop = threading.Event()
    state = State(config, pipeline.label)
    bridge = Bridge(config, pipeline, state)
    worker = SerialWorker(config, bridge, stop)
    if not args.cli:
        import uvicorn

        from .dashboard import HOST, create_app

        app = create_app(state)
    try:
        pipeline.warmup()
    except SpeechError as exc:
        logging.warning("SAPI warmup failed: %s", exc)
    if config.capture_mode == "auto" and pipeline.mode == "local":
        pipeline.prewarm_async(cooldown_s=0.0)
    if args.cli and args.watch_stdin:
        def watch_parent():
            try:
                while True:
                    raw = sys.stdin.buffer.readline()
                    if not raw:
                        break
                    cmd = raw.decode("utf-8", errors="ignore").strip()
                    if cmd == "REPLAY":
                        bridge.request_replay()
                    elif cmd.startswith("MODE:"):
                        bridge.set_capture_mode(cmd[5:].strip().casefold())
                    elif cmd == "ISO:1":
                        bridge.set_voice_isolation(True)
                    elif cmd == "ISO:0":
                        bridge.set_voice_isolation(False)
            except OSError:
                pass
            stop.set()

        threading.Thread(target=watch_parent, name="projectfpga1-stdin-watch", daemon=True).start()
    worker.start()
    try:
        if args.cli:
            last = None
            while not stop.is_set():
                latest = state.snapshot()
                if latest != last:
                    last = latest
                    print(json.dumps(latest, ensure_ascii=False), flush=True)
                stop.wait(0.05)
        else:
            uvicorn.run(app, host=HOST, port=config.dashboard_port, access_log=False,
                        proxy_headers=False, ws="none")
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        worker.join(timeout=2)
        pipeline.close()
        close_logging()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
