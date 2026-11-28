//! Tauri shell: opens the window, starts the Python engine as a sidecar, hands its port and a per-launch
//! access token to the UI, stops it on quit, and adds the ⌘R Refresh menu item.
//!
//! Lifecycle (QC fixes from docs/reviews/phase-1-neon.md):
//! - The engine binds its own socket (`--port 0`) and prints `FORECAST_ENGINE_READY port=N` only once it is
//!   listening, so there is no probe-then-bind port race.
//! - Every (re)start bumps a generation counter; events from an older sidecar are ignored.
//! - `engine_port` fails fast if the sidecar fails to spawn or exits before it is ready.
//! - Readiness is signalled through a tokio watch channel (no polling threads).
//!
//! Dev mode: if FORECAST_ENGINE_PORT is set (scripts/dev.sh runs the engine itself), no sidecar is spawned and
//! FORECAST_ENGINE_TOKEN (if set) is passed through.

use std::io::Read;
use std::sync::Mutex;
use std::time::Duration;

use serde::Serialize;
use tauri::menu::{Menu, MenuItem, Submenu};
use tauri::{AppHandle, Emitter, Manager, RunEvent, State};
use tauri_plugin_shell::process::{CommandChild, CommandEvent};
use tauri_plugin_shell::ShellExt;
use tokio::sync::watch;

#[derive(Clone, Debug, PartialEq)]
enum Phase {
    Starting,
    Ready(u16),
    Failed(String),
}

#[derive(Clone, Debug)]
struct ReaderTarget {
    page_base: String,
    section_id: Option<String>,
    text_needle: Option<String>,
}

struct Engine {
    generation: Mutex<u64>,
    child: Mutex<Option<CommandChild>>,
    token: String,
    tx: watch::Sender<Phase>,
    reader_target: Mutex<Option<ReaderTarget>>,
}

#[derive(Serialize)]
struct EngineInfo {
    port: u16,
    token: String,
}

fn random_token() -> String {
    let mut buf = [0u8; 24];
    if let Ok(mut f) = std::fs::File::open("/dev/urandom") {
        let _ = f.read_exact(&mut buf);
    }
    buf.iter().map(|b| format!("{b:02x}")).collect()
}

fn start_engine(app: &AppHandle) {
    let state: State<Engine> = app.state();
    let gen = {
        let mut g = state.generation.lock().unwrap();
        *g += 1;
        *g
    };
    state.tx.send_replace(Phase::Starting);

    if let Ok(p) = std::env::var("FORECAST_ENGINE_PORT") {
        match p.parse::<u16>() {
            Ok(port) => state.tx.send_replace(Phase::Ready(port)),
            Err(_) => state.tx.send_replace(Phase::Failed("bad FORECAST_ENGINE_PORT".into())),
        };
        return;
    }

    let cmd = match app.shell().sidecar("forecast-engine") {
        Ok(c) => c
            .args(["--port", "0", "--schedule", "--parent-pid", &std::process::id().to_string()])
            .env("FORECAST_ENGINE_TOKEN", &state.token),
        Err(e) => {
            state.tx.send_replace(Phase::Failed(format!("Forecast engine binary is missing: {e}")));
            return;
        }
    };
    let (mut rx, child) = match cmd.spawn() {
        Ok(x) => x,
        Err(e) => {
            state.tx.send_replace(Phase::Failed(format!("Forecast engine failed to start: {e}")));
            return;
        }
    };
    *state.child.lock().unwrap() = Some(child);

    let handle = app.clone();
    tauri::async_runtime::spawn(async move {
        let mut last_err = String::new();
        while let Some(ev) = rx.recv().await {
            let st: State<Engine> = handle.state();
            if *st.generation.lock().unwrap() != gen {
                continue; // an older sidecar; ignore
            }
            match ev {
                CommandEvent::Stdout(line) => {
                    let s = String::from_utf8_lossy(&line);
                    if let Some(rest) = s.split("FORECAST_ENGINE_READY port=").nth(1) {
                        if let Ok(port) = rest.trim().parse::<u16>() {
                            st.tx.send_replace(Phase::Ready(port));
                        }
                    }
                }
                CommandEvent::Stderr(line) => {
                    let s = String::from_utf8_lossy(&line).trim().to_string();
                    if !s.is_empty() {
                        last_err = s;
                    }
                }
                CommandEvent::Terminated(payload) => {
                    *st.child.lock().unwrap() = None;
                    let msg = if last_err.is_empty() {
                        format!("Forecast engine stopped (exit code {:?})", payload.code)
                    } else {
                        format!("Forecast engine stopped: {last_err}")
                    };
                    st.tx.send_replace(Phase::Failed(msg));
                }
                _ => {}
            }
        }
    });
}

fn stop_engine(app: &AppHandle) {
    let state: State<Engine> = app.state();
    // Bump the generation first so the dying sidecar's Terminated event is ignored.
    *state.generation.lock().unwrap() += 1;
    let child = state.child.lock().unwrap().take();
    if let Some(child) = child {
        let _ = child.kill();
    }
}

/// Port and access token once the engine is listening. Fails fast if it can't start (60 s cap on a cold start).
#[tauri::command]
async fn engine_port(state: State<'_, Engine>) -> Result<EngineInfo, String> {
    let token = std::env::var("FORECAST_ENGINE_TOKEN").unwrap_or_else(|_| state.token.clone());
    let mut rx = state.tx.subscribe();
    let wait = async {
        loop {
            let phase = rx.borrow_and_update().clone();
            match phase {
                Phase::Ready(port) => return Ok(EngineInfo { port, token: token.clone() }),
                Phase::Failed(e) => return Err(e),
                Phase::Starting => {
                    if rx.changed().await.is_err() {
                        return Err("Lost contact with the forecast engine.".to_string());
                    }
                }
            }
        }
    };
    match tokio::time::timeout(Duration::from_secs(60), wait).await {
        Ok(r) => r,
        Err(_) => Err("The forecast engine took more than 60 seconds to start.".into()),
    }
}

/// Public web pages only: http(s) to a real host, never this machine, the local network or another app's scheme.
fn safe_url(u: &tauri::Url) -> bool {
    if u.scheme() != "https" && u.scheme() != "http" {
        return false;
    }
    match u.host() {
        Some(url::Host::Domain(d)) => {
            let d = d.to_ascii_lowercase();
            !(d == "localhost" || d.ends_with(".localhost") || d.ends_with(".local") || d.ends_with(".internal"))
        }
        Some(url::Host::Ipv4(ip)) => !(ip.is_loopback() || ip.is_private() || ip.is_link_local() || ip.is_unspecified()),
        Some(url::Host::Ipv6(ip)) => !(ip.is_loopback() || ip.is_unspecified() || (ip.segments()[0] & 0xfe00) == 0xfc00),
        None => false,
    }
}

const READER: &str = "source-reader";

fn percent_decode(s: &str) -> String {
    let bytes = s.as_bytes();
    let mut out = Vec::with_capacity(bytes.len());
    let mut i = 0;
    while i < bytes.len() {
        if bytes[i] == b'%' && i + 2 < bytes.len() {
            if let Ok(hex) = std::str::from_utf8(&bytes[i + 1..i + 3]) {
                if let Ok(val) = u8::from_str_radix(hex, 16) {
                    out.push(val);
                    i += 3;
                    continue;
                }
            }
        }
        out.push(bytes[i]);
        i += 1;
    }
    String::from_utf8_lossy(&out).into_owned()
}

fn url_base(u: &tauri::Url) -> String {
    let mut c = u.clone();
    c.set_fragment(None);
    c.into()
}

fn parse_reader_target(u: &tauri::Url) -> Option<ReaderTarget> {
    let frag = u.fragment()?;
    let (id_part, text_part) = match frag.split_once(":~:text=") {
        Some((a, b)) => (a, Some(b.split('&').next().unwrap_or(b))),
        None => (frag, None),
    };
    let section_id = (!id_part.is_empty()).then(|| percent_decode(id_part));
    let text_needle = text_part.filter(|t| !t.is_empty()).map(percent_decode);
    if section_id.is_none() && text_needle.is_none() {
        return None;
    }
    Some(ReaderTarget { page_base: url_base(u), section_id, text_needle })
}

fn highlight_script(target: &ReaderTarget) -> String {
    let sec_json = serde_json::to_string(&target.section_id).unwrap_or_else(|_| "null".into());
    let needle_json = serde_json::to_string(&target.text_needle).unwrap_or_else(|_| "null".into());
    format!(
        r#"(() => {{
  const secId = {sec_json};
  const needle = {needle_json};
  document.querySelectorAll('[data-foresight-hit]').forEach((el) => {{
    el.removeAttribute('data-foresight-hit');
    el.style.backgroundColor = '';
    el.style.borderRadius = '';
    el.style.padding = '';
  }});
  const norm = (s) => (s || '').replace(/\s+/g, ' ').trim().toLowerCase();
  const focusEl = (el, block) => {{
    el.scrollIntoView({{ behavior: 'smooth', block }});
    // Re-center after late images/sticky headers or native hash jumps settle.
    setTimeout(() => el.scrollIntoView({{ behavior: 'smooth', block }}), 300);
  }};
  const heading = secId ? document.getElementById(secId) : null;
  if (needle) {{
    const want = norm(needle);
    const items = [];
    if (heading) {{
      const sec = heading.closest('section');
      if (sec) {{
        sec.querySelectorAll('li, tr, h4, h5').forEach((x) => items.push(x));
      }} else {{
        let el = heading.closest('.mw-heading') || heading;
        while ((el = el.nextElementSibling)) {{
          if (/^H[1-3]$/.test(el.tagName) || el.matches?.('.mw-heading2, .mw-heading3')) break;
          el.querySelectorAll('li, tr, h4, h5').forEach((x) => items.push(x));
        }}
      }}
    }}
    const pool = items.length ? items : Array.from(document.querySelectorAll('li, tr, h4, h5'));
    const hit = pool.find((el) => {{
      const clone = el.cloneNode(true);
      clone.querySelectorAll('sup').forEach((s) => s.remove());
      return norm(clone.textContent).includes(want);
    }});
    if (hit) {{
      hit.setAttribute('data-foresight-hit', '1');
      hit.style.backgroundColor = '#fff3a8';
      hit.style.borderRadius = '3px';
      hit.style.padding = '2px 4px';
      focusEl(hit, 'center');
      return;
    }}
  }}
  if (heading) {{
    focusEl(heading, 'start');
  }}
}})();"#,
    )
}

/// Open a cited source in ForeSight's reader window (one window, reused; web pages only). The reader has no app
/// permissions, every navigation inside it is checked, and links that try to open new windows load in the reader.
#[tauri::command]
async fn open_source(app: AppHandle, url: String, title: Option<String>) -> Result<(), String> {
    let parsed: tauri::Url = url.parse().map_err(|_| "That link is not valid.".to_string())?;
    if !safe_url(&parsed) {
        return Err("Only public web links can be opened here.".into());
    }
    let target = parse_reader_target(&parsed);
    {
        let st: State<Engine> = app.state();
        *st.reader_target.lock().unwrap() = target.clone();
    }
    if let Some(win) = app.get_webview_window(READER) {
        let same_page = win.url().ok().map(|u| url_base(&u) == url_base(&parsed)).unwrap_or(false);
        if same_page {
            if let Some(t) = target {
                let _ = win.eval(highlight_script(&t));
            } else {
                win.navigate(parsed).map_err(|e| e.to_string())?;
            }
        } else {
            win.navigate(parsed).map_err(|e| e.to_string())?;
        }
        let _ = win.unminimize();
        let _ = win.set_focus();
        return Ok(());
    }
    let handle = app.clone();
    let load_handle = app.clone();
    tauri::WebviewWindowBuilder::new(&app, READER, tauri::WebviewUrl::External(parsed))
        .title(title.unwrap_or_else(|| "Source".into()))
        .inner_size(1100.0, 820.0)
        .min_inner_size(600.0, 400.0)
        .on_navigation(|u| safe_url(u))
        .on_page_load(move |win, payload| {
            if payload.event() != tauri::webview::PageLoadEvent::Finished {
                return;
            }
            let st: State<Engine> = load_handle.state();
            let mut guard = st.reader_target.lock().unwrap();
            if let Some(t) = guard.as_ref() {
                if url_base(payload.url()) == t.page_base {
                    let _ = win.eval(highlight_script(t));
                    *guard = None;
                }
            }
        })
        .on_new_window(move |u, _features| {
            if safe_url(&u) {
                if let Some(win) = handle.get_webview_window(READER) {
                    let _ = win.navigate(u);
                }
            }
            tauri::webview::NewWindowResponse::Deny
        })
        .on_document_title_changed(|win, t| {
            let _ = win.set_title(&t);
        })
        .build()
        .map_err(|e| e.to_string())?;
    Ok(())
}

/// Show a saved report in Finder. Only PDFs the engine wrote into ~/Downloads are accepted.
#[tauri::command]
async fn reveal_in_finder(path: String) -> Result<(), String> {
    let p = std::path::Path::new(&path);
    let home = std::env::var("HOME").map_err(|e| e.to_string())?;
    let downloads = std::path::Path::new(&home).join("Downloads");
    let ok = p.extension().map(|e| e == "pdf").unwrap_or(false)
        && p.parent().map(|d| d == downloads).unwrap_or(false)
        && p.exists();
    if !ok {
        return Err("That file is not a saved report in Downloads.".into());
    }
    std::process::Command::new("/usr/bin/open").arg("-R").arg(p).status().map_err(|e| e.to_string())?;
    Ok(())
}

#[tauri::command]
async fn restart_engine(app: AppHandle) -> Result<(), String> {
    stop_engine(&app);
    start_engine(&app);
    Ok(())
}

pub fn run() {
    let (tx, _rx) = watch::channel(Phase::Starting);
    let engine = Engine {
        generation: Mutex::new(0),
        child: Mutex::new(None),
        token: random_token(),
        tx,
        reader_target: Mutex::new(None),
    };
    let app = tauri::Builder::default()
        .plugin(tauri_plugin_shell::init())
        .manage(engine)
        .invoke_handler(tauri::generate_handler![engine_port, restart_engine, open_source, reveal_in_finder])
        .menu(|handle| {
            let menu = Menu::default(handle)?;
            let refresh = MenuItem::with_id(handle, "refresh", "Refresh", true, Some("CmdOrCtrl+R"))?;
            let force = MenuItem::with_id(handle, "force-refresh", "Refresh All Sources", true, Some("CmdOrCtrl+Shift+R"))?;
            let sub = Submenu::with_items(handle, "Forecast", true, &[&refresh, &force])?;
            menu.insert(&sub, 2)?;
            Ok(menu)
        })
        .on_menu_event(|app, event| match event.id().as_ref() {
            "refresh" => {
                let _ = app.emit("menu-refresh", false);
            }
            "force-refresh" => {
                let _ = app.emit("menu-refresh", true);
            }
            _ => {}
        })
        .setup(|app| {
            start_engine(app.handle());
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("error while building ForeSight");

    app.run(|handle, event| {
        if let RunEvent::Exit = event {
            stop_engine(handle);
        }
    });
}
