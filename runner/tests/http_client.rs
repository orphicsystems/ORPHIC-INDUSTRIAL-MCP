use polyforge_runner::client::GatewayClient;
use std::io::{Read, Write};
use std::net::TcpListener;

fn serve_once(status: &str, body: &str) -> (String, std::thread::JoinHandle<()>) {
    let listener = TcpListener::bind("127.0.0.1:0").unwrap();
    let endpoint = format!("http://{}", listener.local_addr().unwrap());
    let response = format!(
        "HTTP/1.1 {status}\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{body}",
        body.len()
    );
    let thread = std::thread::spawn(move || {
        let (mut stream, _) = listener.accept().unwrap();
        stream
            .set_read_timeout(Some(std::time::Duration::from_secs(3)))
            .unwrap();
        let mut request = [0; 8192];
        let length = stream.read(&mut request).unwrap();
        assert!(String::from_utf8_lossy(&request[..length]).contains("/api/state"));
        stream.write_all(response.as_bytes()).unwrap();
    });
    (endpoint, thread)
}

#[test]
fn reads_real_http_workspace_response() {
    let (endpoint, thread) = serve_once(
        "200 OK",
        r#"{"schema":"polyforge.workspace/0.1","records":[],"integrity":{"valid":true}}"#,
    );
    let state = GatewayClient::new(&endpoint).unwrap().snapshot().unwrap();
    assert!(state.records.is_empty());
    assert_eq!(state.integrity["valid"], true);
    thread.join().unwrap();
}

#[test]
fn preserves_gateway_error_instead_of_treating_failure_as_empty_workspace() {
    let (endpoint, thread) = serve_once("403 Forbidden", r#"{"error":"Invalid workspace host"}"#);
    let error = GatewayClient::new(&endpoint)
        .unwrap()
        .snapshot()
        .unwrap_err();
    assert!(error.contains("403"));
    assert!(error.contains("Invalid workspace host"));
    thread.join().unwrap();
}

#[test]
fn malformed_gateway_data_is_an_error() {
    let (endpoint, thread) = serve_once("200 OK", "{broken");
    assert!(
        GatewayClient::new(&endpoint)
            .unwrap()
            .snapshot()
            .unwrap_err()
            .contains("Invalid gateway JSON")
    );
    thread.join().unwrap();
}

#[test]
fn invalid_endpoints_are_rejected() {
    for endpoint in [
        "file:///etc/passwd",
        "not a URL",
        "http://user:secret@localhost",
        "http://localhost/#fragment",
    ] {
        assert!(GatewayClient::new(endpoint).is_err(), "{endpoint}");
    }
}
