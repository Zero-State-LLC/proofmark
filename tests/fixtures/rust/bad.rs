use serde_json::Value;
use std::collections::HashMap;

pub fn load(raw: &str) -> HashMap<String, Value> {
    let value: Value = serde_json::from_str(raw).unwrap();
    let mut payload = HashMap::new();
    payload.insert("status".to_string(), value);
    payload
}

pub struct Job {
    pub status: String,
}
