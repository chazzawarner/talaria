#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod menu;
mod workspace;

use tauri::utils::config::BackgroundThrottlingPolicy;
use tauri::{AppHandle, State, WebviewUrl, WebviewWindowBuilder};
use tauri_plugin_dialog::DialogExt;
use workspace::{Listing, RunResult, Workspace};

#[tauri::command(async)]
fn list_workspace(app: AppHandle, workspace: State<Workspace>) -> Result<Listing, String> {
    let listing = workspace.list();
    menu::show_recent(&app, &listing).map_err(|e| e.to_string())?;
    Ok(listing)
}

#[tauri::command(async)]
fn open_run(workspace: State<Workspace>, id: String) -> Result<String, String> {
    workspace.open(&id)
}

/// Asks for a `run.json` anywhere on disk. None if the person cancels.
#[tauri::command(async)]
fn pick_run(app: AppHandle) -> Result<Option<String>, String> {
    let picked = app.dialog().file().add_filter("Run record", &["json"]).blocking_pick_file();
    let Some(file) = picked else { return Ok(None) };
    let path = file.into_path().map_err(|e| e.to_string())?;
    std::fs::read_to_string(path).map(Some).map_err(|e| e.to_string())
}

#[tauri::command(async)]
fn open_scenario(workspace: State<Workspace>, scenario: String) -> Result<String, String> {
    workspace.scenario(&scenario)
}

#[tauri::command(async)]
fn run_scenario(
    workspace: State<Workspace>,
    scenario: String,
    guidance: Option<String>,
    changes: serde_json::Map<String, serde_json::Value>,
) -> Result<RunResult, String> {
    workspace.run(&scenario, guidance.as_deref(), &changes)
}

#[tauri::command(async)]
fn describe_inputs(workspace: State<Workspace>, inputs: serde_json::Value) -> Result<String, String> {
    workspace.describe(&inputs)
}

#[tauri::command(async)]
fn open_campaign(workspace: State<Workspace>, id: String) -> Result<String, String> {
    workspace.open_campaign(&id)
}

#[tauri::command(async)]
fn run_member(workspace: State<Workspace>, id: String, index: u32) -> Result<RunResult, String> {
    workspace.member(&id, index)
}

/// For `TALARIA_SMOKE`: the page reports what it drew, then ends the program.
#[tauri::command]
fn smoke_line(line: String) {
    println!("{line}");
}

#[tauri::command]
fn smoke_choose(app: AppHandle, id: String) {
    menu::choose(&app, &id);
}

#[tauri::command]
fn smoke_done(app: AppHandle, ok: bool) {
    app.exit(if ok { 0 } else { 1 });
}

fn main() {
    let smoke = std::env::var_os("TALARIA_SMOKE").is_some();
    tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .manage(Workspace::find())
        .menu(menu::build)
        .on_menu_event(|app, event| menu::choose(app, event.id().as_ref()))
        .invoke_handler(tauri::generate_handler![
            list_workspace,
            open_run,
            pick_run,
            open_scenario,
            run_scenario,
            describe_inputs,
            open_campaign,
            run_member,
            smoke_line,
            smoke_choose,
            smoke_done
        ])
        .setup(move |app| {
            #[cfg(target_os = "macos")]
            if smoke {
                app.set_activation_policy(tauri::ActivationPolicy::Prohibited);
            }
            let page = if smoke { "index.html?smoke" } else { "index.html" };
            let mut window = WebviewWindowBuilder::new(app, "main", WebviewUrl::App(page.into()))
                .title("Talaria")
                .inner_size(1440.0, 900.0)
                .min_inner_size(960.0, 600.0)
                .disable_drag_drop_handler()
                .visible(!smoke);
            #[cfg(target_os = "macos")]
            {
                // The page's top bar is the title bar; the window's own buttons sit inside it.
                window = window
                    .title_bar_style(tauri::TitleBarStyle::Overlay)
                    .hidden_title(true)
                    .traffic_light_position(tauri::LogicalPosition::new(16.0, 22.0));
            }
            if smoke {
                // macOS suspends a hidden page after a few seconds, which would stall the check.
                // Private storage keeps the check away from the person's own saved layout.
                window = window
                    .background_throttling(BackgroundThrottlingPolicy::Disabled)
                    .incognito(true);
            }
            window.build()?;
            Ok(())
        })
        .run(tauri::generate_context!())
        .expect("error while running Talaria");
}
