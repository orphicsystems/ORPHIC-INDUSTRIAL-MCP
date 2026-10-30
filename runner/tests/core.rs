use polyforge_runner::core::{
    CoreClient, MAX_PACKET_BYTES, handle_stdio_request, parse_json_strict, read_bounded, sha256,
    validate_packet,
};
use serde_json::{Value, json};
use std::io::{Read, Write};
use std::net::TcpListener;
use std::time::{Duration, SystemTime, UNIX_EPOCH};

struct Reply {
    path: String,
    status: u16,
    body: Vec<u8>,
    headers: Vec<(String, String)>,
}

fn serve(replies: Vec<Reply>) -> (String, std::thread::JoinHandle<()>) {
    let listener = TcpListener::bind("127.0.0.1:0").unwrap();
    listener.set_nonblocking(true).unwrap();
    let endpoint = format!("http://{}", listener.local_addr().unwrap());
    let thread = std::thread::spawn(move || {
        for reply in replies {
            let deadline = std::time::Instant::now() + Duration::from_secs(5);
            let mut stream = loop {
                match listener.accept() {
                    Ok((stream, _)) => break stream,
                    Err(error) if error.kind() == std::io::ErrorKind::WouldBlock => {
                        assert!(
                            std::time::Instant::now() < deadline,
                            "Expected request {}",
                            reply.path
                        );
                        std::thread::sleep(Duration::from_millis(5));
                    }
                    Err(error) => panic!("{error}"),
                }
            };
            stream
                .set_read_timeout(Some(Duration::from_secs(3)))
                .unwrap();
            let mut request = Vec::new();
            let mut chunk = [0; 4096];
            while !request.windows(4).any(|x| x == b"\r\n\r\n") {
                let n = stream.read(&mut chunk).unwrap();
                assert!(n > 0);
                request.extend_from_slice(&chunk[..n]);
            }
            let head = String::from_utf8_lossy(&request);
            assert_eq!(
                head.lines()
                    .next()
                    .unwrap()
                    .split_whitespace()
                    .nth(1)
                    .unwrap(),
                reply.path
            );
            let mut headers = format!(
                "HTTP/1.1 {} Test\r\nContent-Length: {}\r\nConnection: close\r\n",
                reply.status,
                reply.body.len()
            );
            for (key, value) in reply.headers {
                headers.push_str(&format!("{key}: {value}\r\n"));
            }
            headers.push_str("\r\n");
            stream.write_all(headers.as_bytes()).unwrap();
            stream.write_all(&reply.body).unwrap();
        }
    });
    (endpoint, thread)
}

fn record_bytes(id: &str, kind: &str, payload: Value) -> Vec<u8> {
    serde_json::to_vec(&json!({"id":id,"kind":kind,"created_at":"2026-01-01T00:00:00+00:00","payload":payload,"parents":[],"previous_hash":"0".repeat(64)})).unwrap()
}

fn canonical(id: &str, kind: &str, payload: Value) -> Reply {
    let body = record_bytes(id, kind, payload);
    let hash = sha256(&body);
    Reply {
        path: format!("/api/records/{id}/canonical"),
        status: 200,
        body,
        headers: vec![("X-Record-SHA256".into(), hash)],
    }
}

fn full_record(bytes: &[u8]) -> Value {
    let mut value: Value = serde_json::from_slice(bytes).unwrap();
    value["hash"] = json!(sha256(bytes));
    value
}

fn json_reply(path: &str, value: Value) -> Reply {
    Reply {
        path: path.into(),
        status: 200,
        body: serde_json::to_vec(&value).unwrap(),
        headers: vec![],
    }
}

// Calendar generation for moving transport-bound fixtures, independent of the
// library's forward timestamp parser. Never requires a shell, Python or network.
fn current_timestamp() -> String {
    let seconds = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap()
        .as_secs() as i64;
    let z = seconds / 86400 + 719468;
    let era = z / 146097;
    let doe = z - era * 146097;
    let yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    let mut year = yoe + era * 400;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let day = doy - (153 * mp + 2) / 5 + 1;
    let month = mp + if mp < 10 { 3 } else { -9 };
    year += i64::from(month <= 2);
    let daytime = seconds % 86400;
    format!(
        "{year:04}-{month:02}-{day:02}T{:02}:{:02}:{:02}Z",
        daytime / 3600,
        daytime % 3600 / 60,
        daytime % 60
    )
}

fn packet() -> Value {
    let time = current_timestamp();
    json!({"schema":"polyforge.edge_gateway_packet/0.1","session_id":"session-1","interface_id":"interface-1","interface_hash":"a".repeat(64),"captured_at":time,
        "rows":[{"cycle_number":1,"started_at":time,"status":"completed","Pressure":45.0,"signal_metadata":{"Pressure":{"source_timestamp":time,"quality":"good","status_code":0,"calibration_status":"not_applicable"}}}]})
}

fn unused_client() -> CoreClient {
    CoreClient::new("http://127.0.0.1:1").unwrap()
}

#[test]
fn sha256_known_vectors() {
    assert_eq!(
        sha256(b"abc"),
        "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    );
    assert_eq!(
        sha256(b""),
        "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    );
}

#[test]
fn rejects_duplicate_json_keys_at_every_level_and_after_unescaping() {
    for bytes in [
        br#"{"a":1,"a":2}"#.as_slice(),
        br#"{"x":[{"a":1,"\u0061":2}]}"#.as_slice(),
    ] {
        assert!(
            parse_json_strict(bytes, 1024)
                .unwrap_err()
                .message
                .contains("Duplicate")
        );
    }
}

#[test]
fn strict_json_rejects_nonfinite_trailing_and_oversized_input() {
    for bytes in [b"NaN".as_slice(), b"Infinity", b"1e9999", b"{} {}", b""] {
        assert!(parse_json_strict(bytes, 1024).is_err());
    }
    assert!(parse_json_strict(b"{\"a\":1}", 4).is_err());
    assert!(read_bounded(&b"12345"[..], 4).is_err());
    assert_eq!(read_bounded(&b"1234"[..], 4).unwrap(), b"1234");
}

#[test]
fn parser_preserves_numbers_unicode_and_accepts_utf8_bom_without_hash_reencoding() {
    let value =
        parse_json_strict("\u{feff}{\"title\":\"é\",\"number\":1.25}".as_bytes(), 1024).unwrap();
    assert_eq!(value["title"], "é");
    assert_eq!(value["number"], 1.25);
}

#[test]
fn endpoint_policy_accepts_only_loopback_origins_without_proxy_credentials_or_paths() {
    for endpoint in [
        "http://127.0.0.1:8080",
        "http://127.8.9.10:8080/",
        "http://localhost:8080",
        "http://[::1]:8080",
        "https://localhost",
    ] {
        assert!(CoreClient::new(endpoint).is_ok(), "{endpoint}");
    }
    for endpoint in [
        "http://example.org",
        "http://192.168.1.1",
        "http://localhost.evil.invalid",
        "http://user:secret@localhost",
        "http://127.0.0.1/api",
        "http://127.0.0.1?x=1",
        "http://localhost/#fragment",
        "file:///tmp/state",
        "not a URL",
        "http://[::ffff:192.168.1.1]",
    ] {
        assert!(CoreClient::new(endpoint).is_err(), "{endpoint}");
    }
}

#[test]
fn accepts_a_bounded_source_timed_packet_and_retains_unknown_signal_quality() {
    let mut p = packet();
    p["rows"][0]["Pressure"] = Value::Null;
    p["rows"][0]["signal_metadata"]["Pressure"]["quality"] = json!("unknown");
    let raw = serde_json::to_vec(&p).unwrap();
    let parsed = validate_packet(&raw, "session-1", &"a".repeat(64)).unwrap();
    assert!(parsed.rows[0]["Pressure"].is_null());
    assert_eq!(
        parsed.rows[0]["signal_metadata"]["Pressure"]["quality"],
        "unknown"
    );
}

#[test]
fn explicit_null_quality_or_calibration_is_rejected_before_upload() {
    for field in ["quality", "calibration_status"] {
        let mut p = packet();
        p["rows"][0]["signal_metadata"]["Pressure"][field] = Value::Null;
        assert!(
            validate_packet(
                &serde_json::to_vec(&p).unwrap(),
                "session-1",
                &"a".repeat(64)
            )
            .is_err()
        );
    }
}

#[test]
fn rejects_packet_unknown_fields_wrong_identity_and_unsupported_numeric_values() {
    for mutation in [
        "unknown",
        "wrong_session",
        "wrong_hash",
        "bad_metadata",
        "bad_quality",
        "bad_code",
        "boolean_code",
        "bad_calibration",
    ] {
        let mut p = packet();
        match mutation {
            "unknown" => p["unknown"] = json!(true),
            "wrong_session" => p["session_id"] = json!("session-2"),
            "wrong_hash" => p["interface_hash"] = json!("b".repeat(64)),
            "bad_metadata" => p["rows"][0]["signal_metadata"]["Pressure"]["extra"] = json!(true),
            "bad_quality" => {
                p["rows"][0]["signal_metadata"]["Pressure"]["quality"] = json!("perfect")
            }
            "bad_code" => {
                p["rows"][0]["signal_metadata"]["Pressure"]["status_code"] = json!(4294967296_u64)
            }
            "boolean_code" => {
                p["rows"][0]["signal_metadata"]["Pressure"]["status_code"] = json!(false)
            }
            "bad_calibration" => {
                p["rows"][0]["signal_metadata"]["Pressure"]["calibration_status"] =
                    json!("certified")
            }
            _ => unreachable!(),
        }
        assert!(
            validate_packet(
                &serde_json::to_vec(&p).unwrap(),
                "session-1",
                &"a".repeat(64)
            )
            .is_err(),
            "{mutation}"
        );
    }
}

#[test]
fn rejects_credentials_and_write_fields_at_any_packet_depth() {
    for field in [
        "password",
        "Password",
        "authorization",
        "api_key",
        "write_parameters",
        "endpoint",
        "apply_machine_change",
        "machine_write_enabled",
    ] {
        let mut p = packet();
        p["rows"][0]["signal_metadata"]["Pressure"][field] = json!("forbidden");
        assert_eq!(
            validate_packet(
                &serde_json::to_vec(&p).unwrap(),
                "session-1",
                &"a".repeat(64)
            )
            .unwrap_err()
            .code,
            "forbidden_field"
        );
    }
}

#[test]
fn packet_timestamp_bounds_require_valid_calendar_and_timezone() {
    for time in [
        "2026-02-30T01:02:03Z",
        "2026-10-28T01:02:03",
        "2026-10-28T24:02:03Z",
        "2026-10-28T01:02:03+99:99",
        "1970-01-01T00:00:00Z",
        "9999-01-01T00:00:00Z",
    ] {
        let mut p = packet();
        p["captured_at"] = json!(time);
        assert!(
            validate_packet(
                &serde_json::to_vec(&p).unwrap(),
                "session-1",
                &"a".repeat(64)
            )
            .is_err(),
            "{time}"
        );
    }
}

#[test]
fn packet_row_count_and_size_are_bounded_before_network() {
    let mut p = packet();
    p["rows"] = json!([]);
    assert!(
        validate_packet(
            &serde_json::to_vec(&p).unwrap(),
            "session-1",
            &"a".repeat(64)
        )
        .is_err()
    );
    p["rows"] = json!(vec![packet()["rows"][0].clone(); 1001]);
    assert!(
        validate_packet(
            &serde_json::to_vec(&p).unwrap(),
            "session-1",
            &"a".repeat(64)
        )
        .is_err()
    );
    assert!(
        validate_packet(
            &vec![b' '; MAX_PACKET_BYTES + 1],
            "session-1",
            &"a".repeat(64)
        )
        .is_err()
    );
}

#[test]
fn verifies_the_exact_python_canonical_bytes_without_rust_float_serialization() {
    let body=br#"{"created_at":"2026-01-01T00:00:00+00:00","id":"r1","kind":"source","parents":[],"payload":{"float":1e-06,"label":"\u00e9"},"previous_hash":"0000000000000000000000000000000000000000000000000000000000000000"}"#.to_vec();
    let hash = sha256(&body);
    let (endpoint, thread) = serve(vec![Reply {
        path: "/api/records/r1/canonical".into(),
        status: 200,
        body,
        headers: vec![("X-Record-SHA256".into(), hash.clone())],
    }]);
    let record = CoreClient::new(&endpoint)
        .unwrap()
        .verified_record("r1")
        .unwrap();
    assert_eq!(record.hash, hash);
    assert_eq!(record.identity.payload["label"], "é");
    assert_eq!(record.identity.payload["float"], 0.000001);
    thread.join().unwrap();
}

#[test]
fn canonical_record_corruption_or_missing_digest_fails_closed() {
    for headers in [vec![("X-Record-SHA256".into(), "a".repeat(64))], vec![]] {
        let (endpoint, thread) = serve(vec![Reply {
            path: "/api/records/r1/canonical".into(),
            status: 200,
            body: record_bytes("r1", "source", json!({})),
            headers,
        }]);
        let error = CoreClient::new(&endpoint)
            .unwrap()
            .verified_record("r1")
            .unwrap_err();
        assert!(matches!(
            error.code.as_str(),
            "digest_mismatch" | "unverified_record"
        ));
        thread.join().unwrap();
    }
}

#[test]
fn canonical_record_identity_and_duplicate_keys_are_validated_after_hash() {
    let mut wrong = canonical("other", "source", json!({}));
    wrong.path = "/api/records/r1/canonical".into();
    let duplicate = br#"{"id":"r1","id":"r1"}"#.to_vec();
    let replies = [
        wrong,
        Reply {
            path: "/api/records/r1/canonical".into(),
            status: 200,
            headers: vec![("X-Record-SHA256".into(), sha256(&duplicate))],
            body: duplicate,
        },
    ];
    for reply in replies {
        let (endpoint, thread) = serve(vec![reply]);
        assert!(
            CoreClient::new(&endpoint)
                .unwrap()
                .verified_record("r1")
                .is_err()
        );
        thread.join().unwrap();
    }
}

#[test]
fn record_ids_are_encoded_as_a_single_url_segment() {
    let mut reply = canonical("record/one?x=1", "source", json!({}));
    reply.path = "/api/records/record%2Fone%3Fx=1/canonical".into();
    let (endpoint, thread) = serve(vec![reply]);
    CoreClient::new(&endpoint)
        .unwrap()
        .verified_record("record/one?x=1")
        .unwrap();
    thread.join().unwrap();
}

#[test]
fn artifact_bytes_are_checked_against_verified_identity_size_and_digest() {
    let content = b"original packet bytes".to_vec();
    let hash = sha256(&content);
    let (endpoint, thread) = serve(vec![
        canonical(
            "a1",
            "evidence_artifact",
            json!({"sha256":hash,"size_bytes":content.len()}),
        ),
        Reply {
            path: "/api/artifacts/a1/content".into(),
            status: 200,
            body: content.clone(),
            headers: vec![("X-Content-SHA256".into(), hash)],
        },
    ]);
    assert_eq!(
        CoreClient::new(&endpoint)
            .unwrap()
            .verified_artifact("a1")
            .unwrap(),
        content
    );
    thread.join().unwrap();
}

#[test]
fn artifact_corruption_fails_even_when_http_succeeds() {
    let original = b"original";
    let changed = b"tampered".to_vec();
    let hash = sha256(original);
    let (endpoint, thread) = serve(vec![
        canonical(
            "a1",
            "evidence_artifact",
            json!({"sha256":hash,"size_bytes":original.len()}),
        ),
        Reply {
            path: "/api/artifacts/a1/content".into(),
            status: 200,
            body: changed,
            headers: vec![("X-Content-SHA256".into(), hash)],
        },
    ]);
    assert_eq!(
        CoreClient::new(&endpoint)
            .unwrap()
            .verified_artifact("a1")
            .unwrap_err()
            .code,
        "digest_mismatch"
    );
    thread.join().unwrap();
}

#[test]
fn gateway_errors_keep_status_and_retained_failure_reference() {
    let (endpoint, thread) = serve(vec![Reply {
        path: "/api/records/r1/canonical".into(),
        status: 422,
        body: br#"{"error":"Denied source rights","result_record_id":"failure1"}"#.to_vec(),
        headers: vec![],
    }]);
    let error = CoreClient::new(&endpoint)
        .unwrap()
        .verified_record("r1")
        .unwrap_err();
    assert_eq!(error.http_status, Some(422));
    assert_eq!(error.message, "Denied source rights");
    assert_eq!(error.details.unwrap()["result_record_id"], "failure1");
    thread.join().unwrap();
}

#[test]
fn redirects_are_rejected_without_following_another_endpoint() {
    let (endpoint, thread) = serve(vec![Reply {
        path: "/api/records/r1/canonical".into(),
        status: 302,
        body: b"{}".to_vec(),
        headers: vec![("Location".into(), "http://example.org/secret".into())],
    }]);
    assert_eq!(
        CoreClient::new(&endpoint)
            .unwrap()
            .verified_record("r1")
            .unwrap_err()
            .http_status,
        Some(302)
    );
    thread.join().unwrap();
}

#[test]
fn stdio_exposes_only_fixed_tools_and_denies_unknown_or_duplicate_fields() {
    for request in [br#"{"id":1,"tool":"apply_machine_change","arguments":{}}"#.as_slice(),br#"{"id":1,"tool":"run_program","arguments":{"program_id":"p1","endpoint":"http://example.org"}}"#,br#"{"id":1,"tool":"run_program","arguments":{"program_id":"p1"},"shell":"pwd"}"#,br#"{"id":1,"tool":"run_program","arguments":{"program_id":"p1","program_id":"p2"}}"#] {
        let response=handle_stdio_request(&unused_client(),request);assert_eq!(response["ok"],false);assert!(response.get("error").is_some());
    }
}

#[test]
fn program_deadlines_and_request_keys_are_bounded_before_network() {
    let client = unused_client();
    for timeout in [0, 601, u64::MAX] {
        assert_eq!(
            client.run_program("p1", None, timeout).unwrap_err().code,
            "input_bound"
        );
    }
    assert!(client.run_program("p1", Some(" "), 10).is_err());
    assert!(
        client
            .run_program("p1", Some(&"x".repeat(129)), 10)
            .is_err()
    );
}

#[test]
fn gate_input_rejects_extra_authority_flags_and_invalid_time_without_api_writes() {
    let client = unused_client();
    for input in [
        json!({"policy_id":"p1","feature_table_id":"f1","as_of":"2026-01-01T00:00:00Z","procurement_authorized":true}),
        json!({"policy_id":"p1","feature_table_id":"f1","as_of":"2026-01-01"}),
        json!({"policy_id":"p1","feature_table_id":"f1","as_of":"2026-01-01T00:00:00Z","purpose":"commercial"}),
    ] {
        assert!(client.assess_gate(&input).is_err());
    }
}

#[test]
fn stdio_correlates_valid_id_on_a_bounded_tool_error() {
    let response=handle_stdio_request(&unused_client(),br#"{"id":"caller-7","tool":"run_program","arguments":{"program_id":"p1","timeout_s":601}}"#);
    assert_eq!(response["id"], "caller-7");
    assert_eq!(response["ok"], false);
    assert_eq!(response["error"]["code"], "input_bound");
}

#[test]
fn held_gate_is_returned_as_held_without_procurement_authority() {
    let payload = json!({"status":"hold_for_evidence","ready_for_toll_review":false,"procurement_authorized":false,"machine_write_enabled":false,"blocked_reasons":["prospective_model_evidence"]});
    let bytes = record_bytes("gate1", "procurement_gate_assessment", payload);
    let response = json!({"record":full_record(&bytes)});
    let (endpoint, thread) = serve(vec![
        canonical("policy1", "procurement_gate_policy", json!({})),
        canonical("features1", "material_feature_table", json!({})),
        json_reply("/api/operations/assess_procurement_gate", response),
        Reply {
            path: "/api/records/gate1/canonical".into(),
            status: 200,
            headers: vec![("X-Record-SHA256".into(), sha256(&bytes))],
            body: bytes,
        },
    ]);
    let result=CoreClient::new(&endpoint).unwrap().assess_gate(&json!({"policy_id":"policy1","feature_table_id":"features1","as_of":"2026-10-28T00:00:00Z"})).unwrap();
    assert_eq!(result["status"], "held");
    assert_eq!(result["ready_for_toll_review"], false);
    assert_eq!(result["procurement_authorized"], false);
    assert_eq!(
        result["assessment"]["payload"]["blocked_reasons"][0],
        "prospective_model_evidence"
    );
    thread.join().unwrap();
}

#[test]
fn failed_workflow_returns_verified_partial_evidence_instead_of_success() {
    let program = canonical(
        "program1",
        "computational_program",
        json!({"purpose":"research"}),
    );
    let compilation_payload = json!({"program_id":"program1","status":"ready","workflow_plan_id":"plan1","stages":[{"id":"stage1","name":"Held reference","output_node_id":"p000_task","completion_node_id":"p000_check"}]});
    let compilation = record_bytes("compilation1", "program_compilation", compilation_payload);
    let mut plan = json!({"id":"plan1","kind":"workflow_plan","created_at":"2026-01-01T00:00:00Z","payload":{"status":"ready","nodes":[{"id":"p000_task"},{"id":"p000_check"}]},"parents":["program1"],"previous_hash":"0".repeat(64)});
    let plan_bytes = serde_json::to_vec(&plan).unwrap();
    let nodes = json!({"p000_task":{"status":"failed","error":"Scientific reference failed"},"p000_check":{"status":"blocked"}});
    let root = canonical(
        "run1",
        "workflow_run",
        json!({"plan_id":"plan1","request_key":null}),
    );
    plan["id"] = json!("event1");
    plan["kind"] = json!("workflow_event");
    plan["parents"] = json!(["run1"]);
    plan["payload"] = json!({"run_id":"run1","status":"failed","nodes":nodes,"error":"Scientific reference failed"});
    let event = serde_json::to_vec(&plan).unwrap();
    let run = json!({"id":"run1","plan_id":"plan1","status":"failed","latest_event_id":"event1","nodes":nodes});
    let (endpoint, thread) = serve(vec![
        program,
        json_reply(
            "/api/operations/compile_computational_program",
            json!({"record":full_record(&compilation)}),
        ),
        Reply {
            path: "/api/records/compilation1/canonical".into(),
            status: 200,
            headers: vec![("X-Record-SHA256".into(), sha256(&compilation))],
            body: compilation,
        },
        Reply {
            path: "/api/records/plan1/canonical".into(),
            status: 200,
            headers: vec![("X-Record-SHA256".into(), sha256(&plan_bytes))],
            body: plan_bytes,
        },
        json_reply("/api/workflows", run),
        root,
        Reply {
            path: "/api/records/event1/canonical".into(),
            status: 200,
            headers: vec![("X-Record-SHA256".into(), sha256(&event))],
            body: event,
        },
    ]);
    let error = CoreClient::new(&endpoint)
        .unwrap()
        .run_program("program1", None, 10)
        .unwrap_err();
    assert_eq!(error.code, "program_not_succeeded");
    let result = error.details.unwrap();
    assert_eq!(result["computational_success"], false);
    assert_eq!(result["status"], "failed");
    assert_eq!(
        result["stage_outcomes"][0]["computational_check_passed"],
        false
    );
    assert_eq!(
        result["latest_event"]["payload"]["error"],
        "Scientific reference failed"
    );
    thread.join().unwrap();
}

#[test]
fn gate_accepts_exact_mix_assessment_binding_and_preserves_the_hold() {
    let payload = json!({"status":"hold_for_evidence","mix_assessment_id":"mix1","ready_for_toll_review":false,"procurement_authorized":false,"machine_write_enabled":false});
    let bytes = record_bytes("gate1", "procurement_gate_assessment", payload);
    let (endpoint, thread) = serve(vec![
        canonical(
            "policy1",
            "procurement_gate_policy",
            json!({"simulation_policy_id":"simulation-policy1"}),
        ),
        canonical("features1", "material_feature_table", json!({})),
        canonical(
            "mix1",
            "mix_screen_assessment",
            json!({"status":"hold_for_engineering_evidence"}),
        ),
        json_reply(
            "/api/operations/assess_procurement_gate",
            json!({"record":full_record(&bytes)}),
        ),
        Reply {
            path: "/api/records/gate1/canonical".into(),
            status: 200,
            headers: vec![("X-Record-SHA256".into(), sha256(&bytes))],
            body: bytes,
        },
    ]);
    let result=CoreClient::new(&endpoint).unwrap().assess_gate(&json!({"policy_id":"policy1","feature_table_id":"features1","mix_assessment_id":"mix1","as_of":"2026-10-28T00:00:00Z"})).unwrap();
    assert_eq!(result["status"], "held");
    assert_eq!(result["ready_for_toll_review"], false);
    assert_eq!(result["assessment"]["payload"]["mix_assessment_id"], "mix1");
    thread.join().unwrap();
}

#[test]
fn gate_rejects_an_incorrect_record_kind_for_mix_assessment_before_writing() {
    let (endpoint, thread) = serve(vec![
        canonical("policy1", "procurement_gate_policy", json!({})),
        canonical("features1", "material_feature_table", json!({})),
        canonical("mix1", "external_service_assessment", json!({})),
    ]);
    let error=CoreClient::new(&endpoint).unwrap().assess_gate(&json!({"policy_id":"policy1","feature_table_id":"features1","mix_assessment_id":"mix1","as_of":"2026-10-28T00:00:00Z"})).unwrap_err();
    assert_eq!(error.code, "invalid_binding");
    assert!(error.message.contains("mix_screen_assessment"));
    thread.join().unwrap();
}

#[test]
fn completed_program_surfaces_engineering_procurement_and_tooling_holds() {
    let stages = json!([
        {"id":"mix","name":"Mixing reference screen","output_node_id":"p000_task","completion_node_id":"p000_check"},
        {"id":"gate","name":"Toll gate","output_node_id":"p001_task","completion_node_id":"p001_check"},
        {"id":"tooling","name":"Tooling fit","output_node_id":"p002_task","completion_node_id":"p002_check"},
    ]);
    let compilation = record_bytes(
        "compilation1",
        "program_compilation",
        json!({"program_id":"program1","status":"ready","workflow_plan_id":"plan1","stages":stages}),
    );
    let plan = json!({"id":"plan1","kind":"workflow_plan","created_at":"2026-01-01T00:00:00Z","payload":{"status":"ready","nodes":[{"id":"p000_task"},{"id":"p000_check"},{"id":"p001_task"},{"id":"p001_check"},{"id":"p002_task"},{"id":"p002_check"}]},"parents":["program1"],"previous_hash":"0".repeat(64)});
    let plan_bytes = serde_json::to_vec(&plan).unwrap();
    let nodes = json!({"p000_task":{"status":"succeeded","result_record_id":"mix1"},"p000_check":{"status":"succeeded","result_record_id":"check-mix"},"p001_task":{"status":"succeeded","result_record_id":"gate1"},"p001_check":{"status":"succeeded","result_record_id":"check-gate"},"p002_task":{"status":"succeeded","result_record_id":"tooling1"},"p002_check":{"status":"succeeded","result_record_id":"check-tooling"}});
    let event = json!({"id":"event1","kind":"workflow_event","created_at":"2026-01-01T00:00:00Z","payload":{"run_id":"run1","status":"succeeded","nodes":nodes},"parents":["run1"],"previous_hash":"0".repeat(64)});
    let event_bytes = serde_json::to_vec(&event).unwrap();
    let run = json!({"id":"run1","plan_id":"plan1","status":"succeeded","latest_event_id":"event1","nodes":nodes});
    let (endpoint, thread) = serve(vec![
        canonical(
            "program1",
            "computational_program",
            json!({"purpose":"research"}),
        ),
        json_reply(
            "/api/operations/compile_computational_program",
            json!({"record":full_record(&compilation)}),
        ),
        Reply {
            path: "/api/records/compilation1/canonical".into(),
            status: 200,
            headers: vec![("X-Record-SHA256".into(), sha256(&compilation))],
            body: compilation,
        },
        Reply {
            path: "/api/records/plan1/canonical".into(),
            status: 200,
            headers: vec![("X-Record-SHA256".into(), sha256(&plan_bytes))],
            body: plan_bytes,
        },
        json_reply("/api/workflows", run),
        canonical(
            "run1",
            "workflow_run",
            json!({"plan_id":"plan1","request_key":null}),
        ),
        Reply {
            path: "/api/records/event1/canonical".into(),
            status: 200,
            headers: vec![("X-Record-SHA256".into(), sha256(&event_bytes))],
            body: event_bytes,
        },
        canonical(
            "check-mix",
            "program_result_check",
            json!({"program_id":"program1","record_id":"mix1","status":"passed"}),
        ),
        canonical(
            "mix1",
            "mix_screen_assessment",
            json!({"status":"hold_for_engineering_evidence","reference_screen_passed":true,"procurement_authorized":false,"ready_for_toll_review":false}),
        ),
        canonical(
            "check-gate",
            "program_result_check",
            json!({"program_id":"program1","record_id":"gate1","status":"passed"}),
        ),
        canonical(
            "gate1",
            "procurement_gate_assessment",
            json!({"status":"hold_for_evidence","procurement_authorized":false,"ready_for_toll_review":false}),
        ),
        canonical(
            "check-tooling",
            "program_result_check",
            json!({"program_id":"program1","record_id":"tooling1","status":"passed"}),
        ),
        canonical(
            "tooling1",
            "tooling_fit_assessment",
            json!({"status":"within_declared_envelope","engineering_status":"hold_for_tooling_engineering","tool_cutting_authorized":false,"procurement_authorized":false}),
        ),
    ]);
    let result = CoreClient::new(&endpoint)
        .unwrap()
        .run_program("program1", None, 10)
        .unwrap();
    assert_eq!(result["computational_success"], true);
    assert_eq!(result["status"], "succeeded");
    let decisions = result["gate_decisions"].as_array().unwrap();
    assert_eq!(decisions.len(), 3);
    let mixing = decisions
        .iter()
        .find(|d| d["kind"] == "mix_screen_assessment")
        .unwrap();
    assert_eq!(mixing["status"], "hold_for_engineering_evidence");
    assert_eq!(mixing["reference_screen_passed"], true);
    assert_eq!(mixing["ready_for_toll_review"], false);
    let procurement = decisions
        .iter()
        .find(|d| d["kind"] == "procurement_gate_assessment")
        .unwrap();
    assert_eq!(procurement["status"], "hold_for_evidence");
    assert_eq!(procurement["procurement_authorized"], false);
    let tooling = decisions
        .iter()
        .find(|d| d["kind"] == "tooling_fit_assessment")
        .unwrap();
    assert_eq!(tooling["status"], "within_declared_envelope");
    assert_eq!(
        tooling["engineering_status"],
        "hold_for_tooling_engineering"
    );
    assert_eq!(tooling["tool_cutting_authorized"], false);
    thread.join().unwrap();
}

fn edge_interface(protocol: &str, writes_enabled: bool) -> Vec<u8> {
    record_bytes(
        "interface-1",
        "interface_capability",
        json!({"protocol":protocol,"mode":"read_only","writes_enabled":writes_enabled,"nature":"synthetic",
            "source_mappings":{"Pressure":"signal-1"},"cycle_fields":{"cycle_number":"cycle_number","started_at":"started_at","status":"status"},
            "permitted_uses":["research"]}),
    )
}

#[test]
fn modbus_read_only_packet_passes_preflight_before_the_owned_upload_boundary() {
    let interface = edge_interface("modbus_tcp", false);
    let interface_hash = sha256(&interface);
    let mut packet = packet();
    packet["interface_hash"] = json!(interface_hash);
    let raw = serde_json::to_vec(&packet).unwrap();
    let (endpoint, thread) = serve(vec![
        canonical(
            "session-1",
            "acquisition_session",
            json!({"interface_id":"interface-1","nature":"synthetic","started_at":packet["captured_at"],"permitted_uses":["research"]}),
        ),
        Reply {
            path: "/api/records/interface-1/canonical".into(),
            status: 200,
            headers: vec![("X-Record-SHA256".into(), interface_hash.clone())],
            body: interface,
        },
        Reply {
            path: "/api/artifacts".into(),
            status: 422,
            headers: vec![],
            body:
                br#"{"error":"Intentional artifact-upload boundary in this protocol regression"}"#
                    .to_vec(),
        },
    ]);
    let error = CoreClient::new(&endpoint)
        .unwrap()
        .ingest_edge(&raw, "modbus-message", "session-1", &interface_hash)
        .unwrap_err();
    assert_eq!(error.code, "gateway_rejected");
    assert_eq!(error.http_status, Some(422));
    assert!(
        error
            .message
            .contains("Intentional artifact-upload boundary")
    );
    thread.join().unwrap();
}

#[test]
fn modbus_packet_cannot_promote_write_capability_or_an_unselected_motion_protocol() {
    for (protocol, writes) in [("modbus_tcp", true), ("linuxcnc", false)] {
        let interface = edge_interface(protocol, writes);
        let interface_hash = sha256(&interface);
        let mut packet = packet();
        packet["interface_hash"] = json!(interface_hash);
        let (endpoint, thread) = serve(vec![
            canonical(
                "session-1",
                "acquisition_session",
                json!({"interface_id":"interface-1","nature":"synthetic","started_at":packet["captured_at"],"permitted_uses":["research"]}),
            ),
            Reply {
                path: "/api/records/interface-1/canonical".into(),
                status: 200,
                headers: vec![("X-Record-SHA256".into(), interface_hash.clone())],
                body: interface,
            },
        ]);
        let error = CoreClient::new(&endpoint)
            .unwrap()
            .ingest_edge(
                &serde_json::to_vec(&packet).unwrap(),
                "rejected-motion-message",
                "session-1",
                &interface_hash,
            )
            .unwrap_err();
        assert_eq!(error.code, "invalid_binding");
        assert!(error.message.contains("read-only"));
        thread.join().unwrap();
    }
}

#[test]
fn completed_retrofit_program_retains_binding_motion_and_message_holds_separately() {
    let records = [
        (
            "retrofit_plan_assessment",
            json!({"status":"hold_for_equipment_binding","controller_runtime_bound":false,"motion_authorized":false,"primary_controller_replacement_authorized":false,"external_message_sent":false}),
        ),
        (
            "auxiliary_health_assessment",
            json!({"status":"review_required","motion_authorized":false,"primary_controller_replacement_authorized":false,"external_message_sent":false}),
        ),
        (
            "signal_drift_assessment",
            json!({"status":"unresolved","controller_runtime_bound":false,"motion_authorized":false,"primary_controller_replacement_authorized":false,"external_message_sent":false}),
        ),
        (
            "retrofit_exception_report",
            json!({"status":"review_required","controller_runtime_bound":false,"motion_authorized":false,"primary_controller_replacement_authorized":false,"external_message_sent":false}),
        ),
        (
            "retrofit_review_packet",
            json!({"status":"prepared_for_internal_review","controller_runtime_bound":false,"motion_authorized":false,"primary_controller_replacement_authorized":false,"external_message_sent":false}),
        ),
    ];
    let stages: Vec<_> = (0..records.len())
        .map(|i| {
            json!({"id":format!("stage{i}"),"name":format!("Retained retrofit stage {i}"),
        "output_node_id":format!("p{i:03}_task"),"completion_node_id":format!("p{i:03}_check")})
        })
        .collect();
    let mut plan_nodes = Vec::new();
    let mut states = serde_json::Map::new();
    for i in 0..records.len() {
        for suffix in ["task", "check"] {
            let id = format!("p{i:03}_{suffix}");
            plan_nodes.push(json!({"id":id}));
            states.insert(
                id,
                json!({"status":"succeeded","result_record_id":format!("{suffix}-{i}")}),
            );
        }
    }
    let compilation = record_bytes(
        "retrofit-compilation",
        "program_compilation",
        json!({"program_id":"retrofit-program","status":"ready","workflow_plan_id":"retrofit-plan","stages":stages}),
    );
    let plan = serde_json::to_vec(&json!({"id":"retrofit-plan","kind":"workflow_plan","created_at":"2026-01-01T00:00:00Z",
        "payload":{"status":"ready","nodes":plan_nodes},"parents":["retrofit-program"],"previous_hash":"0".repeat(64)})).unwrap();
    let event = serde_json::to_vec(&json!({"id":"retrofit-event","kind":"workflow_event","created_at":"2026-01-01T00:00:00Z",
        "payload":{"run_id":"retrofit-run","status":"succeeded","nodes":states},"parents":["retrofit-run"],"previous_hash":"0".repeat(64)})).unwrap();
    let mut replies = vec![
        canonical(
            "retrofit-program",
            "computational_program",
            json!({"purpose":"research"}),
        ),
        json_reply(
            "/api/operations/compile_computational_program",
            json!({"record":full_record(&compilation)}),
        ),
        Reply {
            path: "/api/records/retrofit-compilation/canonical".into(),
            status: 200,
            headers: vec![("X-Record-SHA256".into(), sha256(&compilation))],
            body: compilation,
        },
        Reply {
            path: "/api/records/retrofit-plan/canonical".into(),
            status: 200,
            headers: vec![("X-Record-SHA256".into(), sha256(&plan))],
            body: plan,
        },
        json_reply(
            "/api/workflows",
            json!({"id":"retrofit-run","plan_id":"retrofit-plan","status":"succeeded","latest_event_id":"retrofit-event","nodes":states}),
        ),
        canonical(
            "retrofit-run",
            "workflow_run",
            json!({"plan_id":"retrofit-plan","request_key":null}),
        ),
        Reply {
            path: "/api/records/retrofit-event/canonical".into(),
            status: 200,
            headers: vec![("X-Record-SHA256".into(), sha256(&event))],
            body: event,
        },
    ];
    for (i, (kind, payload)) in records.iter().enumerate() {
        replies.push(canonical(&format!("check-{i}"), "program_result_check",
            json!({"program_id":"retrofit-program","record_id":format!("task-{i}"),"status":"passed"})));
        replies.push(canonical(&format!("task-{i}"), kind, payload.clone()));
    }
    let (endpoint, thread) = serve(replies);
    let result = CoreClient::new(&endpoint)
        .unwrap()
        .run_program("retrofit-program", None, 10)
        .unwrap();
    assert_eq!(result["computational_success"], true);
    assert_eq!(result["machine_write_enabled"], false);
    let decisions = result["gate_decisions"].as_array().unwrap();
    assert_eq!(decisions.len(), records.len());
    for (kind, payload) in records {
        let decision = decisions.iter().find(|row| row["kind"] == kind).unwrap();
        assert_eq!(decision["status"], payload["status"]);
        for flag in [
            "motion_authorized",
            "primary_controller_replacement_authorized",
            "external_message_sent",
        ] {
            assert_eq!(decision[flag], false);
        }
        if kind == "auxiliary_health_assessment" {
            assert!(decision.get("controller_runtime_bound").is_none());
        } else {
            assert_eq!(decision["controller_runtime_bound"], false);
        }
    }
    thread.join().unwrap();
}

#[test]
fn completed_measurement_program_keeps_conformance_separate_from_execution_success() {
    let records = [
        json!({"status":"unresolved","context_complete":null,"procurement_authorized":false,
            "production_authorized":false,"physical_qualification_established":false}),
        json!({"status":"outside_declared_limits","context_complete":true,"procurement_authorized":false,
            "production_authorized":false,"physical_qualification_established":false}),
        json!({"status":"within_declared_limits","context_complete":true,"procurement_authorized":false,
            "production_authorized":false,"physical_qualification_established":false}),
    ];
    let stages: Vec<_> = (0..records.len())
        .map(|i| {
            json!({"id":format!("stage{i}"),"name":format!("Measurement review {i}"),
                "output_node_id":format!("p{i:03}_task"),"completion_node_id":format!("p{i:03}_check")})
        })
        .collect();
    let mut plan_nodes = Vec::new();
    let mut states = serde_json::Map::new();
    for i in 0..records.len() {
        for suffix in ["task", "check"] {
            let id = format!("p{i:03}_{suffix}");
            plan_nodes.push(json!({"id":id}));
            states.insert(
                id,
                json!({"status":"succeeded","result_record_id":format!("{suffix}-{i}")}),
            );
        }
    }
    let compilation = record_bytes(
        "measurement-compilation",
        "program_compilation",
        json!({"program_id":"measurement-program","status":"ready","workflow_plan_id":"measurement-plan","stages":stages}),
    );
    let plan = serde_json::to_vec(&json!({"id":"measurement-plan","kind":"workflow_plan","created_at":"2026-01-01T00:00:00Z",
        "payload":{"status":"ready","nodes":plan_nodes},"parents":["measurement-program"],"previous_hash":"0".repeat(64)})).unwrap();
    let event = serde_json::to_vec(&json!({"id":"measurement-event","kind":"workflow_event","created_at":"2026-01-01T00:00:00Z",
        "payload":{"run_id":"measurement-run","status":"succeeded","nodes":states},"parents":["measurement-run"],"previous_hash":"0".repeat(64)})).unwrap();
    let mut replies = vec![
        canonical(
            "measurement-program",
            "computational_program",
            json!({"purpose":"research"}),
        ),
        json_reply(
            "/api/operations/compile_computational_program",
            json!({"record":full_record(&compilation)}),
        ),
        Reply {
            path: "/api/records/measurement-compilation/canonical".into(),
            status: 200,
            headers: vec![("X-Record-SHA256".into(), sha256(&compilation))],
            body: compilation,
        },
        Reply {
            path: "/api/records/measurement-plan/canonical".into(),
            status: 200,
            headers: vec![("X-Record-SHA256".into(), sha256(&plan))],
            body: plan,
        },
        json_reply(
            "/api/workflows",
            json!({"id":"measurement-run","plan_id":"measurement-plan","status":"succeeded","latest_event_id":"measurement-event","nodes":states}),
        ),
        canonical(
            "measurement-run",
            "workflow_run",
            json!({"plan_id":"measurement-plan","request_key":null}),
        ),
        Reply {
            path: "/api/records/measurement-event/canonical".into(),
            status: 200,
            headers: vec![("X-Record-SHA256".into(), sha256(&event))],
            body: event,
        },
    ];
    for (i, payload) in records.iter().enumerate() {
        replies.push(canonical(&format!("check-{i}"), "program_result_check",
            json!({"program_id":"measurement-program","record_id":format!("task-{i}"),"status":"passed"})));
        replies.push(canonical(
            &format!("task-{i}"),
            "measurement_conformance",
            payload.clone(),
        ));
    }
    let (endpoint, thread) = serve(replies);
    let result = CoreClient::new(&endpoint)
        .unwrap()
        .run_program("measurement-program", None, 10)
        .unwrap();
    thread.join().unwrap();
    assert_eq!(result["status"], "succeeded");
    assert_eq!(result["computational_success"], true);
    assert_eq!(result["machine_write_enabled"], false);
    assert_eq!(result["physical_qualification_established"], false);
    let decisions = result["gate_decisions"].as_array().unwrap();
    assert_eq!(decisions.len(), records.len());
    for (i, payload) in records.iter().enumerate() {
        let decision = decisions
            .iter()
            .find(|row| row["record_id"] == format!("task-{i}"))
            .unwrap();
        assert_eq!(decision["kind"], "measurement_conformance");
        assert_eq!(decision["status"], payload["status"]);
        assert_eq!(
            decision.get("context_complete"),
            payload.get("context_complete")
        );
        for field in [
            "procurement_authorized",
            "production_authorized",
            "physical_qualification_established",
        ] {
            assert_eq!(decision[field], false);
        }
    }
}

#[test]
fn completed_discovery_program_preserves_research_outcomes_without_authorizing_release() {
    let records = [
        (
            "molecular_screening_result",
            json!({"status":"screened","selected_ids":["candidate-a"],
            "research_only":true,"qualification":"NOT_QUALIFIED","procurement_authorized":false,
            "production_authorized":false,"physical_execution_authorized":false,"physical_qualification_established":false}),
        ),
        (
            "discovery_review",
            json!({"status":"ready_for_scientific_review","research_only":true,
            "qualification":"NOT_QUALIFIED","procurement_authorized":false,"production_authorized":false,
            "physical_execution_authorized":false,"physical_qualification_established":false}),
        ),
        (
            "discovery_review",
            json!({"status":"incomplete","research_only":true,
            "qualification":"NOT_QUALIFIED","procurement_authorized":false,"production_authorized":false,
            "physical_execution_authorized":false,"physical_qualification_established":false}),
        ),
    ];
    let result = completed_program(&records);
    assert_eq!(result["status"], "succeeded");
    assert_eq!(result["computational_success"], true);
    assert_eq!(result["machine_write_enabled"], false);
    assert_eq!(result["physical_qualification_established"], false);
    let decisions = result["gate_decisions"].as_array().unwrap();
    assert_eq!(decisions.len(), records.len());
    for (i, (kind, payload)) in records.iter().enumerate() {
        let decision = decisions
            .iter()
            .find(|row| row["record_id"] == format!("task-{i}"))
            .unwrap();
        assert_eq!(decision["kind"], *kind);
        assert_eq!(decision["status"], payload["status"]);
        assert_eq!(decision["research_only"], true);
        assert_eq!(decision["qualification"], "NOT_QUALIFIED");
        assert!(decision["ready_for_toll_review"].is_null());
        for field in [
            "procurement_authorized",
            "production_authorized",
            "physical_execution_authorized",
            "physical_qualification_established",
        ] {
            assert_eq!(decision[field], false);
        }
    }
    let outputs = result["stage_outcomes"].as_array().unwrap();
    assert_eq!(
        outputs[0]["output"]["payload"]["selected_ids"],
        json!(["candidate-a"])
    );
}

// Every output still travels through canonical record bytes, a bound stage
// check and the completed workflow. These records vary only domain outcomes.
fn completed_program(records: &[(&str, Value)]) -> Value {
    let stages: Vec<_> = (0..records.len())
        .map(|i| {
            json!({"id":format!("stage{i}"),"name":format!("Molecular discovery review {i}"),
                "output_node_id":format!("p{i:03}_task"),"completion_node_id":format!("p{i:03}_check")})
        })
        .collect();
    let mut plan_nodes = Vec::new();
    let mut states = serde_json::Map::new();
    for i in 0..records.len() {
        for suffix in ["task", "check"] {
            let id = format!("p{i:03}_{suffix}");
            plan_nodes.push(json!({"id":id}));
            states.insert(
                id,
                json!({"status":"succeeded","result_record_id":format!("{suffix}-{i}")}),
            );
        }
    }
    let compilation = record_bytes(
        "discovery-compilation",
        "program_compilation",
        json!({"program_id":"discovery-program","status":"ready","workflow_plan_id":"discovery-plan","stages":stages}),
    );
    let plan = serde_json::to_vec(&json!({"id":"discovery-plan","kind":"workflow_plan","created_at":"2026-01-01T00:00:00Z",
        "payload":{"status":"ready","nodes":plan_nodes},"parents":["discovery-program"],"previous_hash":"0".repeat(64)})).unwrap();
    let event = serde_json::to_vec(&json!({"id":"discovery-event","kind":"workflow_event","created_at":"2026-01-01T00:00:00Z",
        "payload":{"run_id":"discovery-run","status":"succeeded","nodes":states},"parents":["discovery-run"],"previous_hash":"0".repeat(64)})).unwrap();
    let mut replies = vec![
        canonical(
            "discovery-program",
            "computational_program",
            json!({"purpose":"research"}),
        ),
        json_reply(
            "/api/operations/compile_computational_program",
            json!({"record":full_record(&compilation)}),
        ),
        Reply {
            path: "/api/records/discovery-compilation/canonical".into(),
            status: 200,
            headers: vec![("X-Record-SHA256".into(), sha256(&compilation))],
            body: compilation,
        },
        Reply {
            path: "/api/records/discovery-plan/canonical".into(),
            status: 200,
            headers: vec![("X-Record-SHA256".into(), sha256(&plan))],
            body: plan,
        },
        json_reply(
            "/api/workflows",
            json!({"id":"discovery-run","plan_id":"discovery-plan","status":"succeeded","latest_event_id":"discovery-event","nodes":states}),
        ),
        canonical(
            "discovery-run",
            "workflow_run",
            json!({"plan_id":"discovery-plan","request_key":null}),
        ),
        Reply {
            path: "/api/records/discovery-event/canonical".into(),
            status: 200,
            headers: vec![("X-Record-SHA256".into(), sha256(&event))],
            body: event,
        },
    ];
    for (i, (kind, payload)) in records.iter().enumerate() {
        replies.push(canonical(&format!("check-{i}"), "program_result_check",
            json!({"program_id":"discovery-program","record_id":format!("task-{i}"),"status":"passed"})));
        replies.push(canonical(&format!("task-{i}"), kind, payload.clone()));
    }
    let (endpoint, thread) = serve(replies);
    let result = CoreClient::new(&endpoint)
        .unwrap()
        .run_program("discovery-program", None, 10)
        .unwrap();
    thread.join().unwrap();
    result
}

#[test]
fn compound_criteria_keep_success_failure_unknown_and_synthetic_release_separate() {
    let result = completed_program(&[(
        "compound_confirmation_assessment",
        json!({"status":"incomplete","nature":"synthetic",
            "actual_compound_validation_established":false,
            "reported_prediction_validation_passed":false,
            "all_numerical_criteria_met":false,
            "target_results":{"viscosity":{"criteria_passed":true},
                "uv_retention":{"criteria_passed":false},"sealing":{}}}),
    )]);
    assert_eq!(result["computational_success"], true);
    let decision = &result["gate_decisions"][0];
    assert_eq!(decision["target_criteria_passed"]["viscosity"], true);
    assert_eq!(decision["target_criteria_passed"]["uv_retention"], false);
    assert!(decision["target_criteria_passed"]["sealing"].is_null());
    assert_eq!(decision["actual_compound_validation_established"], false);
    assert_eq!(decision["reported_prediction_validation_passed"], false);
}

#[test]
fn completed_extension_program_preserves_held_states_context_and_all_declared_authority_limits() {
    let kinds_and_states = [
        ("temporal_measurement_analysis", "unresolved"),
        ("state_estimation_analysis", "computed"),
        ("sensor_observability_analysis", "unobservable"),
        ("measurement_dynamics_verification", "verified_computation"),
        ("material_design_optimization", "computational_proposals"),
        ("material_design_verification", "verified_computation"),
        ("material_pilot_compilation", "blocked_missing_inputs"),
        ("continuum_study_result", "checkpointed"),
        ("continuum_study_verification", "verified_computation"),
        ("mould_assembly_result", "generated_for_engineering_review"),
        ("tooling_cam_result", "prepared_for_simulation_review"),
        ("tooling_completion_verification", "verified_computation"),
        ("commercial_journal_entry", "internal_entry_recorded"),
        ("commercial_trial_balance", "internal_balance_computed"),
        ("commercial_invoice", "draft_prepared"),
        ("internal_stock_reservation", "internal_allocation_recorded"),
        ("internal_stock_release", "internal_allocation_released"),
        ("internal_stock_assessment", "unknown_stock"),
        (
            "commercial_operation_verification",
            "verified_internal_computation",
        ),
        ("external_exchange_receipt", "reported_unverified"),
        ("external_exchange_verification", "verified_computation"),
        ("compound_evidence_audit", "incomplete"),
        ("compound_model_fit", "partial"),
        ("compound_property_prediction", "withheld"),
        ("compound_model_verification", "verified_computation"),
        ("compound_confirmation_plan", "frozen_awaiting_measurements"),
        ("compound_confirmation_assessment", "incomplete"),
        ("compound_confirmation_verification", "verified_computation"),
    ];
    let limits = [
        "procurement_authorized",
        "production_authorized",
        "physical_execution_authorized",
        "physical_qualification_established",
        "tool_cutting_authorized",
        "machine_write_enabled",
        "motion_authorized",
        "source_authenticity_established",
        "physical_authenticity_established",
        "laboratory_capability_established",
        "scope_applicability_established",
        "industrial_moulding_solver",
        "engineering_release_established",
        "production_ready",
        "external_balance_authenticated",
        "external_action_performed",
        "payment_requested",
        "payment_executed",
        "message_sent",
        "external_message_sent",
        "order_placed",
        "shipment_booked",
        "external_inventory_reserved",
        "external_general_ledger_posted",
        "invoice_issued",
        "provider_authenticated",
        "physical_observation_created",
        "actual_compound_validation_established",
        "reported_prediction_validation_passed",
    ];
    let mut records: Vec<_> = kinds_and_states
        .iter()
        .map(|(kind, status)| {
            let mut payload = json!({"status":status,"qualification":"NOT_QUALIFIED",
            "scope":{"material_id":"material:declared","lot_id":null},
            "context_complete":null,"verification_scope":"retained_calculation_only",
            "missing_inputs":["external_measured_evidence"],"computational_only":true});
            for field in limits {
                payload[field] = json!(false);
            }
            (*kind, payload)
        })
        .collect();
    // A domain without context does not gain an invented context declaration.
    records.push((
        "material_pilot_compilation",
        json!({"status":"blocked_missing_inputs"}),
    ));
    records.push((
        "unrelated_research_result",
        json!({"status":"computed","production_authorized":true}),
    ));
    // The real workflow contract limits each plan to 32 nodes (16 stages).
    for batch in records.chunks(12) {
        let result = completed_program(batch);
        assert_eq!(result["computational_success"], true);
        assert_eq!(result["physical_qualification_established"], false);
        let decisions = result["gate_decisions"].as_array().unwrap();
        let expected_count = batch
            .iter()
            .filter(|(kind, _)| *kind != "unrelated_research_result")
            .count();
        assert_eq!(decisions.len(), expected_count);
        for (index, (kind, payload)) in batch.iter().enumerate() {
            if *kind == "unrelated_research_result" {
                assert!(
                    !decisions
                        .iter()
                        .any(|row| row["record_id"] == format!("task-{index}"))
                );
                continue;
            }
            let decision = decisions
                .iter()
                .find(|row| row["record_id"] == format!("task-{index}"))
                .unwrap();
            assert_eq!(decision["kind"], *kind);
            assert_eq!(decision["status"], payload["status"]);
            for (field, value) in payload.as_object().unwrap() {
                assert_eq!(decision.get(field), Some(value), "{kind}: {field}");
            }
            if payload.get("context_complete").is_none() {
                assert!(decision.get("context_complete").is_none());
                assert!(decision.get("physical_qualification_established").is_none());
                assert!(decision["procurement_authorized"].is_null());
            }
        }
    }
}
