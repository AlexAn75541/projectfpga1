use serde::Deserialize;
use std::collections::BTreeMap;
use std::fmt;
use std::io::{self, BufRead, BufReader, Write};
use std::path::{Path, PathBuf};
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::{Duration, Instant};

#[cfg(windows)]
use std::os::windows::process::CommandExt;

#[cfg(windows)]
const CREATE_NO_WINDOW: u32 = 0x0800_0000;

#[derive(Debug)]
pub enum CliError {
    MissingProjectRoot,
    Spawn(io::Error),
}

impl fmt::Display for CliError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::MissingProjectRoot => {
                f.write_str("Could not locate server/__main__.py from working directory or executable path")
            }
            Self::Spawn(err) => write!(f, "Failed to launch projectfpga1 CLI: {err}"),
        }
    }
}

impl std::error::Error for CliError {
    fn source(&self) -> Option<&(dyn std::error::Error + 'static)> {
        match self {
            Self::Spawn(err) => Some(err),
            Self::MissingProjectRoot => None,
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Default)]
pub enum PortMode {
    #[default]
    Auto,
    Manual,
}

impl PortMode {
    pub const fn from_index(index: i32) -> Self {
        if index == 1 { Self::Manual } else { Self::Auto }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Default)]
pub enum Backend {
    #[default]
    Local,
    Mock,
    Google,
}

impl Backend {
    pub const fn as_cli_str(self) -> &'static str {
        match self {
            Self::Local => "local",
            Self::Mock => "mock",
            Self::Google => "google",
        }
    }

    pub const fn from_index(index: i32) -> Self {
        match index {
            1 => Self::Mock,
            2 => Self::Google,
            _ => Self::Local,
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Default)]
pub enum CaptureMode {
    #[default]
    Ptt,
    Auto,
}

impl CaptureMode {
    pub const fn as_cli_str(self) -> &'static str {
        match self {
            Self::Ptt => "ptt",
            Self::Auto => "auto",
        }
    }

    pub const fn from_index(index: i32) -> Self {
        if index == 1 { Self::Auto } else { Self::Ptt }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Default)]
pub enum Direction {
    #[default]
    ViToEn,
    EnToVi,
}

impl Direction {
    pub const fn as_cli_str(self) -> &'static str {
        match self {
            Self::ViToEn => "vi-en",
            Self::EnToVi => "en-vi",
        }
    }

    pub const fn source_lang(self) -> &'static str {
        match self {
            Self::ViToEn => "vi-VN",
            Self::EnToVi => "en-US",
        }
    }

    pub const fn target_lang(self) -> &'static str {
        match self {
            Self::ViToEn => "en-US",
            Self::EnToVi => "vi-VN",
        }
    }

    pub const fn from_index(index: i32) -> Self {
        if index == 1 {
            Self::EnToVi
        } else {
            Self::ViToEn
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Default)]
pub enum LemonadeStartup {
    #[default]
    Auto,
    AsIs,
    Custom,
}

impl LemonadeStartup {
    pub const fn as_cli_str(self) -> &'static str {
        match self {
            Self::Auto => "auto",
            Self::AsIs => "asis",
            Self::Custom => "custom",
        }
    }

    pub const fn from_index(index: i32) -> Self {
        match index {
            1 => Self::AsIs,
            2 => Self::Custom,
            _ => Self::Auto,
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Default)]
pub enum TtsEngine {
    #[default]
    Sapi,
    Kokoro,
}

impl TtsEngine {
    pub const fn as_cli_str(self) -> &'static str {
        match self {
            Self::Sapi => "sapi",
            Self::Kokoro => "kokoro",
        }
    }

    pub const fn from_index(index: i32) -> Self {
        if index == 1 { Self::Kokoro } else { Self::Sapi }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ModelTarget {
    All,
    Stt,
    Translation,
}

impl ModelTarget {
    pub const fn as_cli_str(self) -> &'static str {
        match self {
            Self::All => "all",
            Self::Stt => "stt",
            Self::Translation => "translation",
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum OneShotKind {
    Ports,
    Doctor,
    Warmup,
    LoadModel(ModelTarget),
    UnloadModel(ModelTarget),
}

impl OneShotKind {
    pub const fn label(self) -> &'static str {
        match self {
            Self::Ports => "Ports",
            Self::Doctor => "Doctor",
            Self::Warmup => "Warmup",
            Self::LoadModel(ModelTarget::All) => "Load All",
            Self::LoadModel(ModelTarget::Stt) => "Load STT",
            Self::LoadModel(ModelTarget::Translation) => "Load TR",
            Self::UnloadModel(ModelTarget::All) => "Unload All",
            Self::UnloadModel(ModelTarget::Stt) => "Unload STT",
            Self::UnloadModel(ModelTarget::Translation) => "Unload TR",
        }
    }
}

#[derive(Debug, Clone, Deserialize, Default)]
pub struct ModelStatusInfo {
    #[serde(default)]
    pub available: bool,
    #[serde(default)]
    pub stt_loaded: bool,
    #[serde(default)]
    pub translation_loaded: bool,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct PortEntry {
    pub device: String,
    pub description: String,
    pub is_fpga: bool,
    pub fpga_reason: String,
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
    pub lcd_text: String,
    #[serde(default)]
    pub stage: String,
    #[serde(default)]
    pub timings_ms: BTreeMap<String, i64>,
    #[serde(default)]
    pub error: String,
    #[serde(default)]
    pub frames_discarded: u64,
    #[serde(default)]
    pub has_replay: bool,
    #[serde(default)]
    pub updated_at: String,
}

#[derive(Debug, Clone)]
#[allow(clippy::struct_excessive_bools)]
pub struct SessionConfig {
    pub port_mode: PortMode,
    pub port: String,
    pub baud: String,
    pub backend: Backend,
    pub direction: Direction,
    pub capture_mode: CaptureMode,
    pub voice_isolation: bool,
    pub lemonade_startup: LemonadeStartup,
    pub lemonade_ctx_size: String,
    pub lemonade_flm_args: String,
    pub lemonade_pin: bool,
    pub lemonade_save_options: bool,
    pub stt_model: String,
    pub translation_model: String,
    pub tts: TtsEngine,
    pub voice: String,
    pub debug_verbose: bool,
    pub google_token: String,
    pub google_quota_project: String,
}

impl Default for SessionConfig {
    fn default() -> Self {
        Self {
            port_mode: PortMode::Auto,
            port: "COM5".to_string(),
            baud: "921600".to_string(),
            backend: Backend::Local,
            direction: Direction::ViToEn,
            capture_mode: CaptureMode::Ptt,
            voice_isolation: true,
            lemonade_startup: LemonadeStartup::Auto,
            lemonade_ctx_size: "-1".to_string(),
            lemonade_flm_args: "--pmode turbo".to_string(),
            lemonade_pin: true,
            lemonade_save_options: false,
            stt_model: "whisper-v3-turbo-FLM".to_string(),
            translation_model: "hy-mt3-flash-1.8b-FLM".to_string(),
            tts: TtsEngine::Sapi,
            voice: "Microsoft Zira Desktop".to_string(),
            debug_verbose: true,
            google_token: String::new(),
            google_quota_project: String::new(),
        }
    }
}

#[derive(Clone, Default)]
pub struct CancelHandle {
    cancelled: Arc<AtomicBool>,
    pid: Arc<Mutex<Option<u32>>>,
}

impl CancelHandle {
    #[must_use]
    pub fn is_cancelled(&self) -> bool {
        self.cancelled.load(Ordering::SeqCst)
    }

    fn set_pid(&self, pid: Option<u32>) {
        if let Ok(mut guard) = self.pid.lock() {
            *guard = pid;
        }
    }

    pub fn cancel(&self) -> Option<u32> {
        self.cancelled.store(true, Ordering::SeqCst);
        let pid = self.pid.lock().ok().and_then(|guard| *guard);
        #[cfg(windows)]
        if let Some(pid) = pid {
            let mut kill = Command::new("taskkill");
            kill.args(["/PID", &pid.to_string(), "/T", "/F"])
                .stdin(Stdio::null())
                .stdout(Stdio::null())
                .stderr(Stdio::null())
                .creation_flags(CREATE_NO_WINDOW);
            let _ = kill.spawn();
        }
        pid
    }
}

#[derive(Debug)]
pub enum CliEvent {
    Ports(Vec<PortEntry>),
    ModelStatus(ModelStatusInfo),
    OneShotDone {
        kind: OneShotKind,
        success: bool,
        cancelled: bool,
        exit_code: Option<i32>,
        elapsed_ms: u64,
        output: String,
    },
    Snapshot(Box<StateSnapshot>),
    Log(String),
    SessionExited(Option<i32>),
}

#[must_use]
pub fn find_project_root() -> Option<PathBuf> {
    let mut starts = Vec::with_capacity(2);
    if let Ok(cwd) = std::env::current_dir() {
        starts.push(cwd);
    }
    if let Ok(exe) = std::env::current_exe()
        && let Some(parent) = exe.parent()
    {
        starts.push(parent.to_path_buf());
    }
    for start in starts {
        for ancestor in start.ancestors() {
            if ancestor.join("server").join("__main__.py").is_file() {
                return Some(ancestor.to_path_buf());
            }
        }
    }
    None
}

fn resolve_python(root: &Path) -> (PathBuf, &'static [&'static str]) {
    let venv_py = root
        .join("server")
        .join(".venv")
        .join("Scripts")
        .join("python.exe");
    if venv_py.is_file() {
        (venv_py, &[])
    } else {
        (PathBuf::from("py"), &["-3.14"])
    }
}

fn apply_lemonade_startup_args(cmd: &mut Command, cfg: &SessionConfig) {
    match cfg.lemonade_startup {
        LemonadeStartup::Custom => {
            let ctx = cfg.lemonade_ctx_size.trim();
            if ctx.is_empty() {
                cmd.env_remove("PROJECTFPGA1_LEMONADE_CTX_SIZE");
            } else {
                cmd.args(["--lemonade-ctx-size", ctx])
                    .env("PROJECTFPGA1_LEMONADE_CTX_SIZE", ctx);
            }
            let flm = cfg.lemonade_flm_args.trim();
            if flm.is_empty() {
                cmd.env_remove("PROJECTFPGA1_LEMONADE_FLM_ARGS");
            } else {
                cmd.args(["--lemonade-flm-args", flm])
                    .env("PROJECTFPGA1_LEMONADE_FLM_ARGS", flm);
            }
            if cfg.lemonade_pin {
                cmd.env("PROJECTFPGA1_LEMONADE_PIN", "1");
            } else {
                cmd.arg("--no-pin").env("PROJECTFPGA1_LEMONADE_PIN", "0");
            }
            if cfg.lemonade_save_options {
                cmd.arg("--lemonade-save-options")
                    .env("PROJECTFPGA1_LEMONADE_SAVE_OPTIONS", "1");
            } else {
                cmd.env("PROJECTFPGA1_LEMONADE_SAVE_OPTIONS", "0");
            }
        }
        LemonadeStartup::Auto | LemonadeStartup::AsIs => {
            cmd.env_remove("PROJECTFPGA1_LEMONADE_CTX_SIZE")
                .env_remove("PROJECTFPGA1_LEMONADE_FLM_ARGS")
                .env_remove("PROJECTFPGA1_LEMONADE_PIN")
                .env_remove("PROJECTFPGA1_LEMONADE_SAVE_OPTIONS");
        }
    }
}

pub fn build_command(root: &Path, cfg: &SessionConfig, extra_args: &[&str]) -> Command {
    let (program, prefix) = resolve_python(root);
    let mut cmd = Command::new(program);
    cmd.current_dir(root)
        .args(prefix)
        .args(["-X", "utf8", "-u", "-B", "-m", "server"])
        .args(extra_args);

    let port = cfg.port.trim();
    match cfg.port_mode {
        PortMode::Auto => {
            cmd.args(["--port", "auto"])
                .env("PROJECTFPGA1_PORT", "auto");
            if port.is_empty() {
                cmd.env_remove("PROJECTFPGA1_FALLBACK_PORT");
            } else {
                cmd.args(["--fallback-port", port])
                    .env("PROJECTFPGA1_FALLBACK_PORT", port);
            }
        }
        PortMode::Manual => {
            if !port.is_empty() {
                cmd.args(["--port", port]);
            }
            cmd.env("PROJECTFPGA1_PORT", port)
                .env_remove("PROJECTFPGA1_FALLBACK_PORT");
        }
    }
    let baud = cfg.baud.trim();
    if !baud.is_empty() {
        cmd.args(["--baud", baud]);
    }
    cmd.args(["--backend", cfg.backend.as_cli_str()]);

    cmd.args([
        "--direction",
        cfg.direction.as_cli_str(),
        "--mode",
        cfg.capture_mode.as_cli_str(),
        if cfg.voice_isolation {
            "--voice-isolation"
        } else {
            "--no-voice-isolation"
        },
        "--lemonade-startup",
        cfg.lemonade_startup.as_cli_str(),
    ]);

    cmd.env("PROJECTFPGA1_BAUD", baud)
        .env("PROJECTFPGA1_TRANSLATION", "lemonade")
        .env("PROJECTFPGA1_DIRECTION", cfg.direction.as_cli_str())
        .env("PROJECTFPGA1_CAPTURE_MODE", cfg.capture_mode.as_cli_str())
        .env(
            "PROJECTFPGA1_VOICE_ISOLATION",
            if cfg.voice_isolation { "1" } else { "0" },
        )
        .env("PROJECTFPGA1_SOURCE_LANGUAGE", cfg.direction.source_lang())
        .env("PROJECTFPGA1_TARGET_LANGUAGE", cfg.direction.target_lang())
        .env(
            "PROJECTFPGA1_LEMONADE_STARTUP",
            cfg.lemonade_startup.as_cli_str(),
        )
        .env("PROJECTFPGA1_STT_MODEL", cfg.stt_model.trim())
        .env(
            "PROJECTFPGA1_TRANSLATION_MODEL",
            cfg.translation_model.trim(),
        )
        .env("PROJECTFPGA1_TTS", cfg.tts.as_cli_str());

    apply_lemonade_startup_args(&mut cmd, cfg);

    match cfg.tts {
        TtsEngine::Sapi => {
            cmd.env("PROJECTFPGA1_SAPI_VOICE", cfg.voice.trim())
                .env("PROJECTFPGA1_KOKORO_VOICE", "");
        }
        TtsEngine::Kokoro => {
            cmd.env("PROJECTFPGA1_KOKORO_VOICE", cfg.voice.trim())
                .env("PROJECTFPGA1_SAPI_VOICE", "");
        }
    }

    // Explicitly strip Google credentials unless backend == Google.
    if cfg.debug_verbose {
        cmd.arg("--debug").env("PROJECTFPGA1_DEBUG", "1");
    } else {
        cmd.env_remove("PROJECTFPGA1_DEBUG");
    }
    cmd.env_remove("GOOGLE_CLOUD_ACCESS_TOKEN")
        .env_remove("GOOGLE_CLOUD_QUOTA_PROJECT");
    if cfg.backend == Backend::Google {
        let token = cfg.google_token.trim();
        if !token.is_empty() {
            cmd.env("GOOGLE_CLOUD_ACCESS_TOKEN", token);
        }
        let quota = cfg.google_quota_project.trim();
        if !quota.is_empty() {
            cmd.env("GOOGLE_CLOUD_QUOTA_PROJECT", quota);
        }
    }

    #[cfg(windows)]
    cmd.creation_flags(CREATE_NO_WINDOW);

    cmd
}

#[must_use]
pub fn parse_ports(output: &str) -> Vec<PortEntry> {
    let mut entries = Vec::new();
    for line in output.lines() {
        let trimmed = line.trim();
        if trimmed.is_empty() || trimmed.eq_ignore_ascii_case("No serial ports found.") {
            continue;
        }
        if trimmed.contains('\t') {
            let mut cols = trimmed.split('\t');
            let dev = cols.next().unwrap_or_default().trim();
            if dev.is_empty() {
                continue;
            }
            let desc = cols.next().unwrap_or_default().trim();
            let marker = cols.next().unwrap_or_default().trim();
            let reason = cols.next().unwrap_or_default().trim();
            entries.push(PortEntry {
                device: dev.to_string(),
                description: desc.to_string(),
                is_fpga: marker.eq_ignore_ascii_case("fpga"),
                fpga_reason: reason.to_string(),
            });
        } else if trimmed
            .get(..3)
            .is_some_and(|prefix| prefix.eq_ignore_ascii_case("COM"))
        {
            entries.push(PortEntry {
                device: trimmed.to_string(),
                description: String::new(),
                is_fpga: false,
                fpga_reason: String::new(),
            });
        }
    }
    entries
}

pub fn refresh_model_status<F>(root: PathBuf, cfg: SessionConfig, emit: F)
where
    F: Fn(CliEvent) + Send + Sync + 'static,
{
    thread::spawn(move || {
        let mut cmd = build_command(&root, &cfg, &["--model-status"]);
        if let Ok(out) = cmd.output() {
            let stdout = String::from_utf8_lossy(&out.stdout);
            let info = serde_json::from_str::<ModelStatusInfo>(stdout.trim()).unwrap_or_default();
            emit(CliEvent::ModelStatus(info));
        } else {
            emit(CliEvent::ModelStatus(ModelStatusInfo::default()));
        }
    });
}

fn format_command(cmd: &Command) -> String {
    let mut parts = Vec::new();
    let prog = cmd.get_program().to_string_lossy();
    if prog.contains(' ') {
        parts.push(format!("\"{prog}\""));
    } else {
        parts.push(prog.into_owned());
    }
    for arg in cmd.get_args() {
        let s = arg.to_string_lossy();
        if s.contains(' ') {
            parts.push(format!("\"{s}\""));
        } else {
            parts.push(s.into_owned());
        }
    }
    parts.join(" ")
}

fn spawn_stream_one_shot<F>(mut cmd: Command, kind: OneShotKind, cancel: &CancelHandle, emit: F)
where
    F: Fn(CliEvent) + Send + Sync + 'static,
{
    let emit = Arc::new(emit);
    let started = Instant::now();
    emit(CliEvent::Log(format!(
        "[START] {} -> {}",
        kind.label(),
        format_command(&cmd)
    )));
    cmd.stdout(Stdio::piped()).stderr(Stdio::piped());
    let mut child = match cmd.spawn() {
        Ok(c) => c,
        Err(err) => {
            let elapsed_ms = u64::try_from(started.elapsed().as_millis()).unwrap_or(u64::MAX);
            emit(CliEvent::OneShotDone {
                kind,
                success: false,
                cancelled: false,
                exit_code: None,
                elapsed_ms,
                output: format!("Failed to start {} command: {err}", kind.label()),
            });
            return;
        }
    };

    let pid = child.id();
    cancel.set_pid(Some(pid));
    emit(CliEvent::Log(format!(
        "[PID] {} running (pid={pid})",
        kind.label()
    )));

    let stdout_handle = child.stdout.take().map(|out| {
        let emit_out = Arc::clone(&emit);
        let capture = kind == OneShotKind::Ports;
        thread::spawn(move || {
            let mut buf = String::new();
            for line in BufReader::new(out).lines().map_while(Result::ok) {
                if capture {
                    if !buf.is_empty() {
                        buf.push('\n');
                    }
                    buf.push_str(&line);
                }
                if !line.trim().is_empty() {
                    emit_out(CliEvent::Log(line));
                }
            }
            buf
        })
    });

    let stderr_handle = child.stderr.take().map(|err| {
        let emit_err = Arc::clone(&emit);
        thread::spawn(move || {
            for line in BufReader::new(err).lines().map_while(Result::ok) {
                if !line.trim().is_empty() {
                    emit_err(CliEvent::Log(line));
                }
            }
        })
    });

    let mut killed = false;
    let exit_code = loop {
        match child.try_wait() {
            Ok(Some(status)) => break status.code(),
            Ok(None) => {
                if cancel.is_cancelled() && !killed {
                    killed = true;
                    let _ = child.kill();
                }
                thread::sleep(Duration::from_millis(40));
            }
            Err(_) => break None,
        }
    };
    cancel.set_pid(None);

    let captured = stdout_handle
        .and_then(|h| h.join().ok())
        .unwrap_or_default();
    if let Some(h) = stderr_handle {
        let _ = h.join();
    }
    let elapsed_ms = u64::try_from(started.elapsed().as_millis()).unwrap_or(u64::MAX);
    let cancelled = cancel.is_cancelled();
    let success = !cancelled && exit_code == Some(0);
    if kind == OneShotKind::Ports && success {
        emit(CliEvent::Ports(parse_ports(&captured)));
    }
    emit(CliEvent::OneShotDone {
        kind,
        success,
        cancelled,
        exit_code,
        elapsed_ms,
        output: String::new(),
    });
}

pub fn run_one_shot<F>(
    root: PathBuf,
    cfg: SessionConfig,
    kind: OneShotKind,
    emit: F,
) -> CancelHandle
where
    F: Fn(CliEvent) + Send + Sync + 'static,
{
    let cancel = CancelHandle::default();
    let worker_cancel = cancel.clone();
    thread::spawn(move || {
        let cmd = match kind {
            OneShotKind::Ports => {
                let (program, prefix) = resolve_python(&root);
                let mut c = Command::new(program);
                c.current_dir(&root)
                    .args(prefix)
                    .args(["-X", "utf8", "-u", "-B", "-m", "server", "--ports"]);
                if cfg.debug_verbose {
                    c.arg("--debug").env("PROJECTFPGA1_DEBUG", "1");
                }
                #[cfg(windows)]
                c.creation_flags(CREATE_NO_WINDOW);
                c
            }
            OneShotKind::Doctor => build_command(&root, &cfg, &["--doctor"]),
            OneShotKind::Warmup => build_command(&root, &cfg, &["--warmup"]),
            OneShotKind::LoadModel(target) => {
                build_command(&root, &cfg, &["--load-model", target.as_cli_str()])
            }
            OneShotKind::UnloadModel(target) => {
                build_command(&root, &cfg, &["--unload-model", target.as_cli_str()])
            }
        };
        spawn_stream_one_shot(cmd, kind, &worker_cancel, emit);
    });
    cancel
}

pub struct LiveSession {
    child: Child,
    stdin: Option<ChildStdin>,
}

impl LiveSession {
    pub fn start<F>(root: &Path, cfg: &SessionConfig, emit: F) -> Result<Self, CliError>
    where
        F: Fn(CliEvent) + Send + Sync + 'static,
    {
        let emit = std::sync::Arc::new(emit);
        let mut cmd = build_command(root, cfg, &["--cli", "--watch-stdin"]);
        cmd.stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped());

        let mut child = cmd.spawn().map_err(CliError::Spawn)?;
        let stdin = child.stdin.take();
        let stdout = child.stdout.take();
        let stderr = child.stderr.take();

        if let Some(out) = stdout {
            let emit_out = std::sync::Arc::clone(&emit);
            thread::spawn(move || {
                for line in BufReader::new(out).lines().map_while(Result::ok) {
                    let trimmed = line.trim();
                    if trimmed.is_empty() {
                        continue;
                    }
                    if let Ok(snap) = serde_json::from_str::<StateSnapshot>(trimmed) {
                        emit_out(CliEvent::Snapshot(Box::new(snap)));
                    } else {
                        emit_out(CliEvent::Log(trimmed.to_string()));
                    }
                }
                emit_out(CliEvent::SessionExited(None));
            });
        }

        if let Some(err) = stderr {
            let emit_err = std::sync::Arc::clone(&emit);
            thread::spawn(move || {
                for line in BufReader::new(err).lines().map_while(Result::ok) {
                    let trimmed = line.trim();
                    if !trimmed.is_empty() {
                        emit_err(CliEvent::Log(trimmed.to_string()));
                    }
                }
            });
        }

        Ok(Self { child, stdin })
    }

    pub fn is_running(&mut self) -> bool {
        matches!(self.child.try_wait(), Ok(None))
    }

    pub fn send_command(&mut self, line: &str) -> io::Result<()> {
        let Some(stdin) = self.stdin.as_mut() else {
            return Err(io::Error::new(
                io::ErrorKind::BrokenPipe,
                "CLI stdin is closed",
            ));
        };
        writeln!(stdin, "{line}")?;
        stdin.flush()
    }

    pub fn stop(&mut self) -> Option<i32> {
        // Closing stdin triggers --watch-stdin for clean serial abort & SAPI shutdown.
        drop(self.stdin.take());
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
        if self.is_running() {
            let _ = self.stop();
        }
    }
}

#[cfg(test)]
#[allow(clippy::panic)]
mod tests {
    use super::*;

    #[test]
    fn parses_ports_output() {
        let out = "COM5\tUSB Serial Port (COM5)\tfpga\tDigilent Basys 3 (FTDI FT2232H)\r\nCOM4\tBluetooth Serial\r\n";
        let ports = parse_ports(out);
        assert_eq!(ports.len(), 2);
        assert_eq!(ports[0].device, "COM5");
        assert_eq!(ports[0].description, "USB Serial Port (COM5)");
        assert!(ports[0].is_fpga);
        assert_eq!(ports[0].fpga_reason, "Digilent Basys 3 (FTDI FT2232H)");
        assert_eq!(ports[1].device, "COM4");
        assert!(!ports[1].is_fpga);
        assert_eq!(parse_ports("No serial ports found.\n"), &[]);
        assert_eq!(ModelTarget::Translation.as_cli_str(), "translation");
        let Ok(status) = serde_json::from_str::<ModelStatusInfo>(
            r#"{"available":true,"stt_loaded":true,"translation_loaded":false}"#,
        ) else {
            panic!("expected valid ModelStatusInfo JSON");
        };
        assert!(status.available);
        assert!(status.stt_loaded);
        assert!(!status.translation_loaded);
    }

    #[test]
    fn deserializes_unicode_snapshot() {
        let json = r#"{
            "port":"COM5","baud":921600,"backend":"Local · FLM translation",
            "connected":true,"phase":"idle","turn":3,
            "transcript":"Xin chào, bạn khỏe không?","output":"Hello, how are you?",
            "stage":"","timings_ms":{"stt_ms":1040,"translation_ms":302,"tts_ms":12,"pipeline_ms":1358},
            "error":"","frames_discarded":0,"updated_at":"2026-12-22T12:00:00.000+00:00"
        }"#;
        let Ok(snap) = serde_json::from_str::<StateSnapshot>(json) else {
            panic!("expected valid StateSnapshot JSON");
        };
        assert!(snap.connected);
        assert_eq!(snap.turn, Some(3));
        assert_eq!(snap.transcript, "Xin chào, bạn khỏe không?");
        assert_eq!(snap.output, "Hello, how are you?");
        assert_eq!(snap.timings_ms.get("pipeline_ms"), Some(&1358));
    }

    #[test]
    fn builds_command_with_typed_enums_and_no_token_leak() {
        let manual_cfg = SessionConfig {
            port_mode: PortMode::Manual,
            port: "COM7".to_string(),
            baud: "921600".to_string(),
            backend: Backend::Local,
            direction: Direction::EnToVi,
            lemonade_startup: LemonadeStartup::AsIs,
            debug_verbose: false,
            google_token: "must-not-leak".to_string(),
            ..SessionConfig::default()
        };
        let cmd = build_command(Path::new("."), &manual_cfg, &["--cli", "--watch-stdin"]);
        let args: Vec<String> = cmd
            .get_args()
            .map(|a| a.to_string_lossy().into_owned())
            .collect();
        assert!(args.contains(&"--cli".to_string()));
        assert!(args.contains(&"--watch-stdin".to_string()));
        assert!(args.contains(&"COM7".to_string()));
        assert!(args.contains(&"en-vi".to_string()));
        assert!(args.contains(&"--mode".to_string()));
        assert!(args.contains(&"ptt".to_string()));
        assert!(args.contains(&"--voice-isolation".to_string()));
        assert!(args.contains(&"asis".to_string()));
        assert!(!args.contains(&"--fallback-port".to_string()));

        let envs: BTreeMap<String, Option<String>> = cmd
            .get_envs()
            .map(|(k, v)| {
                (
                    k.to_string_lossy().into_owned(),
                    v.map(|val| val.to_string_lossy().into_owned()),
                )
            })
            .collect();
        assert_eq!(envs.get("PROJECTFPGA1_PORT").cloned().flatten(), Some("COM7".to_string()));
        assert_eq!(envs.get("PROJECTFPGA1_FALLBACK_PORT").cloned().flatten(), None);
        assert_eq!(envs.get("PROJECTFPGA1_TRANSLATION").cloned().flatten(), Some("lemonade".to_string()));
        assert_eq!(envs.get("PROJECTFPGA1_DIRECTION").cloned().flatten(), Some("en-vi".to_string()));
        assert_eq!(envs.get("PROJECTFPGA1_SOURCE_LANGUAGE").cloned().flatten(), Some("en-US".to_string()));
        assert_eq!(envs.get("PROJECTFPGA1_TARGET_LANGUAGE").cloned().flatten(), Some("vi-VN".to_string()));
        assert_eq!(envs.get("PROJECTFPGA1_LEMONADE_STARTUP").cloned().flatten(), Some("asis".to_string()));
        assert_eq!(envs.get("PROJECTFPGA1_LEMONADE_CTX_SIZE").cloned().flatten(), None);
        assert_eq!(
            envs.get("PROJECTFPGA1_TRANSLATION_MODEL")
                .cloned()
                .flatten(),
            Some("hy-mt3-flash-1.8b-FLM".to_string())
        );
        assert_eq!(
            envs.get("GOOGLE_CLOUD_ACCESS_TOKEN").cloned().flatten(),
            None
        );

        let custom_cfg = SessionConfig {
            port_mode: PortMode::Auto,
            port: "COM5".to_string(),
            lemonade_startup: LemonadeStartup::Custom,
            lemonade_ctx_size: "4096".to_string(),
            lemonade_flm_args: "--pmode balanced --q-len 8".to_string(),
            lemonade_pin: false,
            lemonade_save_options: true,
            debug_verbose: true,
            ..SessionConfig::default()
        };
        let auto_cmd = build_command(Path::new("."), &custom_cfg, &["--cli", "--watch-stdin"]);
        let auto_args: Vec<String> = auto_cmd
            .get_args()
            .map(|a| a.to_string_lossy().into_owned())
            .collect();
        assert!(auto_args.contains(&"auto".to_string()));
        assert!(auto_args.contains(&"--fallback-port".to_string()));
        assert!(auto_args.contains(&"COM5".to_string()));
        assert!(auto_args.contains(&"--debug".to_string()));
        assert!(auto_args.contains(&"--lemonade-ctx-size".to_string()));
        assert!(auto_args.contains(&"4096".to_string()));
        assert!(auto_args.contains(&"--lemonade-flm-args".to_string()));
        assert!(auto_args.contains(&"--no-pin".to_string()));
        assert!(auto_args.contains(&"--lemonade-save-options".to_string()));
        let auto_envs: BTreeMap<String, Option<String>> = auto_cmd
            .get_envs()
            .map(|(k, v)| {
                (
                    k.to_string_lossy().into_owned(),
                    v.map(|val| val.to_string_lossy().into_owned()),
                )
            })
            .collect();
        assert_eq!(auto_envs.get("PROJECTFPGA1_DEBUG").cloned().flatten(), Some("1".to_string()));
        assert_eq!(auto_envs.get("PROJECTFPGA1_LEMONADE_PIN").cloned().flatten(), Some("0".to_string()));
        assert_eq!(auto_envs.get("PROJECTFPGA1_LEMONADE_SAVE_OPTIONS").cloned().flatten(), Some("1".to_string()));
        assert!(!args.contains(&"--debug".to_string()));
        assert_eq!(envs.get("PROJECTFPGA1_DEBUG").cloned().flatten(), None);
    }

    #[test]
    fn finds_project_root_from_gui_crate() {
        let Some(root) = find_project_root() else {
            panic!("expected to locate server/__main__.py");
        };
        assert!(root.join("server").join("__main__.py").is_file());
    }
}
