//! POLYFORGE's shared Bevy application core.
//!
//! The ledger is authoritative. ECS entities are projections keyed by persistent
//! record IDs; network requests run on a separate thread, never the frame loop.

mod credentials;

use bevy::prelude::*;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::collections::{BTreeMap, HashMap, HashSet};
use std::num::NonZeroU8;
use std::sync::{Mutex, mpsc};
use std::time::{Duration, Instant};

pub mod client;
pub mod core;
#[cfg(feature = "desktop")]
pub mod desktop;
pub mod geometry;
pub mod operator;
#[cfg(feature = "desktop")]
pub mod operator_ui;
pub mod programs;
#[cfg(feature = "desktop")]
pub mod scene;
pub mod signal_analysis;

pub const PRODUCT: &str = "POLYFORGE";

/// Names advertised by the current gateway; no local capability is invented.
pub fn operation_names(snapshot: Option<&WorkspaceSnapshot>) -> Vec<String> {
    let mut operations = snapshot
        .and_then(|state| state.extra.get("operations"))
        .and_then(Value::as_array)
        .map(|values| {
            values
                .iter()
                .filter_map(|value| {
                    if value.get("available").and_then(Value::as_bool) == Some(false) {
                        return None;
                    }
                    value
                        .as_str()
                        .or_else(|| value.get("name").and_then(Value::as_str))
                        .filter(|name| !name.is_empty())
                        .map(str::to_owned)
                })
                .collect::<Vec<_>>()
        })
        .unwrap_or_default();
    operations.sort();
    operations.dedup();
    operations
}

#[derive(Clone, Debug, Deserialize, PartialEq, Serialize)]
pub struct Record {
    pub id: String,
    pub kind: String,
    #[serde(default)]
    pub created_at: String,
    pub payload: Value,
    #[serde(default)]
    pub parents: Vec<String>,
    #[serde(default)]
    pub hash: String,
}

impl Record {
    pub fn title(&self) -> String {
        ["name", "title", "property", "operation", "status"]
            .iter()
            .find_map(|key| self.payload.get(key).and_then(Value::as_str))
            .unwrap_or(&self.id)
            .to_owned()
    }

    pub fn nature(&self) -> &str {
        self.payload
            .get("nature")
            .and_then(Value::as_str)
            .unwrap_or("record")
    }
}

#[derive(Clone, Debug, Deserialize, Serialize)]
pub struct WorkspaceSnapshot {
    pub schema: String,
    pub records: Vec<Record>,
    #[serde(default)]
    pub integrity: Value,
    #[serde(flatten)]
    pub extra: BTreeMap<String, Value>,
}

#[derive(Clone, Debug, Deserialize, Serialize)]
pub struct Job {
    pub id: String,
    pub operation: String,
    pub status: String,
    #[serde(default)]
    pub input: Value,
    #[serde(default)]
    pub result_record_id: Option<String>,
    #[serde(default)]
    pub error: Option<String>,
    #[serde(flatten)]
    pub extra: BTreeMap<String, Value>,
}

impl Job {
    pub fn terminal(&self) -> bool {
        matches!(
            self.status.as_str(),
            "succeeded" | "completed" | "failed" | "cancelled" | "interrupted"
        )
    }
}

#[derive(Component, Clone, Debug)]
pub struct StableRecordId(pub String);

#[derive(Component, Clone, Debug)]
pub struct DomainRecord(pub Record);

#[derive(Component, Clone, Debug)]
pub struct PartView;
#[derive(Component, Clone, Debug)]
pub struct MachineView;
#[derive(Component, Clone, Debug)]
pub struct WorkOrderView;
#[derive(Component, Clone, Debug)]
pub struct EvidenceView;

#[derive(Resource, Default)]
pub struct RecordIndex(pub HashMap<String, Entity>);

#[derive(Resource)]
pub struct RunnerState {
    pub endpoint: String,
    pub snapshot: Option<WorkspaceSnapshot>,
    pub jobs: Vec<Job>,
    pub last_error: Option<String>,
    pub action_error: Option<String>,
    pub selected_record: Option<String>,
    pub submitted_job: Option<String>,
    pub submitted_workflow: Option<programs::WorkflowRun>,
    pub poll_pending: bool,
    pub last_poll: Instant,
    pub last_success: Option<Instant>,
    pub requests_pending: usize,
}

impl RunnerState {
    /// Routine polling does not block a separate user action. One outstanding
    /// poll is tracked separately; other pending requests deduplicate actions.
    pub fn user_action_pending(&self) -> bool {
        self.requests_pending
            .saturating_sub(usize::from(self.poll_pending))
            > 0
    }

    pub fn new(endpoint: String) -> Self {
        Self {
            endpoint,
            snapshot: None,
            jobs: Vec::new(),
            last_error: None,
            action_error: None,
            selected_record: None,
            submitted_job: None,
            submitted_workflow: None,
            poll_pending: false,
            last_poll: Instant::now() - Duration::from_secs(10),
            last_success: None,
            requests_pending: 0,
        }
    }
}

#[derive(Resource, Clone)]
pub struct RunnerOptions {
    pub headless: bool,
    pub once: bool,
    pub wait: bool,
    pub submit: Option<(String, Value)>,
    pub run_workflow: Option<String>,
    pub timeout: Duration,
    pub started: Instant,
    pub submission_sent: bool,
    pub output_written: bool,
}

impl Default for RunnerOptions {
    fn default() -> Self {
        Self {
            headless: true,
            once: false,
            wait: false,
            submit: None,
            run_workflow: None,
            timeout: Duration::from_secs(120),
            started: Instant::now(),
            submission_sent: false,
            output_written: false,
        }
    }
}

#[derive(Debug)]
pub enum Command {
    Poll,
    Submit { operation: String, input: Value },
    Cancel { id: String },
    RunWorkflow { plan_id: String },
    CancelWorkflow { id: String },
}

pub enum NetworkEvent {
    Snapshot(WorkspaceSnapshot, Vec<Job>),
    Submitted(Job),
    Cancelled(Job),
    WorkflowSubmitted(programs::WorkflowRun),
    WorkflowCancelled(programs::WorkflowRun),
    Failed {
        request: &'static str,
        error: String,
    },
}

#[derive(Resource)]
pub struct Gateway {
    sender: mpsc::SyncSender<Command>,
    receiver: Mutex<mpsc::Receiver<NetworkEvent>>,
}

impl Gateway {
    pub fn connect(endpoint: &str) -> Result<Self, String> {
        Self::connect_authenticated(endpoint, None)
    }

    pub fn connect_from_environment(endpoint: &str) -> Result<Self, String> {
        let token = credentials::environment_token()?;
        Self::connect_authenticated(endpoint, token.as_deref())
    }

    pub fn connect_authenticated(endpoint: &str, token: Option<&str>) -> Result<Self, String> {
        let client = client::GatewayClient::with_bearer(endpoint, token)?;
        let (sender, incoming) = mpsc::sync_channel(16);
        let (outgoing, receiver) = mpsc::sync_channel(16);
        std::thread::Builder::new()
            .name("polyforge-gateway".into())
            .spawn(move || {
                while let Ok(command) = incoming.recv() {
                    let response = match command {
                        Command::Poll => match client
                            .snapshot()
                            .and_then(|state| client.jobs().map(|jobs| (state, jobs)))
                        {
                            Ok((state, jobs)) => NetworkEvent::Snapshot(state, jobs),
                            Err(error) => NetworkEvent::Failed {
                                request: "poll",
                                error,
                            },
                        },
                        Command::Submit { operation, input } => {
                            match client.submit(&operation, input) {
                                Ok(job) => NetworkEvent::Submitted(job),
                                Err(error) => NetworkEvent::Failed {
                                    request: "submit",
                                    error,
                                },
                            }
                        }
                        Command::Cancel { id } => match client.cancel(&id) {
                            Ok(job) => NetworkEvent::Cancelled(job),
                            Err(error) => NetworkEvent::Failed {
                                request: "cancel",
                                error,
                            },
                        },
                        Command::RunWorkflow { plan_id } => match client.run_workflow(&plan_id) {
                            Ok(run) => NetworkEvent::WorkflowSubmitted(run),
                            Err(error) => NetworkEvent::Failed {
                                request: "run workflow",
                                error,
                            },
                        },
                        Command::CancelWorkflow { id } => match client.cancel_workflow(&id) {
                            Ok(run) => NetworkEvent::WorkflowCancelled(run),
                            Err(error) => NetworkEvent::Failed {
                                request: "cancel workflow",
                                error,
                            },
                        },
                    };
                    if outgoing.send(response).is_err() {
                        break;
                    }
                }
            })
            .map_err(|error| format!("Could not start gateway thread: {error}"))?;
        Ok(Self {
            sender,
            receiver: Mutex::new(receiver),
        })
    }

    pub fn send(&self, command: Command) -> Result<(), String> {
        self.sender
            .try_send(command)
            .map_err(|error| format!("Gateway command was not queued: {error}"))
    }
}

pub struct PolyforgeCorePlugin;

impl Plugin for PolyforgeCorePlugin {
    fn build(&self, app: &mut App) {
        app.init_resource::<RecordIndex>()
            .init_resource::<operator::OperatorWorkspace>()
            .add_systems(
                Update,
                (collect_network, schedule_requests, finish_headless).chain(),
            );
    }
}

/// Apply one authoritative snapshot atomically with respect to identity checks.
/// Repeated snapshots preserve entity IDs; a changed immutable record is rejected.
pub fn reconcile_snapshot(world: &mut World, snapshot: WorkspaceSnapshot) -> Result<(), String> {
    if snapshot.integrity.get("valid").and_then(Value::as_bool) == Some(false) {
        return Err("Workspace ledger integrity check failed".into());
    }
    let mut incoming = HashSet::new();
    for record in &snapshot.records {
        if record.id.is_empty() || !incoming.insert(record.id.clone()) {
            return Err("Workspace contains empty or duplicate record identifiers".into());
        }
        if let Some(entity) = world.resource::<RecordIndex>().0.get(&record.id) {
            let existing = world
                .get::<DomainRecord>(*entity)
                .ok_or("Record index refers to a missing ECS entity")?;
            if existing.0 != *record {
                return Err(format!("Immutable record changed: {}", record.id));
            }
        }
    }
    let removed: Vec<_> = world
        .resource::<RecordIndex>()
        .0
        .iter()
        .filter(|(id, _)| !incoming.contains(*id))
        .map(|(id, entity)| (id.clone(), *entity))
        .collect();
    for (id, entity) in removed {
        world.despawn(entity);
        world.resource_mut::<RecordIndex>().0.remove(&id);
    }
    for record in &snapshot.records {
        if world.resource::<RecordIndex>().0.contains_key(&record.id) {
            continue;
        }
        let mut entity = world.spawn((
            StableRecordId(record.id.clone()),
            DomainRecord(record.clone()),
        ));
        match record.kind.as_str() {
            "part" | "assembly" => {
                entity.insert(PartView);
            }
            "machine" => {
                entity.insert(MachineView);
            }
            "work_order" | "cycle" => {
                entity.insert(WorkOrderView);
            }
            "source" | "observation" | "inspection" | "decision" => {
                entity.insert(EvidenceView);
            }
            _ => {}
        }
        let entity_id = entity.id();
        world
            .resource_mut::<RecordIndex>()
            .0
            .insert(record.id.clone(), entity_id);
    }
    world.insert_resource(operator::OperatorWorkspace::from_snapshot(&snapshot));
    let mut state = world.resource_mut::<RunnerState>();
    state.snapshot = Some(snapshot);
    state.last_success = Some(Instant::now());
    state.last_error = None;
    Ok(())
}

fn collect_network(world: &mut World) {
    let received: Result<Vec<_>, String> = {
        let gateway = world.resource::<Gateway>();
        let result = gateway
            .receiver
            .lock()
            .map(|receiver| receiver.try_iter().collect())
            .map_err(|_| "Gateway receiver lock failed".to_owned());
        result
    };
    let events = match received {
        Ok(events) => events,
        Err(error) => {
            world.resource_mut::<RunnerState>().last_error = Some(error);
            return;
        }
    };
    for event in events {
        {
            let mut state = world.resource_mut::<RunnerState>();
            state.requests_pending = state.requests_pending.saturating_sub(1);
        }
        match event {
            NetworkEvent::Snapshot(snapshot, jobs) => {
                world.resource_mut::<RunnerState>().poll_pending = false;
                let latest_workflow = world
                    .resource::<RunnerState>()
                    .submitted_workflow
                    .as_ref()
                    .and_then(|prior| {
                        snapshot
                            .extra
                            .get("workflows")
                            .and_then(Value::as_array)
                            .and_then(|runs| {
                                runs.iter().find(|run| {
                                    run.get("id").and_then(Value::as_str) == Some(prior.id.as_str())
                                })
                            })
                            .and_then(|run| {
                                serde_json::from_value::<programs::WorkflowRun>(run.clone()).ok()
                            })
                    });
                match reconcile_snapshot(world, snapshot) {
                    Ok(()) => {
                        let mut state = world.resource_mut::<RunnerState>();
                        state.jobs = jobs;
                        if let Some(run) = latest_workflow {
                            state.submitted_workflow = Some(run);
                        }
                    }
                    Err(error) => world.resource_mut::<RunnerState>().last_error = Some(error),
                }
            }
            NetworkEvent::Submitted(job) => {
                let mut state = world.resource_mut::<RunnerState>();
                state.submitted_job = Some(job.id.clone());
                state.action_error = None;
                state.jobs.retain(|old| old.id != job.id);
                state.jobs.push(job);
                state.last_error = None;
                state.last_poll = Instant::now() - Duration::from_secs(10);
            }
            NetworkEvent::Cancelled(job) => {
                let mut state = world.resource_mut::<RunnerState>();
                state.jobs.retain(|old| old.id != job.id);
                state.jobs.push(job);
                state.last_poll = Instant::now() - Duration::from_secs(10);
            }
            NetworkEvent::WorkflowSubmitted(run) | NetworkEvent::WorkflowCancelled(run) => {
                let mut state = world.resource_mut::<RunnerState>();
                state.submitted_workflow = Some(run);
                state.action_error = None;
                state.last_error = None;
                state.last_poll = Instant::now() - Duration::from_secs(10);
            }
            NetworkEvent::Failed { request, error } => {
                let mut state = world.resource_mut::<RunnerState>();
                if request == "poll" {
                    state.poll_pending = false;
                }
                let message = format!("{request}: {error}");
                if request != "poll" {
                    state.action_error = Some(message.clone());
                }
                state.last_error = Some(message);
            }
        }
    }
}

fn schedule_requests(
    gateway: Res<Gateway>,
    mut state: ResMut<RunnerState>,
    mut options: ResMut<RunnerOptions>,
) {
    if !options.submission_sent {
        if let Some((operation, input)) = &options.submit {
            match gateway.send(Command::Submit {
                operation: operation.clone(),
                input: input.clone(),
            }) {
                Ok(()) => {
                    state.requests_pending += 1;
                    options.submission_sent = true;
                }
                Err(error) => state.last_error = Some(error),
            }
        } else if let Some(plan_id) = &options.run_workflow {
            match gateway.send(Command::RunWorkflow {
                plan_id: plan_id.clone(),
            }) {
                Ok(()) => {
                    state.requests_pending += 1;
                    options.submission_sent = true;
                }
                Err(error) => state.last_error = Some(error),
            }
        } else {
            options.submission_sent = true;
        }
    }
    if !state.poll_pending && state.last_poll.elapsed() >= Duration::from_millis(750) {
        match gateway.send(Command::Poll) {
            Ok(()) => {
                state.poll_pending = true;
                state.last_poll = Instant::now();
                state.requests_pending += 1;
            }
            Err(error) => state.last_error = Some(error),
        }
    }
}

pub fn summary(world: &mut World) -> Value {
    let counts = {
        let mut query = world.query::<&DomainRecord>();
        let mut counts = BTreeMap::<String, usize>::new();
        for record in query.iter(world) {
            *counts.entry(record.0.kind.clone()).or_default() += 1;
        }
        counts
    };
    let state = world.resource::<RunnerState>();
    let job = state
        .submitted_job
        .as_ref()
        .and_then(|id| state.jobs.iter().find(|job| &job.id == id));
    json!({
        "product": PRODUCT,
        "runner": "bevy/0.16.1",
        "mode": "headless",
        "endpoint": state.endpoint,
        "ecs_record_count": counts.values().sum::<usize>(),
        "records_by_kind": counts,
        "integrity": state.snapshot.as_ref().map(|snapshot| &snapshot.integrity),
        "jobs": state.jobs,
        "submitted_job": job,
        "submitted_workflow": state.submitted_workflow,
        "error": state.action_error.as_ref().or(state.last_error.as_ref()),
        "operator_view": world.get_resource::<operator::OperatorWorkspace>().map(|view| view.summary()),
        "qualification": "NOT_QUALIFIED"
    })
}

fn finish_headless(world: &mut World) {
    let options = world.resource::<RunnerOptions>();
    if !options.headless || !options.once || options.output_written {
        return;
    }
    let state = world.resource::<RunnerState>();
    let timed_out = options.started.elapsed() > options.timeout;
    let failed_request = state.last_error.is_some() || state.action_error.is_some();
    let mut failed = timed_out || failed_request;
    let finished = if options.run_workflow.is_some() {
        state.submitted_workflow.as_ref().is_some_and(|run| {
            if !options.wait {
                return state.snapshot.is_some();
            }
            if !run.terminal() {
                return false;
            }
            if run.status != "succeeded" {
                failed = true;
                return true;
            }
            run.nodes
                .values()
                .filter_map(|node| node.get("result_record_id").and_then(Value::as_str))
                .all(|id| world.resource::<RecordIndex>().0.contains_key(id))
                && state.snapshot.is_some()
        })
    } else if options.submit.is_some() {
        state
            .submitted_job
            .as_ref()
            .and_then(|id| state.jobs.iter().find(|job| &job.id == id))
            .is_some_and(|job| {
                if !options.wait {
                    return state.snapshot.is_some();
                }
                if !job.terminal() {
                    return false;
                }
                if !matches!(job.status.as_str(), "succeeded" | "completed") {
                    failed = true;
                    return true;
                }
                job.result_record_id
                    .as_ref()
                    .is_none_or(|id| world.resource::<RecordIndex>().0.contains_key(id))
                    && state.snapshot.is_some()
            })
    } else {
        state.snapshot.is_some()
    };
    if !finished && !failed {
        return;
    }
    if timed_out {
        world.resource_mut::<RunnerState>().last_error =
            Some("Runner timeout while awaiting workspace/job/workflow".into());
    }
    let output = summary(world);
    println!(
        "{}",
        serde_json::to_string_pretty(&output).expect("JSON values serialize")
    );
    world.resource_mut::<RunnerOptions>().output_written = true;
    world.send_event(if failed {
        AppExit::Error(NonZeroU8::new(1).expect("nonzero exit code"))
    } else {
        AppExit::Success
    });
}
