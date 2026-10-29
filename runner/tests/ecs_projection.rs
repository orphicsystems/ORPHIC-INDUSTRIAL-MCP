use bevy::prelude::*;
use polyforge_runner::{
    DomainRecord, Record, RecordIndex, RunnerState, WorkspaceSnapshot, reconcile_snapshot, summary,
};
use serde_json::json;
use std::collections::BTreeMap;

fn record(id: &str, kind: &str, name: &str) -> Record {
    Record {
        id: id.into(),
        kind: kind.into(),
        created_at: "2026-10-28T00:00:00Z".into(),
        payload: json!({"name":name}),
        parents: Vec::new(),
        hash: String::new(),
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

fn world() -> World {
    let mut world = World::new();
    world.insert_resource(RecordIndex::default());
    world.insert_resource(RunnerState::new("http://127.0.0.1:8080".into()));
    world
}

#[test]
fn repeat_snapshots_keep_persistent_id_entity_mapping() {
    let mut world = world();
    let first = record("part:1", "part", "Outdoor enclosure");
    reconcile_snapshot(&mut world, snapshot(vec![first.clone()])).unwrap();
    let entity = world.resource::<RecordIndex>().0["part:1"];
    reconcile_snapshot(
        &mut world,
        snapshot(vec![
            first,
            record("machine:2", "machine", "Synthetic press"),
        ]),
    )
    .unwrap();
    assert_eq!(world.resource::<RecordIndex>().0["part:1"], entity);
    assert_eq!(world.query::<&DomainRecord>().iter(&world).count(), 2);
    assert_eq!(summary(&mut world)["records_by_kind"]["machine"], 1);
}

#[test]
fn changes_to_immutable_identity_are_rejected_without_partial_insert() {
    let mut world = world();
    reconcile_snapshot(
        &mut world,
        snapshot(vec![record("part:1", "part", "Original")]),
    )
    .unwrap();
    let result = reconcile_snapshot(
        &mut world,
        snapshot(vec![
            record("part:2", "part", "New"),
            record("part:1", "part", "Changed"),
        ]),
    );
    assert!(result.unwrap_err().contains("Immutable record changed"));
    assert_eq!(world.resource::<RecordIndex>().0.len(), 1);
    assert!(!world.resource::<RecordIndex>().0.contains_key("part:2"));
}

#[test]
fn duplicate_persistent_ids_are_rejected_before_projection() {
    let mut world = world();
    let duplicate = record("part:1", "part", "Original");
    assert!(reconcile_snapshot(&mut world, snapshot(vec![duplicate.clone(), duplicate])).is_err());
    assert_eq!(world.resource::<RecordIndex>().0.len(), 0);
}

#[test]
fn authoritative_snapshot_prunes_only_absent_entities() {
    let mut world = world();
    let retained = record("source:1", "source", "Sheet");
    reconcile_snapshot(
        &mut world,
        snapshot(vec![retained.clone(), record("part:2", "part", "Part")]),
    )
    .unwrap();
    reconcile_snapshot(&mut world, snapshot(vec![retained])).unwrap();
    assert_eq!(world.resource::<RecordIndex>().0.len(), 1);
    assert_eq!(world.query::<&DomainRecord>().iter(&world).count(), 1);
}

#[test]
fn corrupt_ledger_snapshot_is_not_presented_as_healthy_workspace() {
    let mut world = world();
    let mut invalid = snapshot(vec![record("part:1", "part", "Untrusted")]);
    invalid.integrity = json!({"valid":false,"failed_sequence":1});
    assert!(
        reconcile_snapshot(&mut world, invalid)
            .unwrap_err()
            .contains("integrity")
    );
    assert_eq!(world.resource::<RecordIndex>().0.len(), 0);
    assert!(world.resource::<RunnerState>().snapshot.is_none());
}

#[test]
fn backend_job_statuses_are_recognized_as_terminal() {
    use polyforge_runner::Job;
    for status in [
        "succeeded",
        "completed",
        "failed",
        "cancelled",
        "interrupted",
    ] {
        let job: Job = serde_json::from_value(
            json!({"id":"job:1","operation":"simulate_cure","status":status}),
        )
        .unwrap();
        assert!(job.terminal(), "{status}");
    }
    let job: Job = serde_json::from_value(
        json!({"id":"job:1","operation":"simulate_cure","status":"running"}),
    )
    .unwrap();
    assert!(!job.terminal());
}

#[test]
fn operation_registry_uses_only_advertised_available_capabilities() {
    let mut source = snapshot(Vec::new());
    source.extra.insert("operations".into(),json!(["import_geometry", "describe_polymer", "import_geometry",{"name":"run_gromacs","available":false},{"name":"fit_bayesian_model","available":true}]));
    assert_eq!(
        polyforge_runner::operation_names(Some(&source)),
        vec!["describe_polymer", "fit_bayesian_model", "import_geometry"]
    );
    assert!(polyforge_runner::operation_names(None).is_empty());
}

#[test]
fn missing_registry_does_not_advertise_locally_invented_operations() {
    assert!(polyforge_runner::operation_names(Some(&snapshot(Vec::new()))).is_empty());
}
