//! Prompts, Antwortschemas und Anfrageform der lokalen KI. Einzige Quelle ist `ai_prompts.json` im Python-Board,
//! das dieselbe Datei liest. `tests/fixtures/ai-requests.json` prüft, dass beide Seiten dieselben Anfragen senden.
use serde_json::{json, Value};
use std::sync::OnceLock;

const SOURCE: &str = include_str!("../../../python-board/outlook_kanban/ai_prompts.json");

/// Wie lange Ollama das Modell nach einer Anfrage geladen hält.
pub const KEEP_ALIVE: &str = "30m";
/// Reserve für die Antwort, wenn der Befehl kein eigenes Tokenlimit hat.
const ANSWER_RESERVE: u64 = 1024;
/// Feste Stufen des Kontextfensters. Wechselnde Werte ließen Ollama das Modell bei jeder Anfrage neu laden.
const CONTEXT_TIERS: [u64; 3] = [8192, 16384, 32768];

fn all() -> &'static Value {
    static PROMPTS: OnceLock<Value> = OnceLock::new();
    PROMPTS.get_or_init(|| serde_json::from_str(SOURCE).expect("ai_prompts.json ist kein gültiges JSON"))
}

fn command(name: &str) -> &'static Value {
    let entry = &all()["befehle"][name];
    assert!(entry.is_object(), "Befehl {name} fehlt in ai_prompts.json");
    entry
}

/// Version der Prompts. Das Board erstellt gespeicherte Analysen neu, wenn sie sich ändert.
pub fn version() -> u64 {
    all()["version"].as_u64().unwrap_or(0)
}

/// Mail-Arten, wenn der Aufrufer keine eigenen nennt.
pub(crate) fn default_types() -> Vec<String> {
    all()["standard_arten"]
        .as_array()
        .into_iter()
        .flatten()
        .filter_map(|v| v.as_str().map(str::to_owned))
        .collect()
}

/// Antwortschema eines Befehls (Kopie, damit die Stichwahl ihre Kandidaten eintragen kann).
pub(crate) fn schema(name: &str) -> Value {
    command(name)["schema"].clone()
}

/// Deutscher Wochentag des Eingangs (`JJJJ-MM-TT` am Anfang), leer ohne gültiges Datum.
pub(crate) fn weekday(received: &str) -> String {
    use chrono::Datelike;
    received
        .get(..10)
        .and_then(|d| chrono::NaiveDate::parse_from_str(d, "%Y-%m-%d").ok())
        .and_then(|d| all()["wochentage"][d.weekday().num_days_from_monday() as usize].as_str())
        .unwrap_or("")
        .to_string()
}

/// Kontextlänge laut `/api/show`.
pub(crate) fn model_context(metadata: &Value) -> Option<u64> {
    metadata["model_info"].as_object().and_then(|m| {
        m.iter()
            .find(|(k, _)| k.ends_with(".context_length"))
            .and_then(|(_, v)| v.as_u64())
    })
}

/// Ollama meldet in `/api/show` unter `capabilities` u. a. „thinking“.
pub(crate) fn can_think(metadata: &Value) -> bool {
    metadata["capabilities"]
        .as_array()
        .is_some_and(|c| c.iter().any(|v| v.as_str() == Some("thinking")))
}

/// Kleinste Stufe, in die Prompt (grob drei Zeichen je Token) und Antwortreserve passen, höchstens die Modellgrenze.
pub(crate) fn context_size(chars: usize, reserve: u64, model_limit: Option<u64>) -> u64 {
    let needed = (chars as u64).div_ceil(3) + reserve;
    let tier = CONTEXT_TIERS
        .into_iter()
        .find(|t| *t >= needed)
        .unwrap_or(CONTEXT_TIERS[CONTEXT_TIERS.len() - 1]);
    model_limit.filter(|c| *c > 0).map_or(tier, |c| tier.min(c))
}

/// Anfrage an Ollamas `/api/chat` für den Befehl `name`. Für llama.cpp und LM Studio übersetzt `Ollama::request`.
/// `schema` ersetzt das Schema aus der Datei. `metadata` stammt aus dem Lokalitätsnachweis.
pub(crate) fn chat_request(
    model: &str,
    name: &str,
    context: &Value,
    schema: Option<Value>,
    metadata: Option<&Value>,
) -> Value {
    let spec = command(name);
    let system = spec["system"].as_str().unwrap_or("");
    let user = context.to_string();
    let limit = spec["max_tokens"].as_u64();
    let mut options = json!({"temperature": spec["temperatur"].clone()});
    if let Some(limit) = limit {
        options["num_predict"] = json!(limit);
    }
    options["num_ctx"] = json!(context_size(
        system.chars().count() + user.chars().count(),
        limit.unwrap_or(ANSWER_RESERVE),
        metadata.and_then(model_context),
    ));
    let mut payload = json!({"model": model, "stream": false, "keep_alive": KEEP_ALIVE,
        "format": schema.unwrap_or_else(|| spec["schema"].clone()), "options": options,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]});
    // Denkende Modelle (qwen3, deepseek-r1 …) brauchen sonst ein Vielfaches der Zeit oder verbrauchen das Tokenlimit.
    // Ollama nimmt `think` nur bei Modellen mit der Fähigkeit „thinking“ an.
    if spec["denken"] == json!(false) && metadata.is_some_and(can_think) {
        payload["think"] = json!(false);
    }
    payload
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn every_command_has_system_text_and_object_schema() {
        for name in ["analyze", "choose", "style", "reply", "profile", "subfolders", "folder_name", "cluster_name"] {
            assert!(!command(name)["system"].as_str().unwrap().is_empty(), "{name}");
            assert_eq!(schema(name)["type"], "object", "{name}");
        }
        assert!(version() >= 2);
        assert!(default_types().contains(&"Rechnung".to_string()));
    }

    #[test]
    fn schema_keeps_the_order_of_the_file() {
        let keys: Vec<_> = schema("analyze")["properties"].as_object().unwrap().keys().cloned().collect();
        assert_eq!(keys, ["zusammenfassung", "antwort_noetig", "gespraech", "frist", "arten", "aufgaben", "ordner"]);
        let keys: Vec<_> = schema("choose")["properties"].as_object().unwrap().keys().cloned().collect();
        assert_eq!(keys, ["grund", "ordner"]);
    }

    #[test]
    fn weekday_and_context_tiers() {
        assert_eq!(weekday("2026-12-04T09:00:00"), "Freitag");
        assert_eq!(weekday(""), "");
        assert_eq!(context_size(3000, 1024, None), 8192);
        assert_eq!(context_size(30000, 1024, None), 16384);
        assert_eq!(context_size(300000, 1024, None), 32768);
        assert_eq!(context_size(30000, 1024, Some(4096)), 4096);
    }
}
