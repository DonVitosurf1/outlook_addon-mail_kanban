#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use mailboard_args::{compose_args, draft_args, folder_counts_args, folder_page_args, validate_id, validate_read_id};
#[cfg(windows)]
use mailboard_args::{full_helper, legacy_test};

static STATUS_PREFIX: std::sync::Mutex<Option<String>> = std::sync::Mutex::new(None);

#[tauri::command]
fn outlook_prefix(prefix: String) -> Result<(), String> {
    if prefix.trim().is_empty() || prefix.chars().count() > 128 || prefix.contains(char::is_control)
    {
        return Err("Ungültiges Statuspräfix.".into());
    }
    *STATUS_PREFIX.lock().map_err(|e| e.to_string())? = Some(prefix);
    Ok(())
}

async fn run_helper(args: Vec<String>) -> Result<String, String> {
    run_helper_with_source(args, false).await
}

async fn run_helper_with_source(args: Vec<String>, with_source: bool) -> Result<String, String> {
    // Daten und Quelle aus derselben Routenentscheidung, auch bei parallelem Serverausfall.
    let (source, rows) = if outlook_source::use_server() {
        let source = if outlook_source::demo_mode() { "server-demo" } else { "python" };
        let rows = tauri::async_runtime::spawn_blocking(move || {
            let _write_guard = desktop::WriteGuard::for_command(args.first())?;
            outlook_source::call(args)
        })
        .await
        .map_err(|e| e.to_string())??;
        (source, rows)
    } else {
        ("helper", run_native_helper(args).await?)
    };
    if with_source {
        Ok(format!(r#"{{"source":"{source}","rows":{rows}}}"#))
    } else {
        Ok(rows)
    }
}

async fn run_native_helper(args: Vec<String>) -> Result<String, String> {
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        tauri::async_runtime::spawn_blocking(move || {
            let _write_guard = desktop::WriteGuard::for_command(args.first())?;
            let helper = full_helper(&std::env::current_exe().map_err(|e| e.to_string())?)?;
            let mut command = std::process::Command::new(helper);
            if let Some(prefix) = STATUS_PREFIX.lock().map_err(|e| e.to_string())?.as_ref() {
                command.env("KANBAN_STATUS_PREFIX", prefix);
            }
            let result = command
                .args(args)
                .creation_flags(0x08000000)
                .output()
                .map_err(|e| e.to_string())?;
            if result.status.success() {
                Ok(String::from_utf8_lossy(&result.stdout).into_owned())
            } else {
                Err(format!(
                    "{}: {}",
                    result.status,
                    String::from_utf8_lossy(&result.stderr)
                ))
            }
        })
        .await
        .map_err(|e| e.to_string())?
    }
    #[cfg(not(windows))]
    Err("Die Verbindung zu Outlook benötigt Windows.".into())
}

#[tauri::command]
async fn outlook_inbox() -> Result<String, String> {
    run_helper(vec!["--inbox".into()]).await
}

#[tauri::command]
async fn outlook_folders() -> Result<String, String> {
    run_helper(vec!["--folders".into()]).await
}

/// Anzahl der Elemente je Ordner (`[{id, count}]`), nur für die Stellen, die sie brauchen (Einrichtung, Zusammenlegen).
/// Ohne `folders` alle Ordner, sonst nur die genannten.
#[tauri::command]
async fn outlook_folder_counts(folders: Option<Vec<String>>) -> Result<String, String> {
    run_helper(folder_counts_args(folders)?).await
}

#[tauri::command]
async fn outlook_folder(
    folder: String,
    inbox_days: u32,
    done_days: u32,
    limit: u32,
    with_source: Option<bool>,
) -> Result<String, String> {
    validate_read_id(&folder, outlook_source::demo_mode())?;
    run_helper_with_source(vec![
        "--folder".into(),
        folder,
        inbox_days.to_string(),
        done_days.to_string(),
        limit.to_string(),
    ], with_source.unwrap_or(false))
    .await
}

#[tauri::command]
async fn outlook_folder_page(folder: String, limit: u32, cursor: Option<String>, with_source: Option<bool>) -> Result<String, String> {
    let args = folder_page_args(&folder, limit, cursor.as_deref(), outlook_source::demo_mode())?;
    run_helper_with_source(args, with_source.unwrap_or(false)).await
}

#[tauri::command]
async fn outlook_open(id: String, folder: String) -> Result<String, String> {
    validate_id(&id)?;
    validate_id(&folder)?;
    run_helper(vec!["--open".into(), id, folder]).await
}

async fn change_folder(
    action: &str,
    id: String,
    source: String,
    target: String,
) -> Result<String, String> {
    for value in [&id, &source, &target] {
        validate_id(value)?;
    }
    if source == target {
        return Err("Die Mail liegt bereits im Zielordner.".into());
    }
    run_helper(vec![action.into(), id, source, target]).await
}

#[tauri::command]
async fn outlook_move(id: String, source: String, target: String) -> Result<String, String> {
    change_folder("--move", id, source, target).await
}

#[tauri::command]
async fn outlook_undo(id: String, source: String, target: String) -> Result<String, String> {
    change_folder("--undo", id, source, target).await
}

#[tauri::command]
async fn outlook_status(
    id: String,
    folder: String,
    status: String,
    since: Option<String>,
    expected: Option<String>,
    expected_since: Option<String>,
) -> Result<String, String> {
    validate_id(&id)?;
    validate_id(&folder)?;
    if !matches!(
        status.as_str(),
        "" | "Offen" | "In Bearbeitung" | "Warten" | "Erledigt"
    ) {
        return Err("Ungültiger Status.".into());
    }
    let mut args = vec!["--status".into(), id, folder, status];
    if let Some(value) = expected {
        args.push(since.unwrap_or_default());
        args.push(value);
        if let Some(stamp) = expected_since {
            args.push(stamp);
        }
    } else if let Some(stamp) = since {
        args.push(stamp);
    }
    run_helper(args).await
}

#[tauri::command]
async fn outlook_field(
    id: String,
    folder: String,
    field: String,
    value: String,
    expected: Option<String>,
) -> Result<String, String> {
    validate_id(&id)?;
    validate_id(&folder)?;
    if !matches!(field.as_str(), "note" | "followUp" | "snoozeUntil") {
        return Err("Unbekanntes Mailfeld.".into());
    }
    let mut args = vec!["--field".into(), id, folder, field, value];
    if let Some(value) = expected {
        args.push(value);
    }
    run_helper(args).await
}

#[tauri::command]
async fn outlook_tags(
    id: String,
    folder: String,
    previous: Vec<String>,
    wanted: Vec<String>,
) -> Result<String, String> {
    validate_id(&id)?;
    validate_id(&folder)?;
    let encode = |tags: Vec<String>| serde_json::to_string(&tags).map_err(|e| e.to_string());
    run_helper(vec![
        "--tags".into(),
        id,
        folder,
        encode(previous)?,
        encode(wanted)?,
    ])
    .await
}

#[tauri::command]
async fn outlook_connect() -> Result<String, String> {
    run_helper(vec!["--connect".into()]).await
}

/// Öffnet die Datei Outlook-Test.exe vom 20. November. Sie zeigt den Posteingang in einem eigenen Fenster
/// und bleibt von Mail-Board-Outlook.exe unabhängig.
#[tauri::command]
async fn outlook_test_window() -> Result<(), String> {
    if outlook_source::demo_mode() {
        return Err("Das Outlook-Testfenster ist im Server-Demomodus deaktiviert.".into());
    }
    #[cfg(windows)]
    {
        tauri::async_runtime::spawn_blocking(|| {
            let helper = legacy_test(&std::env::current_exe().map_err(|e| e.to_string())?)?;
            let mut child = std::process::Command::new(helper)
                .spawn()
                .map_err(|error| format!("Outlook-Test.exe konnte nicht starten: {error}"))?;
            // Ein sofortiger Absturz (fehlende Laufzeit, Sperre) soll nicht als Erfolg gemeldet werden.
            std::thread::sleep(std::time::Duration::from_millis(1500));
            match child.try_wait() {
                Ok(Some(status)) if !status.success() => {
                    Err(format!("Outlook-Test.exe wurde sofort beendet ({status})."))
                }
                Ok(_) => Ok(()),
                Err(error) => Err(format!("Outlook-Test.exe lässt sich nicht prüfen: {error}")),
            }
        })
        .await
        .map_err(|error| error.to_string())?
    }
    #[cfg(not(windows))]
    Err("Das Outlook-Testfenster benötigt Windows.".into())
}

#[tauri::command]
async fn outlook_draft(
    id: String,
    folder: String,
    mode: String,
    text: String,
) -> Result<String, String> {
    run_helper(draft_args(&id, &folder, &mode, &text)?).await
}

#[tauri::command]
async fn outlook_compose(to: String, subject: String, text: Option<String>) -> Result<String, String> {
    run_helper(compose_args(&to, &subject, text.as_deref())?).await
}

#[tauri::command]
async fn outlook_board(
    folders: Vec<String>,
    inbox_days: u32,
    done_days: u32,
    limit: u32,
    with_source: Option<bool>,
) -> Result<String, String> {
    for id in &folders {
        validate_id(id)?;
    }
    run_helper_with_source(vec![
        "--board".into(),
        serde_json::to_string(&folders).map_err(|e| e.to_string())?,
        inbox_days.to_string(),
        done_days.to_string(),
        limit.to_string(),
    ], with_source.unwrap_or(false))
    .await
}

#[tauri::command]
async fn outlook_training(folder: String, limit: u32, days: u32) -> Result<String, String> {
    validate_id(&folder)?;
    run_helper(vec![
        "--training".into(),
        folder,
        limit.to_string(),
        days.to_string(),
    ])
    .await
}

#[tauri::command]
async fn outlook_body(id: String, folder: String) -> Result<String, String> {
    validate_id(&id)?;
    validate_id(&folder)?;
    run_helper(vec!["--body".into(), id, folder]).await
}

#[tauri::command]
async fn outlook_thread(id: String, folder: String) -> Result<String, String> {
    validate_id(&id)?;
    validate_id(&folder)?;
    run_helper(vec!["--thread".into(), id, folder]).await
}

#[tauri::command]
async fn outlook_sent_style() -> Result<String, String> {
    run_helper(vec!["--sent-style".into()]).await
}

#[tauri::command]
async fn outlook_correspondence(days: u32, folders: Vec<String>) -> Result<String, String> {
    for id in &folders {
        validate_id(id)?;
    }
    let mut args = vec!["--correspondence".into(), days.to_string()];
    args.extend(folders);
    run_helper(args).await
}

#[tauri::command]
async fn outlook_categories() -> Result<String, String> {
    run_helper(vec!["--categories".into()]).await
}

#[tauri::command]
async fn outlook_sync_colors(colors: [u8; 4]) -> Result<String, String> {
    if colors.iter().any(|color| *color > 25) {
        return Err("Unbekannte Outlook-Farbe.".into());
    }
    let mut args = vec!["--sync-colors".into()];
    args.extend(colors.iter().map(|color| color.to_string()));
    run_helper(args).await
}

mod ai;
mod backlog;
mod desktop;
mod lifetime;
mod outlook_source;
mod projects;
fn main() {
    use tauri_plugin_window_state::{Builder as WindowState, StateFlags};
    tauri::Builder::default()
        .plugin(
            WindowState::new()
                .with_state_flags(StateFlags::POSITION | StateFlags::SIZE | StateFlags::MAXIMIZED)
                .build(),
        )
        .setup(|_app| {
            outlook_source::try_start();
            Ok(())
        })
        .on_window_event(desktop::window_event)
        .on_page_load(|_, payload| {
            if matches!(payload.event(), tauri::webview::PageLoadEvent::Started) {
                desktop::end_batch();
            }
        })
        .invoke_handler(tauri::generate_handler![
            desktop::outlook_batch,
            outlook_categories,
            outlook_sync_colors,
            outlook_prefix,
            outlook_inbox,
            outlook_open,
            outlook_folders,
            outlook_folder_counts,
            outlook_folder,
            outlook_folder_page,
            outlook_move,
            outlook_undo,
            outlook_status,
            outlook_board,
            outlook_training,
            outlook_body,
            outlook_thread,
            outlook_sent_style,
            outlook_correspondence,
            backlog::outlook_backlog,
            outlook_field,
            outlook_tags,
            outlook_draft,
            outlook_compose,
            outlook_connect,
            outlook_test_window,
            projects::project_create,
            projects::project_rename,
            projects::project_move,
            ai::ai_mail_action,
            ai::ai_case_question,
            ai::ai_models,
            ai::ai_model_info,
            ai::ai_analyze,
            ai::ai_choose,
            ai::ai_suggest,
            ai::ai_subfolders,
            ai::ai_folder_name,
            ai::ai_style,
            ai::ai_reply,
            ai::ai_reply_start,
            ai::ai_reply_poll,
            ai::ai_profile,
            ai::ai_centroid,
            ai::ai_holdout,
            ai::ai_embed,
            ai::ai_rank,
            ai::ai_groups,
            ai::ai_outliers,
            ai::ai_clusters,
            ai::ai_cluster_name
        ])
        .build(tauri::generate_context!())
        .expect("Das Mail-Board konnte nicht gestartet werden")
        .run(|_handle, event| {
            if let tauri::RunEvent::Exit = event {
                outlook_source::shutdown();
            }
        });
}
