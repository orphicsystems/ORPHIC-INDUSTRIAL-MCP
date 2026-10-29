use polyforge_runner::core::{CoreClient, sha256};
use std::io::{Read, Write};
use std::net::TcpListener;
use std::time::Duration;

#[test]
fn authenticated_core_sends_a_header_and_still_verifies_original_record_bytes() {
    let token = "r".repeat(40);
    let expected_token = token.clone();
    let listener = TcpListener::bind("127.0.0.1:0").unwrap();
    let endpoint = format!("http://{}", listener.local_addr().unwrap());
    let body = br#"{"created_at":"2026-01-01T00:00:00Z","id":"source1","kind":"source","parents":[],"payload":{"nature":"synthetic"},"previous_hash":"0000000000000000000000000000000000000000000000000000000000000000"}"#.to_vec();
    let digest = sha256(&body);
    let expected_digest = digest.clone();
    let thread = std::thread::spawn(move || {
        let (mut stream, _) = listener.accept().unwrap();
        stream
            .set_read_timeout(Some(Duration::from_secs(5)))
            .unwrap();
        let mut raw = Vec::new();
        loop {
            let mut buffer = [0; 4096];
            let read = stream.read(&mut buffer).unwrap();
            assert!(read > 0);
            raw.extend_from_slice(&buffer[..read]);
            if raw.windows(4).any(|w| w == b"\r\n\r\n") {
                break;
            }
        }
        let request = String::from_utf8(raw).unwrap();
        assert!(request.starts_with("GET /api/records/source1/canonical HTTP/1.1"));
        assert!(
            request
                .to_lowercase()
                .contains(&format!("authorization: bearer {expected_token}"))
        );
        write!(stream, "HTTP/1.1 200 OK\r\nContent-Length: {}\r\nX-Record-SHA256: {}\r\nConnection: close\r\n\r\n", body.len(), digest).unwrap();
        stream.write_all(&body).unwrap();
    });
    let record = CoreClient::with_bearer(&endpoint, Some(&token))
        .unwrap()
        .verified_record("source1")
        .unwrap();
    assert_eq!(record.hash, expected_digest);
    thread.join().unwrap();
}

#[test]
fn malformed_credential_errors_do_not_echo_the_supplied_value() {
    for token in [
        "private\ncredential".to_string(),
        "x".repeat(300),
        "秘密".repeat(30),
    ] {
        let error = match CoreClient::with_bearer("http://127.0.0.1:1", Some(&token)) {
            Ok(_) => panic!("invalid credentials were accepted"),
            Err(error) => error,
        };
        assert_eq!(error.code, "credential_configuration");
        assert!(!error.message.contains(&token));
    }
}
