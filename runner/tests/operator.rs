use polyforge_runner::operator::OperatorWorkspace;
use polyforge_runner::{Record, WorkspaceSnapshot};
use serde_json::{Value, json};
use std::collections::BTreeMap;

fn record(id: &str, kind: &str, payload: Value) -> Record {
    Record {
        id: id.into(),
        kind: kind.into(),
        created_at: "2026-10-28T00:00:00Z".into(),
        payload,
        parents: vec![],
        hash: format!("hash-{id}"),
    }
}

fn snapshot(records: Vec<Record>) -> WorkspaceSnapshot {
    WorkspaceSnapshot {
        schema: "polyforge.workspace/0.1".into(),
        records,
        integrity: json!({"valid":true}),
        extra: BTreeMap::new(),
    }
}

fn machine(id: &str) -> Record {
    record(
        id,
        "machine",
        json!({"name":"Same displayed name","nature":"synthetic","connection_status":"not_connected","controller_revision":"declared-revision","writes_enabled":true}),
    )
}

fn replay_records() -> Vec<Record> {
    vec![
        machine("m:1"),
        machine("m:2"),
        record(
            "geometry:1",
            "scene_geometry",
            json!({"format":"openusd_projection","unit":"m"}),
        ),
        record(
            "signal:1",
            "signal_definition",
            json!({"machine_id":"m:1","unit":"bar"}),
        ),
        record(
            "definition:1",
            "twin_definition",
            json!({"assets":[{"id":"Press","record_id":"m:1"},{"id":"Preview","record_id":"geometry:1"}],"signal_bindings":[{"asset_id":"Press","signal_id":"signal:1","unit":"MPa"}]}),
        ),
        record(
            "replay:1",
            "twin_telemetry_replay",
            json!({"definition_id":"definition:1","definition_hash":"hash-definition:1","scene_record_id":"geometry:1","mode":"recorded_replay","synchronization_status":"not_live","as_of":"2001-01-01T00:01:00Z","rows":[
                {"signal_id":"signal:1","source_timestamp":"2001-01-01T00:00:00Z","timestamp":"2001-01-01T00:00:01Z","unit":"MPa","value":45,"quality":"good","calibration_status":"documented","freshness":"fresh","threshold_status":"within","replay_context_complete":true},
                {"signal_id":"signal:1","source_timestamp":null,"timestamp":"2026-10-28T00:00:00Z","unit":"MPa","value":53,"quality":"unknown","freshness":"unknown","threshold_status":"unknown","replay_context_complete":false},
                {"signal_id":"signal:1","source_timestamp":"2001-01-01T00:00:02Z","timestamp":"2001-01-01T00:00:03Z","unit":"MPa","value":null,"quality":"good","freshness":"fresh","threshold_status":"unknown","replay_context_complete":false}
            ]}),
        ),
    ]
}

fn drift_record() -> Record {
    record(
        "drift:1",
        "signal_drift_assessment",
        json!({"primary_machine_id":"m:1","auxiliary_machine_id":"m:2","unit":"mm","status":"threshold_breach","as_of":"2026-10-28T00:00:10Z",
        "baseline":{"target":0,"sigma":1,"basis":"source_declared_phase_ii"},"baseline_fitted_to_assessed_data":false,
        "chart":{"h":4},"sample_count":6,"evaluated_sample_count":4,"excluded_count":1,"insufficient_sample_count":1,"segment_count":3,
        "reasons":["missing_value","insufficient_segment_samples"],"segments":[
            {"id":0,"indices":[1,2],"values":[0,2],"sample_count":2,"chart_ready":true,"evaluated":true,"rows":[
                {"index":1,"segment_id":0,"sample_ordinal":0,"ewma":0,"lcl":-1,"ucl":1,"cusum_upper":0,"cusum_lower":0,"ewma_signal":false,"cusum_signal":false},
                {"index":2,"segment_id":0,"sample_ordinal":1,"ewma":2,"lcl":-1,"ucl":1,"cusum_upper":1,"cusum_lower":0,"ewma_signal":true,"cusum_signal":false}]},
            {"id":1,"indices":[4,5],"values":[0,0],"sample_count":2,"chart_ready":true,"evaluated":true,"rows":[
                {"index":4,"segment_id":1,"sample_ordinal":0,"ewma":0,"lcl":-1,"ucl":1,"cusum_upper":0,"cusum_lower":0,"ewma_signal":false,"cusum_signal":false},
                {"index":5,"segment_id":1,"sample_ordinal":1,"ewma":0,"lcl":-1,"ucl":1,"cusum_upper":0,"cusum_lower":0,"ewma_signal":false,"cusum_signal":false}]},
            {"id":2,"indices":[6],"values":[0],"sample_count":1,"chart_ready":false,"evaluated":false,"rows":[]}]}),
    )
}

#[test]
fn missing_false_or_duplicate_integrity_cannot_produce_operator_values() {
    for integrity in [
        Value::Null,
        json!({}),
        json!({"valid":false}),
        json!({"valid":"true"}),
    ] {
        let mut input = snapshot(vec![machine("m:1")]);
        input.integrity = integrity;
        let view = OperatorWorkspace::from_snapshot(&input);
        assert!(!view.integrity_confirmed);
        assert!(view.machines.is_empty());
        assert!(!view.issues.is_empty());
    }
    let view = OperatorWorkspace::from_snapshot(&snapshot(vec![machine("m:1"), machine("m:1")]));
    assert!(!view.integrity_confirmed);
    assert!(view.machines.is_empty());
}

#[test]
fn same_names_do_not_merge_machines_or_invent_a_live_connection() {
    let input = snapshot(vec![
        machine("m:1"),
        machine("m:2"),
        record(
            "interface:1",
            "interface_capability",
            json!({"machine_id":"m:1","protocol":"modbus_tcp","mode":"read_only"}),
        ),
        record(
            "session:1",
            "acquisition_session",
            json!({"interface_id":"interface:1","status":"open","last_observed_at":null}),
        ),
        record(
            "session:orphan",
            "acquisition_session",
            json!({"interface_id":"absent"}),
        ),
    ]);
    let view = OperatorWorkspace::from_snapshot(&input);
    assert_eq!(view.machines.len(), 2);
    assert_eq!(view.machines[0].interfaces.len(), 1);
    assert!(view.machines[1].interfaces.is_empty());
    assert_eq!(
        view.machines[0].connection_status.as_deref(),
        Some("not_connected")
    );
    assert!(view.machines[0].interfaces[0].connection_status.is_none());
    assert!(
        view.machines[0].interfaces[0].sessions[0]
            .last_observed_at
            .is_none()
    );
    assert!(
        view.issues
            .iter()
            .any(|issue| issue.contains("session:orphan"))
    );
    let summary = view.summary();
    assert_eq!(summary["machine_write_enabled"], false);
    assert_eq!(summary["physical_connection_established"], false);
    assert_eq!(input.records[0].payload["writes_enabled"], true);
}

#[test]
fn windows_bind_exact_order_recipe_and_machine_without_zero_defaults() {
    let mut input = snapshot(vec![
        machine("m:1"),
        machine("m:2"),
        record("recipe:1", "recipe", json!({})),
        record(
            "order:1",
            "work_order",
            json!({"machine_id":"m:1","recipe_id":"recipe:1"}),
        ),
        record(
            "window:1",
            "adjustment_envelope",
            json!({"work_order_id":"order:1","recipe_id":"recipe:1","domain":{"machine_id":"m:1","recipe_id":"recipe:1"},"min":30,"max":54,"baseline_value":45,"max_step":null,"parameter":"pack_pressure","unit":"MPa","advisory_only":true}),
        ),
    ]);
    let view = OperatorWorkspace::from_snapshot(&input);
    let window = &view.windows[0];
    assert_eq!(window.machine_id.as_deref(), Some("m:1"));
    assert_eq!(window.min, Some(30.));
    assert!(window.max_step.is_none());
    assert!(window.issues.is_empty());
    input.records.last_mut().unwrap().payload["domain"]["machine_id"] = json!("m:2");
    let view = OperatorWorkspace::from_snapshot(&input);
    assert!(view.windows[0].machine_id.is_none());
    assert!(!view.windows[0].issues.is_empty());
    assert_eq!(view.windows[0].reference.id, "window:1");
    assert_eq!(view.windows[0].unit.as_deref(), Some("MPa"));
}

#[test]
fn replay_retains_frozen_clock_units_and_unknowns_without_wall_clock_refresh() {
    let view = OperatorWorkspace::from_snapshot(&snapshot(replay_records()));
    let replay = &view.replays[0];
    assert_eq!(replay.machine_ids, vec!["m:1"]);
    assert_eq!(replay.scene_id.as_deref(), Some("geometry:1"));
    assert_eq!(replay.as_of.as_deref(), Some("2001-01-01T00:01:00Z"));
    assert_eq!(replay.synchronization_status.as_deref(), Some("not_live"));
    assert_eq!(replay.rows[0].replay_value, Some(45.));
    assert_eq!(replay.rows[0].unit.as_deref(), Some("MPa"));
    assert_eq!(replay.rows[1].retained_value, Some(53.));
    assert!(replay.rows[1].replay_value.is_none());
    assert!(replay.rows[1].source_timestamp.is_none());
    assert_eq!(
        replay.rows[1].capture_timestamp.as_deref(),
        Some("2026-10-28T00:00:00Z")
    );
    assert!(replay.rows[2].retained_value.is_none());
    let summary = view.summary();
    assert_eq!(summary["replays"][0]["replay_value_count"], 1);
    assert_eq!(summary["replays"][0]["unknown_source_clock_count"], 1);
    assert_eq!(summary["replays"][0]["incomplete_context_count"], 2);
}

#[test]
fn claimed_complete_replay_cannot_override_unknown_calibration() {
    for calibration in [Value::Null, json!("unknown"), json!("expired")] {
        let mut records = replay_records();
        records.last_mut().unwrap().payload["rows"][0]["calibration_status"] = calibration;
        let view = OperatorWorkspace::from_snapshot(&snapshot(records));
        assert_eq!(view.replays[0].rows[0].retained_value, Some(45.));
        assert!(view.replays[0].rows[0].replay_value.is_none());
    }
}

#[test]
fn replay_definition_hash_signal_scope_unit_or_geometry_mismatch_stays_unbound() {
    for (field, value) in [
        ("definition_hash", json!("different")),
        ("definition_id", json!("m:1")),
    ] {
        let mut records = replay_records();
        records.last_mut().unwrap().payload[field] = value;
        let view = OperatorWorkspace::from_snapshot(&snapshot(records));
        assert!(view.replays[0].machine_ids.is_empty());
        assert!(!view.replays[0].issues.is_empty());
        assert!(
            view.replays[0]
                .rows
                .iter()
                .all(|row| row.replay_value.is_none())
        );
    }
    for (field, value) in [("unit", json!("bar")), ("signal_id", json!("absent"))] {
        let mut records = replay_records();
        records.last_mut().unwrap().payload["rows"][0][field] = value;
        let view = OperatorWorkspace::from_snapshot(&snapshot(records));
        assert!(view.replays[0].rows[0].replay_value.is_none());
        assert!(!view.replays[0].issues.is_empty());
    }
    let mut records = replay_records();
    records.last_mut().unwrap().payload["scene_record_id"] = json!("m:1");
    let view = OperatorWorkspace::from_snapshot(&snapshot(records));
    assert!(view.replays[0].scene_id.is_none());
}

#[test]
fn chart_points_preserve_original_indices_and_independent_segments() {
    let input = snapshot(vec![machine("m:1"), machine("m:2"), drift_record()]);
    let before = serde_json::to_value(&input).unwrap();
    let view = OperatorWorkspace::from_snapshot(&input);
    let drift = &view.drifts[0];
    let chart = drift.chart.as_ref().unwrap();
    assert_eq!(chart.sample_count, 6);
    assert_eq!(chart.segments.len(), 2);
    assert_eq!(
        chart.segments[0]
            .points
            .iter()
            .map(|p| p.index)
            .collect::<Vec<_>>(),
        vec![1, 2]
    );
    assert_eq!(
        chart.segments[1]
            .points
            .iter()
            .map(|p| p.index)
            .collect::<Vec<_>>(),
        vec![4, 5]
    );
    assert_eq!(chart.segments[0].points[1].value, 2.);
    assert!(chart.segments[0].points[1].ewma_signal);
    assert_eq!(drift.excluded_count, Some(1));
    assert_eq!(drift.insufficient_sample_count, Some(1));
    assert_eq!(serde_json::to_value(&input).unwrap(), before);
    assert_eq!(
        view.summary()["drifts"][0]["plotted_segment_indices"],
        json!([[1, 2], [4, 5]])
    );
}

#[test]
fn unsupported_live_mode_or_incomplete_quality_cannot_supply_replay_values() {
    for (field, value) in [
        ("mode", json!("live")),
        ("synchronization_status", json!("synchronized")),
        ("as_of", Value::Null),
    ] {
        let mut records = replay_records();
        records.last_mut().unwrap().payload[field] = value;
        let view = OperatorWorkspace::from_snapshot(&snapshot(records));
        assert!(
            view.replays[0]
                .rows
                .iter()
                .all(|row| row.replay_value.is_none())
        );
        assert!(!view.replays[0].issues.is_empty());
        assert_eq!(view.summary()["physical_connection_established"], false);
    }
    for (field, value) in [
        ("quality", json!("bad")),
        ("freshness", json!("stale")),
        ("replay_context_complete", Value::Null),
        ("source_timestamp", Value::Null),
    ] {
        let mut records = replay_records();
        records.last_mut().unwrap().payload["rows"][0][field] = value;
        let view = OperatorWorkspace::from_snapshot(&snapshot(records));
        assert_eq!(view.replays[0].rows[0].retained_value, Some(45.));
        assert!(view.replays[0].rows[0].replay_value.is_none());
    }
}

#[test]
fn oversized_replay_or_chart_is_not_silently_displayed_as_a_selected_subset() {
    let mut records = replay_records();
    let row = records.last().unwrap().payload["rows"][0].clone();
    records.last_mut().unwrap().payload["rows"] = json!(vec![row; 4097]);
    let view = OperatorWorkspace::from_snapshot(&snapshot(records));
    assert!(view.replays[0].rows.is_empty());
    assert!(!view.replays[0].issues.is_empty());
    let mut drift = drift_record();
    drift.payload["sample_count"] = json!(1025);
    let view = OperatorWorkspace::from_snapshot(&snapshot(vec![drift]));
    assert!(view.drifts[0].chart.is_none());
    assert_eq!(view.drifts[0].sample_count, Some(1025));
}

#[test]
fn malformed_chart_never_draws_partial_or_bridged_lines_but_record_stays_visible() {
    for pointer in [
        "/segments/0/rows/1/index",
        "/segments/0/rows/1/ewma_signal",
        "/evaluated_sample_count",
        "/segments/1/indices/1",
    ] {
        let mut drift = drift_record();
        *drift.payload.pointer_mut(pointer).unwrap() = json!(999);
        let view = OperatorWorkspace::from_snapshot(&snapshot(vec![
            machine("m:1"),
            machine("m:2"),
            drift,
        ]));
        let card = &view.drifts[0];
        assert!(card.chart.is_none(), "{pointer}");
        assert!(!card.issues.is_empty(), "{pointer}");
        assert_eq!(card.status.as_deref(), Some("threshold_breach"));
    }
    for bad in [json!(null), json!(true), json!("2"), json!(1e100)] {
        let mut drift = drift_record();
        drift.payload["segments"][0]["rows"][0]["ewma"] = bad;
        let view = OperatorWorkspace::from_snapshot(&snapshot(vec![drift]));
        assert!(view.drifts[0].chart.is_none());
    }
}

#[test]
fn absent_baseline_or_unevaluated_record_produces_no_invented_plot() {
    let mut drift = drift_record();
    drift.payload["baseline"]["target"] = Value::Null;
    let view = OperatorWorkspace::from_snapshot(&snapshot(vec![drift]));
    assert!(view.drifts[0].baseline_target.is_none());
    assert!(view.drifts[0].chart.is_none());
    let empty = record(
        "drift:unknown",
        "signal_drift_assessment",
        json!({"status":"unresolved","sample_count":3,"evaluated_sample_count":0,"excluded_count":3,"insufficient_sample_count":0,"segment_count":0,"segments":[],"reasons":["source_clock_not_wall_time"]}),
    );
    let view = OperatorWorkspace::from_snapshot(&snapshot(vec![empty]));
    assert!(view.drifts[0].chart.is_none());
    assert_eq!(view.drifts[0].excluded_count, Some(3));
    assert_eq!(view.drifts[0].reasons, vec!["source_clock_not_wall_time"]);
}

#[test]
fn geometry_and_all_retained_revisions_keep_original_units_and_identity() {
    let mut one = drift_record();
    let mut two = one.clone();
    one.id = "drift:old".into();
    two.id = "drift:new".into();
    let view = OperatorWorkspace::from_snapshot(&snapshot(vec![
        one,
        two,
        record(
            "g:1",
            "scene_geometry",
            json!({"format":"trajectory_json","unit":"reduced_lj","frames":[{},{}]}),
        ),
        record("g:2", "scene_geometry", json!({"format":"stl","unit":"mm"})),
    ]));
    assert_eq!(view.drifts.len(), 2);
    assert_eq!(view.drifts[0].reference.id, "drift:old");
    assert_eq!(view.drifts[1].reference.id, "drift:new");
    assert_eq!(view.geometries[0].unit.as_deref(), Some("reduced_lj"));
    assert_eq!(view.geometries[0].frame_count, Some(2));
    assert!(view.geometries[1].frame_count.is_none());
}
