#[cfg(feature = "diagnostics")]
#[path = "../src/telemetry.rs"]
mod telemetry;

#[cfg(feature = "diagnostics")]
mod enabled {
    use super::telemetry;
    use polyforge_runner::core::sha256;
    use serde_json::{Value, json};
    use std::fs;
    use std::io::{Read, Write};
    use std::net::TcpListener;
    use std::path::{Path, PathBuf};
    use std::process::{Command, Output, Stdio};
    use std::sync::atomic::{AtomicUsize, Ordering};
    use std::time::{Duration, SystemTime, UNIX_EPOCH};
    use telemetry::{
        Diagnostics, MAX_FILE_BYTES, MAX_RECORD_BYTES, MAX_RECORDS, Operation, Outcome,
    };

    struct Temp(PathBuf);
    impl Temp {
        fn new() -> Self {
            static NEXT: AtomicUsize = AtomicUsize::new(0);
            let path = std::env::temp_dir().join(format!(
                "polyforge-telemetry-{}-{}-{}",
                std::process::id(),
                SystemTime::now()
                    .duration_since(UNIX_EPOCH)
                    .unwrap()
                    .as_nanos(),
                NEXT.fetch_add(1, Ordering::Relaxed)
            ));
            fs::create_dir(&path).unwrap();
            Self(path)
        }
        fn file(&self, name: &str) -> PathBuf {
            self.0.join(name)
        }
    }
    impl Drop for Temp {
        fn drop(&mut self) {
            let _ = fs::remove_dir_all(&self.0);
        }
    }

    fn command(temp: &Temp, sink: Option<&Path>) -> Command {
        let mut command = Command::new(env!("CARGO_BIN_EXE_polyforge-core"));
        command.current_dir(&temp.0);
        if let Some(sink) = sink {
            command.arg("--diagnostics-file").arg(sink);
        }
        command
    }

    fn stdio(temp: &Temp, sink: Option<&Path>, input: &[u8]) -> Output {
        let mut child = command(temp, sink)
            .arg("stdio")
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .spawn()
            .unwrap();
        child.stdin.take().unwrap().write_all(input).unwrap();
        child.wait_with_output().unwrap()
    }

    fn records(path: &Path) -> Vec<Value> {
        let data = fs::read(path).unwrap();
        assert!(data.is_empty() || data.ends_with(b"\n"));
        data.split(|b| *b == b'\n')
            .filter(|line| !line.is_empty())
            .map(|line| {
                assert!(line.len() + 1 <= MAX_RECORD_BYTES);
                serde_json::from_slice(line).unwrap()
            })
            .collect()
    }

    #[test]
    fn actual_sdk_emits_private_root_spans_and_explicit_resource() {
        let temp = Temp::new();
        let sink = temp.file("diagnostics.jsonl");
        let diagnostics = Diagnostics::open(&sink).unwrap();
        diagnostics
            .start(Operation::RunProgram)
            .finish(Outcome::Success, None);
        diagnostics
            .start(Operation::AssessGate)
            .finish(Outcome::Held, None);
        diagnostics
            .start(Operation::IngestEdge)
            .finish(Outcome::Error, Some("private body, recipe, URL"));
        let rows = records(&sink);
        assert_eq!(rows.len(), 3);
        assert_eq!(rows[0]["operation"], "run_program");
        assert_eq!(rows[1]["status"], "held");
        assert_eq!(rows[2]["error_code"], "operation_failed");
        for row in &rows {
            assert_eq!(row["schema"], telemetry::SCHEMA);
            assert_eq!(row["authoritative_evidence"], false);
            assert_eq!(row["sdk_version"], "0.32.1");
            assert_eq!(row["api_version"], "0.32.0");
            assert_eq!(row["resource"]["service.name"], "polyforge-core");
            assert_eq!(row["resource"]["telemetry.sdk.version"], "0.32.1");
            assert_eq!(row["instrumentation_scope"]["name"], "polyforge-core");
            let trace = row["trace_id"].as_str().unwrap();
            let span = row["span_id"].as_str().unwrap();
            assert_eq!(trace.len(), 32);
            assert_eq!(span.len(), 16);
            assert!(trace.bytes().all(|b| b.is_ascii_hexdigit()));
            assert_ne!(trace, "0".repeat(32));
            assert_eq!(row["correlation_id"], trace);
            assert!(row["started_at_unix_ns"].as_u64().unwrap() > 0);
            assert!(
                row["ended_at_unix_ns"].as_u64().unwrap()
                    >= row["started_at_unix_ns"].as_u64().unwrap()
            );
            assert!(row["elapsed_ns"].as_u64().is_some());
        }
        assert_ne!(rows[0]["correlation_id"], rows[1]["correlation_id"]);
        assert!(!fs::read_to_string(sink).unwrap().contains("private body"));
    }

    #[test]
    fn default_cli_has_no_diagnostic_file_and_keeps_json_stdio() {
        let temp = Temp::new();
        let output = stdio(
            &temp,
            None,
            b"{\"id\":7,\"tool\":\"unknown\",\"arguments\":{}}\n",
        );
        assert!(output.status.success());
        assert!(output.stderr.is_empty());
        let value: Value = serde_json::from_slice(&output.stdout).unwrap();
        assert_eq!(value["id"], 7);
        assert_eq!(value["error"]["code"], "unknown_tool");
        assert_eq!(fs::read_dir(&temp.0).unwrap().count(), 0);
    }

    #[test]
    fn stdio_diagnostics_do_not_leak_requests_environment_or_pollute_stdout() {
        let temp = Temp::new();
        let sink = temp.file("diagnostics.jsonl");
        let secret = "CONFIDENTIAL_formulation_customer_url_path_123";
        let input = format!(
            "{{\"id\":\"{secret}\",\"tool\":\"run_program\",\"arguments\":{{\"program_id\":\"{secret}\",\"timeout_s\":0}}}}\n"
        );
        let mut child = command(&temp, Some(&sink))
            .arg("stdio")
            .env("OTEL_RESOURCE_ATTRIBUTES", format!("secret={secret}"))
            .env("OTEL_SERVICE_NAME", secret)
            .env("OTEL_TRACES_SAMPLER", "always_off")
            .env(
                "OTEL_EXPORTER_OTLP_ENDPOINT",
                format!("https://{secret}.invalid"),
            )
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .spawn()
            .unwrap();
        child
            .stdin
            .take()
            .unwrap()
            .write_all(input.as_bytes())
            .unwrap();
        let output = child.wait_with_output().unwrap();
        assert!(output.status.success());
        assert!(output.stderr.is_empty());
        let response: Value = serde_json::from_slice(&output.stdout).unwrap();
        assert_eq!(response["id"], secret);
        assert_eq!(response["error"]["code"], "input_bound");
        let rows = records(&sink);
        assert_eq!(rows.len(), 1);
        assert_eq!(rows[0]["operation"], "run_program");
        assert_eq!(rows[0]["error_code"], "input_bound");
        let text = fs::read_to_string(sink).unwrap();
        assert!(!text.contains(secret));
        assert!(!text.contains("https://"));
    }

    #[test]
    fn append_preserves_original_bytes_and_does_not_truncate() {
        let temp = Temp::new();
        let sink = temp.file("diagnostics.jsonl");
        let input = b"{\"id\":1,\"tool\":\"unknown\",\"arguments\":{}}\n";
        assert!(stdio(&temp, Some(&sink), input).status.success());
        let first = fs::read(&sink).unwrap();
        assert!(stdio(&temp, Some(&sink), input).status.success());
        let all = fs::read(&sink).unwrap();
        assert!(all.starts_with(&first));
        assert!(all.len() > first.len());
        assert_eq!(records(&sink).len(), 2);
    }

    #[test]
    fn local_input_errors_emit_only_fixed_codes_for_both_file_commands() {
        let temp = Temp::new();
        let sink = temp.file("diagnostics.jsonl");
        let missing = temp.file("SECRET_customer_recipe_path");
        let output = command(&temp, Some(&sink))
            .arg("ingest-edge")
            .arg("--packet")
            .arg(&missing)
            .args([
                "--message-id",
                "SECRET_message",
                "--session-id",
                "SECRET_session",
                "--expected-interface-hash",
                "SECRET_hash",
            ])
            .output()
            .unwrap();
        assert!(!output.status.success());
        let output = command(&temp, Some(&sink))
            .arg("assess-gate")
            .arg("--input")
            .arg(&missing)
            .output()
            .unwrap();
        assert!(!output.status.success());
        let rows = records(&sink);
        assert_eq!(rows.len(), 2);
        assert_eq!(rows[0]["operation"], "ingest_edge");
        assert_eq!(rows[1]["operation"], "assess_gate");
        assert!(rows.iter().all(|r| r["error_code"] == "local_input_failed"));
        assert!(!fs::read_to_string(sink).unwrap().contains("SECRET"));
    }

    #[test]
    fn run_program_cli_emits_a_fixed_error_without_request_or_program_ids() {
        let temp = Temp::new();
        let sink = temp.file("diagnostics.jsonl");
        let output = command(&temp, Some(&sink))
            .args([
                "run-program",
                "--program-id",
                "SECRET_program",
                "--request-key",
            ])
            .arg("SECRET_request".repeat(20))
            .output()
            .unwrap();
        assert_eq!(output.status.code(), Some(1));
        let response: Value = serde_json::from_slice(&output.stdout).unwrap();
        assert_eq!(response["error"]["code"], "invalid_input");
        let rows = records(&sink);
        assert_eq!(rows.len(), 1);
        assert_eq!(rows[0]["operation"], "run_program");
        assert_eq!(rows[0]["error_code"], "invalid_input");
        assert!(!fs::read_to_string(sink).unwrap().contains("SECRET"));
    }

    fn ready_gate_server() -> (String, std::thread::JoinHandle<()>) {
        let listener = TcpListener::bind("127.0.0.1:0").unwrap();
        listener.set_nonblocking(true).unwrap();
        let endpoint = format!("http://{}", listener.local_addr().unwrap());
        fn canonical(id: &str, kind: &str, payload: Value) -> Vec<u8> {
            serde_json::to_vec(&json!({"id":id,"kind":kind,"created_at":"2026-01-01T00:00:00Z","payload":payload,"parents":[],"previous_hash":"0".repeat(64)})).unwrap()
        }
        let policy = canonical("policy1", "procurement_gate_policy", json!({}));
        let features = canonical("features1", "material_feature_table", json!({}));
        let payload = json!({"status":"ready_for_toll_review","ready_for_toll_review":true,"procurement_authorized":false,"machine_write_enabled":false});
        let gate = canonical("gate1", "procurement_gate_assessment", payload.clone());
        let mut record: Value = serde_json::from_slice(&gate).unwrap();
        record["hash"] = json!(sha256(&gate));
        let post = serde_json::to_vec(&json!({"record":record,"result":payload})).unwrap();
        let responses = vec![
            ("/api/records/policy1/canonical", policy, true),
            ("/api/records/features1/canonical", features, true),
            ("/api/operations/assess_procurement_gate", post, false),
            ("/api/records/gate1/canonical", gate, true),
        ];
        let thread = std::thread::spawn(move || {
            for (path, body, hashed) in responses {
                let deadline = std::time::Instant::now() + Duration::from_secs(5);
                let mut stream = loop {
                    match listener.accept() {
                        Ok((stream, _)) => break stream,
                        Err(error) if error.kind() == std::io::ErrorKind::WouldBlock => {
                            assert!(std::time::Instant::now() < deadline, "Expected {path}");
                            std::thread::sleep(Duration::from_millis(2));
                        }
                        Err(error) => panic!("{error}"),
                    }
                };
                stream
                    .set_read_timeout(Some(Duration::from_secs(3)))
                    .unwrap();
                let mut request = Vec::new();
                let mut chunk = [0u8; 4096];
                while !request.windows(4).any(|b| b == b"\r\n\r\n") {
                    let n = stream.read(&mut chunk).unwrap();
                    assert!(n > 0);
                    request.extend_from_slice(&chunk[..n]);
                }
                assert_eq!(
                    String::from_utf8_lossy(&request)
                        .lines()
                        .next()
                        .unwrap()
                        .split_whitespace()
                        .nth(1)
                        .unwrap(),
                    path
                );
                let mut head = format!(
                    "HTTP/1.1 200 OK\r\nContent-Length: {}\r\nConnection: close\r\n",
                    body.len()
                );
                if hashed {
                    head.push_str(&format!("X-Record-SHA256: {}\r\n", sha256(&body)));
                }
                head.push_str("\r\n");
                stream.write_all(head.as_bytes()).unwrap();
                stream.write_all(&body).unwrap();
            }
        });
        (endpoint, thread)
    }

    #[test]
    fn unsafe_sink_does_not_change_a_successful_authoritative_gate_result() {
        let temp = Temp::new();
        let input = temp.file("gate.json");
        fs::write(&input,serde_json::to_vec(&json!({"policy_id":"policy1","feature_table_id":"features1","as_of":"2026-10-28T00:00:00Z"})).unwrap()).unwrap();
        // A directory is never an append target; the actual core API flow still completes.
        let (endpoint, thread) = ready_gate_server();
        let output = command(&temp, Some(&temp.0))
            .arg("--endpoint")
            .arg(endpoint)
            .arg("assess-gate")
            .arg("--input")
            .arg(input)
            .output()
            .unwrap();
        thread.join().unwrap();
        assert!(output.status.success());
        let response: Value = serde_json::from_slice(&output.stdout).unwrap();
        assert_eq!(response["ok"], true);
        assert_eq!(response["result"]["status"], "ready_for_review");
        assert!(
            String::from_utf8(output.stderr)
                .unwrap()
                .contains("diagnostic_nonregular_rejected")
        );
    }

    #[test]
    fn successful_authoritative_cli_emits_an_actual_sdk_success_span() {
        let temp = Temp::new();
        let input = temp.file("gate.json");
        let sink = temp.file("diagnostics.jsonl");
        fs::write(&input,serde_json::to_vec(&json!({"policy_id":"policy1","feature_table_id":"features1","as_of":"2026-10-28T00:00:00Z"})).unwrap()).unwrap();
        let (endpoint, thread) = ready_gate_server();
        let output = command(&temp, Some(&sink))
            .arg("--endpoint")
            .arg(endpoint)
            .arg("assess-gate")
            .arg("--input")
            .arg(input)
            .output()
            .unwrap();
        thread.join().unwrap();
        assert!(output.status.success());
        assert!(output.stderr.is_empty());
        let response: Value = serde_json::from_slice(&output.stdout).unwrap();
        assert_eq!(response["ok"], true);
        let rows = records(&sink);
        assert_eq!(rows.len(), 1);
        assert_eq!(rows[0]["status"], "success");
        assert_eq!(rows[0]["operation"], "assess_gate");
        assert_eq!(rows[0]["error_code"], Value::Null);
    }

    #[test]
    fn file_and_record_limits_preserve_existing_bytes_and_report_failure() {
        let temp = Temp::new();
        let sink = temp.file("diagnostics.jsonl");
        let input = b"{\"id\":1,\"tool\":\"unknown\",\"arguments\":{}}\n";
        assert!(stdio(&temp, Some(&sink), input).status.success());
        let one = fs::read(&sink).unwrap();
        let full = one.repeat(MAX_RECORDS);
        assert!((full.len() as u64) < MAX_FILE_BYTES);
        fs::write(&sink, &full).unwrap();
        let output = stdio(&temp, Some(&sink), input);
        assert!(output.status.success());
        assert!(
            String::from_utf8(output.stderr)
                .unwrap()
                .contains("diagnostic_record_limit")
        );
        assert_eq!(fs::read(&sink).unwrap(), full);
        let oversized = vec![b'x'; MAX_FILE_BYTES as usize + 1];
        fs::write(&sink, &oversized).unwrap();
        let output = stdio(&temp, Some(&sink), input);
        assert!(output.status.success());
        assert!(
            String::from_utf8(output.stderr)
                .unwrap()
                .contains("diagnostic_file_byte_limit")
        );
        assert_eq!(fs::read(sink).unwrap(), oversized);
    }

    #[test]
    fn malformed_existing_log_is_never_modified() {
        let temp = Temp::new();
        let sink = temp.file("diagnostics.jsonl");
        let original = b"Unrelated original evidence.\n";
        fs::write(&sink, original).unwrap();
        let output = stdio(
            &temp,
            Some(&sink),
            b"{\"id\":1,\"tool\":\"unknown\",\"arguments\":{}}\n",
        );
        assert!(output.status.success());
        assert!(
            String::from_utf8(output.stderr)
                .unwrap()
                .contains("diagnostic_existing_format_invalid")
        );
        assert_eq!(fs::read(sink).unwrap(), original);
    }

    #[cfg(unix)]
    #[test]
    fn symlinks_special_files_and_changed_names_are_rejected_without_writes() {
        use std::os::unix::fs::symlink;
        let temp = Temp::new();
        let original = temp.file("original");
        fs::write(&original, b"preserve").unwrap();
        let link = temp.file("link");
        symlink(&original, &link).unwrap();
        assert!(Diagnostics::open(&link).is_err());
        assert!(Diagnostics::open(Path::new("/dev/null")).is_err());
        let linked_dir = temp.file("linked-dir");
        symlink(&temp.0, &linked_dir).unwrap();
        assert!(Diagnostics::open(&linked_dir.join("new-file")).is_err());
        assert!(!temp.file("new-file").exists());
        let sink = temp.file("diagnostics.jsonl");
        let diagnostics = Diagnostics::open(&sink).unwrap();
        let moved = temp.file("moved.jsonl");
        fs::rename(&sink, &moved).unwrap();
        symlink(&original, &sink).unwrap();
        diagnostics
            .start(Operation::StdioRequest)
            .finish(Outcome::Success, None);
        assert_eq!(fs::read(original).unwrap(), b"preserve");
        assert!(fs::read(moved).unwrap().is_empty());
        let output = stdio(
            &temp,
            Some(&link),
            b"{\"id\":1,\"tool\":\"unknown\",\"arguments\":{}}\n",
        );
        assert!(output.status.success());
        assert!(
            String::from_utf8(output.stderr)
                .unwrap()
                .contains("diagnostic_symlink_rejected")
        );
    }

    #[test]
    fn busy_sink_reports_failure_without_blocking_or_overwriting() {
        let temp = Temp::new();
        let sink = temp.file("diagnostics.jsonl");
        let file = fs::File::create(&sink).unwrap();
        file.lock().unwrap();
        let output = stdio(
            &temp,
            Some(&sink),
            b"{\"id\":1,\"tool\":\"unknown\",\"arguments\":{}}\n",
        );
        assert!(output.status.success());
        assert!(
            String::from_utf8(output.stderr)
                .unwrap()
                .contains("diagnostic_sink_busy")
        );
        assert!(fs::read(&sink).unwrap().is_empty());
        file.unlock().unwrap();
    }
}

#[cfg(not(feature = "diagnostics"))]
#[test]
fn selected_diagnostics_on_an_uncompiled_binary_fails_before_the_operation() {
    use std::process::Command;
    use std::time::{SystemTime, UNIX_EPOCH};
    let path = std::env::temp_dir().join(format!(
        "polyforge-uncompiled-diagnostics-{}-{}.jsonl",
        std::process::id(),
        SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos()
    ));
    let output = Command::new(env!("CARGO_BIN_EXE_polyforge-core"))
        .arg("--diagnostics-file")
        .arg(&path)
        .args([
            "--endpoint",
            "invalid-endpoint-before-any-operation",
            "stdio",
        ])
        .output()
        .unwrap();
    assert_eq!(output.status.code(), Some(1));
    let value: serde_json::Value = serde_json::from_slice(&output.stdout).unwrap();
    assert_eq!(value["error"]["code"], "diagnostics_not_compiled");
    assert!(
        String::from_utf8(output.stderr)
            .unwrap()
            .contains("diagnostics_not_compiled")
    );
    assert!(!path.exists());
}
