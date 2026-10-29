//! Optional SDK spans written only to an explicitly selected bounded local file.
//! Diagnostics never carry request arguments or decide authoritative outcomes.

#![cfg_attr(not(feature = "diagnostics"), allow(dead_code))]

use std::path::Path;

pub const MAX_FILE_BYTES: u64 = 1024 * 1024;
pub const MAX_RECORDS: usize = 1024;
pub const MAX_RECORD_BYTES: usize = 2048;
pub const SCHEMA: &str = "polyforge.software_diagnostic/0.1";

#[derive(Clone, Copy)]
pub enum Operation {
    RunProgram,
    IngestEdge,
    AssessGate,
    StdioRequest,
}

impl Operation {
    pub fn name(self) -> &'static str {
        match self {
            Self::RunProgram => "run_program",
            Self::IngestEdge => "ingest_edge",
            Self::AssessGate => "assess_gate",
            Self::StdioRequest => "stdio_request",
        }
    }
}

#[derive(Clone, Copy)]
pub enum Outcome {
    Success,
    Held,
    Error,
}

impl Outcome {
    fn name(self) -> &'static str {
        match self {
            Self::Success => "success",
            Self::Held => "held",
            Self::Error => "error",
        }
    }
}

/// Only this fixed vocabulary may enter diagnostics, even if an error changes.
fn error_code(value: Option<&str>) -> &'static str {
    match value {
        Some("cache_error") => "cache_error",
        Some("clock_error") => "clock_error",
        Some("digest_mismatch") => "digest_mismatch",
        Some("forbidden_field") => "forbidden_field",
        Some("http_failed") => "http_failed",
        Some("http_initialization") => "http_initialization",
        Some("input_bound") => "input_bound",
        Some("invalid_binding") => "invalid_binding",
        Some("invalid_digest") => "invalid_digest",
        Some("invalid_endpoint") => "invalid_endpoint",
        Some("invalid_input") => "invalid_input",
        Some("invalid_json") => "invalid_json",
        Some("invalid_number") => "invalid_number",
        Some("invalid_packet") => "invalid_packet",
        Some("invalid_record") => "invalid_record",
        Some("invalid_request") => "invalid_request",
        Some("invalid_structure") => "invalid_structure",
        Some("invalid_timestamp") => "invalid_timestamp",
        Some("local_input_failed") => "local_input_failed",
        Some("program_blocked") => "program_blocked",
        Some("program_not_succeeded") => "program_not_succeeded",
        Some("read_failed") => "read_failed",
        Some("request_key_conflict") => "request_key_conflict",
        Some("rights_denied") => "rights_denied",
        Some("timeout") => "timeout",
        Some("unknown_tool") => "unknown_tool",
        Some("unverified_record") => "unverified_record",
        _ => "operation_failed",
    }
}

#[derive(Debug)]
pub struct DiagnosticError(pub &'static str);

impl std::fmt::Display for DiagnosticError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str(self.0)
    }
}

pub struct Diagnostics {
    #[cfg(feature = "diagnostics")]
    active: active::Active,
}

pub struct OperationSpan {
    #[cfg(feature = "diagnostics")]
    active: active::ActiveSpan,
}

impl Diagnostics {
    pub fn open(path: &Path) -> Result<Self, DiagnosticError> {
        #[cfg(feature = "diagnostics")]
        {
            Ok(Self {
                active: active::Active::open(path)?,
            })
        }
        #[cfg(not(feature = "diagnostics"))]
        {
            let _ = path;
            Err(DiagnosticError("diagnostics_not_compiled"))
        }
    }

    pub fn start(&self, operation: Operation) -> OperationSpan {
        #[cfg(feature = "diagnostics")]
        {
            OperationSpan {
                active: self.active.start(operation),
            }
        }
        #[cfg(not(feature = "diagnostics"))]
        {
            let _ = operation;
            OperationSpan {}
        }
    }
}

impl OperationSpan {
    pub fn finish(self, outcome: Outcome, code: Option<&str>) {
        #[cfg(feature = "diagnostics")]
        self.active.finish(outcome, code);
        #[cfg(not(feature = "diagnostics"))]
        let _ = (outcome, code);
    }
}

#[cfg(feature = "diagnostics")]
mod active {
    use super::*;
    use opentelemetry::trace::{Span, Status, Tracer, TracerProvider};
    use opentelemetry::{Context, InstrumentationScope, KeyValue, Value};
    use opentelemetry_sdk::Resource;
    use opentelemetry_sdk::error::{OTelSdkError, OTelSdkResult};
    use opentelemetry_sdk::trace::{
        Sampler, SdkTracer, SdkTracerProvider, SpanData, SpanExporter, SpanLimits,
    };
    use serde_json::json;
    use std::collections::BTreeMap;
    use std::fs::{self, File, OpenOptions};
    use std::io::{Read, Seek, SeekFrom, Write};
    use std::path::{Component, PathBuf};
    use std::sync::Mutex;
    use std::time::{Instant, SystemTime, UNIX_EPOCH};

    pub struct Active {
        // Keep the actual SDK provider alive for every command/span.
        _provider: SdkTracerProvider,
        tracer: SdkTracer,
    }

    pub struct ActiveSpan {
        span: opentelemetry_sdk::trace::Span,
        started: Instant,
    }

    impl Active {
        pub fn open(path: &Path) -> Result<Self, DiagnosticError> {
            let sink = LocalSink::open(path)?;
            // builder_empty excludes environment/resource detectors. No global
            // provider, propagator, collector or environment exporter is used.
            let resource = Resource::builder_empty()
                .with_attributes([
                    KeyValue::new("service.name", "polyforge-core"),
                    KeyValue::new("service.version", env!("CARGO_PKG_VERSION")),
                    KeyValue::new("telemetry.sdk.name", "opentelemetry"),
                    KeyValue::new("telemetry.sdk.language", "rust"),
                    KeyValue::new("telemetry.sdk.version", "0.32.1"),
                ])
                .build();
            let exporter = LocalExporter {
                sink: Mutex::new(sink),
                resource: Resource::builder_empty().build(),
            };
            let provider = SdkTracerProvider::builder()
                .with_sampler(Sampler::AlwaysOn)
                .with_span_limits(SpanLimits {
                    max_attributes_per_span: 4,
                    max_events_per_span: 0,
                    max_links_per_span: 0,
                    max_attributes_per_event: 0,
                    max_attributes_per_link: 0,
                })
                .with_resource(resource)
                .with_simple_exporter(exporter)
                .build();
            let tracer = provider.tracer_with_scope(
                InstrumentationScope::builder("polyforge-core")
                    .with_version(env!("CARGO_PKG_VERSION"))
                    .build(),
            );
            Ok(Self {
                _provider: provider,
                tracer,
            })
        }

        pub fn start(&self, operation: Operation) -> ActiveSpan {
            ActiveSpan {
                span: self
                    .tracer
                    .span_builder(operation.name())
                    .start_with_context(&self.tracer, &Context::new()),
                started: Instant::now(),
            }
        }
    }

    impl ActiveSpan {
        pub fn finish(mut self, outcome: Outcome, code: Option<&str>) {
            let elapsed = i64::try_from(self.started.elapsed().as_nanos()).unwrap_or(i64::MAX);
            self.span
                .set_attribute(KeyValue::new("polyforge.status", outcome.name()));
            self.span
                .set_attribute(KeyValue::new("polyforge.elapsed_ns", elapsed));
            if matches!(outcome, Outcome::Error) {
                let code = error_code(code);
                self.span
                    .set_attribute(KeyValue::new("polyforge.error_code", code));
                self.span.set_status(Status::error(code));
            } else {
                self.span.set_status(Status::Ok);
            }
            // SimpleSpanProcessor invokes the actual exporter synchronously.
            // The exporter reports failures on stderr without returning them
            // through the authoritative operation's Result.
            self.span.end();
        }
    }

    struct LocalExporter {
        sink: Mutex<LocalSink>,
        resource: Resource,
    }

    impl std::fmt::Debug for LocalExporter {
        fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
            f.write_str("POLYFORGE bounded local diagnostic exporter")
        }
    }

    fn wall_ns(time: SystemTime) -> Option<u64> {
        time.duration_since(UNIX_EPOCH)
            .ok()
            .and_then(|d| u64::try_from(d.as_nanos()).ok())
    }

    impl SpanExporter for LocalExporter {
        async fn export(&self, batch: Vec<SpanData>) -> OTelSdkResult {
            let result = (|| -> Result<(), DiagnosticError> {
                if batch.len() != 1 {
                    return Err(DiagnosticError("unexpected_diagnostic_batch"));
                }
                for span in batch {
                    if !matches!(
                        span.name.as_ref(),
                        "run_program" | "ingest_edge" | "assess_gate" | "stdio_request"
                    ) {
                        return Err(DiagnosticError("invalid_diagnostic_operation"));
                    }
                    let attr = |name: &str| {
                        span.attributes
                            .iter()
                            .find(|v| v.key.as_str() == name)
                            .map(|v| &v.value)
                    };
                    let status = match attr("polyforge.status") {
                        Some(Value::String(s))
                            if matches!(s.as_str(), "success" | "held" | "error") =>
                        {
                            s.as_str()
                        }
                        _ => return Err(DiagnosticError("invalid_diagnostic_status")),
                    };
                    let elapsed = match attr("polyforge.elapsed_ns") {
                        Some(Value::I64(n)) if *n >= 0 => *n,
                        _ => return Err(DiagnosticError("invalid_diagnostic_duration")),
                    };
                    let code = if status == "error" {
                        Some(error_code(match attr("polyforge.error_code") {
                            Some(Value::String(s)) => Some(s.as_str()),
                            _ => None,
                        }))
                    } else {
                        None
                    };
                    let resource: BTreeMap<String, String> = self
                        .resource
                        .iter()
                        .map(|(k, v)| (k.to_string(), v.to_string()))
                        .collect();
                    let trace_id = span.span_context.trace_id().to_string();
                    let record = json!({
                        "schema":SCHEMA,"authoritative_evidence":false,
                        "operation":span.name,"status":status,"error_code":code,
                        "correlation_id":trace_id,"trace_id":trace_id,
                        "span_id":span.span_context.span_id().to_string(),
                        "started_at_unix_ns":wall_ns(span.start_time),
                        "ended_at_unix_ns":wall_ns(span.end_time),
                        "wall_clock":"local_software","elapsed_ns":elapsed,
                        "elapsed_clock":"process_monotonic",
                        "resource":resource,
                        "instrumentation_scope":{"name":span.instrumentation_scope.name(),"version":span.instrumentation_scope.version()},
                        "api_version":"0.32.0","sdk_version":"0.32.1"
                    });
                    let mut bytes = serde_json::to_vec(&record)
                        .map_err(|_| DiagnosticError("diagnostic_encoding_failed"))?;
                    bytes.push(b'\n');
                    self.sink
                        .lock()
                        .map_err(|_| DiagnosticError("diagnostic_sink_poisoned"))?
                        .append(&bytes)?;
                }
                Ok(())
            })();
            result.map_err(|error| {
                let _ = writeln!(
                    std::io::stderr().lock(),
                    "POLYFORGE diagnostics unavailable: {error}"
                );
                OTelSdkError::InternalFailure(error.0.into())
            })
        }

        fn set_resource(&mut self, resource: &Resource) {
            self.resource = resource.clone();
        }
    }

    struct LocalSink {
        path: PathBuf,
        file: File,
    }

    fn check_components(path: &Path) -> Result<(), DiagnosticError> {
        let mut current = PathBuf::new();
        for component in path.components() {
            if matches!(component, Component::ParentDir) {
                return Err(DiagnosticError("diagnostic_parent_path_rejected"));
            }
            current.push(component);
            match fs::symlink_metadata(&current) {
                Ok(metadata) if metadata.file_type().is_symlink() => {
                    return Err(DiagnosticError("diagnostic_symlink_rejected"));
                }
                Ok(metadata) if current != path && !metadata.is_dir() => {
                    return Err(DiagnosticError("diagnostic_parent_not_directory"));
                }
                Ok(_) => {}
                Err(error) if error.kind() == std::io::ErrorKind::NotFound && current == path => {}
                Err(_) => return Err(DiagnosticError("diagnostic_path_unavailable")),
            }
        }
        Ok(())
    }

    impl LocalSink {
        fn open(path: &Path) -> Result<Self, DiagnosticError> {
            let path = if path.is_absolute() {
                path.to_owned()
            } else {
                std::env::current_dir()
                    .map_err(|_| DiagnosticError("diagnostic_path_unavailable"))?
                    .join(path)
            };
            check_components(&path)?;
            let existed = match fs::symlink_metadata(&path) {
                Ok(metadata) => {
                    if !metadata.is_file() {
                        return Err(DiagnosticError("diagnostic_nonregular_rejected"));
                    }
                    Some(metadata)
                }
                Err(error) if error.kind() == std::io::ErrorKind::NotFound => None,
                Err(_) => return Err(DiagnosticError("diagnostic_path_unavailable")),
            };
            let mut options = OpenOptions::new();
            options.read(true).append(true);
            if existed.is_none() {
                options.create_new(true);
            }
            #[cfg(unix)]
            {
                use std::os::unix::fs::OpenOptionsExt;
                options.mode(0o600);
            }
            let file = options
                .open(&path)
                .map_err(|_| DiagnosticError("diagnostic_open_failed"))?;
            let sink = Self { path, file };
            sink.check_identity()?;
            #[cfg(unix)]
            if let Some(before) = existed {
                use std::os::unix::fs::MetadataExt;
                let after = sink
                    .file
                    .metadata()
                    .map_err(|_| DiagnosticError("diagnostic_metadata_failed"))?;
                if before.dev() != after.dev() || before.ino() != after.ino() {
                    return Err(DiagnosticError("diagnostic_identity_changed"));
                }
            }
            Ok(sink)
        }

        fn check_identity(&self) -> Result<(), DiagnosticError> {
            check_components(&self.path)?;
            let named = fs::symlink_metadata(&self.path)
                .map_err(|_| DiagnosticError("diagnostic_path_unavailable"))?;
            let opened = self
                .file
                .metadata()
                .map_err(|_| DiagnosticError("diagnostic_metadata_failed"))?;
            if !named.is_file() || !opened.is_file() {
                return Err(DiagnosticError("diagnostic_nonregular_rejected"));
            }
            #[cfg(unix)]
            {
                use std::os::unix::fs::MetadataExt;
                if named.dev() != opened.dev() || named.ino() != opened.ino() {
                    return Err(DiagnosticError("diagnostic_identity_changed"));
                }
            }
            Ok(())
        }

        fn append(&mut self, record: &[u8]) -> Result<(), DiagnosticError> {
            if record.len() > MAX_RECORD_BYTES {
                return Err(DiagnosticError("diagnostic_record_byte_limit"));
            }
            self.file
                .try_lock()
                .map_err(|_| DiagnosticError("diagnostic_sink_busy"))?;
            let result = self.append_locked(record);
            let unlock = self
                .file
                .unlock()
                .map_err(|_| DiagnosticError("diagnostic_unlock_failed"));
            result.and(unlock)
        }

        fn append_locked(&mut self, record: &[u8]) -> Result<(), DiagnosticError> {
            self.check_identity()?;
            let length = self
                .file
                .metadata()
                .map_err(|_| DiagnosticError("diagnostic_metadata_failed"))?
                .len();
            if length.saturating_add(record.len() as u64) > MAX_FILE_BYTES {
                return Err(DiagnosticError("diagnostic_file_byte_limit"));
            }
            self.file
                .seek(SeekFrom::Start(0))
                .map_err(|_| DiagnosticError("diagnostic_read_failed"))?;
            let mut existing = Vec::new();
            (&mut self.file)
                .take(MAX_FILE_BYTES + 1)
                .read_to_end(&mut existing)
                .map_err(|_| DiagnosticError("diagnostic_read_failed"))?;
            if existing.len() as u64 != length {
                return Err(DiagnosticError("diagnostic_identity_changed"));
            }
            let records = existing.iter().filter(|b| **b == b'\n').count();
            if records >= MAX_RECORDS {
                return Err(DiagnosticError("diagnostic_record_limit"));
            }
            if !existing.is_empty() {
                if existing.last() != Some(&b'\n') {
                    return Err(DiagnosticError("diagnostic_existing_format_invalid"));
                }
                for line in existing.split(|b| *b == b'\n').take(records) {
                    if line.len() + 1 > MAX_RECORD_BYTES {
                        return Err(DiagnosticError("diagnostic_existing_format_invalid"));
                    }
                    let value: serde_json::Value = serde_json::from_slice(line)
                        .map_err(|_| DiagnosticError("diagnostic_existing_format_invalid"))?;
                    if value.get("schema").and_then(serde_json::Value::as_str) != Some(SCHEMA)
                        || value.get("authoritative_evidence") != Some(&json!(false))
                    {
                        return Err(DiagnosticError("diagnostic_existing_format_invalid"));
                    }
                }
            }
            self.file
                .write_all(record)
                .and_then(|_| self.file.flush())
                .map_err(|_| DiagnosticError("diagnostic_write_failed"))
        }
    }
}
