//! HTTP gateway client. Used only by the network thread.
use crate::programs::WorkflowRun;
use crate::{Job, WorkspaceSnapshot};
use reqwest::Url;
use reqwest::blocking::{Client, Response};
use serde::de::DeserializeOwned;
use serde_json::{Value, json};
use std::time::Duration;

pub struct GatewayClient {
    base: Url,
    client: Client,
}

impl GatewayClient {
    pub fn new(endpoint: &str) -> Result<Self, String> {
        Self::with_bearer(endpoint, None)
    }

    pub fn with_bearer(endpoint: &str, token: Option<&str>) -> Result<Self, String> {
        let headers = crate::credentials::headers(token)?;
        let mut base =
            Url::parse(endpoint).map_err(|error| format!("Invalid endpoint: {error}"))?;
        if !matches!(base.scheme(), "http" | "https") || base.host_str().is_none() {
            return Err("Endpoint must be an HTTP(S) URL".into());
        }
        if !base.username().is_empty()
            || base.password().is_some()
            || base.query().is_some()
            || base.fragment().is_some()
        {
            return Err("Endpoint must not contain credentials, query or fragment".into());
        }
        if token.is_some()
            && base.scheme() != "https"
            && !base.host_str().is_some_and(|host| {
                host == "localhost"
                    || host
                        .trim_start_matches('[')
                        .trim_end_matches(']')
                        .parse::<std::net::IpAddr>()
                        .is_ok_and(|ip| ip.is_loopback())
            })
        {
            return Err("Workspace credentials require HTTPS or loopback transport".into());
        }
        let path = format!("{}/", base.path().trim_end_matches('/'));
        base.set_path(&path);
        let client = Client::builder()
            .default_headers(headers)
            .connect_timeout(Duration::from_secs(3))
            .timeout(Duration::from_secs(15))
            .redirect(reqwest::redirect::Policy::none())
            .build()
            .map_err(|error| format!("Could not initialize HTTP client: {error}"))?;
        Ok(Self { base, client })
    }

    fn url(&self, path: &str) -> Result<Url, String> {
        self.base
            .join(path)
            .map_err(|error| format!("Invalid API path: {error}"))
    }

    fn decode<T: DeserializeOwned>(response: Response) -> Result<T, String> {
        let status = response.status();
        // Bound response memory: the workspace is a projection, not a trajectory store.
        use std::io::Read;
        let mut data = Vec::new();
        response
            .take(32 * 1024 * 1024 + 1)
            .read_to_end(&mut data)
            .map_err(|error| format!("Could not read gateway response: {error}"))?;
        if data.len() > 32 * 1024 * 1024 {
            return Err(
                "Workspace response exceeds 32 MiB; retain large artifacts outside the projection"
                    .into(),
            );
        }
        if !status.is_success() {
            let message = serde_json::from_slice::<Value>(&data)
                .ok()
                .and_then(|value| {
                    value
                        .get("error")
                        .and_then(Value::as_str)
                        .map(str::to_owned)
                })
                .unwrap_or_else(|| status.to_string());
            return Err(format!("Gateway returned {status}: {message}"));
        }
        serde_json::from_slice(&data).map_err(|error| format!("Invalid gateway JSON: {error}"))
    }

    pub fn snapshot(&self) -> Result<WorkspaceSnapshot, String> {
        let response = self
            .client
            .get(self.url("api/state")?)
            .send()
            .map_err(|error| format!("Workspace request failed: {error}"))?;
        Self::decode(response)
    }

    pub fn jobs(&self) -> Result<Vec<Job>, String> {
        let response = self
            .client
            .get(self.url("api/jobs")?)
            .send()
            .map_err(|error| format!("Jobs request failed: {error}"))?;
        let value: Value = Self::decode(response)?;
        let list = match value {
            Value::Array(_) => value,
            Value::Object(mut object) => object
                .remove("jobs")
                .ok_or("Jobs response has no jobs list")?,
            _ => return Err("Jobs response must contain a list".into()),
        };
        serde_json::from_value(list).map_err(|error| format!("Invalid jobs response: {error}"))
    }

    pub fn submit(&self, operation: &str, input: Value) -> Result<Job, String> {
        if !input.is_object() {
            return Err("Job input must be a JSON object".into());
        }
        let response = self
            .client
            .post(self.url("api/jobs")?)
            .json(&json!({"operation":operation,"input":input}))
            .send()
            .map_err(|error| format!("Job submission failed: {error}"))?;
        Self::decode(response)
    }

    pub fn cancel(&self, id: &str) -> Result<Job, String> {
        let mut url = self.url("api/jobs/")?;
        url.path_segments_mut()
            .map_err(|_| "Invalid jobs endpoint")?
            .pop_if_empty()
            .push(id)
            .push("cancel");
        let response = self
            .client
            .post(url)
            .json(&json!({}))
            .send()
            .map_err(|error| format!("Cancel request failed: {error}"))?;
        Self::decode(response)
    }

    pub fn run_workflow(&self, plan_id: &str) -> Result<WorkflowRun, String> {
        if plan_id.trim().is_empty() {
            return Err("Workflow execution requires a plan ID".into());
        }
        let response = self
            .client
            .post(self.url("api/workflows")?)
            .json(&json!({"plan_id":plan_id}))
            .send()
            .map_err(|error| format!("Workflow submission failed: {error}"))?;
        Self::decode(response)
    }

    pub fn cancel_workflow(&self, id: &str) -> Result<WorkflowRun, String> {
        if id.trim().is_empty() {
            return Err("Workflow cancellation requires a run ID".into());
        }
        let mut url = self.url("api/workflows/")?;
        url.path_segments_mut()
            .map_err(|_| "Invalid workflows endpoint")?
            .pop_if_empty()
            .push(id)
            .push("cancel");
        let response = self
            .client
            .post(url)
            .json(&json!({}))
            .send()
            .map_err(|error| format!("Workflow cancellation failed: {error}"))?;
        Self::decode(response)
    }
}
