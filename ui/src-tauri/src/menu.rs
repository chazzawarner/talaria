//! The menu bar. Choices are sent to the page as a "menu" event, so a menu item and the matching
//! button always do the same thing.

use tauri::menu::{AboutMetadata, IsMenuItem, Menu, MenuItem, PredefinedMenuItem, Submenu};
use tauri::{AppHandle, Emitter, Manager, Wry};

use crate::workspace::Listing;

const RECENT: usize = 10;
const EMPTY: &str = "recent-none";

pub struct Recent(Submenu<Wry>);

pub fn build(app: &AppHandle) -> tauri::Result<Menu<Wry>> {
    let item = |id: &str, text: &str, keys: Option<&str>| MenuItem::with_id(app, id, text, true, keys);
    let line = || PredefinedMenuItem::separator(app);
    let recent = Submenu::with_id(app, "recent", "Open Recent", true)?;
    recent.append(&MenuItem::with_id(app, EMPTY, "No Recorded Runs", false, None::<&str>)?)?;
    app.manage(Recent(recent.clone()));

    let about = AboutMetadata { version: Some(env!("CARGO_PKG_VERSION").into()), ..Default::default() };
    let appearance = Submenu::with_items(app, "Appearance", true, &[
        &item("theme-system", "Match System", None)?,
        &item("theme-light", "Light", None)?,
        &item("theme-dark", "Dark", None)?,
    ])?;
    Menu::with_items(app, &[
        &Submenu::with_items(app, "Talaria", true, &[
            &PredefinedMenuItem::about(app, None, Some(about))?,
            &line()?,
            &PredefinedMenuItem::hide(app, None)?,
            &PredefinedMenuItem::hide_others(app, None)?,
            &PredefinedMenuItem::show_all(app, None)?,
            &line()?,
            &PredefinedMenuItem::quit(app, None)?,
        ])?,
        &Submenu::with_items(app, "File", true, &[
            &item("new-run", "New Run…", Some("CmdOrCtrl+N"))?,
            &item("open-run", "Open Run…", Some("CmdOrCtrl+O"))?,
            &recent,
            &line()?,
            &PredefinedMenuItem::close_window(app, None)?,
        ])?,
        &Submenu::with_items(app, "Edit", true, &[
            &PredefinedMenuItem::copy(app, None)?,
            &PredefinedMenuItem::select_all(app, None)?,
        ])?,
        &Submenu::with_items(app, "View", true, &[
            &item("toggle-sidebar", "Show or Hide Runs", Some("Ctrl+Cmd+S"))?,
            &Submenu::with_items(app, "Add Panel", true, &[
                &item("add-trajectory", "Trajectory", None)?,
                &item("add-signals", "Signals", None)?,
                &item("add-checks", "Checks", None)?,
                &item("add-problem", "Problem", None)?,
                &item("add-craft", "Craft", None)?,
            ])?,
            &item("reset-layout", "Reset Layout", None)?,
            &appearance,
            &line()?,
            &PredefinedMenuItem::fullscreen(app, None)?,
        ])?,
        &Submenu::with_items(app, "Playback", true, &[
            &item("play", "Play or Pause", None)?,
            &line()?,
            &item("faster", "Faster", Some("CmdOrCtrl+Up"))?,
            &item("slower", "Slower", Some("CmdOrCtrl+Down"))?,
            &line()?,
            &item("next-event", "Next Event", Some("CmdOrCtrl+Right"))?,
            &item("previous-event", "Previous Event", Some("CmdOrCtrl+Left"))?,
        ])?,
        &Submenu::with_items(app, "Window", true, &[
            &PredefinedMenuItem::minimize(app, None)?,
            &PredefinedMenuItem::maximize(app, None)?,
        ])?,
    ])
}

pub fn choose(app: &AppHandle, id: &str) {
    // The page may be gone while the program is closing; there is then nothing to tell.
    let _ = app.emit("menu", id);
}

/// Fills Open Recent with the newest runs. A failed run says so here too.
pub fn show_recent(app: &AppHandle, listing: &Listing) -> tauri::Result<()> {
    let menu = &app.state::<Recent>().0;
    let mut items = Vec::new();
    for run in listing.runs.iter().take(RECENT) {
        let mark = if run.sound() { "" } else { " (failed)" };
        let what = run.problem.as_deref().unwrap_or(&run.algorithm).replace('_', " ");
        let text = format!("{}, {what}{mark}", run.name);
        items.push(MenuItem::with_id(app, format!("run:{}", run.id), text, true, None::<&str>)?);
    }
    if items.is_empty() {
        items.push(MenuItem::with_id(app, EMPTY, "No Recorded Runs", false, None::<&str>)?);
    }
    while menu.remove_at(0)?.is_some() {}
    let refs: Vec<&dyn IsMenuItem<Wry>> = items.iter().map(|i| i as _).collect();
    menu.append_items(&refs)
}
