//! Typed views of the backend's unified computational programs.
//!
//! These are immutable-ledger projections. A finished run does not imply a
//! qualified material or permission to change equipment.
use crate::WorkspaceSnapshot;
use serde::{Deserialize, Serialize};
use serde_json::Value;
use std::collections::{BTreeMap, HashSet};

#[derive(Clone, Debug, Deserialize, Serialize)]
pub struct ComputationalDomain {
    pub id: String,
    pub name: String,
    #[serde(default)]
    pub description: String,
    #[serde(default)]
    pub operations: Vec<String>,
}

#[derive(Clone, Debug, Deserialize, Serialize)]
pub struct ProgramStage {
    pub id: String,
    pub name: String,
    pub kind: String,
    #[serde(default)]
    pub depends_on: Vec<String>,
    pub status: String,
    #[serde(default)]
    pub output_record_id: Option<String>,
    #[serde(default)]
    pub check_record_id: Option<String>,
}

#[derive(Clone, Debug, Deserialize, Serialize)]
pub struct WorkflowRun {
    pub id: String,
    pub plan_id: String,
    pub status: String,
    #[serde(default)]
    pub nodes: BTreeMap<String, Value>,
    #[serde(flatten)]
    pub extra: BTreeMap<String, Value>,
}

impl WorkflowRun {
    pub fn active(&self) -> bool {
        matches!(self.status.as_str(), "queued" | "running")
    }

    pub fn terminal(&self) -> bool {
        matches!(
            self.status.as_str(),
            "succeeded" | "failed" | "cancelled" | "interrupted"
        )
    }
}

#[derive(Clone, Debug, Deserialize, Serialize)]
pub struct ComputationalProgram {
    pub id: String,
    pub name: String,
    pub objective: String,
    pub nature: String,
    pub status: String,
    #[serde(default)]
    pub compilation_id: Option<String>,
    #[serde(default)]
    pub workflow_plan_id: Option<String>,
    #[serde(default)]
    pub diagnostics: Vec<Value>,
    #[serde(default)]
    pub stages: Vec<ProgramStage>,
    #[serde(default)]
    pub latest_run: Option<WorkflowRun>,
    #[serde(default)]
    pub output_record_ids: Vec<String>,
    #[serde(default)]
    pub supersedes: Option<String>,
}

impl ComputationalProgram {
    pub fn active_run(&self) -> bool {
        self.latest_run.as_ref().is_some_and(WorkflowRun::active)
    }

    pub fn runnable(&self) -> bool {
        self.workflow_plan_id
            .as_ref()
            .is_some_and(|id| !id.trim().is_empty())
            && !self.active_run()
            && !matches!(self.status.as_str(), "draft" | "blocked" | "superseded")
    }
}

#[derive(Clone, Debug, Deserialize, Serialize)]
pub struct ComputationalPlatform {
    pub schema: String,
    pub product: String,
    #[serde(default)]
    pub domains: Vec<ComputationalDomain>,
    #[serde(default)]
    pub programs: Vec<ComputationalProgram>,
    #[serde(default)]
    pub counts: BTreeMap<String, usize>,
}

impl ComputationalPlatform {
    pub fn from_snapshot(snapshot: Option<&WorkspaceSnapshot>) -> Result<Option<Self>, String> {
        let Some(value) = snapshot.and_then(|snapshot| snapshot.extra.get("platform")) else {
            return Ok(None);
        };
        let platform: Self = serde_json::from_value(value.clone())
            .map_err(|error| format!("Invalid computational platform projection: {error}"))?;
        let mut programs = HashSet::new();
        let mut domains = HashSet::new();
        for domain in &platform.domains {
            if domain.id.trim().is_empty() || !domains.insert(&domain.id) {
                return Err("Computational domains need distinct nonempty IDs".into());
            }
        }
        for program in &platform.programs {
            if program.id.trim().is_empty() || !programs.insert(&program.id) {
                return Err("Computational programs need distinct nonempty IDs".into());
            }
            let mut stages = HashSet::new();
            for stage in &program.stages {
                if stage.id.trim().is_empty() || !stages.insert(&stage.id) {
                    return Err("Computational stages need distinct nonempty IDs".into());
                }
            }
        }
        Ok(Some(platform))
    }

    pub fn preferred_program(&self) -> Option<&ComputationalProgram> {
        let superseded: HashSet<_> = self
            .programs
            .iter()
            .filter_map(|program| program.supersedes.as_deref())
            .collect();
        self.programs
            .iter()
            .rev()
            .find(|program| !superseded.contains(program.id.as_str()))
            .or_else(|| self.programs.last())
    }
}
