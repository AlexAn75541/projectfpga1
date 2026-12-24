#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]
#![deny(unsafe_code)]

mod cli;

#[allow(unsafe_code, clippy::all, clippy::pedantic, clippy::unwrap_used, clippy::expect_used, clippy::panic)]
mod ui {
    slint::include_modules!();
}

use cli::{
    Backend, CancelHandle, CaptureMode, CliError, CliEvent, Direction, LemonadeStartup,
    LiveSession, ModelTarget, OneShotKind, PortEntry, PortMode, SessionConfig, StateSnapshot,
    TtsEngine, find_project_root, refresh_model_status, run_one_shot,
};
use slint::{ComponentHandle, ModelRc, SharedString, VecModel};
use std::cell::RefCell;
use std::collections::VecDeque;
use std::path::PathBuf;
use std::rc::Rc;
use ui::{MainWindow, MenuItem, TimingMetric, TurnItem};

const MAX_LOGS: usize = 1000;
const MAX_HISTORY: usize = 30;
const TARGET_MS: f32 = 3000.0;

const TIMING_FIELDS: &[(&str, &str)] = &[
    ("stt_ms", "STT"),
    ("translation_ms", "Translation"),
    ("tts_ms", "TTS (SAPI)"),
    ("pipeline_ms", "Host Total"),
    ("capture_ms", "Capture"),
    ("rec_end_to_play_started_ms", "PLAY_STARTED*"),
];

struct AppState {
    root: Option<PathBuf>,
    ports: Vec<PortEntry>,
    user_triggered_autoconnect: bool,
    busy: Option<OneShotKind>,
    active_cancel: Option<CancelHandle>,
    session: Option<LiveSession>,
    history: VecDeque<TurnItem>,
    last_turn_key: Option<(u32, String)>,
    dismissed_error: String,
    logs: VecDeque<String>,
}

impl AppState {
    fn new() -> Self {
        let root = find_project_root();
        let mut logs = VecDeque::with_capacity(16);
        match &root {
            Some(path) => logs.push_back(format!("Project root: {}", path.display())),
            None => logs.push_back(format!("ERROR: {}", CliError::MissingProjectRoot)),
        }
        Self {
            root,
            ports: Vec::new(),
            user_triggered_autoconnect: false,
            busy: None,
            active_cancel: None,
            session: None,
            history: VecDeque::new(),
            last_turn_key: None,
            dismissed_error: String::new(),
            logs,
        }
    }

    fn push_log(&mut self, line: impl Into<String>) {
        if self.logs.len() >= MAX_LOGS {
            self.logs.pop_front();
        }
        self.logs.push_back(line.into());
    }

    fn logs_joined(&self) -> SharedString {
        let joined = self
            .logs
            .iter()
            .map(String::as_str)
            .collect::<Vec<_>>()
            .join("\n");
        SharedString::from(joined)
    }

    fn history_model(&self) -> ModelRc<TurnItem> {
        let items: Vec<TurnItem> = self.history.iter().rev().cloned().collect();
        ModelRc::new(VecModel::from(items))
    }
}

fn read_config(win: &MainWindow) -> SessionConfig {
    SessionConfig {
        port_mode: PortMode::from_index(win.get_port_mode_index()),
        port: win.get_port_text().to_string(),
        baud: win.get_baud_text().to_string(),
        backend: Backend::from_index(win.get_backend_index()),
        direction: Direction::from_index(win.get_direction_index()),
        capture_mode: CaptureMode::from_index(win.get_capture_mode_index()),
        voice_isolation: win.get_voice_isolation(),
        lemonade_startup: LemonadeStartup::from_index(win.get_lemonade_startup_index()),
        lemonade_ctx_size: win.get_lemonade_ctx_size().to_string(),
        lemonade_flm_args: win.get_lemonade_flm_args().to_string(),
        lemonade_pin: win.get_lemonade_pin(),
        lemonade_save_options: win.get_lemonade_save_options(),
        stt_model: win.get_stt_model().to_string(),
        translation_model: win.get_translation_model().to_string(),
        tts: TtsEngine::from_index(win.get_tts_index()),
        voice: win.get_voice_text().to_string(),
        debug_verbose: win.get_debug_verbose(),
        google_token: win.get_google_token().to_string(),
        google_quota_project: win.get_google_quota_project().to_string(),
    }
}

fn empty_metrics() -> ModelRc<TimingMetric> {
    let items: Vec<TimingMetric> = TIMING_FIELDS
        .iter()
        .map(|(_, label)| TimingMetric {
            label: SharedString::from(*label),
            value: SharedString::from("—"),
            tone: 0,
        })
        .collect();
    ModelRc::new(VecModel::from(items))
}

fn metrics_from_snapshot(snap: &StateSnapshot) -> ModelRc<TimingMetric> {
    let items: Vec<TimingMetric> = TIMING_FIELDS
        .iter()
        .map(|(key, label)| {
            let (value, tone) = snap.timings_ms.get(*key).map_or_else(
                || (SharedString::from("—"), 0),
                |ms| {
                    let tone = if *key == "pipeline_ms" {
                        if *ms <= 2600 {
                            1
                        } else if *ms <= 3000 {
                            2
                        } else {
                            3
                        }
                    } else {
                        0
                    };
                    (SharedString::from(format!("{ms} ms")), tone)
                },
            );
            TimingMetric {
                label: SharedString::from(*label),
                value,
                tone,
            }
        })
        .collect();
    ModelRc::new(VecModel::from(items))
}

fn apply_lcd_preview(win: &MainWindow, raw: &str) {
    if raw.is_empty() {
        win.set_has_lcd_text(false);
        win.set_lcd_row1(SharedString::from("                "));
        win.set_lcd_row2(SharedString::from("                "));
        win.set_lcd_raw_text(SharedString::default());
        win.set_lcd_pages_text(SharedString::default());
        return;
    }
    let chars: Vec<char> = raw.chars().collect();
    let total_pages = chars.len().div_ceil(32);
    let page_row = |start: usize| -> String {
        let mut s = String::with_capacity(16);
        for i in 0..16 {
            s.push(chars.get(start + i).copied().unwrap_or(' '));
        }
        s
    };
    win.set_has_lcd_text(true);
    win.set_lcd_row1(SharedString::from(page_row(0)));
    win.set_lcd_row2(SharedString::from(page_row(16)));
    win.set_lcd_raw_text(SharedString::from(raw));
    if total_pages <= 1 {
        win.set_lcd_pages_text(SharedString::from(format!(
            "16×2 static ({} / 192 ASCII bytes)",
            chars.len()
        )));
    } else {
        let mut lines = Vec::with_capacity(total_pages + 1);
        lines.push(format!(
            "{total_pages} pages · auto-pages every 2 s ({} / 192 ASCII bytes):",
            chars.len()
        ));
        for page in 0..total_pages {
            let base = page * 32;
            let r1 = page_row(base);
            let r2 = page_row(base + 16);
            lines.push(format!("P{}: [{r1}] / [{r2}]", page + 1));
        }
        win.set_lcd_pages_text(SharedString::from(lines.join("\n")));
    }
}

fn apply_snapshot(win: &MainWindow, state: &mut AppState, snap: &StateSnapshot) {
    let active_label = if snap.stage.is_empty() {
        snap.phase.as_str()
    } else {
        snap.stage.as_str()
    };
    let turn_suffix = snap
        .turn
        .map_or_default(|t| format!(" · Turn #{t}"));
    let (badge, tone) = if !snap.error.is_empty() {
        (format!("{active_label}{turn_suffix}"), 3)
    } else if snap.connected {
        (format!("{active_label}{turn_suffix}"), 1)
    } else {
        (active_label.to_string(), 2)
    };
    win.set_status_badge(SharedString::from(badge));
    win.set_status_tone(tone);

    let summary = if snap.port.is_empty() {
        snap.backend.clone()
    } else {
        format!("{} · {} @ {}", snap.backend, snap.port, snap.baud)
    };
    win.set_connection_summary(SharedString::from(summary));
    win.set_discards_text(SharedString::from(format!(
        "Discards: {}",
        snap.frames_discarded
    )));
    if snap.error.is_empty() {
        state.dismissed_error.clear();
        win.set_error_text(SharedString::default());
    } else if snap.error == state.dismissed_error {
        win.set_error_text(SharedString::default());
    } else {
        state.dismissed_error.clear();
        win.set_error_text(SharedString::from(snap.error.as_str()));
    }

    if snap.transcript.is_empty() {
        win.set_has_transcript(false);
        win.set_transcript_text(SharedString::default());
    } else {
        win.set_has_transcript(true);
        win.set_transcript_text(SharedString::from(snap.transcript.as_str()));
    }

    if snap.output.is_empty() {
        win.set_has_output(false);
        win.set_output_text(SharedString::default());
    } else {
        win.set_has_output(true);
        win.set_output_text(SharedString::from(snap.output.as_str()));
    }
    apply_lcd_preview(win, &snap.lcd_text);
    win.set_has_replay(snap.has_replay);

    win.set_metrics(metrics_from_snapshot(snap));

    let in_progress = snap.phase == "inference" || snap.phase == "recording" || snap.phase == "warming";
    if in_progress {
        win.set_progress_indeterminate(true);
    } else {
        win.set_progress_indeterminate(false);
        let ratio = snap.timings_ms.get("pipeline_ms").map_or(0.0, |ms| {
            #[allow(clippy::cast_precision_loss)]
            let v = (*ms as f32 / TARGET_MS).clamp(0.0, 1.0);
            v
        });
        win.set_progress_value(ratio);
    }

    if let Some(turn_id) = snap.turn
        && !snap.transcript.is_empty()
        && !snap.output.is_empty()
    {
        let key = (turn_id, snap.output.clone());
        if state.last_turn_key.as_ref() != Some(&key) {
            state.last_turn_key = Some(key);
            if state.history.len() >= MAX_HISTORY {
                state.history.pop_front();
            }
            let badge = snap
                .timings_ms
                .get("pipeline_ms")
                .map_or_else(String::new, |ms| format!("{ms} ms total"));
            state.history.push_back(TurnItem {
                #[allow(clippy::cast_possible_wrap)]
                turn: turn_id as i32,
                transcript: SharedString::from(snap.transcript.as_str()),
                output: SharedString::from(snap.output.as_str()),
                timing_badge: SharedString::from(badge),
                updated_at: SharedString::from(snap.updated_at.as_str()),
            });
            win.set_history_items(state.history_model());
        }
    }
}

fn update_ports_ui(win: &MainWindow, state: &mut AppState, list: Vec<PortEntry>) {
    let items: Vec<MenuItem> = list
        .iter()
        .map(|p| {
            let base = if p.description.is_empty() {
                p.device.clone()
            } else {
                format!("{} — {}", p.device, p.description)
            };
            let text = if p.is_fpga {
                format!("[FPGA] {base}")
            } else {
                base
            };
            MenuItem {
                text: SharedString::from(text),
                enabled: true,
                ..MenuItem::default()
            }
        })
        .collect();
    win.set_port_items(ModelRc::new(VecModel::from(items)));

    let fpga_pos = list.iter().position(|p| p.is_fpga);
    if let Some(pos) = fpga_pos {
        if let Some(fpga) = list.get(pos) {
            let hint = if fpga.fpga_reason.is_empty() {
                format!("Detected FPGA: {}", fpga.device)
            } else {
                format!("Detected FPGA: {} ({})", fpga.device, fpga.fpga_reason)
            };
            win.set_auto_port_hint(SharedString::from(hint));
            if win.get_port_text().trim().is_empty() {
                win.set_port_text(SharedString::from(fpga.device.as_str()));
            }
            if state.user_triggered_autoconnect {
                win.set_port_mode_index(0);
                state.push_log(format!("Auto-connect matched {}", fpga.device));
            }
        }
        #[allow(clippy::cast_possible_truncation, clippy::cast_possible_wrap)]
        win.set_selected_port_index(pos as i32);
    } else if let Some(pos) = list
        .iter()
        .position(|p| p.device == win.get_port_text().as_str())
    {
        win.set_auto_port_hint(SharedString::from(
            "No Basys 3 detected — pick a Manual COM port or fallback",
        ));
        if state.user_triggered_autoconnect {
            win.set_port_mode_index(1);
            state.push_log("Auto-connect found no Basys 3; switched to Manual COM.");
        }
        #[allow(clippy::cast_possible_truncation, clippy::cast_possible_wrap)]
        win.set_selected_port_index(pos as i32);
    } else if let Some(first) = list.first() {
        win.set_auto_port_hint(SharedString::from(
            "No Basys 3 detected — pick a Manual COM port or fallback",
        ));
        win.set_port_text(SharedString::from(first.device.as_str()));
        if state.user_triggered_autoconnect {
            win.set_port_mode_index(1);
            state.push_log("Auto-connect found no Basys 3; switched to Manual COM.");
        }
        win.set_selected_port_index(0);
    } else {
        win.set_auto_port_hint(SharedString::from(
            "No COM ports detected — plug in Basys 3 or enter a Manual/Fallback port",
        ));
        win.set_selected_port_index(-1);
    }
    state.user_triggered_autoconnect = false;
    state.ports = list;
}

fn trigger_model_status(
    win: &MainWindow,
    state: &Rc<RefCell<AppState>>,
    tx: &std::sync::mpsc::Sender<CliEvent>,
) {
    let Some(root) = state.borrow().root.clone() else {
        return;
    };
    let cfg = read_config(win);
    let tx_c = tx.clone();
    refresh_model_status(root, cfg, move |event| {
        if tx_c.send(event).is_ok() {
            dispatch_event_loop();
        }
    });
}

fn handle_event(
    win: &MainWindow,
    state: &mut AppState,
    event: CliEvent,
) -> bool {
    match event {
        CliEvent::Ports(list) => {
            update_ports_ui(win, state, list);
            win.set_log_text(state.logs_joined());
            false
        }
        CliEvent::ModelStatus(info) => {
            win.set_stt_loaded(info.stt_loaded);
            win.set_tr_loaded(info.translation_loaded);
            let text = if info.available {
                let stt = if info.stt_loaded { "Loaded" } else { "Unloaded" };
                let tr = if info.translation_loaded { "Loaded" } else { "Unloaded" };
                format!("STT: {stt} · TR: {tr}")
            } else {
                "Lemonade offline / unavailable".to_string()
            };
            win.set_model_status_text(SharedString::from(text));
            false
        }
        CliEvent::OneShotDone {
            kind,
            success,
            cancelled,
            exit_code,
            elapsed_ms,
            output,
        } => {
            state.busy = None;
            state.active_cancel = None;
            win.set_tool_busy(false);
            win.set_busy_label(SharedString::default());
            if state.session.is_none() {
                win.set_progress_indeterminate(false);
            }
            let status = if cancelled {
                "CANCELLED"
            } else if success {
                "OK"
            } else {
                "FAILED"
            };
            let code_str = exit_code.map_or_else(|| "none".to_string(), |c| c.to_string());
            state.push_log(format!(
                "[DONE] {} [{status}] (exit={code_str}, elapsed={elapsed_ms}ms)",
                kind.label()
            ));
            for line in output.lines() {
                state.push_log(line.to_string());
            }
            win.set_log_text(state.logs_joined());
            !matches!(kind, OneShotKind::Ports)
        }
        CliEvent::Snapshot(snap) => {
            apply_snapshot(win, state, &snap);
            false
        }
        CliEvent::Log(line) => {
            state.push_log(line);
            win.set_log_text(state.logs_joined());
            false
        }
        CliEvent::SessionExited(code) => {
            state.session = None;
            win.set_session_running(false);
            win.set_progress_indeterminate(false);
            win.set_status_badge(SharedString::from("Stopped"));
            win.set_status_tone(0);
            state.push_log(format!("CLI session exited (code: {code:?})."));
            win.set_log_text(state.logs_joined());
            true
        }
    }
}

thread_local! {
    static DRAIN: RefCell<Option<Rc<dyn Fn()>>> = RefCell::new(None);
}

fn dispatch_event_loop() {
    let _ = slint::invoke_from_event_loop(|| {
        DRAIN.with(|slot| {
            if let Some(drain_fn) = slot.borrow().as_ref() {
                drain_fn();
            }
        });
    });
}

fn launch_one_shot(
    win: &MainWindow,
    state_rc: &Rc<RefCell<AppState>>,
    tx: &std::sync::mpsc::Sender<CliEvent>,
    kind: OneShotKind,
) {
    let root = {
        let mut st = state_rc.borrow_mut();
        if st.busy.is_some() {
            return;
        }
        let Some(root) = st.root.clone() else {
            st.push_log(format!("ERROR: {}", CliError::MissingProjectRoot));
            win.set_log_text(st.logs_joined());
            return;
        };
        st.busy = Some(kind);
        let dbg_note = if win.get_debug_verbose() {
            " [--debug]"
        } else {
            ""
        };
        st.push_log(format!("=== {} {dbg_note} ===", kind.label()));
        win.set_tool_busy(true);
        win.set_busy_label(SharedString::from(format!("Running {}…", kind.label())));
        win.set_progress_indeterminate(true);
        win.set_log_text(st.logs_joined());
        root
    };
    let cfg = read_config(win);
    let tx_c = tx.clone();
    let cancel = run_one_shot(root, cfg, kind, move |event| {
        if tx_c.send(event).is_ok() {
            dispatch_event_loop();
        }
    });
    state_rc.borrow_mut().active_cancel = Some(cancel);
}

fn cancel_active_operation(win: &MainWindow, state_rc: &Rc<RefCell<AppState>>) {
    let mut st = state_rc.borrow_mut();
    let Some(kind) = st.busy else {
        return;
    };
    let pid = st.active_cancel.as_ref().and_then(CancelHandle::cancel);
    let pid_text = pid.map_or_else(|| "pending".to_string(), |p| p.to_string());
    st.push_log(format!(
        "[CANCEL] Cancelling {} (pid={pid_text})…",
        kind.label()
    ));
    win.set_busy_label(SharedString::from(format!("Cancelling {}…", kind.label())));
    win.set_bottom_tab(1);
    win.set_log_text(st.logs_joined());
}

fn toggle_session(
    win: &MainWindow,
    state_rc: &Rc<RefCell<AppState>>,
    tx: &std::sync::mpsc::Sender<CliEvent>,
) {
    let existing = state_rc.borrow_mut().session.take();
    if let Some(mut session) = existing {
        let mut s = state_rc.borrow_mut();
        s.push_log("Stopping CLI session…");
        let code = session.stop();
        s.push_log(format!("Session stopped (exit code: {code:?})."));
        win.set_session_running(false);
        win.set_progress_indeterminate(false);
        win.set_status_badge(SharedString::from("Stopped"));
        win.set_status_tone(0);
        win.set_log_text(s.logs_joined());
        return;
    }

    let root = {
        let mut s = state_rc.borrow_mut();
        let Some(root) = s.root.clone() else {
            s.push_log(format!("ERROR: {}", CliError::MissingProjectRoot));
            win.set_log_text(s.logs_joined());
            return;
        };
        root
    };
    let cfg = read_config(win);
    let port_desc = match cfg.port_mode {
        PortMode::Auto if cfg.port.trim().is_empty() => "auto".to_string(),
        PortMode::Auto => format!("auto (fallback {})", cfg.port.trim()),
        PortMode::Manual => cfg.port.trim().to_string(),
    };
    {
        let mut s = state_rc.borrow_mut();
        let debug_tag = if cfg.debug_verbose { ", debug=on" } else { "" };
        s.push_log(format!(
            "Starting CLI session ({port_desc} @ {}, backend={}, direction={}, startup={}{debug_tag})…",
            cfg.baud,
            cfg.backend.as_cli_str(),
            cfg.direction.as_cli_str(),
            cfg.lemonade_startup.as_cli_str()
        ));
        win.set_log_text(s.logs_joined());
    }

    let tx_ev = tx.clone();
    match LiveSession::start(&root, &cfg, move |event| {
        if tx_ev.send(event).is_ok() {
            dispatch_event_loop();
        }
    }) {
        Ok(session) => {
            state_rc.borrow_mut().session = Some(session);
            win.set_session_running(true);
            win.set_status_badge(SharedString::from("Starting…"));
            win.set_status_tone(2);
            win.set_progress_indeterminate(true);
            win.set_error_text(SharedString::default());
        }
        Err(err) => {
            let mut s = state_rc.borrow_mut();
            s.push_log(format!("ERROR: {err}"));
            win.set_error_text(SharedString::from(err.to_string()));
            win.set_log_text(s.logs_joined());
        }
    }
}

fn wire_live_controls(win: &MainWindow, state: &Rc<RefCell<AppState>>) {
    {
        let weak = win.as_weak();
        let st = Rc::clone(state);
        win.on_replay_last(move || {
            let mut s = st.borrow_mut();
            if let Some(session) = s.session.as_mut() {
                match session.send_command("REPLAY") {
                    Ok(()) => s.push_log("[REPLAY] Sent replay trigger to Basys 3 speaker."),
                    Err(err) => s.push_log(format!("[REPLAY] ERROR: {err}")),
                }
                if let Some(w) = weak.upgrade() {
                    w.set_log_text(s.logs_joined());
                }
            }
        });
    }
    {
        let weak = win.as_weak();
        let st = Rc::clone(state);
        win.on_capture_mode_changed(move |idx| {
            let mode = CaptureMode::from_index(idx).as_cli_str();
            let mut s = st.borrow_mut();
            if let Some(session) = s.session.as_mut() {
                let _ = session.send_command(&format!("MODE:{mode}"));
                s.push_log(format!("[MODE] Switched live capture mode to {mode}."));
                if let Some(w) = weak.upgrade() {
                    w.set_log_text(s.logs_joined());
                }
            }
        });
    }
    {
        let weak = win.as_weak();
        let st = Rc::clone(state);
        win.on_voice_isolation_toggled(move |enabled| {
            let flag = if enabled { "1" } else { "0" };
            let mut s = st.borrow_mut();
            if let Some(session) = s.session.as_mut() {
                let _ = session.send_command(&format!("ISO:{flag}"));
                s.push_log(format!(
                    "[DSP] Voice isolation {}.",
                    if enabled { "ENABLED" } else { "DISABLED" }
                ));
                if let Some(w) = weak.upgrade() {
                    w.set_log_text(s.logs_joined());
                }
            }
        });
    }
}

fn wire_model_callbacks(
    win: &MainWindow,
    state: &Rc<RefCell<AppState>>,
    tx: &std::sync::mpsc::Sender<CliEvent>,
) {
    {
        let weak = win.as_weak();
        let st = Rc::clone(state);
        let tx_c = tx.clone();
        win.on_load_all_models(move || {
            if let Some(w) = weak.upgrade() {
                launch_one_shot(&w, &st, &tx_c, OneShotKind::LoadModel(ModelTarget::All));
            }
        });
    }
    {
        let weak = win.as_weak();
        let st = Rc::clone(state);
        let tx_c = tx.clone();
        win.on_unload_all_models(move || {
            if let Some(w) = weak.upgrade() {
                launch_one_shot(&w, &st, &tx_c, OneShotKind::UnloadModel(ModelTarget::All));
            }
        });
    }
    {
        let weak = win.as_weak();
        let st = Rc::clone(state);
        let tx_c = tx.clone();
        win.on_toggle_stt_model(move || {
            if let Some(w) = weak.upgrade() {
                let kind = if w.get_stt_loaded() {
                    OneShotKind::UnloadModel(ModelTarget::Stt)
                } else {
                    OneShotKind::LoadModel(ModelTarget::Stt)
                };
                launch_one_shot(&w, &st, &tx_c, kind);
            }
        });
    }
    {
        let weak = win.as_weak();
        let st = Rc::clone(state);
        win.on_cancel_operation(move || {
            if let Some(w) = weak.upgrade() {
                cancel_active_operation(&w, &st);
            }
        });
    }
    {
        let weak = win.as_weak();
        let st = Rc::clone(state);
        let tx_c = tx.clone();
        win.on_toggle_tr_model(move || {
            if let Some(w) = weak.upgrade() {
                let kind = if w.get_tr_loaded() {
                    OneShotKind::UnloadModel(ModelTarget::Translation)
                } else {
                    OneShotKind::LoadModel(ModelTarget::Translation)
                };
                launch_one_shot(&w, &st, &tx_c, kind);
            }
        });
    }
}

fn wire_callbacks(
    win: &MainWindow,
    state: &Rc<RefCell<AppState>>,
    tx: &std::sync::mpsc::Sender<CliEvent>,
) {
    {
        let weak = win.as_weak();
        let st = Rc::clone(state);
        let tx_c = tx.clone();
        win.on_auto_connect_scan(move || {
            if let Some(w) = weak.upgrade() {
                st.borrow_mut().user_triggered_autoconnect = true;
                launch_one_shot(&w, &st, &tx_c, OneShotKind::Ports);
            }
        });
    }
    {
        let weak = win.as_weak();
        let st = Rc::clone(state);
        let tx_c = tx.clone();
        win.on_run_doctor(move || {
            if let Some(w) = weak.upgrade() {
                launch_one_shot(&w, &st, &tx_c, OneShotKind::Doctor);
            }
        });
    }
    {
        let weak = win.as_weak();
        let st = Rc::clone(state);
        let tx_c = tx.clone();
        win.on_run_warmup(move || {
            if let Some(w) = weak.upgrade() {
                launch_one_shot(&w, &st, &tx_c, OneShotKind::Warmup);
            }
        });
    }
    wire_live_controls(win, state);
    wire_model_callbacks(win, state, tx);
    {
        let weak = win.as_weak();
        let st = Rc::clone(state);
        win.on_port_selected(move |idx| {
            if let Some(w) = weak.upgrade()
                && let Ok(i) = usize::try_from(idx)
                && let Some(entry) = st.borrow().ports.get(i)
            {
                w.set_port_text(SharedString::from(entry.device.as_str()));
            }
        });
    }
    {
        let weak = win.as_weak();
        let st = Rc::clone(state);
        win.on_clear_history(move || {
            st.borrow_mut().history.clear();
            if let Some(w) = weak.upgrade() {
                w.set_history_items(st.borrow().history_model());
            }
        });
    }
    {
        let weak = win.as_weak();
        let st = Rc::clone(state);
        win.on_clear_logs(move || {
            st.borrow_mut().logs.clear();
            if let Some(w) = weak.upgrade() {
                w.set_log_text(SharedString::default());
            }
        });
    }
    {
        let weak = win.as_weak();
        win.on_tts_changed(move |idx| {
            if let Some(w) = weak.upgrade() {
                let cur = w.get_voice_text().to_string();
                if idx == 1 && (cur.is_empty() || cur == "Microsoft Zira Desktop") {
                    w.set_voice_text(SharedString::from("af_heart"));
                } else if idx == 0 && (cur.is_empty() || cur == "af_heart") {
                    w.set_voice_text(SharedString::from("Microsoft Zira Desktop"));
                }
            }
        });
    }
    {
        let weak = win.as_weak();
        let st = Rc::clone(state);
        win.on_dismiss_error(move || {
            if let Some(w) = weak.upgrade() {
                st.borrow_mut().dismissed_error = w.get_error_text().to_string();
                w.set_error_text(SharedString::default());
            }
        });
    }
    {
        let weak = win.as_weak();
        let st = Rc::clone(state);
        let tx_sess = tx.clone();
        win.on_toggle_session(move || {
            if let Some(w) = weak.upgrade() {
                toggle_session(&w, &st, &tx_sess);
            }
        });
    }
}

fn main() -> Result<(), slint::PlatformError> {
    let win = MainWindow::new()?;
    win.set_metrics(empty_metrics());

    let state = Rc::new(RefCell::new(AppState::new()));
    win.set_log_text(state.borrow().logs_joined());

    // Thread-safe event channel drained cleanly via invoke_from_event_loop
    // so non-Send Rc<RefCell<AppState>> stays strictly on the UI thread (0% idle CPU).
    let (tx, rx) = std::sync::mpsc::channel::<CliEvent>();
    let ui_drain: Rc<dyn Fn()> = {
        let weak = win.as_weak();
        let state_rc = Rc::clone(&state);
        let tx_refresh = tx.clone();
        Rc::new(move || {
            let Some(w) = weak.upgrade() else {
                return;
            };
            let mut need_status = false;
            {
                let mut st = state_rc.borrow_mut();
                while let Ok(event) = rx.try_recv() {
                    need_status |= handle_event(&w, &mut st, event);
                }
            }
            if need_status {
                trigger_model_status(&w, &state_rc, &tx_refresh);
            }
        })
    };
    DRAIN.with(|slot| {
        *slot.borrow_mut() = Some(ui_drain);
    });

    // Initial port discovery and Lemonade model status check on startup
    launch_one_shot(&win, &state, &tx, OneShotKind::Ports);
    trigger_model_status(&win, &state, &tx);
    wire_callbacks(&win, &state, &tx);

    let result = win.run();
    DRAIN.with(|slot| {
        *slot.borrow_mut() = None;
    });
    if let Some(cancel) = state.borrow_mut().active_cancel.take() {
        let _ = cancel.cancel();
    }
    if let Some(mut session) = state.borrow_mut().session.take() {
        let _ = session.stop();
    }
    result
}
