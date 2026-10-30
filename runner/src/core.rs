//! Bounded Rust validation and orchestration over the existing POLYFORGE API.
//!
//! The Python service remains the sole ledger, queue, scientific-decision and
//! equipment-rights authority. This module owns no database and has no PLC,
//! provider, shell or caller-selected operation transport. SHA-256 verification
//! detects byte corruption relative to the ledger's recorded digest; it does
//! not authenticate a source, operator, physical measurement or remote service.

use base64::{Engine, engine::general_purpose::STANDARD};
use reqwest::blocking::{Client, Response};
use reqwest::{Method, Url};
use ring::digest::{SHA256, digest};
use serde::de::{MapAccess, SeqAccess, Visitor};
use serde::{Deserialize, Deserializer, Serialize};
use serde_json::{Map, Number, Value, json};
use std::collections::{HashMap, HashSet};
use std::fmt;
use std::io::Read;
use std::net::{IpAddr, Ipv4Addr, SocketAddr};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

pub const MAX_PACKET_BYTES: usize = 1024 * 1024;
pub const MAX_RESPONSE_BYTES: usize = 32 * 1024 * 1024;
pub const MAX_STDIO_BYTES: usize = 2 * MAX_PACKET_BYTES + 4096;
pub const PACKET_SCHEMA: &str = "polyforge.edge_gateway_packet/0.1";
const MAX_RECORDS: usize = 20_000;
const MAX_VERIFIED_ARTIFACTS: usize = 128;

#[derive(Clone, Debug, Serialize)]
pub struct CoreError {
    pub code: String,
    pub message: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub http_status: Option<u16>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub details: Option<Value>,
}

impl CoreError {
    fn new(code: &str, message: impl Into<String>) -> Self {
        Self {
            code: code.into(),
            message: message.into(),
            http_status: None,
            details: None,
        }
    }

    fn with_details(mut self, details: Value) -> Self {
        self.details = Some(details);
        self
    }
}

impl fmt::Display for CoreError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{}: {}", self.code, self.message)
    }
}

impl std::error::Error for CoreError {}
type Result<T> = std::result::Result<T, CoreError>;

// serde_json::Value by itself silently accepts duplicate object keys. All
// untrusted JSON enters through this recursive visitor before typed decoding.
struct Strict(Value);

impl<'de> Deserialize<'de> for Strict {
    fn deserialize<D: Deserializer<'de>>(deserializer: D) -> std::result::Result<Self, D::Error> {
        struct StrictVisitor;
        impl<'de> Visitor<'de> for StrictVisitor {
            type Value = Strict;
            fn expecting(&self, f: &mut fmt::Formatter) -> fmt::Result {
                f.write_str("finite JSON with unique object keys")
            }
            fn visit_bool<E: serde::de::Error>(
                self,
                value: bool,
            ) -> std::result::Result<Strict, E> {
                Ok(Strict(Value::Bool(value)))
            }
            fn visit_i64<E: serde::de::Error>(self, value: i64) -> std::result::Result<Strict, E> {
                Ok(Strict(Value::Number(value.into())))
            }
            fn visit_u64<E: serde::de::Error>(self, value: u64) -> std::result::Result<Strict, E> {
                Ok(Strict(Value::Number(value.into())))
            }
            fn visit_f64<E: serde::de::Error>(self, value: f64) -> std::result::Result<Strict, E> {
                Number::from_f64(value)
                    .map(|n| Strict(Value::Number(n)))
                    .ok_or_else(|| E::custom("Nonfinite JSON number"))
            }
            fn visit_str<E: serde::de::Error>(self, value: &str) -> std::result::Result<Strict, E> {
                Ok(Strict(Value::String(value.into())))
            }
            fn visit_string<E: serde::de::Error>(
                self,
                value: String,
            ) -> std::result::Result<Strict, E> {
                Ok(Strict(Value::String(value)))
            }
            fn visit_unit<E: serde::de::Error>(self) -> std::result::Result<Strict, E> {
                Ok(Strict(Value::Null))
            }
            fn visit_none<E: serde::de::Error>(self) -> std::result::Result<Strict, E> {
                Ok(Strict(Value::Null))
            }
            fn visit_seq<A: SeqAccess<'de>>(
                self,
                mut seq: A,
            ) -> std::result::Result<Strict, A::Error> {
                let mut result = Vec::new();
                while let Some(Strict(value)) = seq.next_element()? {
                    result.push(value);
                }
                Ok(Strict(Value::Array(result)))
            }
            fn visit_map<A: MapAccess<'de>>(
                self,
                mut map: A,
            ) -> std::result::Result<Strict, A::Error> {
                let mut result = Map::new();
                while let Some(key) = map.next_key::<String>()? {
                    if result.contains_key(&key) {
                        return Err(serde::de::Error::custom("Duplicate JSON object key"));
                    }
                    let Strict(value) = map.next_value()?;
                    result.insert(key, value);
                }
                Ok(Strict(Value::Object(result)))
            }
        }
        deserializer.deserialize_any(StrictVisitor)
    }
}

pub fn parse_json_strict(bytes: &[u8], maximum: usize) -> Result<Value> {
    if bytes.is_empty() || bytes.len() > maximum {
        return Err(CoreError::new(
            "input_bound",
            "JSON input exceeds its nonempty byte bound",
        ));
    }
    let bytes = bytes.strip_prefix(&[0xef, 0xbb, 0xbf]).unwrap_or(bytes);
    let mut decoder = serde_json::Deserializer::from_slice(bytes);
    let Strict(value) = Strict::deserialize(&mut decoder)
        .map_err(|e| CoreError::new("invalid_json", e.to_string()))?;
    decoder
        .end()
        .map_err(|e| CoreError::new("invalid_json", e.to_string()))?;
    Ok(value)
}

pub fn read_bounded(reader: impl Read, maximum: usize) -> Result<Vec<u8>> {
    let mut bytes = Vec::new();
    reader
        .take(maximum as u64 + 1)
        .read_to_end(&mut bytes)
        .map_err(|e| CoreError::new("read_failed", e.to_string()))?;
    if bytes.len() > maximum {
        return Err(CoreError::new(
            "input_bound",
            "Input exceeds its byte bound",
        ));
    }
    Ok(bytes)
}

fn text(value: &str, name: &str, maximum: usize) -> Result<()> {
    if value.trim().is_empty() || value.len() > maximum || value.chars().any(char::is_control) {
        return Err(CoreError::new(
            "invalid_input",
            format!("{name} must be bounded nonblank text"),
        ));
    }
    Ok(())
}

fn sha(value: &str) -> Result<()> {
    if value.len() != 64
        || !value
            .bytes()
            .all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
    {
        return Err(CoreError::new(
            "invalid_digest",
            "Expected a lowercase SHA-256",
        ));
    }
    Ok(())
}

pub fn sha256(bytes: &[u8]) -> String {
    digest(&SHA256, bytes)
        .as_ref()
        .iter()
        .map(|b| format!("{b:02x}"))
        .collect()
}

fn string<'a>(value: &'a Value, key: &str) -> Result<&'a str> {
    value
        .get(key)
        .and_then(Value::as_str)
        .ok_or_else(|| CoreError::new("invalid_structure", format!("Missing text field {key}")))
}

fn string_array(value: &Value, name: &str, maximum: usize) -> Result<Vec<String>> {
    let values = value
        .as_array()
        .ok_or_else(|| CoreError::new("invalid_structure", format!("{name} must be an array")))?;
    if values.len() > maximum {
        return Err(CoreError::new(
            "input_bound",
            format!("{name} exceeds its count bound"),
        ));
    }
    let mut seen = HashSet::new();
    values
        .iter()
        .map(|v| {
            let s = v.as_str().ok_or_else(|| {
                CoreError::new("invalid_structure", format!("{name} needs text values"))
            })?;
            text(s, name, 200)?;
            if !seen.insert(s) {
                return Err(CoreError::new(
                    "invalid_structure",
                    format!("Duplicate {name}"),
                ));
            }
            Ok(s.to_owned())
        })
        .collect()
}

/// Strict timezone-bearing ISO-8601 seconds. The service remains authoritative
/// for acquisition/session/quality time semantics; this checks transport bounds.
fn timestamp(value: &str) -> Result<f64> {
    let invalid = || {
        CoreError::new(
            "invalid_timestamp",
            "Expected a bounded ISO-8601 timestamp with timezone",
        )
    };
    if value.len() < 20 || value.len() > 40 || !value.is_ascii() {
        return Err(invalid());
    }
    let b = value.as_bytes();
    if b[4] != b'-'
        || b[7] != b'-'
        || !matches!(b[10], b'T' | b't' | b' ')
        || b[13] != b':'
        || b[16] != b':'
    {
        return Err(invalid());
    }
    let n = |start: usize, end: usize| -> Result<i64> {
        if !b[start..end].iter().all(u8::is_ascii_digit) {
            return Err(invalid());
        }
        value[start..end].parse().map_err(|_| invalid())
    };
    let (year, month, day, hour, minute, second) = (
        n(0, 4)?,
        n(5, 7)?,
        n(8, 10)?,
        n(11, 13)?,
        n(14, 16)?,
        n(17, 19)?,
    );
    if !(1..=9999).contains(&year)
        || !(1..=12).contains(&month)
        || hour > 23
        || minute > 59
        || second > 59
    {
        return Err(invalid());
    }
    let leap = year % 4 == 0 && (year % 100 != 0 || year % 400 == 0);
    let days = [
        31,
        if leap { 29 } else { 28 },
        31,
        30,
        31,
        30,
        31,
        31,
        30,
        31,
        30,
        31,
    ];
    if day < 1 || day > days[(month - 1) as usize] {
        return Err(invalid());
    }
    let mut end = 19;
    if b.get(end) == Some(&b'.') {
        end += 1;
        let start = end;
        while b.get(end).is_some_and(u8::is_ascii_digit) {
            end += 1;
        }
        if start == end || end - start > 9 {
            return Err(invalid());
        }
    }
    let fraction = if end > 19 {
        value[19..end].parse::<f64>().map_err(|_| invalid())?
    } else {
        0.
    };
    let offset = match &value[end..] {
        "Z" | "z" => 0,
        tail if tail.len() == 6
            && matches!(tail.as_bytes()[0], b'+' | b'-')
            && tail.as_bytes()[3] == b':' =>
        {
            let h: i64 = tail[1..3].parse().map_err(|_| invalid())?;
            let m: i64 = tail[4..6].parse().map_err(|_| invalid())?;
            if h > 23
                || m > 59
                || !tail.as_bytes()[1..3]
                    .iter()
                    .chain(&tail.as_bytes()[4..6])
                    .all(u8::is_ascii_digit)
            {
                return Err(invalid());
            }
            (h * 3600 + m * 60) * if tail.as_bytes()[0] == b'+' { 1 } else { -1 }
        }
        _ => return Err(invalid()),
    };
    let y = year - i64::from(month <= 2);
    let era = y.div_euclid(400);
    let yoe = y - era * 400;
    let mp = month + if month > 2 { -3 } else { 9 };
    let doy = (153 * mp + 2) / 5 + day - 1;
    let doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    let epoch_days = era * 146097 + doe - 719468;
    Ok((epoch_days * 86400 + hour * 3600 + minute * 60 + second - offset) as f64 + fraction)
}

fn now_seconds() -> Result<f64> {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs_f64())
        .map_err(|e| CoreError::new("clock_error", e.to_string()))
}

fn bounded_capture(value: &str, now: f64) -> Result<f64> {
    let at = timestamp(value)?;
    if now - at < -300. || now - at > 366. * 86400. {
        return Err(CoreError::new(
            "invalid_timestamp",
            "Capture is future-dated or outside the one-year transport horizon",
        ));
    }
    Ok(at)
}

fn safe_tree(value: &Value, depth: usize) -> Result<()> {
    if depth > 8 {
        return Err(CoreError::new(
            "input_bound",
            "Input exceeds its nesting bound",
        ));
    }
    match value {
        Value::Object(object) => {
            for (key, value) in object {
                if matches!(
                    key.to_ascii_lowercase().as_str(),
                    "password"
                        | "username"
                        | "token"
                        | "secret"
                        | "private_key"
                        | "security_string"
                        | "authorization"
                        | "credentials"
                        | "endpoint"
                        | "write"
                        | "writes"
                        | "write_parameters"
                        | "set_parameter"
                        | "apply_machine_change"
                        | "api_key"
                        | "access_token"
                        | "machine_write_enabled"
                        | "write_enabled"
                ) {
                    return Err(CoreError::new(
                        "forbidden_field",
                        "Credentials, endpoints and machine-write fields are unavailable",
                    ));
                }
                safe_tree(value, depth + 1)?;
            }
        }
        Value::Array(values) => {
            for value in values {
                safe_tree(value, depth + 1)?;
            }
        }
        Value::Number(number) if number.as_f64().is_none_or(|x| !x.is_finite()) => {
            return Err(CoreError::new(
                "invalid_number",
                "Numeric input must be finite",
            ));
        }
        _ => {}
    }
    Ok(())
}

#[derive(Clone, Debug, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct EdgePacket {
    pub schema: String,
    pub session_id: String,
    pub interface_id: String,
    pub interface_hash: String,
    pub captured_at: String,
    pub rows: Vec<Map<String, Value>>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct SignalMetadata {
    source_timestamp: Option<String>,
    server_timestamp: Option<String>,
    status_code: Option<u32>,
    quality: Option<String>,
    calibration_status: Option<String>,
}

pub fn validate_packet(
    raw: &[u8],
    session_id: &str,
    expected_interface_hash: &str,
) -> Result<EdgePacket> {
    text(session_id, "session_id", 200)?;
    sha(expected_interface_hash)?;
    let value = parse_json_strict(raw, MAX_PACKET_BYTES)?;
    safe_tree(&value, 0)?;
    let packet: EdgePacket = serde_json::from_value(value)
        .map_err(|e| CoreError::new("invalid_packet", e.to_string()))?;
    text(&packet.interface_id, "interface_id", 200)?;
    if packet.schema != PACKET_SCHEMA
        || packet.session_id != session_id
        || packet.interface_hash != expected_interface_hash
    {
        return Err(CoreError::new(
            "invalid_binding",
            "Packet schema/session/interface hash does not match the declared intake",
        ));
    }
    if packet.rows.is_empty() || packet.rows.len() > 1000 {
        return Err(CoreError::new(
            "input_bound",
            "Packet requires 1..1000 rows",
        ));
    }
    let now = now_seconds()?;
    let capture = bounded_capture(&packet.captured_at, now)?;
    for row in &packet.rows {
        if row.len() > 69 {
            return Err(CoreError::new(
                "input_bound",
                "Row exceeds 64 signals plus cycle fields",
            ));
        }
        for key in row.keys() {
            text(key, "Row key", 128)?;
        }
        if let Some(row_time) = row.get("captured_at") {
            let at = bounded_capture(
                row_time.as_str().ok_or_else(|| {
                    CoreError::new("invalid_timestamp", "Row captured_at must be text")
                })?,
                now,
            )?;
            if at - capture > 300. {
                return Err(CoreError::new(
                    "invalid_timestamp",
                    "Row capture exceeds packet bounds",
                ));
            }
        }
        if let Some(meta) = row.get("signal_metadata") {
            let object = meta.as_object().ok_or_else(|| {
                CoreError::new("invalid_packet", "signal_metadata must be a mapping")
            })?;
            if object.len() > 64 {
                return Err(CoreError::new(
                    "input_bound",
                    "Too many signal metadata entries",
                ));
            }
            for (key, entry) in object {
                text(key, "Signal key", 128)?;
                if ["quality", "calibration_status"]
                    .iter()
                    .any(|field| entry.get(*field).is_some_and(Value::is_null))
                {
                    return Err(CoreError::new(
                        "invalid_packet",
                        "Declared quality/calibration must be a supported string; omit unknown declarations",
                    ));
                }
                let m: SignalMetadata = serde_json::from_value(entry.clone())
                    .map_err(|e| CoreError::new("invalid_packet", e.to_string()))?;
                for time in [m.source_timestamp, m.server_timestamp]
                    .into_iter()
                    .flatten()
                {
                    timestamp(&time)?;
                }
                if m.quality
                    .as_deref()
                    .is_some_and(|q| !matches!(q, "good" | "bad" | "uncertain" | "unknown"))
                    || m.calibration_status.as_deref().is_some_and(|c| {
                        !matches!(c, "documented" | "unverified" | "not_applicable")
                    })
                {
                    return Err(CoreError::new(
                        "invalid_packet",
                        "Unsupported source quality/calibration",
                    ));
                }
                let _ = m.status_code;
            }
        }
    }
    Ok(packet)
}

#[derive(Clone, Debug, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct IdentityRecord {
    pub id: String,
    pub kind: String,
    pub created_at: String,
    pub payload: Value,
    pub parents: Vec<String>,
    pub previous_hash: String,
}

#[derive(Clone, Debug, Serialize)]
pub struct VerifiedRecord {
    #[serde(flatten)]
    pub identity: IdentityRecord,
    pub hash: String,
}

impl VerifiedRecord {
    fn kind(&self, expected: &str) -> Result<()> {
        if self.identity.kind != expected {
            return Err(CoreError::new(
                "invalid_binding",
                format!("Expected {expected}, received {}", self.identity.kind),
            ));
        }
        Ok(())
    }
    fn payload(&self) -> &Value {
        &self.identity.payload
    }
    fn id(&self) -> &str {
        &self.identity.id
    }
}

// Program completion describes execution of the requested calculations. Keep
// each retained domain outcome and its declared limits alongside that status;
// a verified replay is not a material, tooling or commercial release.
fn gate_decision(record: &VerifiedRecord) -> Option<Value> {
    if !matches!(
        record.identity.kind.as_str(),
        "procurement_gate_assessment"
            | "procurement_gate_review"
            | "mix_screen_assessment"
            | "tooling_fit_assessment"
            | "tooling_inspection_assessment"
            | "tooling_review_package"
            | "retrofit_plan_assessment"
            | "auxiliary_health_assessment"
            | "signal_drift_assessment"
            | "retrofit_exception_report"
            | "retrofit_review_packet"
            | "measurement_conformance"
            | "molecular_screening_result"
            | "discovery_review"
            | "temporal_measurement_analysis"
            | "state_estimation_analysis"
            | "sensor_observability_analysis"
            | "measurement_dynamics_verification"
            | "material_design_optimization"
            | "material_design_verification"
            | "material_pilot_compilation"
            | "continuum_study_result"
            | "continuum_study_verification"
            | "mould_assembly_result"
            | "tooling_cam_result"
            | "tooling_completion_verification"
            | "commercial_journal_entry"
            | "commercial_trial_balance"
            | "commercial_invoice"
            | "internal_stock_reservation"
            | "internal_stock_release"
            | "internal_stock_assessment"
            | "commercial_operation_verification"
            | "external_exchange_receipt"
            | "external_exchange_verification"
            | "compound_evidence_audit"
            | "compound_model_fit"
            | "compound_property_prediction"
            | "compound_model_verification"
            | "compound_confirmation_plan"
            | "compound_confirmation_assessment"
            | "compound_confirmation_verification"
    ) {
        return None;
    }
    let payload = record.payload();
    let mut decision = json!({"record_id":record.id(),"kind":record.identity.kind,
        "status":payload.get("status"),"procurement_authorized":payload.get("procurement_authorized"),
        "ready_for_toll_review":payload.get("ready_for_toll_review"),
        "reference_screen_passed":payload.get("reference_screen_passed"),
        "engineering_status":payload.get("engineering_status"),
        "tool_cutting_authorized":payload.get("tool_cutting_authorized")});
    for field in [
        "controller_runtime_bound",
        "motion_authorized",
        "primary_controller_replacement_authorized",
        "external_message_sent",
        "context_complete",
        "scope_applicability_established",
        "physical_qualification_established",
        "production_authorized",
        "research_only",
        "physical_execution_authorized",
        "qualification",
        "machine_write_enabled",
        "source_authenticity_established",
        "physical_authenticity_established",
        "laboratory_capability_established",
        "computational_only",
        "industrial_moulding_solver",
        "engineering_release_established",
        "production_ready",
        "external_balance_authenticated",
        "external_action_performed",
        "payment_requested",
        "payment_executed",
        "message_sent",
        "order_placed",
        "shipment_booked",
        "external_inventory_reserved",
        "external_general_ledger_posted",
        "invoice_issued",
        "provider_authenticated",
        "physical_observation_created",
        "balanced",
        "scope",
        "model_scope",
        "numerical_scope",
        "verification_scope",
        "interpretation",
        "profile",
        "reference_state",
        "method_revision",
        "frame_id",
        "as_of",
        "missing_inputs",
        "engineering_gaps",
        "actual_compound_validation_established",
        "reported_prediction_validation_passed",
        "all_numerical_criteria_met",
        "all_retrospective_criteria_passed",
        "evidence_status",
        "evidence_classification",
        "validation_scope",
        "independence_unit",
        "gaps",
    ] {
        if let Some(value) = payload.get(field) {
            // Retain false and null exactly. An absent declaration must never
            // become a positive release or be converted into a false fact.
            decision[field] = value.clone();
        }
    }
    if let Some(targets) = payload.get("target_results").and_then(Value::as_object) {
        if record.identity.kind.starts_with("compound_") {
            let criteria: serde_json::Map<String, Value> = targets
                .iter()
                .map(|(key, value)| {
                    (
                        key.clone(),
                        value.get("criteria_passed").cloned().unwrap_or(Value::Null),
                    )
                })
                .collect();
            decision["target_criteria_passed"] = Value::Object(criteria);
        }
    }
    if record.identity.kind == "measurement_conformance" {
        // Preserve the earlier explicit-null contract for legacy records.
        for field in [
            "context_complete",
            "physical_qualification_established",
            "production_authorized",
        ] {
            decision[field] = json!(payload.get(field));
        }
    }
    Some(decision)
}

#[derive(Clone)]
pub struct CoreClient {
    base: Url,
    client: Client,
    records: Arc<Mutex<HashMap<String, VerifiedRecord>>>,
    deadline: Option<Instant>,
}

impl CoreClient {
    pub fn new(endpoint: &str) -> Result<Self> {
        Self::with_bearer(endpoint, None)
    }

    pub fn from_environment(endpoint: &str) -> Result<Self> {
        let token = crate::credentials::environment_token()
            .map_err(|message| CoreError::new("credential_configuration", message))?;
        Self::with_bearer(endpoint, token.as_deref())
    }

    pub fn with_bearer(endpoint: &str, token: Option<&str>) -> Result<Self> {
        let headers = crate::credentials::headers(token)
            .map_err(|message| CoreError::new("credential_configuration", message))?;
        let base =
            Url::parse(endpoint).map_err(|e| CoreError::new("invalid_endpoint", e.to_string()))?;
        if !matches!(base.scheme(), "http" | "https")
            || base.path() != "/"
            || !base.username().is_empty()
            || base.password().is_some()
            || base.query().is_some()
            || base.fragment().is_some()
        {
            return Err(CoreError::new(
                "invalid_endpoint",
                "Endpoint must be a credential-free loopback HTTP(S) origin",
            ));
        }
        let localhost = base.host_str().is_some_and(|host| {
            host == "localhost"
                || host
                    .trim_start_matches('[')
                    .trim_end_matches(']')
                    .parse::<IpAddr>()
                    .is_ok_and(|ip| ip.is_loopback())
        });
        if !localhost {
            return Err(CoreError::new(
                "invalid_endpoint",
                "Unauthenticated core endpoints are restricted to loopback",
            ));
        }
        let mut builder = Client::builder()
            .default_headers(headers)
            .no_proxy()
            .redirect(reqwest::redirect::Policy::none())
            .connect_timeout(Duration::from_secs(3))
            .timeout(Duration::from_secs(15));
        if base.host_str() == Some("localhost") {
            builder = builder.resolve(
                "localhost",
                SocketAddr::new(
                    IpAddr::V4(Ipv4Addr::LOCALHOST),
                    base.port_or_known_default().unwrap_or(80),
                ),
            );
        }
        let client = builder
            .build()
            .map_err(|e| CoreError::new("http_initialization", e.to_string()))?;
        Ok(Self {
            base,
            client,
            records: Arc::new(Mutex::new(HashMap::new())),
            deadline: None,
        })
    }

    fn remaining(&self) -> Result<Duration> {
        match self.deadline {
            Some(deadline) => deadline
                .checked_duration_since(Instant::now())
                .filter(|d| !d.is_zero())
                .map(|d| d.min(Duration::from_secs(15)))
                .ok_or_else(|| {
                    CoreError::new(
                        "timeout",
                        "Bounded orchestration deadline exceeded; retained work is not cancelled",
                    )
                }),
            None => Ok(Duration::from_secs(15)),
        }
    }

    fn url(&self, parts: &[&str]) -> Result<Url> {
        let mut url = self.base.clone();
        let mut segments = url
            .path_segments_mut()
            .map_err(|_| CoreError::new("invalid_endpoint", "Invalid API origin"))?;
        segments.clear();
        for part in parts {
            segments.push(part);
        }
        drop(segments);
        Ok(url)
    }

    fn send(
        &self,
        method: Method,
        parts: &[&str],
        input: Option<&Value>,
        query: &[(&str, String)],
    ) -> Result<Response> {
        let mut request = self
            .client
            .request(method, self.url(parts)?)
            .timeout(self.remaining()?)
            .query(query);
        if let Some(input) = input {
            request = request.json(input);
        }
        request
            .send()
            .map_err(|e| CoreError::new("http_failed", e.to_string()))
    }

    fn response(
        response: Response,
        maximum: usize,
    ) -> Result<(Vec<u8>, reqwest::header::HeaderMap)> {
        let status = response.status();
        let headers = response.headers().clone();
        let bytes = read_bounded(response, maximum)?;
        if !status.is_success() {
            let details = parse_json_strict(&bytes, maximum)
                .unwrap_or_else(|_| json!({"body":String::from_utf8_lossy(&bytes)}));
            let message = details
                .get("error")
                .and_then(Value::as_str)
                .unwrap_or("Gateway rejected the request")
                .to_owned();
            return Err(CoreError {
                code: "gateway_rejected".into(),
                message,
                http_status: Some(status.as_u16()),
                details: Some(details),
            });
        }
        Ok((bytes, headers))
    }

    fn json(
        &self,
        method: Method,
        parts: &[&str],
        input: Option<&Value>,
        query: &[(&str, String)],
    ) -> Result<Value> {
        let (bytes, _) =
            Self::response(self.send(method, parts, input, query)?, MAX_RESPONSE_BYTES)?;
        parse_json_strict(&bytes, MAX_RESPONSE_BYTES)
    }

    fn operation(&self, name: &str, input: &Value) -> Result<Value> {
        // All callers supply names compiled into this module, never user input.
        self.json(Method::POST, &["api", "operations", name], Some(input), &[])
    }

    pub fn verified_record(&self, id: &str) -> Result<VerifiedRecord> {
        text(id, "record ID", 200)?;
        if let Some(record) = self
            .records
            .lock()
            .map_err(|_| CoreError::new("cache_error", "Record verification cache poisoned"))?
            .get(id)
            .cloned()
        {
            return Ok(record);
        }
        let (bytes, headers) = Self::response(
            self.send(Method::GET, &["api", "records", id, "canonical"], None, &[])?,
            MAX_RESPONSE_BYTES,
        )?;
        let hash = headers
            .get("X-Record-SHA256")
            .and_then(|v| v.to_str().ok())
            .ok_or_else(|| {
                CoreError::new(
                    "unverified_record",
                    "Canonical record response has no digest header",
                )
            })?;
        sha(hash)?;
        if sha256(&bytes) != hash {
            return Err(CoreError::new(
                "digest_mismatch",
                "Canonical record bytes do not match their recorded SHA-256",
            ));
        }
        let value = parse_json_strict(&bytes, MAX_RESPONSE_BYTES)?;
        let identity: IdentityRecord = serde_json::from_value(value)
            .map_err(|e| CoreError::new("invalid_record", e.to_string()))?;
        if identity.id != id || !identity.payload.is_object() {
            return Err(CoreError::new(
                "invalid_binding",
                "Canonical record identity/payload does not match the request",
            ));
        }
        text(&identity.kind, "record kind", 100)?;
        timestamp(&identity.created_at)?;
        sha(&identity.previous_hash)?;
        string_array(&json!(identity.parents), "record parents", MAX_RECORDS)?;
        let record = VerifiedRecord {
            identity,
            hash: hash.into(),
        };
        let mut cache = self
            .records
            .lock()
            .map_err(|_| CoreError::new("cache_error", "Record verification cache poisoned"))?;
        if cache.len() >= MAX_RECORDS {
            return Err(CoreError::new(
                "input_bound",
                "Verified-record budget exceeded",
            ));
        }
        cache.insert(id.into(), record.clone());
        Ok(record)
    }

    fn response_record(&self, response: &Value, kind: &str) -> Result<VerifiedRecord> {
        let returned = response.get("record").unwrap_or(response);
        let record = self.verified_record(string(returned, "id")?)?;
        record.kind(kind)?;
        if returned.get("hash").and_then(Value::as_str) != Some(record.hash.as_str())
            || returned.get("payload") != Some(record.payload())
        {
            return Err(CoreError::new(
                "unverified_record",
                "Operation record differs from the verified ledger identity",
            ));
        }
        Ok(record)
    }

    pub fn verified_artifact(&self, id: &str) -> Result<Vec<u8>> {
        let record = self.verified_record(id)?;
        record.kind("evidence_artifact")?;
        let expected = string(record.payload(), "sha256")?;
        sha(expected)?;
        let size = record
            .payload()
            .get("size_bytes")
            .and_then(Value::as_u64)
            .filter(|size| *size <= MAX_RESPONSE_BYTES as u64)
            .ok_or_else(|| {
                CoreError::new(
                    "input_bound",
                    "Artifact exceeds the Rust verification byte bound",
                )
            })?;
        let (bytes, headers) = Self::response(
            self.send(Method::GET, &["api", "artifacts", id, "content"], None, &[])?,
            size as usize,
        )?;
        if bytes.len() as u64 != size
            || sha256(&bytes) != expected
            || headers
                .get("X-Content-SHA256")
                .and_then(|v| v.to_str().ok())
                != Some(expected)
        {
            return Err(CoreError::new(
                "digest_mismatch",
                "Artifact content, size or content digest differs from its verified record",
            ));
        }
        Ok(bytes)
    }

    fn require_research(&self, roots: &[&str]) -> Result<()> {
        let mut pending: Vec<String> = roots.iter().map(|x| (*x).into()).collect();
        let mut visited = HashSet::new();
        while let Some(id) = pending.pop() {
            if !visited.insert(id.clone()) {
                continue;
            }
            if visited.len() > MAX_RECORDS {
                return Err(CoreError::new(
                    "input_bound",
                    "Rights ancestry exceeds its record budget",
                ));
            }
            let record = self.verified_record(&id)?;
            if let Some(uses) = record.payload().get("permitted_uses") {
                let uses = string_array(uses, "permitted uses", 100)?;
                if !uses.iter().any(|x| x == "research") {
                    return Err(CoreError::new(
                        "rights_denied",
                        format!("Evidence {id} does not permit research"),
                    ));
                }
            }
            pending.extend(record.identity.parents);
        }
        Ok(())
    }

    fn validate_configured_rows(
        &self,
        packet: &EdgePacket,
        session: &VerifiedRecord,
        interface: &VerifiedRecord,
    ) -> Result<()> {
        let config = interface.payload();
        if string(config, "mode")? != "read_only"
            || config.get("writes_enabled") != Some(&Value::Bool(false))
            || !matches!(
                string(config, "protocol")?,
                "opcua" | "euromap63_file" | "modbus_tcp"
            )
        {
            return Err(CoreError::new(
                "invalid_binding",
                "Only existing read-only OPC UA, Modbus TCP or file-export capabilities accept packets",
            ));
        }
        if config.get("nature") != session.payload().get("nature") {
            return Err(CoreError::new(
                "invalid_binding",
                "Session/interface nature differs",
            ));
        }
        let mappings = config
            .get("source_mappings")
            .and_then(Value::as_object)
            .filter(|m| !m.is_empty() && m.len() <= 64)
            .ok_or_else(|| {
                CoreError::new(
                    "invalid_structure",
                    "Interface requires 1..64 source mappings",
                )
            })?;
        let fields = config
            .get("cycle_fields")
            .and_then(Value::as_object)
            .ok_or_else(|| CoreError::new("invalid_structure", "Interface lacks cycle fields"))?;
        let cycle_key = string(&Value::Object(fields.clone()), "cycle_number")?.to_owned();
        let start_key = string(&Value::Object(fields.clone()), "started_at")?.to_owned();
        let status_key = string(&Value::Object(fields.clone()), "status")?.to_owned();
        let allowed: HashSet<&str> = fields
            .values()
            .map(|v| {
                v.as_str()
                    .ok_or_else(|| CoreError::new("invalid_structure", "Cycle fields must be text"))
            })
            .collect::<Result<_>>()?;
        if allowed.contains("captured_at")
            || allowed.contains("signal_metadata")
            || mappings.contains_key("captured_at")
            || mappings.contains_key("signal_metadata")
        {
            return Err(CoreError::new(
                "invalid_structure",
                "Interface collides with reserved packet metadata",
            ));
        }
        let session_start = timestamp(string(session.payload(), "started_at")?)?;
        let capture = timestamp(&packet.captured_at)?;
        if capture < session_start - 300. {
            return Err(CoreError::new(
                "invalid_timestamp",
                "Capture predates the exact acquisition session",
            ));
        }
        let mut cycle_numbers = HashSet::new();
        for row in &packet.rows {
            for key in row.keys() {
                if !allowed.contains(key.as_str())
                    && !mappings.contains_key(key)
                    && !matches!(key.as_str(), "captured_at" | "signal_metadata")
                {
                    return Err(CoreError::new(
                        "invalid_packet",
                        "Packet row contains an unconfigured field",
                    ));
                }
            }
            let number = row
                .get(&cycle_key)
                .and_then(Value::as_u64)
                .filter(|n| *n >= 1 && *n <= 1_000_000_000)
                .ok_or_else(|| {
                    CoreError::new(
                        "invalid_packet",
                        "Cycle number must be a bounded positive integer",
                    )
                })?;
            if !cycle_numbers.insert(number) {
                return Err(CoreError::new(
                    "invalid_packet",
                    "Duplicate cycle numbers within a packet",
                ));
            }
            let started = row
                .get(&start_key)
                .and_then(Value::as_str)
                .ok_or_else(|| CoreError::new("invalid_packet", "Cycle requires started_at"))?;
            let began = bounded_capture(started, now_seconds()?)?;
            let row_capture = row
                .get("captured_at")
                .and_then(Value::as_str)
                .map(timestamp)
                .transpose()?
                .unwrap_or(capture);
            if began < session_start - 300. || began > row_capture + 300. {
                return Err(CoreError::new(
                    "invalid_timestamp",
                    "Cycle time differs from its captured acquisition session",
                ));
            }
            if !matches!(
                row.get(&status_key).and_then(Value::as_str),
                Some("completed" | "rejected" | "interrupted")
            ) {
                return Err(CoreError::new("invalid_packet", "Unsupported cycle status"));
            }
            for key in mappings.keys() {
                if row
                    .get(key)
                    .is_some_and(|value| !value.is_null() && !value.is_number())
                {
                    return Err(CoreError::new(
                        "invalid_packet",
                        "Normalized signal values must be finite numbers or null",
                    ));
                }
            }
            if let Some(meta) = row.get("signal_metadata").and_then(Value::as_object) {
                if meta.keys().any(|key| !mappings.contains_key(key)) {
                    return Err(CoreError::new(
                        "invalid_packet",
                        "Metadata names an unconfigured signal",
                    ));
                }
            }
        }
        Ok(())
    }

    pub fn ingest_edge(
        &self,
        raw: &[u8],
        message_id: &str,
        session_id: &str,
        expected_interface_hash: &str,
    ) -> Result<Value> {
        text(message_id, "message_id", 128)?;
        let packet = validate_packet(raw, session_id, expected_interface_hash)?;
        let session = self.verified_record(session_id)?;
        session.kind("acquisition_session")?;
        let interface = self.verified_record(string(session.payload(), "interface_id")?)?;
        interface.kind("interface_capability")?;
        if packet.interface_id != interface.id() || interface.hash != expected_interface_hash {
            return Err(CoreError::new(
                "invalid_binding",
                "Packet does not match the exact retained session/interface revision",
            ));
        }
        self.require_research(&[session.id(), interface.id()])?;
        self.validate_configured_rows(&packet, &session, &interface)?;
        let nature = string(session.payload(), "nature")?;
        if !matches!(nature, "physical" | "synthetic" | "reported") {
            return Err(CoreError::new(
                "invalid_binding",
                "Unsupported acquisition nature",
            ));
        }
        let upload = json!({"filename":"rust-edge-original-packet.json","media_type":"application/json","content_base64":STANDARD.encode(raw),
            "parents":[session.id(),interface.id()],"metadata":{"nature":nature,"capture_channel":"transformation","permitted_uses":["research"],"acquired_at":packet.captured_at}});
        let artifact = self.response_record(
            &self.json(Method::POST, &["api", "artifacts"], Some(&upload), &[])?,
            "evidence_artifact",
        )?;
        if self.verified_artifact(artifact.id())? != raw {
            return Err(CoreError::new(
                "digest_mismatch",
                "Uploaded source bytes changed",
            ));
        }
        let retained=self.operation("retain_edge_packet",&json!({"session_id":session_id,"artifact_id":artifact.id(),"message_id":message_id,"expected_interface_hash":expected_interface_hash,"purpose":"research"}))?;
        let retained_record = self.response_record(&retained, "edge_packet")?;
        if string(retained_record.payload(), "packet_sha256")? != sha256(raw)
            || string(retained_record.payload(), "message_id")? != message_id
            || string(retained_record.payload(), "session_id")? != session_id
            || string(retained_record.payload(), "interface_hash")? != expected_interface_hash
        {
            return Err(CoreError::new(
                "invalid_binding",
                "Retained edge packet does not match the submitted bytes and acquisition binding",
            ));
        }
        for field in [
            "source_artifact_id",
            "normalized_artifact_id",
            "quality_artifact_id",
        ] {
            self.verified_artifact(string(retained_record.payload(), field)?)?;
        }
        let replayed = self.operation(
            "replay_edge_packet",
            &json!({"packet_id":retained_record.id(),"purpose":"research"}),
        )?;
        let ack = self.response_record(&replayed, "edge_packet_ack")?;
        if string(ack.payload(), "packet_id")? != retained_record.id()
            || string(ack.payload(), "message_id")? != message_id
            || string(ack.payload(), "packet_sha256")? != sha256(raw)
            || string(ack.payload(), "status")? != "acknowledged"
            || ack.payload().get("writes_enabled") != Some(&Value::Bool(false))
        {
            return Err(CoreError::new(
                "invalid_binding",
                "Central acknowledgement does not match the retained packet",
            ));
        }
        let ids = string_array(
            ack.payload().get("cycle_ids").ok_or_else(|| {
                CoreError::new("invalid_structure", "Acknowledgement lacks cycle IDs")
            })?,
            "cycle IDs",
            1000,
        )?;
        let mut cycles = Vec::new();
        for id in ids {
            let cycle = self.verified_record(&id)?;
            cycle.kind("cycle")?;
            cycles.push(cycle);
        }
        self.verified_record(string(ack.payload(), "gateway_import_id")?)?
            .kind("gateway_import")?;
        self.verified_artifact(string(ack.payload(), "replayed_artifact_id")?)?;
        Ok(
            json!({"status":"acknowledged","computational_success":true,"packet":retained_record,"acknowledgement":ack,"cycles":cycles,
            "idempotent":replayed.get("idempotent")==Some(&Value::Bool(true)),"packet_retention_idempotent":retained.get("idempotent")==Some(&Value::Bool(true)),
            "byte_verification":"record SHA-256 and retained artifact bytes verified against recorded ledger digests",
            "authoritative_persistence":"existing POLYFORGE API and ledger","machine_write_enabled":false,"physical_authenticity_established":false} ),
        )
    }

    pub fn assess_gate(&self, input: &Value) -> Result<Value> {
        #[derive(Deserialize)]
        #[serde(deny_unknown_fields)]
        struct GateInput {
            policy_id: String,
            feature_table_id: String,
            machine_fit_id: Option<String>,
            validation_id: Option<String>,
            quote_id: Option<String>,
            external_assessment_id: Option<String>,
            mix_assessment_id: Option<String>,
            as_of: String,
            purpose: Option<String>,
        }
        safe_tree(input, 0)?;
        let gate: GateInput = serde_json::from_value(input.clone())
            .map_err(|e| CoreError::new("invalid_input", e.to_string()))?;
        timestamp(&gate.as_of)?;
        if gate.purpose.as_deref().is_some_and(|p| p != "research") {
            return Err(CoreError::new(
                "rights_denied",
                "Development gates support research purpose only",
            ));
        }
        for (id, kind) in [
            (Some(gate.policy_id), "procurement_gate_policy"),
            (Some(gate.feature_table_id), "material_feature_table"),
            (gate.machine_fit_id, "candidate_machine_fit"),
            (gate.validation_id, "development_model_validation"),
            (gate.quote_id, "external_service_quote"),
            (gate.external_assessment_id, "external_service_assessment"),
            (gate.mix_assessment_id, "mix_screen_assessment"),
        ] {
            if let Some(id) = id {
                text(&id, "gate input ID", 200)?;
                self.verified_record(&id)?.kind(kind)?;
            }
        }
        let assessment = self.response_record(
            &self.operation("assess_procurement_gate", input)?,
            "procurement_gate_assessment",
        )?;
        let status = string(assessment.payload(), "status")?;
        let ready = status == "ready_for_toll_review";
        if !matches!(status, "ready_for_toll_review" | "hold_for_evidence")
            || assessment.payload().get("ready_for_toll_review") != Some(&Value::Bool(ready))
            || assessment.payload().get("procurement_authorized") != Some(&Value::Bool(false))
            || assessment.payload().get("machine_write_enabled") != Some(&Value::Bool(false))
        {
            return Err(CoreError::new(
                "invalid_structure",
                "Gate response lacks consistent decision and authority limits",
            ));
        }
        Ok(
            json!({"status":if ready {"ready_for_review"}else{"held"},"computational_success":true,"gate_status":status,"ready_for_toll_review":ready,
            "assessment":assessment,"procurement_authorized":false,"machine_write_enabled":false,"physical_qualification_established":false}),
        )
    }

    fn workflow_by_key(&self, key: &str) -> Result<Option<Value>> {
        let response = self.json(Method::GET, &["api", "workflows"], None, &[])?;
        let runs = response
            .get("runs")
            .and_then(Value::as_array)
            .ok_or_else(|| CoreError::new("invalid_structure", "Workflow list lacks runs"))?;
        if runs.len() > MAX_RECORDS {
            return Err(CoreError::new(
                "input_bound",
                "Workflow-list count bound exceeded",
            ));
        }
        let mut found = runs
            .iter()
            .filter(|r| r.get("request_key").and_then(Value::as_str) == Some(key));
        let result = found.next().cloned();
        if found.next().is_some() {
            return Err(CoreError::new(
                "invalid_structure",
                "Ambiguous workflow request key",
            ));
        }
        Ok(result)
    }

    fn compilation_for_plan(&self, program_id: &str, plan_id: &str) -> Result<VerifiedRecord> {
        let plan = self.verified_record(plan_id)?;
        plan.kind("workflow_plan")?;
        if !plan.identity.parents.iter().any(|p| p == program_id) {
            return Err(CoreError::new(
                "request_key_conflict",
                "Request key belongs to a different program",
            ));
        }
        let mut after = 0_u64;
        let mut count = 0;
        loop {
            let page = self.json(
                Method::GET,
                &["api", "records"],
                None,
                &[
                    ("kind", "program_compilation".into()),
                    ("after", after.to_string()),
                    ("limit", "200".into()),
                ],
            )?;
            let records = page
                .get("records")
                .and_then(Value::as_array)
                .ok_or_else(|| CoreError::new("invalid_structure", "Record page lacks records"))?;
            count += records.len();
            if count > MAX_RECORDS {
                return Err(CoreError::new(
                    "input_bound",
                    "Compilation lookup exceeds its record budget",
                ));
            }
            for row in records {
                if row.pointer("/payload/program_id").and_then(Value::as_str) == Some(program_id)
                    && row
                        .pointer("/payload/workflow_plan_id")
                        .and_then(Value::as_str)
                        == Some(plan_id)
                {
                    let record = self.verified_record(string(row, "id")?)?;
                    record.kind("program_compilation")?;
                    if string(record.payload(), "program_id")? != program_id
                        || string(record.payload(), "workflow_plan_id")? != plan_id
                        || string(record.payload(), "status")? != "ready"
                    {
                        return Err(CoreError::new(
                            "invalid_binding",
                            "Compilation lookup differs from verified record",
                        ));
                    }
                    return Ok(record);
                }
            }
            if page.get("has_more") == Some(&Value::Bool(false)) {
                break;
            }
            let cursor = page
                .get("cursor")
                .and_then(Value::as_u64)
                .filter(|c| *c > after)
                .ok_or_else(|| CoreError::new("invalid_structure", "Nonadvancing record cursor"))?;
            after = cursor;
        }
        Err(CoreError::new(
            "invalid_binding",
            "No verified program compilation exists for the retained workflow plan",
        ))
    }

    fn verify_workflow(
        &self,
        projection: &Value,
        plan_id: &str,
    ) -> Result<(VerifiedRecord, VerifiedRecord)> {
        let root = self.verified_record(string(projection, "id")?)?;
        root.kind("workflow_run")?;
        if string(root.payload(), "plan_id")? != plan_id {
            return Err(CoreError::new(
                "invalid_binding",
                "Workflow root uses a different plan",
            ));
        }
        let event = self.verified_record(string(projection, "latest_event_id")?)?;
        event.kind("workflow_event")?;
        if string(event.payload(), "run_id")? != root.id()
            || event.payload().get("status") != projection.get("status")
            || event.payload().get("nodes") != projection.get("nodes")
            || !event.identity.parents.iter().any(|p| p == root.id())
        {
            return Err(CoreError::new(
                "unverified_record",
                "Workflow projection differs from its verified latest event",
            ));
        }
        Ok((root, event))
    }

    fn artifact_receipts(&self, records: &[VerifiedRecord]) -> Result<Vec<Value>> {
        fn collect(value: &Value, ids: &mut HashSet<String>, depth: usize) -> Result<()> {
            if depth > 32 {
                return Err(CoreError::new(
                    "input_bound",
                    "Artifact references exceed nesting bound",
                ));
            }
            match value {
                Value::Object(object) => {
                    for (key, value) in object {
                        if key == "artifact_id" || key.ends_with("_artifact_id") {
                            if let Some(id) = value.as_str() {
                                text(id, "artifact ID", 200)?;
                                ids.insert(id.into());
                            }
                        } else if key == "artifact_ids" || key.ends_with("_artifact_ids") {
                            if let Some(values) = value.as_array() {
                                for id in values {
                                    if let Some(id) = id.as_str() {
                                        text(id, "artifact ID", 200)?;
                                        ids.insert(id.into());
                                    }
                                }
                            }
                        }
                        collect(value, ids, depth + 1)?;
                    }
                }
                Value::Array(values) => {
                    for value in values {
                        collect(value, ids, depth + 1)?;
                    }
                }
                _ => {}
            }
            Ok(())
        }
        let mut ids = HashSet::new();
        for record in records {
            if record.identity.kind == "evidence_artifact" {
                ids.insert(record.id().to_owned());
            }
            collect(record.payload(), &mut ids, 0)?;
        }
        if ids.len() > MAX_VERIFIED_ARTIFACTS {
            return Err(CoreError::new(
                "input_bound",
                "Artifact verification count bound exceeded",
            ));
        }
        let mut ids: Vec<_> = ids.into_iter().collect();
        ids.sort();
        let mut receipts = Vec::new();
        let mut total = 0;
        for id in ids {
            let bytes = self.verified_artifact(&id)?;
            total += bytes.len();
            if total > 64 * 1024 * 1024 {
                return Err(CoreError::new(
                    "input_bound",
                    "Aggregate artifact verification exceeds 64 MiB",
                ));
            }
            receipts.push(json!({"artifact_id":id,"sha256":sha256(&bytes),"size_bytes":bytes.len(),"verified":true}));
        }
        Ok(receipts)
    }

    fn finished_program(
        &self,
        program: &VerifiedRecord,
        compilation: &VerifiedRecord,
        projection: &Value,
    ) -> Result<Value> {
        let plan_id = string(compilation.payload(), "workflow_plan_id")?;
        let plan = self.verified_record(plan_id)?;
        plan.kind("workflow_plan")?;
        let (root, event) = self.verify_workflow(projection, plan_id)?;
        let nodes = event
            .payload()
            .get("nodes")
            .and_then(Value::as_object)
            .ok_or_else(|| CoreError::new("invalid_structure", "Workflow event lacks nodes"))?;
        let planned = plan
            .payload()
            .get("nodes")
            .and_then(Value::as_array)
            .filter(|n| !n.is_empty() && n.len() <= 32)
            .ok_or_else(|| {
                CoreError::new("invalid_structure", "Workflow plan lacks bounded nodes")
            })?;
        let expected: HashSet<_> = planned
            .iter()
            .map(|n| string(n, "id"))
            .collect::<Result<_>>()?;
        if expected.len() != planned.len()
            || nodes.keys().any(|key| !expected.contains(key.as_str()))
            || nodes.len() != expected.len()
        {
            return Err(CoreError::new(
                "invalid_structure",
                "Workflow event does not account for every planned node",
            ));
        }
        let mut results = HashMap::new();
        let mut verified = Vec::new();
        for (node, state) in nodes {
            if let Some(job_id) = state.get("job_id").and_then(Value::as_str) {
                let job = self.verified_record(job_id)?;
                job.kind("job")?;
                verified.push(job);
            }
            if let Some(result_id) = state.get("result_record_id").and_then(Value::as_str) {
                let record = self.verified_record(result_id)?;
                results.insert(node.clone(), record.clone());
                verified.push(record);
            } else if state.get("status").and_then(Value::as_str) == Some("succeeded") {
                return Err(CoreError::new(
                    "unverified_record",
                    "Succeeded node lacks a retained result",
                ));
            }
        }
        let stages = compilation
            .payload()
            .get("stages")
            .and_then(Value::as_array)
            .filter(|s| !s.is_empty() && s.len() <= 16)
            .ok_or_else(|| {
                CoreError::new(
                    "invalid_structure",
                    "Compilation lacks bounded stage definitions",
                )
            })?;
        let mut outcomes = Vec::new();
        let mut complete = true;
        for stage in stages {
            let output = results.get(string(stage, "output_node_id")?);
            let check = results.get(string(stage, "completion_node_id")?);
            let passed = if let (Some(output), Some(check)) = (output, check) {
                check.kind("program_result_check")?;
                if string(check.payload(), "program_id")? != program.id()
                    || string(check.payload(), "record_id")? != output.id()
                {
                    return Err(CoreError::new(
                        "invalid_binding",
                        "Stage check is not bound to its exact program output",
                    ));
                }
                check.payload().get("status").and_then(Value::as_str) == Some("passed")
            } else {
                false
            };
            complete &= passed;
            outcomes.push(json!({"stage_id":string(stage,"id")?,"name":stage.get("name"),"computational_check_passed":passed,"output":output,"check":check}));
        }
        let status = string(event.payload(), "status")?;
        let computational_success = status == "succeeded"
            && complete
            && nodes
                .values()
                .all(|n| n.get("status").and_then(Value::as_str) == Some("succeeded"));
        let gate_decisions: Vec<_> = results.values().filter_map(gate_decision).collect();
        let artifacts = self.artifact_receipts(&verified)?;
        let result = json!({"status":status,"computational_success":computational_success,"program":program,"compilation":compilation,"workflow":root,"latest_event":event,"stage_outcomes":outcomes,"gate_decisions":gate_decisions,"verified_artifacts":artifacts,
            "authoritative_persistence":"existing POLYFORGE API, workflow queue and ledger","machine_write_enabled":false,"physical_qualification_established":false});
        if !computational_success {
            return Err(CoreError::new(
                "program_not_succeeded",
                "Workflow failed, stopped or lacks complete verified stage checks",
            )
            .with_details(result));
        }
        Ok(result)
    }

    pub fn run_program(
        &self,
        program_id: &str,
        request_key: Option<&str>,
        timeout_s: u64,
    ) -> Result<Value> {
        text(program_id, "program_id", 200)?;
        if !(1..=600).contains(&timeout_s) {
            return Err(CoreError::new(
                "input_bound",
                "timeout_s must be 1..600 seconds",
            ));
        }
        if let Some(key) = request_key {
            text(key, "request_key", 128)?;
        }
        let mut client = self.clone();
        client.deadline = Some(Instant::now() + Duration::from_secs(timeout_s));
        let program = client.verified_record(program_id)?;
        program.kind("computational_program")?;
        let existing = request_key
            .map(|key| client.workflow_by_key(key))
            .transpose()?
            .flatten();
        let (compilation, mut run) = if let Some(run) = existing {
            let root = client.verified_record(string(&run, "id")?)?;
            root.kind("workflow_run")?;
            if root.payload().get("request_key").and_then(Value::as_str) != request_key {
                return Err(CoreError::new(
                    "invalid_binding",
                    "Workflow request-key projection differs from ledger",
                ));
            }
            let compilation =
                client.compilation_for_plan(program_id, string(root.payload(), "plan_id")?)?;
            (compilation, run)
        } else {
            let response = client.operation(
                "compile_computational_program",
                &json!({"program_id":program_id}),
            )?;
            let compilation = client.response_record(&response, "program_compilation")?;
            if string(compilation.payload(), "program_id")? != program_id {
                return Err(CoreError::new(
                    "invalid_binding",
                    "Compiled program identity differs",
                ));
            }
            if string(compilation.payload(), "status")? != "ready" {
                return Err(
                    CoreError::new("program_blocked", "Program compilation is blocked")
                        .with_details(json!({"compilation":compilation})),
                );
            }
            let plan_id = string(compilation.payload(), "workflow_plan_id")?;
            let plan = client.verified_record(plan_id)?;
            plan.kind("workflow_plan")?;
            if !plan.identity.parents.iter().any(|p| p == program_id) {
                return Err(CoreError::new(
                    "invalid_binding",
                    "Compiled workflow is not bound to the program",
                ));
            }
            let submit = client.json(
                Method::POST,
                &["api", "workflows"],
                Some(&json!({"plan_id":plan_id,"request_key":request_key})),
                &[],
            );
            match submit {
                Ok(run) => (compilation, run),
                Err(error) => {
                    // A concurrent or lost-ack retry may have committed the key
                    // against another compilation of the same immutable source.
                    if let Some(run) = request_key
                        .map(|key| client.workflow_by_key(key))
                        .transpose()?
                        .flatten()
                    {
                        let root = client.verified_record(string(&run, "id")?)?;
                        root.kind("workflow_run")?;
                        let compilation = client
                            .compilation_for_plan(program_id, string(root.payload(), "plan_id")?)?;
                        (compilation, run)
                    } else {
                        return Err(error);
                    }
                }
            }
        };
        let run_id = string(&run, "id")?.to_owned();
        loop {
            let status = string(&run, "status")?;
            if matches!(status, "succeeded" | "failed" | "cancelled" | "interrupted") {
                return client.finished_program(&program, &compilation, &run).map_err(|error| {
                    if error.details.is_some() {error} else {error.with_details(json!({"program_id":program_id,"run_id":run_id,"workflow_plan_id":compilation.payload().get("workflow_plan_id"),"computational_success":false}))}
                });
            }
            if !matches!(status, "queued" | "running") {
                return Err(CoreError::new(
                    "invalid_structure",
                    "Unknown workflow status",
                ));
            }
            if let Err(error) = client.remaining() {
                return Err(error.with_details(json!({"program_id":program_id,"run_id":run_id,"workflow_plan_id":compilation.payload().get("workflow_plan_id"),"last_projection":run,"computational_success":false})));
            }
            std::thread::sleep(Duration::from_millis(100));
            run=client.json(Method::GET,&["api","workflows",&run_id],None,&[]).map_err(|error|{let prior=error.details.clone();error.with_details(json!({"program_id":program_id,"run_id":run_id,"computational_success":false,"prior_error_details":prior}))})?;
        }
    }
}

/// One line, one fixed named tool. No path, endpoint, operation or shell may be
/// selected through a stdio request. A packet string preserves original UTF-8
/// bytes; a packet object is serialized once before ordinary byte validation.
pub fn handle_stdio_request(client: &CoreClient, bytes: &[u8]) -> Value {
    let mut request_id = Value::Null;
    let result = (|| -> Result<Value> {
        #[derive(Deserialize)]
        #[serde(deny_unknown_fields)]
        struct Request {
            id: Value,
            tool: String,
            arguments: Value,
        }
        let request: Request = serde_json::from_value(parse_json_strict(bytes, MAX_STDIO_BYTES)?)
            .map_err(|e| CoreError::new("invalid_request", e.to_string()))?;
        if !(request.id.is_null()
            || request.id.as_u64().is_some()
            || request.id.as_str().is_some_and(|s| {
                !s.is_empty() && s.len() <= 128 && !s.chars().any(char::is_control)
            }))
        {
            return Err(CoreError::new(
                "invalid_request",
                "Request id must be null, a bounded string or an unsigned integer",
            ));
        }
        request_id = request.id;
        match request.tool.as_str() {
            "ingest_edge" => {
                #[derive(Deserialize)]
                #[serde(deny_unknown_fields)]
                struct Args {
                    packet: Value,
                    message_id: String,
                    session_id: String,
                    expected_interface_hash: String,
                }
                let args: Args = serde_json::from_value(request.arguments)
                    .map_err(|e| CoreError::new("invalid_request", e.to_string()))?;
                let raw = match args.packet {
                    Value::String(value) => value.into_bytes(),
                    Value::Object(object) => serde_json::to_vec(&object)
                        .map_err(|e| CoreError::new("invalid_request", e.to_string()))?,
                    _ => {
                        return Err(CoreError::new(
                            "invalid_request",
                            "packet must be raw JSON text or a packet object",
                        ));
                    }
                };
                client.ingest_edge(
                    &raw,
                    &args.message_id,
                    &args.session_id,
                    &args.expected_interface_hash,
                )
            }
            "run_program" => {
                #[derive(Deserialize)]
                #[serde(deny_unknown_fields)]
                struct Args {
                    program_id: String,
                    request_key: Option<String>,
                    timeout_s: Option<u64>,
                }
                let args: Args = serde_json::from_value(request.arguments)
                    .map_err(|e| CoreError::new("invalid_request", e.to_string()))?;
                client.run_program(
                    &args.program_id,
                    args.request_key.as_deref(),
                    args.timeout_s.unwrap_or(120),
                )
            }
            "assess_gate" => client.assess_gate(&request.arguments),
            _ => Err(CoreError::new(
                "unknown_tool",
                "Available tools: ingest_edge, run_program, assess_gate",
            )),
        }
    })();
    match result {
        Ok(result) => json!({"id":request_id,"ok":true,"result":result}),
        Err(error) => json!({"id":request_id,"ok":false,"error":error}),
    }
}
