//! A fixed Rust CLI/stdio boundary to the existing authoritative local API.
use clap::{Parser, Subcommand};
use polyforge_runner::core::{
    CoreClient, MAX_PACKET_BYTES, MAX_STDIO_BYTES, handle_stdio_request, parse_json_strict,
    read_bounded,
};
use serde_json::{Value, json};
use std::fs::File;
use std::io::{BufRead, Write};
use std::path::PathBuf;

#[path = "../telemetry.rs"]
mod telemetry;
use telemetry::{Diagnostics, Operation, OperationSpan, Outcome};

#[derive(Parser)]
#[command(
    name = "polyforge-core",
    about = "POLYFORGE Rust validation, evidence ingestion and program orchestration over the existing local API"
)]
struct Args {
    #[arg(long, default_value = "http://127.0.0.1:8080")]
    endpoint: String,
    /// Append bounded diagnostic-only SDK spans to this explicit local JSONL file.
    #[arg(long, global = true)]
    diagnostics_file: Option<PathBuf>,
    #[command(subcommand)]
    command: Command,
}

#[derive(Subcommand)]
enum Command {
    IngestEdge {
        #[arg(long)]
        packet: PathBuf,
        #[arg(long)]
        message_id: String,
        #[arg(long)]
        session_id: String,
        #[arg(long)]
        expected_interface_hash: String,
    },
    RunProgram {
        #[arg(long)]
        program_id: String,
        #[arg(long)]
        request_key: Option<String>,
        #[arg(long,default_value_t=120,value_parser=clap::value_parser!(u64).range(1..=600))]
        timeout_s: u64,
    },
    AssessGate {
        #[arg(long)]
        input: PathBuf,
    },
    /// Newline-delimited {id,tool,arguments}; fixed tools only, no shell or paths.
    Stdio,
}

fn stdio(client: &CoreClient, diagnostics: Option<&Diagnostics>) -> Result<(), String> {
    let mut input = std::io::stdin().lock();
    let mut output = std::io::stdout().lock();
    loop {
        // fill_buf/consume bounds the allocation even without a newline.
        let mut line = Vec::new();
        let mut overlong = false;
        loop {
            let chunk = input.fill_buf().map_err(|e| e.to_string())?;
            if chunk.is_empty() {
                break;
            }
            let take = chunk
                .iter()
                .position(|b| *b == b'\n')
                .map(|n| n + 1)
                .unwrap_or(chunk.len());
            if line.len() + take > MAX_STDIO_BYTES {
                overlong = true;
            } else if !overlong {
                line.extend_from_slice(&chunk[..take]);
            }
            let ended = chunk[take - 1] == b'\n';
            input.consume(take);
            if ended {
                break;
            }
        }
        if line.is_empty() && !overlong {
            break;
        }
        let span = diagnostics.map(|d| {
            let operation = if overlong {
                Operation::StdioRequest
            } else {
                match parse_json_strict(&line, MAX_STDIO_BYTES)
                    .ok()
                    .and_then(|v| v.get("tool").and_then(Value::as_str).map(str::to_owned))
                    .as_deref()
                {
                    Some("run_program") => Operation::RunProgram,
                    Some("ingest_edge") => Operation::IngestEdge,
                    Some("assess_gate") => Operation::AssessGate,
                    _ => Operation::StdioRequest,
                }
            };
            d.start(operation)
        });
        let result = if overlong {
            json!({"id":null,"ok":false,"error":{"code":"input_bound","message":"Stdio line exceeds its byte bound"}})
        } else {
            handle_stdio_request(client, &line)
        };
        if let Some(span) = span {
            let outcome = if result.get("ok") == Some(&json!(true)) {
                if result
                    .get("result")
                    .and_then(|v| v.get("status"))
                    .and_then(Value::as_str)
                    == Some("held")
                {
                    Outcome::Held
                } else {
                    Outcome::Success
                }
            } else {
                Outcome::Error
            };
            span.finish(
                outcome,
                result
                    .get("error")
                    .and_then(|v| v.get("code"))
                    .and_then(Value::as_str),
            );
        }
        serde_json::to_writer(&mut output, &result).map_err(|e| e.to_string())?;
        output.write_all(b"\n").map_err(|e| e.to_string())?;
        output.flush().map_err(|e| e.to_string())?;
    }
    Ok(())
}

fn main() {
    let args = Args::parse();
    let diagnostics = match args
        .diagnostics_file
        .as_deref()
        .map(Diagnostics::open)
        .transpose()
    {
        Ok(value) => value,
        Err(error) if error.0 == "diagnostics_not_compiled" => {
            let _ = writeln!(
                std::io::stderr().lock(),
                "POLYFORGE diagnostics unavailable: diagnostics_not_compiled"
            );
            println!(
                "{}",
                json!({"ok":false,"error":{"code":"diagnostics_not_compiled","message":"Build polyforge-core with the diagnostics feature to select --diagnostics-file"}})
            );
            std::process::exit(1);
        }
        Err(error) => {
            let _ = writeln!(
                std::io::stderr().lock(),
                "POLYFORGE diagnostics unavailable: {error}"
            );
            None
        }
    };
    let operation = match &args.command {
        Command::RunProgram { .. } => Operation::RunProgram,
        Command::IngestEdge { .. } => Operation::IngestEdge,
        Command::AssessGate { .. } => Operation::AssessGate,
        Command::Stdio => Operation::StdioRequest,
    };
    let span: Option<OperationSpan> = if matches!(args.command, Command::Stdio) {
        None
    } else {
        diagnostics.as_ref().map(|d| d.start(operation))
    };
    let client = match CoreClient::from_environment(&args.endpoint) {
        Ok(client) => client,
        Err(error) => {
            if let Some(span) = span.or_else(|| diagnostics.as_ref().map(|d| d.start(operation))) {
                span.finish(Outcome::Error, Some(&error.code));
            }
            println!("{}", json!({"ok":false,"error":error}));
            std::process::exit(1);
        }
    };
    if matches!(args.command, Command::Stdio) {
        if let Err(error) = stdio(&client, diagnostics.as_ref()) {
            if let Some(span) = diagnostics
                .as_ref()
                .map(|d| d.start(Operation::StdioRequest))
            {
                span.finish(Outcome::Error, Some("read_failed"));
            }
            eprintln!("{error}");
            std::process::exit(1);
        }
        return;
    }
    let result = (|| -> Result<Value, Box<dyn std::error::Error>> {
        Ok(match args.command {
            Command::IngestEdge {
                packet,
                message_id,
                session_id,
                expected_interface_hash,
            } => {
                let raw = read_bounded(File::open(packet)?, MAX_PACKET_BYTES)?;
                client.ingest_edge(&raw, &message_id, &session_id, &expected_interface_hash)?
            }
            Command::RunProgram {
                program_id,
                request_key,
                timeout_s,
            } => client.run_program(&program_id, request_key.as_deref(), timeout_s)?,
            Command::AssessGate { input } => client.assess_gate(&parse_json_strict(
                &read_bounded(File::open(input)?, MAX_PACKET_BYTES)?,
                MAX_PACKET_BYTES,
            )?)?,
            Command::Stdio => unreachable!(),
        })
    })();
    match result {
        Ok(result) => {
            let held = result.get("status").and_then(Value::as_str) == Some("held");
            if let Some(span) = span {
                span.finish(
                    if held {
                        Outcome::Held
                    } else {
                        Outcome::Success
                    },
                    None,
                );
            }
            println!("{}", json!({"ok":true,"result":result}));
            if held {
                std::process::exit(2);
            }
        }
        Err(error) => {
            if let Some(span) = span {
                let code = error
                    .downcast_ref::<polyforge_runner::core::CoreError>()
                    .map(|e| e.code.as_str())
                    .unwrap_or("local_input_failed");
                span.finish(Outcome::Error, Some(code));
            }
            let value = if let Some(error) =
                error.downcast_ref::<polyforge_runner::core::CoreError>()
            {
                json!({"ok":false,"error":error})
            } else {
                json!({"ok":false,"error":{"code":"local_input_failed","message":error.to_string()}})
            };
            println!("{value}");
            std::process::exit(1);
        }
    }
}
