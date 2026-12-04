use mailboard_ollama::cache::{Evaluation, EvaluationFolder, SampleIndex};
use mailboard_ollama::index::{Cluster, Group, GroupMatch, Item, Outlier};
use mailboard_ollama::{Analysis, Choice, DraftProgress, Folder, Mail, ModelInfo, Ollama, ReplyExample, Sample, Score, StyleCard};
use std::collections::HashMap;
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::{Mutex, OnceLock};
use tauri::Manager;

#[tauri::command]
pub async fn ai_case_question(url: String, model: String, question: String, sources: Vec<serde_json::Value>) -> Result<serde_json::Value, String> {
    Ollama::new(&url)?.with_shared_verification().case_question(&model, &question, &sources).await
}

#[tauri::command]
pub async fn ai_mail_action(url: String, model: String, action: String, source: String, instruction: String) -> Result<serde_json::Value, String> {
    Ollama::new(&url)?.with_shared_verification().mail_action(&model, &action, &source, &instruction).await
}

#[tauri::command]
pub async fn ai_models(url: String) -> Result<Vec<String>, String> {
    Ollama::new(&url)?.with_shared_verification().models().await
}

#[tauri::command]
pub async fn ai_analyze(
    url: String,
    model: String,
    mail: Mail,
    folders: Vec<Folder>,
    types: Option<Vec<String>>,
) -> Result<Analysis, String> {
    Ollama::new(&url)?
        .with_shared_verification()
        .analyze(&model, &mail, &folders, types.as_deref().unwrap_or(&[]))
        .await
}

/// Größe, Quantisierung, Kontextlänge und Ladezustand eines lokalen Modells (A1). Sendet nur den Modellnamen.
#[tauri::command]
pub async fn ai_model_info(url: String, model: String) -> Result<ModelInfo, String> {
    Ollama::new(&url)?.with_shared_verification().model_info(&model).await
}

/// Schnelle Stichwahl zwischen zwei Ordnern (C2).
#[tauri::command]
pub async fn ai_choose(
    url: String,
    model: String,
    mail: Mail,
    candidates: Vec<Folder>,
) -> Result<Option<Choice>, String> {
    Ollama::new(&url)?.with_shared_verification().choose(&model, &mail, &candidates).await
}

#[tauri::command]
pub async fn ai_suggest(
    app: tauri::AppHandle,
    url: String,
    model: String,
    text: String,
    folders: Vec<Folder>,
    centroids: std::collections::HashMap<String, Vec<f64>>,
) -> Result<Vec<Score>, String> {
    Ollama::new(&url)?.with_shared_verification()
        .with_cache(vector_path(&app)?)
        .scores(&model, &text, &folders, &centroids)
        .await
}

#[tauri::command]
pub async fn ai_centroid(
    app: tauri::AppHandle,
    url: String,
    model: String,
    samples: Vec<Sample>,
    description: String,
    description_weight: f64,
) -> Result<TrainingResult, String> {
    let client = Ollama::new(&url)?.with_shared_verification().with_cache(vector_path(&app)?);
    let vector = client
        .centroid(&model, &samples, &description, description_weight)
        .await?;
    Ok(TrainingResult {
        vector,
        index: client.sample_index(&model, &samples, &description),
    })
}

#[tauri::command]
pub async fn ai_embed(
    app: tauri::AppHandle,
    url: String,
    model: String,
    items: Vec<Item>,
) -> Result<usize, String> {
    Ollama::new(&url)?.with_shared_verification()
        .with_cache(vector_path(&app)?)
        .embed(&model, &items)
        .await
}

#[tauri::command]
pub async fn ai_rank(
    app: tauri::AppHandle,
    url: String,
    model: String,
    query: String,
    items: Vec<Item>,
) -> Result<Vec<mailboard_ollama::index::Score>, String> {
    Ollama::new(&url)?.with_shared_verification()
        .with_cache(vector_path(&app)?)
        .rank(&model, &query, &items)
        .await
}

#[tauri::command]
pub async fn ai_groups(
    app: tauri::AppHandle,
    url: String,
    model: String,
    groups: Vec<Group>,
    items: Vec<Item>,
) -> Result<Vec<GroupMatch>, String> {
    Ollama::new(&url)?.with_shared_verification()
        .with_cache(vector_path(&app)?)
        .groups(&model, &groups, &items)
        .await
}

/// Ausreißer der Lernordner (E3) auf Basis des Vektor-Caches.
#[tauri::command]
pub async fn ai_outliers(
    app: tauri::AppHandle,
    url: String,
    model: String,
    folders: Vec<mailboard_ollama::index::Folder>,
    threshold: f64,
    margin: f64,
) -> Result<Vec<Outlier>, String> {
    Ollama::new(&url)?.with_shared_verification()
        .with_cache(vector_path(&app)?)
        .outliers(&model, &folders, threshold, margin)
        .await
}

#[derive(serde::Serialize)]
pub struct TrainingResult {
    vector: Vec<f64>,
    index: SampleIndex,
}
fn vector_path(app: &tauri::AppHandle) -> Result<std::path::PathBuf, String> {
    Ok(app
        .path()
        .app_local_data_dir()
        .map_err(|_| "Lokaler Cachepfad nicht verfügbar.")?
        .join("embeddings-v1"))
}
#[tauri::command]
pub async fn ai_holdout(
    app: tauri::AppHandle,
    folders: Vec<EvaluationFolder>,
    weight: f64,
    threshold: f64,
    margin: f64,
) -> Result<Evaluation, String> {
    let root = vector_path(&app)?;
    tauri::async_runtime::spawn_blocking(move || {
        mailboard_ollama::cache::holdout(&root, &folders, weight, threshold, margin)
    })
    .await
    .map_err(|_| "Semantik-Testlauf abgebrochen.".into())
}

#[tauri::command]
pub async fn ai_profile(
    url: String,
    model: String,
    key: String,
    samples: Vec<Mail>,
) -> Result<String, String> {
    Ollama::new(&url)?.with_shared_verification().profile(&model, &key, &samples).await
}

#[tauri::command]
pub async fn ai_style(url: String, model: String, samples: Vec<Mail>) -> Result<StyleCard, String> {
    Ollama::new(&url)?.with_shared_verification().style(&model, &samples).await
}

#[tauri::command]
pub async fn ai_reply(
    url: String,
    model: String,
    mail: Mail,
    profile: String,
    style: Option<String>,
    examples: Option<Vec<ReplyExample>>,
    instruction: Option<String>,
) -> Result<String, String> {
    Ollama::new(&url)?.with_shared_verification()
        .reply(
            &model,
            &mail,
            &profile,
            style.as_deref().unwrap_or(""),
            examples.as_deref().unwrap_or(&[]),
            instruction.as_deref().unwrap_or(""),
        )
        .await
}

/// Laufende und fertige gestreamte Antwortentwürfe, bis `ai_reply_poll` sie abholt.
fn drafts() -> &'static Mutex<HashMap<String, DraftProgress>> {
    static DRAFTS: OnceLock<Mutex<HashMap<String, DraftProgress>>> = OnceLock::new();
    DRAFTS.get_or_init(|| Mutex::new(HashMap::new()))
}

fn update_draft(job: &str, change: impl FnOnce(&mut DraftProgress)) {
    if let Ok(mut all) = drafts().lock() {
        if let Some(progress) = all.get_mut(job) {
            change(progress);
        }
    }
}

/// Startet einen gestreamten Antwortentwurf und liefert die Kennung für `ai_reply_poll`.
#[tauri::command]
pub async fn ai_reply_start(
    url: String,
    model: String,
    mail: Mail,
    profile: String,
    style: Option<String>,
    examples: Option<Vec<ReplyExample>>,
    instruction: Option<String>,
) -> Result<String, String> {
    static NEXT: AtomicU64 = AtomicU64::new(1);
    let client = Ollama::new(&url)?.with_shared_verification();
    let job = format!("entwurf-{}", NEXT.fetch_add(1, Ordering::Relaxed));
    if let Ok(mut all) = drafts().lock() {
        // Nicht abgeholte fertige Entwürfe (Dialog geschlossen) nicht ewig aufheben.
        if all.len() > 20 {
            all.retain(|_, progress| !progress.done);
        }
        all.insert(job.clone(), DraftProgress::default());
    }
    let id = job.clone();
    tauri::async_runtime::spawn(async move {
        let show = |text: &str| update_draft(&id, |progress| progress.text = text.to_string());
        let style = style.unwrap_or_default();
        let examples = examples.unwrap_or_default();
        let result = client
            .reply_stream(&model, &mail, &profile, &style, &examples, instruction.as_deref().unwrap_or(""), &show)
            .await;
        update_draft(&id, |progress| {
            progress.done = true;
            match result {
                Ok(text) => progress.text = text,
                Err(error) => progress.error = Some(error),
            }
        });
    });
    Ok(job)
}

/// Bisheriger Text eines gestreamten Entwurfs. Ein fertiger Entwurf wird beim Abholen vergessen.
#[tauri::command]
pub fn ai_reply_poll(job: String) -> Result<DraftProgress, String> {
    let mut all = drafts().lock().map_err(|_| "Entwurfsspeicher gesperrt.")?;
    let progress = all.get(&job).cloned().ok_or("Unbekannter Antwortentwurf.")?;
    if progress.done {
        all.remove(&job);
    }
    Ok(progress)
}

#[tauri::command]
pub async fn ai_subfolders(
    url: String,
    model: String,
    area: String,
    examples: Vec<mailboard_ollama::StructureExample>,
    existing: Vec<String>,
) -> Result<Vec<mailboard_ollama::Subfolder>, String> {
    Ollama::new(&url)?.with_shared_verification()
        .subfolders(&model, &area, &examples, &existing)
        .await
}

/// Namensvorschlag für einen Ordner mit unklarem Namen (E4).
#[tauri::command]
pub async fn ai_folder_name(
    url: String,
    model: String,
    key: String,
    profile: String,
    subjects: Vec<String>,
) -> Result<String, String> {
    Ollama::new(&url)?.with_shared_verification()
        .folder_name(&model, &key, &profile, &subjects)
        .await
}

/// Namensvorschlag für eine Gruppe ähnlicher Posteingangsmails (E4).
#[tauri::command]
pub async fn ai_cluster_name(
    url: String,
    model: String,
    subjects: Vec<String>,
) -> Result<String, String> {
    Ollama::new(&url)?.with_shared_verification().cluster_name(&model, &subjects).await
}

/// Gruppen ähnlicher Mails auf Basis des Vektor-Caches (E4, neue Ordner aus dem Posteingang).
#[tauri::command]
pub async fn ai_clusters(
    app: tauri::AppHandle,
    url: String,
    model: String,
    items: Vec<Item>,
    min_size: usize,
    threshold: f64,
) -> Result<Vec<Cluster>, String> {
    Ollama::new(&url)?.with_shared_verification()
        .with_cache(vector_path(&app)?)
        .clusters(&model, &items, min_size, threshold)
        .await
}
