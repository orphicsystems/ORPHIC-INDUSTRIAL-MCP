//! Single bounded stdin/stdout request. No files, commands or network access.

use polyforge_runner::core::read_bounded;
use polyforge_runner::signal_analysis::{MAX_INPUT_BYTES, SignalAnalysisError, analyze_json};
use serde_json::json;
use std::io::{self, Write};

fn main() {
    let result = if std::env::args_os().len() != 1 {
        Err(SignalAnalysisError::new(
            "invalid_arguments",
            "This worker accepts only one JSON request on standard input",
        ))
    } else {
        read_bounded(io::stdin().lock(), MAX_INPUT_BYTES)
            .map_err(|error| {
                if error.code == "input_bound" {
                    SignalAnalysisError::new("input_bound", "The request exceeds one MiB")
                } else {
                    SignalAnalysisError::new("read_failed", "The request could not be read")
                }
            })
            .and_then(|bytes| analyze_json(&bytes))
    };
    let (output, failed) = match result {
        Ok(result) => (json!(result), false),
        Err(error) => (json!({"ok":false,"error":error}), true),
    };
    let stdout = io::stdout();
    let mut writer = stdout.lock();
    if serde_json::to_writer(&mut writer, &output).is_err()
        || writer.write_all(b"\n").is_err()
        || writer.flush().is_err()
    {
        std::process::exit(1);
    }
    if failed {
        std::process::exit(1);
    }
}
