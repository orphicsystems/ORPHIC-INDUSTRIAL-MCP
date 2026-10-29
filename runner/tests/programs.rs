use polyforge_runner::client::GatewayClient;
use polyforge_runner::programs::ComputationalPlatform;
use polyforge_runner::{RunnerState, WorkspaceSnapshot};
use serde_json::{Value, json};
use std::io::{Read, Write};
use std::net::TcpListener;
use std::sync::{
    Arc,
    atomic::{AtomicBool, Ordering},
};
use std::time::{Duration, Instant};

#[test]
fn routine_polling_keeps_actions_available_but_pending_actions_are_deduplicated() {
    let mut state = RunnerState::new("http://127.0.0.1:8080".into());
    assert!(!state.user_action_pending());
    state.poll_pending = true;
    state.requests_pending = 1;
    assert!(
        !state.user_action_pending(),
        "A routine refresh must not disable program controls"
    );
    state.requests_pending = 2;
    assert!(
        state.user_action_pending(),
        "A submission alongside a poll must deduplicate another action"
    );
    state.poll_pending = false;
    state.requests_pending = 1;
    assert!(
        state.user_action_pending(),
        "A submission remains pending after a poll completes"
    );
    state.poll_pending = true;
    state.requests_pending = 0;
    assert!(
        !state.user_action_pending(),
        "An already collected poll must not underflow the pending counter"
    );
}

fn snapshot(platform: Option<Value>) -> WorkspaceSnapshot {
    let mut value =
        json!({"schema":"polyforge.workspace/0.1","records":[],"integrity":{"valid":true}});
    if let Some(platform) = platform {
        value["platform"] = platform;
    }
    serde_json::from_value(value).unwrap()
}

fn program(id: &str, status: &str) -> Value {
    json!({"id":id,"name":"Material research control","objective":"Connect declared evidence and computation", "nature":"synthetic","status":status,
        "workflow_plan_id":"workflow_plan:sealed","stages":[{"id":"research","name":"Property discovery","kind":"material_research","status":"pending","depends_on":[]}],
        "output_record_ids":[],"diagnostics":[]})
}

fn platform(programs: Vec<Value>) -> Value {
    json!({"schema":"polyforge.computational_platform/0.1","product":"POLYFORGE",
        "domains":[{"id":"materials","name":"Material research","description":"Typed features and models","operations":["transform_materials"]}],
        "programs":programs,"counts":{"programs":1,"active_programs":1,"domains":1,"operations":1}})
}

#[test]
fn older_workspace_without_program_projection_is_not_faked() {
    assert!(
        ComputationalPlatform::from_snapshot(Some(&snapshot(None)))
            .unwrap()
            .is_none()
    );
    assert!(
        ComputationalPlatform::from_snapshot(None)
            .unwrap()
            .is_none()
    );
}

#[test]
fn projection_preserves_exact_stage_outputs_and_domain_capabilities() {
    let mut row = program("computational_program:one", "succeeded");
    row["stages"][0]["status"] = json!("succeeded");
    row["stages"][0]["output_record_id"] = json!("discovery_decision:exact");
    row["stages"][0]["check_record_id"] = json!("program_result_check:exact");
    row["latest_run"] = json!({"id":"workflow_run:exact","plan_id":"workflow_plan:sealed","status":"succeeded","latest_event_id":"workflow_event:exact"});
    let view = ComputationalPlatform::from_snapshot(Some(&snapshot(Some(platform(vec![row])))))
        .unwrap()
        .unwrap();
    assert_eq!(view.domains[0].operations, vec!["transform_materials"]);
    assert_eq!(
        view.programs[0].stages[0].output_record_id.as_deref(),
        Some("discovery_decision:exact")
    );
    assert_eq!(
        view.programs[0].stages[0].check_record_id.as_deref(),
        Some("program_result_check:exact")
    );
    assert_eq!(
        view.programs[0].latest_run.as_ref().unwrap().extra["latest_event_id"],
        "workflow_event:exact"
    );
    assert!(view.programs[0].runnable());
}

#[test]
fn draft_blocked_and_active_programs_do_not_offer_another_execution() {
    for status in ["draft", "blocked", "superseded"] {
        let view =
            ComputationalPlatform::from_snapshot(Some(&snapshot(Some(platform(vec![program(
                "program:one",
                status,
            )])))))
            .unwrap()
            .unwrap();
        assert!(!view.programs[0].runnable());
    }
    for status in ["queued", "running"] {
        let mut row = program("program:one", "ready");
        row["latest_run"] =
            json!({"id":"run:one","plan_id":"workflow_plan:sealed","status":status});
        let view = ComputationalPlatform::from_snapshot(Some(&snapshot(Some(platform(vec![row])))))
            .unwrap()
            .unwrap();
        assert!(!view.programs[0].runnable());
        assert!(view.programs[0].active_run());
    }
}

#[test]
fn current_revision_is_preferred_without_mutating_historical_programs() {
    let first = program("program:first", "succeeded");
    let mut second = program("program:second", "draft");
    second["supersedes"] = json!("program:first");
    let view =
        ComputationalPlatform::from_snapshot(Some(&snapshot(Some(platform(vec![second, first])))))
            .unwrap()
            .unwrap();
    assert_eq!(view.preferred_program().unwrap().id, "program:second");
    assert_eq!(view.programs.len(), 2);
}

#[test]
fn duplicate_identity_and_malformed_projection_are_errors() {
    let first = program("program:first", "ready");
    assert!(
        ComputationalPlatform::from_snapshot(Some(&snapshot(Some(platform(vec![
            first.clone(),
            first.clone()
        ])))))
        .is_err()
    );
    let mut duplicate_stage = first;
    let stage = duplicate_stage["stages"][0].clone();
    duplicate_stage["stages"]
        .as_array_mut()
        .unwrap()
        .push(stage);
    assert!(
        ComputationalPlatform::from_snapshot(Some(&snapshot(Some(platform(vec![
            duplicate_stage
        ])))))
        .is_err()
    );
    assert!(
        ComputationalPlatform::from_snapshot(Some(&snapshot(Some(json!({"programs":null})))))
            .is_err()
    );
}

fn read_request(stream: &mut std::net::TcpStream) -> Option<String> {
    stream
        .set_read_timeout(Some(Duration::from_secs(5)))
        .unwrap();
    let mut bytes = Vec::new();
    let mut buffer = [0; 4096];
    loop {
        let read = match stream.read(&mut buffer) {
            Ok(0) => return None,
            Ok(read) => read,
            Err(error) if error.kind() == std::io::ErrorKind::ConnectionReset => return None,
            Err(error) => panic!("{error}"),
        };
        bytes.extend_from_slice(&buffer[..read]);
        if let Some(index) = bytes.windows(4).position(|part| part == b"\r\n\r\n") {
            let headers = String::from_utf8_lossy(&bytes[..index]);
            let length = headers
                .lines()
                .find_map(|line| {
                    line.split_once(':')
                        .filter(|(name, _)| name.eq_ignore_ascii_case("content-length"))
                        .map(|(_, value)| value.trim().parse::<usize>().unwrap())
                })
                .unwrap_or(0);
            if bytes.len() >= index + 4 + length {
                return Some(String::from_utf8(bytes).unwrap());
            }
        }
    }
}

fn serve_once(status: &str, body: &str) -> (String, std::thread::JoinHandle<String>) {
    let listener = TcpListener::bind("127.0.0.1:0").unwrap();
    let endpoint = format!("http://{}", listener.local_addr().unwrap());
    let response = format!(
        "HTTP/1.1 {status}\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{body}",
        body.len()
    );
    let thread = std::thread::spawn(move || {
        let (mut stream, _) = listener.accept().unwrap();
        let request = read_request(&mut stream).expect("An HTTP request should be sent");
        stream.write_all(response.as_bytes()).unwrap();
        request
    });
    (endpoint, thread)
}

#[test]
fn run_workflow_uses_the_existing_http_runtime_and_preserves_its_run_identity() {
    let (endpoint, thread) = serve_once(
        "202 Accepted",
        r#"{"id":"workflow_run:one","plan_id":"workflow_plan:one","status":"queued","nodes":{}}"#,
    );
    let run = GatewayClient::new(&endpoint)
        .unwrap()
        .run_workflow("workflow_plan:one")
        .unwrap();
    assert_eq!(run.id, "workflow_run:one");
    assert!(run.active());
    let request = thread.join().unwrap();
    assert!(request.starts_with("POST /api/workflows HTTP/1.1"));
    let body: Value = serde_json::from_str(request.split_once("\r\n\r\n").unwrap().1).unwrap();
    assert_eq!(body, json!({"plan_id":"workflow_plan:one"}));
}

#[test]
fn workflow_cancellation_encodes_the_entire_id_as_one_path_segment() {
    let (endpoint, thread) = serve_once(
        "201 Created",
        r#"{"id":"workflow_run:run/with space","plan_id":"workflow_plan:one","status":"running","cancellation_requested":true}"#,
    );
    let run = GatewayClient::new(&endpoint)
        .unwrap()
        .cancel_workflow("workflow_run:run/with space")
        .unwrap();
    assert_eq!(run.extra["cancellation_requested"], true);
    assert!(
        thread
            .join()
            .unwrap()
            .starts_with("POST /api/workflows/workflow_run:run%2Fwith%20space/cancel HTTP/1.1")
    );
}

#[test]
fn rejected_workflow_is_preserved_as_an_error() {
    let (endpoint, thread) = serve_once(
        "422 Unprocessable Entity",
        r#"{"error":"Workflow requires a ready plan"}"#,
    );
    let error = GatewayClient::new(&endpoint)
        .unwrap()
        .run_workflow("workflow_plan:blocked")
        .unwrap_err();
    assert!(error.contains("422"));
    assert!(error.contains("ready plan"));
    thread.join().unwrap();
}

#[test]
fn job_cancellation_uses_one_encoded_path_segment_without_an_empty_prefix() {
    let (endpoint, thread) = serve_once(
        "201 Created",
        r#"{"id":"job:one/with space","operation":"simulate_cure","status":"cancelled"}"#,
    );
    let job = GatewayClient::new(&endpoint)
        .unwrap()
        .cancel("job:one/with space")
        .unwrap();
    assert_eq!(job.status, "cancelled");
    let request = thread.join().unwrap();
    assert!(request.starts_with("POST /api/jobs/job:one%2Fwith%20space/cancel HTTP/1.1"));
    assert_eq!(request.split_once("\r\n\r\n").unwrap().1, "{}");
}

fn runner_backend(
    workflow_status: &str,
    reject: bool,
) -> (String, Arc<AtomicBool>, std::thread::JoinHandle<()>) {
    let listener = TcpListener::bind("127.0.0.1:0").unwrap();
    listener.set_nonblocking(true).unwrap();
    let endpoint = format!("http://{}", listener.local_addr().unwrap());
    let stopped = Arc::new(AtomicBool::new(false));
    let control = stopped.clone();
    let workflow = json!({"id":"workflow_run:one","plan_id":"workflow_plan:one","status":workflow_status,
        "nodes":{"compute":{"status":workflow_status,"result_record_id":"result:one"}}});
    let thread = std::thread::spawn(move || {
        let deadline = Instant::now() + Duration::from_secs(10);
        while !control.load(Ordering::SeqCst) && Instant::now() < deadline {
            match listener.accept() {
                Ok((mut stream, _)) => {
                    // The exiting native process can close an already accepted
                    // polling connection before sending its request bytes.
                    let Some(request) = read_request(&mut stream) else {
                        continue;
                    };
                    let (status, body) = if request.starts_with("POST /api/workflows ") {
                        if reject {
                            (
                                "422 Unprocessable Entity",
                                json!({"error":"Blocked computational plan"}),
                            )
                        } else {
                            ("202 Accepted", workflow.clone())
                        }
                    } else if request.starts_with("GET /api/state ") {
                        (
                            "200 OK",
                            json!({"schema":"polyforge.workspace/0.1","records":[{"id":"result:one","kind":"program_result_check","payload":{"status":"passed","nature":"synthetic"}}],"integrity":{"valid":true},"workflows":[workflow]}),
                        )
                    } else if request.starts_with("GET /api/jobs ") {
                        ("200 OK", json!({"jobs":[]}))
                    } else {
                        panic!("Unexpected request: {request}")
                    };
                    let body = serde_json::to_string(&body).unwrap();
                    let response = format!(
                        "HTTP/1.1 {status}\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{body}",
                        body.len()
                    );
                    let _ = stream.write_all(response.as_bytes());
                }
                Err(error) if error.kind() == std::io::ErrorKind::WouldBlock => {
                    std::thread::sleep(Duration::from_millis(5))
                }
                Err(error) => panic!("{error}"),
            }
        }
    });
    (endpoint, stopped, thread)
}

#[test]
fn headless_runner_waits_for_the_workflow_and_retained_result_projection() {
    let (endpoint, stopped, thread) = runner_backend("succeeded", false);
    let output = std::process::Command::new(env!("CARGO_BIN_EXE_polyforge-runner"))
        .args([
            "--headless",
            "--once",
            "--endpoint",
            &endpoint,
            "--run-workflow",
            "workflow_plan:one",
            "--wait",
            "--timeout-seconds",
            "4",
        ])
        .output()
        .unwrap();
    stopped.store(true, Ordering::SeqCst);
    thread.join().unwrap();
    assert!(
        output.status.success(),
        "{}",
        String::from_utf8_lossy(&output.stderr)
    );
    let result: Value = serde_json::from_slice(&output.stdout).unwrap();
    assert_eq!(result["submitted_workflow"]["status"], "succeeded");
    assert_eq!(result["records_by_kind"]["program_result_check"], 1);
    assert_eq!(result["error"], Value::Null);
}

#[test]
fn headless_runner_propagates_failed_and_rejected_workflows_as_nonzero_exit() {
    for (status, reject) in [("failed", false), ("queued", true)] {
        let (endpoint, stopped, thread) = runner_backend(status, reject);
        let output = std::process::Command::new(env!("CARGO_BIN_EXE_polyforge-runner"))
            .args([
                "--headless",
                "--once",
                "--endpoint",
                &endpoint,
                "--run-workflow",
                "workflow_plan:one",
                "--wait",
                "--timeout-seconds",
                "4",
            ])
            .output()
            .unwrap();
        stopped.store(true, Ordering::SeqCst);
        thread.join().unwrap();
        assert!(!output.status.success());
        let result: Value = serde_json::from_slice(&output.stdout).unwrap();
        if reject {
            assert!(
                result["error"]
                    .as_str()
                    .unwrap()
                    .contains("Blocked computational plan")
            );
        } else {
            assert_eq!(result["submitted_workflow"]["status"], "failed");
        }
    }
}

#[test]
fn run_workflow_and_submit_are_mutually_exclusive() {
    let output = std::process::Command::new(env!("CARGO_BIN_EXE_polyforge-runner"))
        .args([
            "--headless",
            "--once",
            "--run-workflow",
            "workflow_plan:one",
            "--submit",
            "simulate_cure",
            "--input",
            "unused.json",
        ])
        .output()
        .unwrap();
    assert!(!output.status.success());
    assert!(String::from_utf8_lossy(&output.stderr).contains("cannot be used with"));
}
