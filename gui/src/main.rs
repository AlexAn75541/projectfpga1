#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod cli;

use cli::{
    find_project_root, run_one_shot, CliEvent, LiveSession, OneShotKind, PortEntry, SessionConfig,
    StateSnapshot,
};
use eframe::egui::{self, Color32, FontData, FontDefinitions, FontFamily, RichText};
use std::collections::VecDeque;
use std::path::PathBuf;
use std::sync::mpsc::{self, Receiver, Sender};

const MAX_LOGS: usize = 300;
const MAX_HISTORY: usize = 30;

const TIMING_LABELS: &[(&str, &str)] = &[
    ("capture_ms", "Capture (START → END)"),
    ("stt_ms", "Speech recognition (STT)"),
    ("translation_ms", "Translation (VI → EN)"),
    ("tts_ms", "Speech synthesis (TTS)"),
    ("pipeline_ms", "Host pipeline total"),
    ("rec_end_to_play_started_ms", "REC_END → PLAY_STARTED*"),
    ("rec_end_to_play_end_ack_ms", "REC_END → PLAY_END ACK*"),
];

#[derive(Debug, Clone)]
struct TurnRecord {
    turn: u32,
    transcript: String,
    output: String,
    pipeline_ms: Option<i64>,
    updated_at: String,
}

struct VoiceBridgeApp {
    root: Option<PathBuf>,
    cfg: SessionConfig,
    ports: Vec<PortEntry>,
    busy: Option<OneShotKind>,
    session: Option<LiveSession>,
    snapshot: StateSnapshot,
    history: VecDeque<TurnRecord>,
    last_recorded_turn: Option<(u32, String)>,
    logs: VecDeque<String>,
    show_console: bool,
    tx: Sender<CliEvent>,
    rx: Receiver<CliEvent>,
    startup_done: bool,
}

impl VoiceBridgeApp {
    fn new(cc: &eframe::CreationContext<'_>) -> Self {
        install_unicode_font(&cc.egui_ctx);
        let (tx, rx) = mpsc::channel();
        let root = find_project_root();
        let mut logs = VecDeque::new();
        match &root {
            Some(path) => logs.push_back(format!("Project root: {}", path.display())),
            None => logs.push_back(
                "ERROR: Could not find server/__main__.py. Run from the project root or gui\\."
                    .to_string(),
            ),
        }
        Self {
            root,
            cfg: SessionConfig::default(),
            ports: Vec::new(),
            busy: None,
            session: None,
            snapshot: StateSnapshot {
                phase: "stopped".to_string(),
                ..StateSnapshot::default()
            },
            history: VecDeque::new(),
            last_recorded_turn: None,
            logs,
            show_console: true,
            tx,
            rx,
            startup_done: false,
        }
    }

    fn push_log(&mut self, line: impl Into<String>) {
        if self.logs.len() >= MAX_LOGS {
            self.logs.pop_front();
        }
        self.logs.push_back(line.into());
    }

    fn trigger_one_shot(&mut self, ctx: &egui::Context, kind: OneShotKind) {
        if self.busy.is_some() {
            return;
        }
        let Some(root) = self.root.clone() else {
            self.push_log("ERROR: Project root not found.");
            return;
        };
        self.busy = Some(kind);
        self.push_log(format!("Running --{}…", kind.label().to_ascii_lowercase()));
        run_one_shot(root, self.cfg.clone(), kind, self.tx.clone(), ctx.clone());
    }

    fn start_session(&mut self, ctx: &egui::Context) {
        if self.session.is_some() {
            return;
        }
        let Some(root) = self.root.clone() else {
            self.push_log("ERROR: Project root not found.");
            return;
        };
        self.push_log(format!(
            "Starting CLI session ({} @ {}, backend={}, translation={})…",
            self.cfg.port, self.cfg.baud, self.cfg.backend, self.cfg.translation
        ));
        match LiveSession::start(&root, &self.cfg, self.tx.clone(), ctx.clone()) {
            Ok(session) => {
                self.session = Some(session);
                self.snapshot = StateSnapshot {
                    port: self.cfg.port.clone(),
                    baud: self.cfg.baud.parse().unwrap_or(921600),
                    phase: "starting".to_string(),
                    ..StateSnapshot::default()
                };
            }
            Err(err) => {
                self.push_log(format!("ERROR: {err}"));
            }
        }
    }

    fn stop_session(&mut self) {
        if let Some(mut session) = self.session.take() {
            self.push_log("Stopping CLI session…");
            let code = session.stop();
            self.push_log(format!("Session stopped (exit code: {code:?})."));
            self.snapshot.connected = false;
            self.snapshot.phase = "stopped".to_string();
            self.snapshot.stage.clear();
        }
    }

    fn drain_events(&mut self) {
        while let Ok(event) = self.rx.try_recv() {
            match event {
                CliEvent::Ports(list) => {
                    self.ports = list;
                    if !self.ports.is_empty()
                        && !self.ports.iter().any(|p| p.device == self.cfg.port)
                    {
                        self.cfg.port = self.ports[0].device.clone();
                    }
                }
                CliEvent::OneShotDone {
                    kind,
                    success,
                    output,
                } => {
                    self.busy = None;
                    let status = if success { "OK" } else { "FAILED" };
                    self.push_log(format!("--- {} [{status}] ---", kind.label()));
                    if !output.is_empty() {
                        for line in output.lines() {
                            self.push_log(line.to_string());
                        }
                    }
                }
                CliEvent::Snapshot(snap) => {
                    if let Some(turn_id) = snap.turn {
                        if !snap.output.is_empty() && !snap.transcript.is_empty() {
                            let key = (turn_id, snap.output.clone());
                            if self.last_recorded_turn.as_ref() != Some(&key) {
                                self.last_recorded_turn = Some(key);
                                if self.history.len() >= MAX_HISTORY {
                                    self.history.pop_front();
                                }
                                self.history.push_back(TurnRecord {
                                    turn: turn_id,
                                    transcript: snap.transcript.clone(),
                                    output: snap.output.clone(),
                                    pipeline_ms: snap.timings_ms.get("pipeline_ms").copied(),
                                    updated_at: snap.updated_at.clone(),
                                });
                            }
                        }
                    }
                    self.snapshot = snap;
                }
                CliEvent::Log(line) => self.push_log(line),
                CliEvent::SessionExited(code) => {
                    self.push_log(format!("CLI session exited (code: {code:?})."));
                    self.session = None;
                    self.snapshot.connected = false;
                    self.snapshot.phase = "stopped".to_string();
                }
            }
        }

        if let Some(session) = self.session.as_mut() {
            if let Some(code) = session.poll_exit() {
                let _ = self.tx.send(CliEvent::SessionExited(code));
            }
        }
    }
}

impl Drop for VoiceBridgeApp {
    fn drop(&mut self) {
        if let Some(mut session) = self.session.take() {
            let _ = session.stop();
        }
    }
}

impl eframe::App for VoiceBridgeApp {
    fn update(&mut self, ctx: &egui::Context, _frame: &mut eframe::Frame) {
        if !self.startup_done {
            self.startup_done = true;
            self.trigger_one_shot(ctx, OneShotKind::Ports);
        }
        self.drain_events();
        if self.session.is_some() || self.busy.is_some() {
            ctx.request_repaint_after(std::time::Duration::from_millis(120));
        }

        // Top toolbar
        egui::TopBottomPanel::top("top_bar").show(ctx, |ui| {
            ui.add_space(4.0);
            ui.horizontal_wrapped(|ui| {
                ui.heading("VoiceBridge Round 1");
                ui.separator();

                let (badge_text, badge_color) = if self.session.is_some() {
                    if self.snapshot.connected {
                        (
                            format!(
                                "● {} · turn {}",
                                if self.snapshot.stage.is_empty() {
                                    self.snapshot.phase.as_str()
                                } else {
                                    self.snapshot.stage.as_str()
                                },
                                self.snapshot
                                    .turn
                                    .map(|t| t.to_string())
                                    .unwrap_or_else(|| "—".to_string())
                            ),
                            Color32::from_rgb(46, 160, 67),
                        )
                    } else {
                        (
                            format!("● {}", self.snapshot.phase),
                            Color32::from_rgb(210, 153, 34),
                        )
                    }
                } else {
                    ("● stopped".to_string(), Color32::from_rgb(130, 138, 150))
                };
                ui.label(RichText::new(badge_text).color(badge_color).strong());

                ui.separator();
                let idle_tools = self.busy.is_none();
                if ui
                    .add_enabled(idle_tools, egui::Button::new("Refresh Ports"))
                    .clicked()
                {
                    self.trigger_one_shot(ctx, OneShotKind::Ports);
                }
                if ui
                    .add_enabled(idle_tools, egui::Button::new("Doctor"))
                    .clicked()
                {
                    self.trigger_one_shot(ctx, OneShotKind::Doctor);
                }
                if ui
                    .add_enabled(
                        idle_tools && self.session.is_none(),
                        egui::Button::new("Warmup Models"),
                    )
                    .clicked()
                {
                    self.trigger_one_shot(ctx, OneShotKind::Warmup);
                }

                if self.session.is_none() {
                    if ui
                        .add(
                            egui::Button::new(RichText::new("▶ Start Session").strong())
                                .fill(Color32::from_rgb(35, 134, 54)),
                        )
                        .clicked()
                    {
                        self.start_session(ctx);
                    }
                } else if ui
                    .add(
                        egui::Button::new(RichText::new("■ Stop Session").strong())
                            .fill(Color32::from_rgb(185, 50, 50)),
                    )
                    .clicked()
                {
                    self.stop_session();
                }

                if let Some(kind) = self.busy {
                    ui.spinner();
                    ui.label(format!("Running {}…", kind.label()));
                }
            });
            ui.add_space(4.0);
        });

        // Bottom console
        egui::TopBottomPanel::bottom("console_panel")
            .resizable(true)
            .default_height(155.0)
            .show(ctx, |ui| {
                ui.horizontal(|ui| {
                    ui.checkbox(&mut self.show_console, "CLI Log");
                    if ui.button("Clear Log").clicked() {
                        self.logs.clear();
                    }
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                        ui.label(
                            RichText::new("Native Rust GUI · Zero HTML / WebView")
                                .small()
                                .weak(),
                        );
                    });
                });
                if self.show_console {
                    egui::ScrollArea::vertical()
                        .stick_to_bottom(true)
                        .show(ui, |ui| {
                            for line in &self.logs {
                                ui.monospace(line);
                            }
                        });
                }
            });

        // Left configuration sidebar
        egui::SidePanel::left("config_panel")
            .resizable(true)
            .default_width(290.0)
            .show(ctx, |ui| {
                let locked = self.session.is_some();
                ui.add_space(4.0);
                ui.heading("Host Configuration");
                if locked {
                    ui.label(
                        RichText::new("Stop session to edit configuration.")
                            .small()
                            .color(Color32::from_rgb(210, 153, 34)),
                    );
                }
                ui.add_enabled_ui(!locked, |ui| {
                    ui.add_space(6.0);
                    ui.label("Serial Port");
                    ui.horizontal(|ui| {
                        egui::ComboBox::from_id_salt("port_combo")
                            .selected_text(&self.cfg.port)
                            .width(120.0)
                            .show_ui(ui, |ui| {
                                for p in &self.ports {
                                    let text = if p.description.is_empty() {
                                        p.device.clone()
                                    } else {
                                        format!("{} ({})", p.device, p.description)
                                    };
                                    ui.selectable_value(&mut self.cfg.port, p.device.clone(), text);
                                }
                            });
                        ui.add(egui::TextEdit::singleline(&mut self.cfg.port).desired_width(70.0));
                    });

                    ui.label("Baud Rate");
                    ui.text_edit_singleline(&mut self.cfg.baud);

                    ui.separator();
                    ui.label("Backend");
                    egui::ComboBox::from_id_salt("backend_combo")
                        .selected_text(&self.cfg.backend)
                        .show_ui(ui, |ui| {
                            ui.selectable_value(
                                &mut self.cfg.backend,
                                "local".to_string(),
                                "local (Lemonade FLM)",
                            );
                            ui.selectable_value(
                                &mut self.cfg.backend,
                                "mock".to_string(),
                                "mock (silence test only)",
                            );
                            ui.selectable_value(
                                &mut self.cfg.backend,
                                "google".to_string(),
                                "google (opt-in cloud)",
                            );
                        });

                    if self.cfg.backend == "local" {
                        ui.label("Translation Mode");
                        egui::ComboBox::from_id_salt("translation_combo")
                            .selected_text(&self.cfg.translation)
                            .show_ui(ui, |ui| {
                                ui.selectable_value(
                                    &mut self.cfg.translation,
                                    "lemonade".to_string(),
                                    "lemonade (VI → EN)",
                                );
                                ui.selectable_value(
                                    &mut self.cfg.translation,
                                    "placeholder".to_string(),
                                    "placeholder (UNTRANSLATED echo)",
                                );
                                ui.selectable_value(
                                    &mut self.cfg.translation,
                                    "off".to_string(),
                                    "off (SOURCE echo)",
                                );
                            });

                        ui.label("STT Model");
                        ui.text_edit_singleline(&mut self.cfg.stt_model);
                        ui.label("Translation Model");
                        ui.text_edit_singleline(&mut self.cfg.translation_model);

                        ui.separator();
                        ui.label("TTS Engine");
                        egui::ComboBox::from_id_salt("tts_combo")
                            .selected_text(&self.cfg.tts)
                            .show_ui(ui, |ui| {
                                ui.selectable_value(
                                    &mut self.cfg.tts,
                                    "sapi".to_string(),
                                    "sapi (persistent 16 kHz)",
                                );
                                ui.selectable_value(
                                    &mut self.cfg.tts,
                                    "kokoro".to_string(),
                                    "kokoro (local Lemonade)",
                                );
                            });

                        if self.cfg.tts == "sapi" {
                            ui.label("SAPI Voice");
                            ui.text_edit_singleline(&mut self.cfg.sapi_voice);
                        } else {
                            ui.label("Kokoro Voice");
                            ui.text_edit_singleline(&mut self.cfg.kokoro_voice);
                        }
                    } else if self.cfg.backend == "google" {
                        ui.add_space(4.0);
                        ui.label(
                            RichText::new(
                                "Uploads audio & text to Google Cloud. Held in RAM only.",
                            )
                            .small()
                            .color(Color32::from_rgb(235, 110, 80)),
                        );
                        ui.label("OAuth Access Token");
                        ui.add(
                            egui::TextEdit::singleline(&mut self.cfg.google_token).password(true),
                        );
                        ui.label("Quota Project (optional)");
                        ui.text_edit_singleline(&mut self.cfg.google_quota_project);
                    }
                });

                ui.separator();
                ui.label(RichText::new("Vivado FPGA tasks").strong());
                ui.label(
                    RichText::new(
                        "Simulation, implementation, bitstream generation, and board programming are done in Vivado GUI (see README.md).",
                    )
                    .small()
                    .weak(),
                );
            });

        // Main center status panel
        egui::CentralPanel::default().show(ctx, |ui| {
            egui::ScrollArea::vertical().show(ui, |ui| {
                if !self.snapshot.error.is_empty() {
                    egui::Frame::group(ui.style())
                        .fill(Color32::from_rgb(85, 28, 28))
                        .show(ui, |ui| {
                            ui.label(
                                RichText::new(format!("Error: {}", self.snapshot.error))
                                    .color(Color32::from_rgb(255, 200, 200))
                                    .strong(),
                            );
                        });
                    ui.add_space(6.0);
                }

                // Connection summary
                ui.horizontal_wrapped(|ui| {
                    ui.label(
                        RichText::new(if self.snapshot.backend.is_empty() {
                            "No active session"
                        } else {
                            self.snapshot.backend.as_str()
                        })
                        .strong(),
                    );
                    if !self.snapshot.port.is_empty() {
                        ui.separator();
                        ui.label(format!("{} @ {}", self.snapshot.port, self.snapshot.baud));
                    }
                    ui.separator();
                    ui.label(format!(
                        "Parser discards: {}",
                        self.snapshot.frames_discarded
                    ));
                    if !self.snapshot.updated_at.is_empty() {
                        ui.separator();
                        ui.label(RichText::new(&self.snapshot.updated_at).small().weak());
                    }
                });

                ui.add_space(8.0);
                egui::Frame::group(ui.style()).show(ui, |ui| {
                    ui.set_min_width(ui.available_width());
                    ui.label(RichText::new("Vietnamese Transcript").strong());
                    ui.add_space(2.0);
                    let text = if self.snapshot.transcript.is_empty() {
                        "—"
                    } else {
                        self.snapshot.transcript.as_str()
                    };
                    ui.label(RichText::new(text).size(20.0));
                });

                ui.add_space(6.0);
                egui::Frame::group(ui.style()).show(ui, |ui| {
                    ui.set_min_width(ui.available_width());
                    ui.label(RichText::new("English Speech Output").strong());
                    ui.add_space(2.0);
                    let text = if self.snapshot.output.is_empty() {
                        "—"
                    } else {
                        self.snapshot.output.as_str()
                    };
                    ui.label(RichText::new(text).size(20.0));
                });

                ui.add_space(8.0);
                egui::Frame::group(ui.style()).show(ui, |ui| {
                    ui.set_min_width(ui.available_width());
                    ui.label(RichText::new("Host Stage Timings").strong());
                    ui.add_space(4.0);
                    egui::Grid::new("timings_grid")
                        .striped(true)
                        .min_col_width(220.0)
                        .show(ui, |ui| {
                            for (key, label) in TIMING_LABELS {
                                ui.label(*label);
                                if let Some(ms) = self.snapshot.timings_ms.get(*key) {
                                    let color = if *key == "pipeline_ms" {
                                        if *ms <= 2600 {
                                            Color32::from_rgb(46, 160, 67)
                                        } else if *ms <= 3000 {
                                            Color32::from_rgb(210, 153, 34)
                                        } else {
                                            Color32::from_rgb(235, 90, 90)
                                        }
                                    } else {
                                        ui.visuals().text_color()
                                    };
                                    ui.label(RichText::new(format!("{ms} ms")).color(color).strong());
                                } else {
                                    ui.label(RichText::new("—").weak());
                                }
                                ui.end_row();
                            }
                        });
                    ui.add_space(3.0);
                    ui.label(
                        RichText::new(
                            "* Digital markers only; competition latency is measured from physical end-of-speech to audible speaker onset (≤ 3.0 s target).",
                        )
                        .small()
                        .weak(),
                    );
                });

                ui.add_space(8.0);
                egui::Frame::group(ui.style()).show(ui, |ui| {
                    ui.set_min_width(ui.available_width());
                    ui.horizontal(|ui| {
                        ui.label(RichText::new("Session Turn History (in memory only)").strong());
                        if ui.button("Clear").clicked() {
                            self.history.clear();
                        }
                    });
                    if self.history.is_empty() {
                        ui.label(RichText::new("No completed turns yet.").weak());
                    } else {
                        for item in self.history.iter().rev() {
                            ui.separator();
                            let ms_str = item
                                .pipeline_ms
                                .map(|m| format!(" · {m} ms"))
                                .unwrap_or_default();
                            ui.label(
                                RichText::new(format!(
                                    "Turn #{}{} ({})",
                                    item.turn, ms_str, item.updated_at
                                ))
                                .small()
                                .weak(),
                            );
                            ui.label(format!("VI: {}", item.transcript));
                            ui.label(format!("EN: {}", item.output));
                        }
                    }
                });
            });
        });
    }
}

fn install_unicode_font(ctx: &egui::Context) {
    let candidates = [
        r"C:\Windows\Fonts\segoeui.ttf",
        r"C:\Windows\Fonts\arial.ttf",
    ];
    for path in candidates {
        if let Ok(bytes) = std::fs::read(path) {
            let mut fonts = FontDefinitions::default();
            fonts
                .font_data
                .insert("win_unicode".to_string(), FontData::from_owned(bytes).into());
            fonts
                .families
                .entry(FontFamily::Proportional)
                .or_default()
                .insert(0, "win_unicode".to_string());
            ctx.set_fonts(fonts);
            return;
        }
    }
}

fn main() -> eframe::Result<()> {
    let options = eframe::NativeOptions {
        viewport: egui::ViewportBuilder::default()
            .with_title("VoiceBridge Round 1 — Native Control Panel")
            .with_inner_size([1080.0, 720.0])
            .with_min_inner_size([820.0, 540.0]),
        ..Default::default()
    };
    eframe::run_native(
        "VoiceBridge Round 1",
        options,
        Box::new(|cc| Ok(Box::new(VoiceBridgeApp::new(cc)))),
    )
}
