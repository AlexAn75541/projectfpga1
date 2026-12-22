use serde::Deserialize;
use std::collections::BTreeMap;
use std::io::{BufRead, BufReader};
use std::path::{Path, PathBuf};
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::mpsc::Sender;
use std::thread;
use std::time::{Duration, Instant};

#[cfg(windows)]
use std::os::windows::process::CommandExt;

#[cfg(windows)]
const CREATE_NO_WINDOW: u32 = 0x0800_0000;

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct PortEntry {
    pub device: String,
    pub description: String,
}

#[derive(Debug, Clone, Deserialize, Default)]
pub struct StateSnapshot {
    #[serde(default)]
    pub port: String,
    #[serde(default)]
    pub baud: u32,
    #[serde(default)]
    pub backend: String,
    #[serde(default)]
    pub connected: bool,
    #[serde(default)]
    pub phase: String,
    #[serde(default)]
    pub turn: Option<u32>,
    #[serde(default)]
    pub transcript: String,
    #[serde(default)]
    pub output: String,
    #[serde(default)]
    pub stage: String,
    #[serde(default)]
    pub timings_ms: BTreeMap<String, i64>,
    #[serde(default)]
    pub error: String,
    #[serde(default)]
    pub frames_discarded: u64,
    #[serde(default)]
    pub updated_at: String,
}

#[derive(Debug, Clone)]
pub struct SessionConfig {
    pub port: String,
    pub baud: String,
    pub backend: String,
    pub translation: String,
    pub stt_model: String,
    pub translation_model: String,
    pub tts: String,
    pub sapi_voice: String,
    pub kokoro_voice: String,
    pub google_token: String,
    pub google_quota_project: String,
}

impl Default for SessionConfig {
    fn default() -> Self {
        Self {
            port: "COM5".to_string(),
            baud: "921600".to_string(),
            backend: "local".to_string(),
            translation: "lemonade".to_string(),
            stt_model: "whisper-v3-turbo-FLM".to_string(),
            translation_model: "hy-mt3-flash-1.8b-FLM".to_string(),
            tts: "sapi".to_string(),
            sapi_voice: "Microsoft Zira Desktop".to_string(),
            kokoro_voice: String::new(),
            google_token: String::new(),
            google_quota_project: String::new(),
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum OneShotKind {
    Ports,
    Doctor,
    Warmup,
}

impl OneShotKind {
    pub fn label(self) -> &'static str {
        match self {
            Self::Ports => "Ports",
            Self::Doctor => "Doctor",
            Self::Warmup => "Warmup",
        }
    }
}

#[derive(Debug)]
pub enum CliEvent {
    Ports(Vec<PortEntry>),
    OneShotDone {
        kind: OneShotKind,
        success: bool,
        output: String,
    },
    Snapshot(StateSnapshot),
    Log(String),
    SessionExited(Option<i32>),
}

pub fn find_project_root() -> Option<PathBuf> {
    let mut candidates = Vec::new();
    if let Ok(cwd) = std::env::current_dir() {
        candidates.push(cwd);
    }
    if let Ok(exe) = std::env::current_exe() {
        if let Some(parent) = exe.parent() {
            candidates.push(parent.to_path_buf());
        }
    }
    for start in candidates {
        for ancestor in start.ancestors() {
            if ancestor.join("server").join("__main__.py").is_file() {
                return Some(ancestor.to_path_buf());
            }
        }
    }
    None
}

pub fn resolve_python(root: &Path) -> (PathBuf, Vec<String>) {
    let venv_py = root.join("server").join(".venv").join("Scripts").join("python.exe");
    if venv_py.is_file() {
        return (venv_py, Vec::new());
    }
    (PathBuf::from("py"), vec!["-3.14".to_string()])
}

pub fn build_command(root: &Path, cfg: &SessionConfig, extra_args: &[&str]) -> Command {
    let (program, prefix) = resolve_python(root);
    let mut cmd = Command::new(program);
    cmd.current_dir(root);
    for arg in prefix {
        cmd.arg(arg);
    }
    cmd.args(["-X", "utf8", "-B", "-m", "server"]);
    cmd.args(extra_args);
    if !cfg.port.trim().is_empty() {
        cmd.args(["--port", cfg.port.trim()]);
    }
    if !cfg.baud.trim().is_empty() {
        cmd.args(["--baud", cfg.baud.trim()]);
    }
    cmd.args(["--backend", cfg.backend.as_str()]);

    cmd.env("VOICEBRIDGE_PORT", cfg.port.trim());
    cmd.env("VOICEBRIDGE_BAUD", cfg.baud.trim());
    cmd.env("VOICEBRIDGE_TRANSLATION", cfg.translation.as_str());
    cmd.env("VOICEBRIDGE_STT_MODEL", cfg.stt_model.trim());
    cmd.env("VOICEBRIDGE_TRANSLATION_MODEL", cfg.translation_model.trim());
    cmd.env("VOICEBRIDGE_TTS", cfg.tts.as_str());
    cmd.env("VOICEBRIDGE_SAPI_VOICE", cfg.sapi_voice.trim());
    cmd.env("VOICEBRIDGE_KOKORO_VOICE", cfg.kokoro_voice.trim());

    // Pass Google credentials only when explicitly running google backend.
    cmd.env_remove("GOOGLE_CLOUD_ACCESS_TOKEN");
    cmd.env_remove("GOOGLE_CLOUD_QUOTA_PROJECT");
    if cfg.backend == "google" {
        if !cfg.google_token.trim().is_empty() {
            cmd.env("GOOGLE_CLOUD_ACCESS_TOKEN", cfg.google_token.trim());
        }
        if !cfg.google_quota_project.trim().is_empty() {
            cmd.env("GOOGLE_CLOUD_QUOTA_PROJECT", cfg.google_quota_project.trim());
        }
    }

    #[cfg(windows)]
    cmd.creation_flags(CREATE_NO_WINDOW);

    cmd
}

pub fn parse_ports(output: &str) -> Vec<PortEntry> {
    let mut entries = Vec::new();
    for line in output.lines() {
        let trimmed = line.trim();
        if trimmed.is_empty() || trimmed.eq_ignore_ascii_case("No serial ports found.") {
            continue;
        }
        if let Some((dev, desc)) = trimmed.split_once('\t') {
            entries.push(PortEntry {
                device: dev.trim().to_string(),
                description: desc.trim().to_string(),
            });
        } else if trimmed.to_ascii_uppercase().starts_with("COM") {
            entries.push(PortEntry {
                device: trimmed.to_string(),
                description: String::new(),
            });
        }
    }
    entries
}

pub fn run_one_shot(
    root: PathBuf,
    cfg: SessionConfig,
    kind: OneShotKind,
    tx: Sender<CliEvent>,
    ctx: eframe::egui::Context,
) {
    thread::spawn(move || {
        let flag = match kind {
            OneShotKind::Ports => "--ports",
            OneShotKind::Doctor => "--doctor",
            OneShotKind::Warmup => "--warmup",
        };
        let mut cmd = if kind == OneShotKind::Ports {
            let (program, prefix) = resolve_python(&root);
            let mut c = Command::new(program);
            c.current_dir(&root);
            for arg in prefix {
                c.arg(arg);
            }
            c.args(["-X", "utf8", "-B", "-m", "server", "--ports"]);
            #[cfg(windows)]
            c.creation_flags(CREATE_NO_WINDOW);
            c
        } else {
            build_command(&root, &cfg, &[flag])
        };

        match cmd.output() {
            Ok(out) => {
                let mut text = String::from_utf8_lossy(&out.stdout).into_owned();
                let stderr = String::from_utf8_lossy(&out.stderr);
                if !stderr.trim().is_empty() {
                    if !text.is_empty() && !text.ends_with('\n') {
                        text.push('\n');
                    }
                    text.push_str(stderr.trim_end());
                }
                if kind == OneShotKind::Ports && out.status.success() {
                    let _ = tx.send(CliEvent::Ports(parse_ports(&text)));
                }
                let _ = tx.send(CliEvent::OneShotDone {
                    kind,
                    success: out.status.success(),
                    output: text.trim_end().to_string(),
                });
            }
            Err(err) => {
                let _ = tx.send(CliEvent::OneShotDone {
                    kind,
                    success: false,
                    output: format!("Failed to start {} command: {err}", kind.label()),
                });
            }
        }
        ctx.request_repaint();
    });
}

pub struct LiveSession {
    child: Child,
    stdin: Option<ChildStdin>,
}

impl LiveSession {
    pub fn start(
        root: &Path,
        cfg: &SessionConfig,
        tx: Sender<CliEvent>,
        ctx: eframe::egui::Context,
    ) -> Result<Self, String> {
        let mut cmd = build_command(root, cfg, &["--cli", "--watch-stdin"]);
        cmd.stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped());

        let mut child = cmd
            .spawn()
            .map_err(|e| format!("Failed to launch VoiceBridge CLI: {e}"))?;
        let stdin = child.stdin.take();
        let stdout = child.stdout.take();
        let stderr = child.stderr.take();

        if let Some(out) = stdout {
            let tx_out = tx.clone();
            let ctx_out = ctx.clone();
            thread::spawn(move || {
                let reader = BufReader::new(out);
                for line in reader.lines() {
                    match line {
                        Ok(l) => {
                            let trimmed = l.trim();
                            if trimmed.is_empty() {
                                continue;
                            }
                            if let Ok(snap) = serde_json::from_str::<StateSnapshot>(trimmed) {
                                let _ = tx_out.send(CliEvent::Snapshot(snap));
                            } else {
                                let _ = tx_out.send(CliEvent::Log(trimmed.to_string()));
                            }
                            ctx_out.request_repaint();
                        }
                        Err(_) => break,
                    }
                }
            });
        }

        if let Some(err) = stderr {
            let tx_err = tx.clone();
            let ctx_err = ctx.clone();
            thread::spawn(move || {
                let reader = BufReader::new(err);
                for line in reader.lines() {
                    match line {
                        Ok(l) => {
                            let trimmed = l.trim();
                            if !trimmed.is_empty() {
                                let _ = tx_err.send(CliEvent::Log(trimmed.to_string()));
                                ctx_err.request_repaint();
                            }
                        }
                        Err(_) => break,
                    }
                }
            });
        }

        Ok(Self { child, stdin })
    }

    pub fn poll_exit(&mut self) -> Option<Option<i32>> {
        match self.child.try_wait() {
            Ok(Some(status)) => Some(status.code()),
            Ok(None) => None,
            Err(_) => Some(None),
        }
    }

    pub fn stop(&mut self) -> Option<i32> {
        // Closing stdin signals --watch-stdin for graceful serial abort & SAPI cleanup.
        self.stdin.take();
        let deadline = Instant::now() + Duration::from_millis(2500);
        while Instant::now() < deadline {
            if let Ok(Some(status)) = self.child.try_wait() {
                return status.code();
            }
            thread::sleep(Duration::from_millis(40));
        }
        let _ = self.child.kill();
        self.child.wait().ok().and_then(|s| s.code())
    }
}

impl Drop for LiveSession {
    fn drop(&mut self) {
        if self.poll_exit().is_none() {
            let _ = self.stop();
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_ports_output() {
        let out = "COM5\tUSB Serial Port (COM5)\r\nCOM4\tUSB Serial Port (COM4)\r\n";
        let ports = parse_ports(out);
        assert_eq!(ports.len(), 2);
        assert_eq!(ports[0].device, "COM5");
        assert_eq!(ports[0].description, "USB Serial Port (COM5)");
        assert_eq!(ports[1].device, "COM4");
        assert!(parse_ports("No serial ports found.\n").is_empty());
    }

    #[test]
    fn deserializes_unicode_snapshot() {
        let json = r#"{
            "port":"COM5","baud":921600,"backend":"Local · FLM translation",
            "connected":true,"phase":"idle","turn":3,
            "transcript":"Xin chào, bạn khỏe không?","output":"Hello, how are you?",
            "stage":"","timings_ms":{"stt_ms":1320,"translation_ms":950,"tts_ms":25,"pipeline_ms":2295},
            "error":"","frames_discarded":0,"updated_at":"2026-12-22T12:00:00.000+00:00"
        }"#;
        let snap: StateSnapshot = serde_json::from_str(json).expect("valid snapshot");
        assert!(snap.connected);
        assert_eq!(snap.turn, Some(3));
        assert_eq!(snap.transcript, "Xin chào, bạn khỏe không?");
        assert_eq!(snap.output, "Hello, how are you?");
        assert_eq!(snap.timings_ms.get("pipeline_ms"), Some(&2295));
    }

    #[test]
    fn builds_command_with_expected_args_and_env() {
        let cfg = SessionConfig {
            port: "COM7".to_string(),
            baud: "921600".to_string(),
            backend: "local".to_string(),
            translation: "lemonade".to_string(),
            google_token: "should-not-leak".to_string(),
            ..SessionConfig::default()
        };
        let cmd = build_command(Path::new("."), &cfg, &["--cli", "--watch-stdin"]);
        let args: Vec<String> = cmd
            .get_args()
            .map(|a| a.to_string_lossy().into_owned())
            .collect();
        assert!(args.contains(&"--cli".to_string()));
        assert!(args.contains(&"--watch-stdin".to_string()));
        assert!(args.contains(&"COM7".to_string()));
        let envs: BTreeMap<String, Option<String>> = cmd
            .get_envs()
            .map(|(k, v)| {
                (
                    k.to_string_lossy().into_owned(),
                    v.map(|val| val.to_string_lossy().into_owned()),
                )
            })
            .collect();
        assert_eq!(
            envs.get("VOICEBRIDGE_TRANSLATION").cloned().flatten(),
            Some("lemonade".to_string())
        );
        assert_eq!(
            envs.get("GOOGLE_CLOUD_ACCESS_TOKEN").cloned().flatten(),
            None
        );
    }

    #[test]
    fn finds_project_root_from_gui_crate() {
        let root = find_project_root().expect("should locate server/__main__.py");
        assert!(root.join("server").join("__main__.py").is_file());
    }
}
