use super::{clip, Ollama, Result};
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};

#[derive(Deserialize)]
pub struct StructureExample {
    pub subject: String,
    pub body: String,
}

#[derive(Serialize)]
pub struct Subfolder {
    pub name: String,
    pub subjects: Vec<String>,
}

impl Ollama {
    pub async fn subfolders(&self, model: &str, area: &str, examples: &[StructureExample],
                            existing: &[String]) -> Result<Vec<Subfolder>> {
        let metadata = self.local_metadata(model).await?;
        let samples: Vec<_> = examples.iter().take(40).enumerate().map(|(index, mail)|
            json!({"id": index, "betreff": clip(&mail.subject, 450), "text": clip(&mail.body, 200)})).collect();
        let samples_len = samples.len() as u64;
        let context = json!({"ordner": area, "vorhanden": existing, "mails": samples});
        let parsed = self
            .ask(model, metadata.as_ref(), "subfolders", context, None,
                "Die lokale KI hat keinen lesbaren Strukturentwurf geliefert.")
            .await?;
        let proposals = parsed["unterordner"].as_array().ok_or("Die lokale KI hat keine Unterordner vorgeschlagen.")?;
        let mut rows = Vec::new();
        for item in proposals {
            if let Some(name) = item["name"].as_str() {
                let subjects = item["mail_ids"].as_array().into_iter().flatten()
                    .filter_map(Value::as_u64).filter(|id| *id < samples_len)
                    .map(|id| clip(&examples[id as usize].subject, 450)).take(3).collect();
                rows.push(Subfolder { name: clip(name, 120), subjects });
            }
        }
        Ok(rows)
    }
}

impl Ollama {
    /// Schlägt für einen Ordner mit unklarem Namen einen klareren Namen vor (E4).
    /// Grundlage sind Ordnerpfad, Steckbrief und Beispielbetreffs. Der Aufrufer prüft den Namen (Zeichen, Dubletten).
    pub async fn folder_name(&self, model: &str, key: &str, profile: &str, subjects: &[String]) -> Result<String> {
        let metadata = self.local_metadata(model).await?;
        let subjects: Vec<String> = subjects.iter().map(|s| clip(s.trim(), 200))
            .filter(|s| !s.is_empty()).take(20).collect();
        if subjects.is_empty() {
            return Err("Im Ordner fehlen Betreffs für einen Namensvorschlag.".into());
        }
        let context = json!({"ordner": clip(key, 200), "steckbrief": clip(profile, 800), "betreffs": subjects});
        self.name_from_chat(model, metadata.as_ref(), "folder_name", context).await
    }
}

impl Ollama {
    /// Schlägt für eine Gruppe ähnlicher Posteingangsmails einen neuen Ordnernamen vor (E4).
    /// Grundlage sind nur Betreffs. Der Aufrufer prüft den Namen (Zeichen, Dubletten).
    pub async fn cluster_name(&self, model: &str, subjects: &[String]) -> Result<String> {
        let metadata = self.local_metadata(model).await?;
        let subjects: Vec<String> = subjects.iter().map(|s| clip(s.trim(), 200))
            .filter(|s| !s.is_empty()).take(20).collect();
        if subjects.is_empty() {
            return Err("Der Gruppe fehlen Betreffs für einen Namensvorschlag.".into());
        }
        self.name_from_chat(model, metadata.as_ref(), "cluster_name", json!({"betreffs": subjects})).await
    }
}

impl Ollama {
    /// Fragt das (vorher geprüfte) lokale Modell nach einem Namen im Schema `{name}` und liest die Antwort aus.
    async fn name_from_chat(&self, model: &str, metadata: Option<&Value>, name: &str, context: Value) -> Result<String> {
        let parsed = self
            .ask(model, metadata, name, context, None, "Die lokale KI hat keinen lesbaren Namensvorschlag geliefert.")
            .await?;
        let name = parsed["name"].as_str().map(str::trim).filter(|s| !s.is_empty())
            .ok_or("Die lokale KI hat keinen Namen vorgeschlagen.")?;
        Ok(clip(name, 80))
    }
}
