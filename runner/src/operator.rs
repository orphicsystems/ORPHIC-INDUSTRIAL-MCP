//! Read-only operator projections of retained backend evidence.
//!
//! This module performs no I/O, clock substitution, scientific inference or
//! controller action. The API's integrity declaration is required for this
//! view; it is not independent authentication of the source or a physical twin.
use crate::{Record, WorkspaceSnapshot};
use bevy::prelude::Resource;
use serde::Serialize;
use serde_json::{Value, json};
use std::collections::HashMap;

const MAX_RECORDS: usize = 65_536;
const MAX_REPLAY_ROWS: usize = 4_096;
const MAX_CHART_SAMPLES: u64 = 1_024;
const MAX_CHART_SEGMENTS: usize = 64;

#[derive(Clone, Debug, Serialize)]
pub struct Reference {
    pub id: String,
    pub title: String,
    pub nature: String,
    pub hash: String,
}

impl From<&Record> for Reference {
    fn from(record: &Record) -> Self {
        Self {
            id: record.id.clone(),
            title: record.title(),
            nature: record.nature().to_owned(),
            hash: record.hash.clone(),
        }
    }
}

#[derive(Clone, Debug, Serialize)]
pub struct MachineCard {
    pub reference: Reference,
    pub connection_status: Option<String>,
    pub controller_revision: Option<String>,
    pub interfaces: Vec<InterfaceCard>,
}

#[derive(Clone, Debug, Serialize)]
pub struct InterfaceCard {
    pub reference: Reference,
    pub protocol: Option<String>,
    pub mode: Option<String>,
    pub connection_status: Option<String>,
    pub sessions: Vec<SessionCard>,
}

#[derive(Clone, Debug, Serialize)]
pub struct SessionCard {
    pub reference: Reference,
    pub status: Option<String>,
    pub last_observed_at: Option<String>,
}

#[derive(Clone, Debug, Serialize)]
pub struct WindowCard {
    pub reference: Reference,
    pub machine_id: Option<String>,
    pub work_order_id: Option<String>,
    pub recipe_id: Option<String>,
    pub parameter: Option<String>,
    pub unit: Option<String>,
    pub min: Option<f64>,
    pub max: Option<f64>,
    pub baseline: Option<f64>,
    pub max_step: Option<f64>,
    pub advisory_only: Option<bool>,
    pub issues: Vec<String>,
}

#[derive(Clone, Debug, Serialize)]
pub struct ReplayCard {
    pub reference: Reference,
    pub machine_ids: Vec<String>,
    pub as_of: Option<String>,
    pub mode: Option<String>,
    pub synchronization_status: Option<String>,
    pub scene_id: Option<String>,
    pub rows: Vec<SignalRow>,
    pub issues: Vec<String>,
}

#[derive(Clone, Debug, Serialize)]
pub struct SignalRow {
    pub signal_id: Option<String>,
    pub source_timestamp: Option<String>,
    pub capture_timestamp: Option<String>,
    pub unit: Option<String>,
    pub retained_value: Option<f64>,
    pub replay_value: Option<f64>,
    pub quality: Option<String>,
    pub calibration_status: Option<String>,
    pub freshness: Option<String>,
    pub threshold_status: Option<String>,
    pub context_complete: Option<bool>,
}

#[derive(Clone, Debug, Serialize)]
pub struct DriftCard {
    pub reference: Reference,
    pub primary_machine_id: Option<String>,
    pub auxiliary_machine_id: Option<String>,
    pub unit: Option<String>,
    pub as_of: Option<String>,
    pub status: Option<String>,
    pub baseline_target: Option<f64>,
    pub baseline_sigma: Option<f64>,
    pub sample_count: Option<u64>,
    pub evaluated_sample_count: Option<u64>,
    pub excluded_count: Option<u64>,
    pub insufficient_sample_count: Option<u64>,
    pub reasons: Vec<String>,
    pub chart: Option<DriftChart>,
    pub issues: Vec<String>,
}

#[derive(Clone, Debug, Serialize)]
pub struct DriftChart {
    pub sample_count: u64,
    pub cusum_h: f64,
    pub segments: Vec<ChartSegment>,
}

#[derive(Clone, Debug, Serialize)]
pub struct ChartSegment {
    pub id: u64,
    pub points: Vec<ChartPoint>,
}

#[derive(Clone, Debug, Serialize)]
pub struct ChartPoint {
    pub index: u64,
    pub value: f64,
    pub ewma: f64,
    pub lcl: f64,
    pub ucl: f64,
    pub cusum_upper: f64,
    pub cusum_lower: f64,
    pub ewma_signal: bool,
    pub cusum_signal: bool,
}

#[derive(Clone, Debug, Serialize)]
pub struct GeometryCard {
    pub reference: Reference,
    pub format: Option<String>,
    pub unit: Option<String>,
    pub frame_count: Option<usize>,
}

#[derive(Resource, Clone, Debug, Default, Serialize)]
pub struct OperatorWorkspace {
    pub integrity_confirmed: bool,
    pub issues: Vec<String>,
    pub machines: Vec<MachineCard>,
    pub windows: Vec<WindowCard>,
    pub replays: Vec<ReplayCard>,
    pub drifts: Vec<DriftCard>,
    pub geometries: Vec<GeometryCard>,
}

type Records<'a> = HashMap<&'a str, &'a Record>;

fn text(value: &Value, field: &str) -> Option<String> {
    value
        .get(field)?
        .as_str()
        .filter(|s| !s.trim().is_empty())
        .map(str::to_owned)
}

fn number(value: &Value) -> Option<f64> {
    value.as_f64().filter(|n| n.is_finite())
}

fn field_number(value: &Value, field: &str) -> Option<f64> {
    number(value.get(field)?)
}

fn typed<'a>(records: &Records<'a>, id: Option<&str>, kind: &str) -> Option<&'a Record> {
    records.get(id?).copied().filter(|r| r.kind == kind)
}

fn typed_field<'a>(
    records: &Records<'a>,
    payload: &Value,
    field: &str,
    kind: &str,
) -> Option<&'a Record> {
    typed(records, payload.get(field).and_then(Value::as_str), kind)
}

impl OperatorWorkspace {
    pub fn from_snapshot(snapshot: &WorkspaceSnapshot) -> Self {
        let mut view = Self::default();
        if snapshot.integrity.get("valid").and_then(Value::as_bool) != Some(true) {
            view.issues
                .push("Operator data unavailable: backend ledger integrity is unconfirmed.".into());
            return view;
        }
        if snapshot.records.len() > MAX_RECORDS {
            view.issues
                .push("Operator data unavailable: snapshot exceeds the record budget.".into());
            return view;
        }
        let mut records = Records::new();
        for record in &snapshot.records {
            if record.id.trim().is_empty() || records.insert(record.id.as_str(), record).is_some() {
                view.issues
                    .push("Operator data unavailable: empty or duplicate record identity.".into());
                return view;
            }
        }
        view.integrity_confirmed = true;
        // Join exact typed IDs. Never group by label, machine name or timestamp.
        let mut interfaces: HashMap<&str, Vec<&Record>> = HashMap::new();
        let mut sessions: HashMap<&str, Vec<&Record>> = HashMap::new();
        for record in &snapshot.records {
            if record.kind == "interface_capability" {
                if let Some(machine) =
                    typed_field(&records, &record.payload, "machine_id", "machine")
                {
                    interfaces
                        .entry(machine.id.as_str())
                        .or_default()
                        .push(record);
                } else {
                    view.issues.push(format!(
                        "{}: exact machine reference is unresolved.",
                        record.id
                    ));
                }
            } else if record.kind == "acquisition_session" {
                if let Some(interface) = typed_field(
                    &records,
                    &record.payload,
                    "interface_id",
                    "interface_capability",
                ) {
                    sessions
                        .entry(interface.id.as_str())
                        .or_default()
                        .push(record);
                } else {
                    view.issues.push(format!(
                        "{}: exact interface reference is unresolved.",
                        record.id
                    ));
                }
            }
        }
        for record in &snapshot.records {
            let payload = &record.payload;
            match record.kind.as_str() {
                "machine" => view.machines.push(MachineCard {
                    reference: record.into(),
                    connection_status: text(payload, "connection_status"),
                    controller_revision: text(payload, "controller_revision"),
                    interfaces: interfaces
                        .get(record.id.as_str())
                        .into_iter()
                        .flatten()
                        .map(|interface| InterfaceCard {
                            reference: (*interface).into(),
                            protocol: text(&interface.payload, "protocol"),
                            mode: text(&interface.payload, "mode"),
                            connection_status: text(&interface.payload, "connection_status"),
                            sessions: sessions
                                .get(interface.id.as_str())
                                .into_iter()
                                .flatten()
                                .map(|session| SessionCard {
                                    reference: (*session).into(),
                                    status: text(&session.payload, "status"),
                                    last_observed_at: text(&session.payload, "last_observed_at"),
                                })
                                .collect(),
                        })
                        .collect(),
                }),
                "adjustment_envelope" => view.windows.push(window(record, &records)),
                "twin_telemetry_replay" => view.replays.push(replay(record, &records)),
                "signal_drift_assessment" => view.drifts.push(drift(record, &records)),
                "scene_geometry" => view.geometries.push(GeometryCard {
                    reference: record.into(),
                    format: text(payload, "format"),
                    unit: text(payload, "unit"),
                    frame_count: payload
                        .get("frames")
                        .and_then(Value::as_array)
                        .map(Vec::len),
                }),
                _ => {}
            }
        }
        view
    }

    /// Compact, additive headless view; no caller or retained record can enable
    /// control, physical connection or qualification through this projection.
    pub fn summary(&self) -> Value {
        json!({
            "schema":"polyforge.operator_projection/0.1",
            "data_mode":"retained_evidence",
            "integrity_confirmed":self.integrity_confirmed,
            "machine_count":self.machines.len(),
            "interface_count":self.machines.iter().map(|m|m.interfaces.len()).sum::<usize>(),
            "window_count":self.windows.len(),
            "replay_count":self.replays.len(),
            "drift_count":self.drifts.len(),
            "geometry_count":self.geometries.len(),
            "issues":self.issues,
            "machines":self.machines.iter().map(|m|json!({"id":m.reference.id,"nature":m.reference.nature,"declared_connection_status":m.connection_status,"interface_count":m.interfaces.len()})).collect::<Vec<_>>(),
            "replays":self.replays.iter().map(|r|json!({"id":r.reference.id,"machine_ids":r.machine_ids,"as_of":r.as_of,"mode":r.mode,"synchronization_status":r.synchronization_status,"row_count":r.rows.len(),"replay_value_count":r.rows.iter().filter(|row|row.replay_value.is_some()).count(),"unknown_source_clock_count":r.rows.iter().filter(|row|row.source_timestamp.is_none()).count(),"incomplete_context_count":r.rows.iter().filter(|row|row.context_complete!=Some(true)).count(),"issues":r.issues})).collect::<Vec<_>>(),
            "drifts":self.drifts.iter().map(|d|json!({"id":d.reference.id,"status":d.status,"as_of":d.as_of,"unit":d.unit,"sample_count":d.sample_count,"evaluated_sample_count":d.evaluated_sample_count,"excluded_count":d.excluded_count,"insufficient_sample_count":d.insufficient_sample_count,"plotted_segments":d.chart.as_ref().map(|c|c.segments.len()).unwrap_or(0),"plotted_segment_indices":d.chart.as_ref().map(|c|c.segments.iter().map(|s|s.points.iter().map(|p|p.index).collect::<Vec<_>>()).collect::<Vec<_>>()).unwrap_or_default(),"issues":d.issues})).collect::<Vec<_>>(),
            "machine_write_enabled":false,
            "motion_authorized":false,
            "physical_connection_established":false,
            "physical_qualification_established":false,
            "procurement_authorized":false
        })
    }
}

fn window(record: &Record, records: &Records<'_>) -> WindowCard {
    let p = &record.payload;
    let order = typed_field(records, p, "work_order_id", "work_order");
    let recipe = typed_field(records, p, "recipe_id", "recipe");
    let mut issues = Vec::new();
    let machine =
        order.and_then(|order| typed_field(records, &order.payload, "machine_id", "machine"));
    let exact_scope = match (order, recipe, machine) {
        (Some(order), Some(recipe), Some(machine)) => {
            order.payload.get("recipe_id").and_then(Value::as_str) == Some(recipe.id.as_str())
                && p.pointer("/domain/machine_id").and_then(Value::as_str)
                    == Some(machine.id.as_str())
                && p.pointer("/domain/recipe_id").and_then(Value::as_str)
                    == Some(recipe.id.as_str())
        }
        _ => false,
    };
    if !exact_scope {
        issues.push(
            "Exact work-order, recipe and machine scope is unresolved or inconsistent.".into(),
        );
    }
    let min = field_number(p, "min");
    let max = field_number(p, "max");
    let baseline = field_number(p, "baseline_value");
    if !matches!((min,max), (Some(a),Some(b)) if a<=b) {
        issues.push("Declared interval is missing, nonnumeric or reversed.".into());
    }
    if text(p, "unit").is_none() || text(p, "parameter").is_none() {
        issues.push("Parameter or unit is unresolved.".into());
    }
    if p.get("advisory_only").and_then(Value::as_bool) != Some(true) {
        issues.push(
            "Source does not explicitly declare an advisory envelope; view grants no action."
                .into(),
        );
    }
    WindowCard {
        reference: record.into(),
        machine_id: machine.filter(|_| exact_scope).map(|m| m.id.clone()),
        work_order_id: order.map(|r| r.id.clone()),
        recipe_id: recipe.map(|r| r.id.clone()),
        parameter: text(p, "parameter"),
        unit: text(p, "unit"),
        min,
        max,
        baseline,
        max_step: field_number(p, "max_step"),
        advisory_only: p.get("advisory_only").and_then(Value::as_bool),
        issues,
    }
}

fn replay(record: &Record, records: &Records<'_>) -> ReplayCard {
    let p = &record.payload;
    let mut issues = Vec::new();
    let definition =
        typed_field(records, p, "definition_id", "twin_definition").filter(|definition| {
            !definition.hash.is_empty()
                && p.get("definition_hash").and_then(Value::as_str)
                    == Some(definition.hash.as_str())
        });
    if definition.is_none() {
        issues
            .push("Exact twin definition and retained hash are unresolved or inconsistent.".into());
    }
    let mut machine_ids = Vec::new();
    let mut asset_machines = HashMap::new();
    if let Some(definition) = definition {
        for asset in definition
            .payload
            .get("assets")
            .and_then(Value::as_array)
            .into_iter()
            .flatten()
        {
            if let (Some(asset_id), Some(machine)) = (
                text(asset, "id"),
                typed_field(records, asset, "record_id", "machine"),
            ) {
                asset_machines.insert(asset_id, machine.id.as_str());
                if !machine_ids.contains(&machine.id) {
                    machine_ids.push(machine.id.clone());
                }
            }
        }
    }
    // Output units come from the exact twin binding, not from the sensor's
    // source unit: the backend may have performed an explicit bar -> MPa conversion.
    let mut signal_units = HashMap::new();
    if let Some(definition) = definition {
        for binding in definition
            .payload
            .get("signal_bindings")
            .and_then(Value::as_array)
            .into_iter()
            .flatten()
        {
            if let (Some(asset), Some(unit), Some(signal)) = (
                text(binding, "asset_id"),
                text(binding, "unit"),
                typed_field(records, binding, "signal_id", "signal_definition"),
            ) {
                if asset_machines.get(&asset).copied()
                    == signal.payload.get("machine_id").and_then(Value::as_str)
                    && asset_machines.contains_key(&asset)
                {
                    signal_units.insert(signal.id.as_str(), unit);
                }
            }
        }
    }
    let mode = text(p, "mode");
    let synchronization_status = text(p, "synchronization_status");
    let as_of = text(p, "as_of");
    let recorded = mode.as_deref() == Some("recorded_replay")
        && synchronization_status.as_deref() == Some("not_live")
        && as_of.is_some();
    if !recorded {
        issues.push(
            "Recorded replay mode, not-live declaration or frozen review time is unresolved."
                .into(),
        );
    }
    let scene_id =
        typed_field(records, p, "scene_record_id", "scene_geometry").map(|r| r.id.clone());
    if scene_id.is_none() {
        issues.push("Retained scene geometry reference is unresolved.".into());
    }
    let mut rows = Vec::new();
    match p.get("rows").and_then(Value::as_array) {
        Some(source_rows) if source_rows.len() <= MAX_REPLAY_ROWS => {
            for (index, row) in source_rows.iter().enumerate() {
                let signal_id = text(row, "signal_id");
                let unit = text(row, "unit");
                let source_timestamp = text(row, "source_timestamp");
                let retained_value = field_number(row, "value");
                let quality = text(row, "quality");
                let calibration_status = text(row, "calibration_status");
                let freshness = text(row, "freshness");
                let context_complete = row.get("replay_context_complete").and_then(Value::as_bool);
                let bound = signal_id.as_deref().and_then(|id| signal_units.get(id)).is_some_and(|u| unit.as_ref()==Some(u));
                if !bound { issues.push(format!("Replay row {}: exact signal, machine or output-unit binding is unresolved.", index+1)); }
                let replay_value = retained_value.filter(|_| recorded && bound && source_timestamp.is_some()
                    && quality.as_deref()==Some("good") && freshness.as_deref()==Some("fresh") && context_complete==Some(true)
                    && matches!(calibration_status.as_deref(), Some("documented" | "not_applicable")));
                rows.push(SignalRow {
                    signal_id, source_timestamp, capture_timestamp:text(row,"timestamp"), unit, retained_value,
                    replay_value, quality, calibration_status, freshness, threshold_status:text(row,"threshold_status"), context_complete,
                });
            }
        }
        _ => issues.push("Replay rows are missing, malformed or exceed the display budget; no subset is selected.".into()),
    }
    ReplayCard {
        reference: record.into(),
        machine_ids,
        as_of,
        mode,
        synchronization_status,
        scene_id,
        rows,
        issues,
    }
}

fn drift(record: &Record, records: &Records<'_>) -> DriftCard {
    let p = &record.payload;
    let mut issues = Vec::new();
    let primary_machine_id =
        typed_field(records, p, "primary_machine_id", "machine").map(|r| r.id.clone());
    let auxiliary_machine_id =
        typed_field(records, p, "auxiliary_machine_id", "machine").map(|r| r.id.clone());
    if primary_machine_id.is_none() || auxiliary_machine_id.is_none() {
        issues.push("One or both exact machine references are unresolved.".into());
    }
    let chart = match chart(p) {
        Ok(chart) => chart,
        Err(reason) => {
            issues.push(format!("Retained chart is unavailable: {reason}"));
            None
        }
    };
    DriftCard {
        reference: record.into(),
        primary_machine_id,
        auxiliary_machine_id,
        unit: text(p, "unit"),
        as_of: text(p, "as_of"),
        status: text(p, "status"),
        baseline_target: p.pointer("/baseline/target").and_then(number),
        baseline_sigma: p.pointer("/baseline/sigma").and_then(number),
        sample_count: p.get("sample_count").and_then(Value::as_u64),
        evaluated_sample_count: p.get("evaluated_sample_count").and_then(Value::as_u64),
        excluded_count: p.get("excluded_count").and_then(Value::as_u64),
        insufficient_sample_count: p.get("insufficient_sample_count").and_then(Value::as_u64),
        reasons: p
            .get("reasons")
            .and_then(Value::as_array)
            .into_iter()
            .flatten()
            .filter_map(Value::as_str)
            .map(str::to_owned)
            .collect(),
        chart,
        issues,
    }
}

fn integer(p: &Value, field: &str) -> Result<u64, &'static str> {
    p.get(field)
        .and_then(Value::as_u64)
        .ok_or("missing or noninteger cardinality/index")
}

fn bounded(p: &Value, field: &str, bound: f64) -> Result<f64, &'static str> {
    field_number(p, field)
        .filter(|v| v.abs() <= bound)
        .ok_or("missing, nonfinite or out-of-domain numeric value")
}

fn chart(p: &Value) -> Result<Option<DriftChart>, &'static str> {
    let sample_count = integer(p, "sample_count")?;
    let evaluated_count = integer(p, "evaluated_sample_count")?;
    let excluded_count = integer(p, "excluded_count")?;
    let insufficient_count = integer(p, "insufficient_sample_count")?;
    if sample_count > MAX_CHART_SAMPLES
        || evaluated_count > sample_count
        || excluded_count > sample_count
        || insufficient_count > sample_count
    {
        return Err("sample counts exceed the bounded source context");
    }
    let segments = p
        .get("segments")
        .and_then(Value::as_array)
        .ok_or("missing segments")?;
    if segments.len() > MAX_CHART_SEGMENTS || integer(p, "segment_count")? != segments.len() as u64
    {
        return Err("segment count differs or exceeds the budget");
    }
    let mut last_index = 0;
    let mut last_segment = None;
    let mut retained_count = 0;
    let mut plotted_count = 0;
    let mut short_count = 0;
    let mut plotted = Vec::new();
    for segment in segments {
        let id = integer(segment, "id")?;
        if last_segment.is_some_and(|previous| id <= previous) {
            return Err("segment IDs are not strictly increasing");
        }
        last_segment = Some(id);
        let indices = segment
            .get("indices")
            .and_then(Value::as_array)
            .ok_or("missing original indices")?;
        let values = segment
            .get("values")
            .and_then(Value::as_array)
            .ok_or("missing original values")?;
        let rows = segment
            .get("rows")
            .and_then(Value::as_array)
            .ok_or("missing retained rows")?;
        let evaluated = segment
            .get("evaluated")
            .and_then(Value::as_bool)
            .ok_or("missing evaluation state")?;
        let ready = segment
            .get("chart_ready")
            .and_then(Value::as_bool)
            .ok_or("missing segment eligibility")?;
        if indices.is_empty()
            || indices.len() != values.len()
            || integer(segment, "sample_count")? != indices.len() as u64
        {
            return Err("segment sample cardinality differs");
        }
        if (evaluated && (!ready || rows.len() != indices.len()))
            || (!evaluated && !rows.is_empty())
        {
            return Err("retained row cardinality differs from evaluation state");
        }
        retained_count += indices.len() as u64;
        if !ready {
            short_count += indices.len() as u64;
        }
        let mut points = Vec::new();
        for (ordinal, (index, value)) in indices.iter().zip(values).enumerate() {
            let index = index.as_u64().ok_or("invalid original index")?;
            if index <= last_index
                || index > sample_count
                || (ordinal > 0 && index != last_index + 1)
            {
                return Err("original indices repeat, reorder or bridge a source gap");
            }
            last_index = index;
            let value = number(value)
                .filter(|v| v.abs() <= 1e12)
                .ok_or("invalid original value")?;
            if evaluated {
                let row = &rows[ordinal];
                if integer(row, "index")? != index
                    || integer(row, "segment_id")? != id
                    || integer(row, "sample_ordinal")? != ordinal as u64
                {
                    return Err("retained result index differs from its original segment");
                }
                let point = ChartPoint {
                    index,
                    value,
                    ewma: bounded(row, "ewma", 1e30)?,
                    lcl: bounded(row, "lcl", 1e30)?,
                    ucl: bounded(row, "ucl", 1e30)?,
                    cusum_upper: bounded(row, "cusum_upper", 1e30)?,
                    cusum_lower: bounded(row, "cusum_lower", 1e30)?,
                    ewma_signal: row
                        .get("ewma_signal")
                        .and_then(Value::as_bool)
                        .ok_or("missing chart signal flag")?,
                    cusum_signal: row
                        .get("cusum_signal")
                        .and_then(Value::as_bool)
                        .ok_or("missing chart signal flag")?,
                };
                if point.lcl > point.ucl || point.cusum_lower < 0. || point.cusum_upper < 0. {
                    return Err("invalid retained chart bounds");
                }
                points.push(point);
            }
        }
        plotted_count += points.len() as u64;
        if !points.is_empty() {
            plotted.push(ChartSegment { id, points });
        }
    }
    if retained_count + excluded_count != sample_count
        || plotted_count != evaluated_count
        || short_count != insufficient_count
    {
        return Err("summary counts do not reproduce retained segments");
    }
    if plotted_count == 0 {
        return Ok(None);
    }
    let baseline = p.get("baseline").ok_or("missing declared baseline")?;
    bounded(baseline, "target", 1e12)?;
    if bounded(baseline, "sigma", 1e12)? < 1e-12
        || baseline.get("basis").and_then(Value::as_str) != Some("source_declared_phase_ii")
        || p.get("baseline_fitted_to_assessed_data")
            .and_then(Value::as_bool)
            != Some(false)
    {
        return Err("independent declared baseline is unresolved");
    }
    let cusum_h = bounded(
        p.get("chart").ok_or("missing chart declaration")?,
        "h",
        100.,
    )?;
    if cusum_h <= 0. {
        return Err("CUSUM threshold is outside its domain");
    }
    if !matches!(p.get("unit").and_then(Value::as_str), Some("mm" | "rad")) {
        return Err("position chart unit is unresolved");
    }
    Ok(Some(DriftChart {
        sample_count,
        cusum_h,
        segments: plotted,
    }))
}
