use bevy::app::ScheduleRunnerPlugin;
use bevy::prelude::*;
use clap::{ArgGroup, Parser};
use polyforge_runner::{Gateway, PolyforgeCorePlugin, RunnerOptions, RunnerState};
use serde_json::Value;
use std::path::PathBuf;
use std::time::{Duration, Instant};

#[derive(Parser, Debug)]
#[command(group(ArgGroup::new("action").args(["submit","run_workflow"]).multiple(false)))]
#[command(
    version,
    about = "POLYFORGE materials research and manufacturing runner"
)]
struct Args {
    #[arg(long, default_value = "http://127.0.0.1:8080")]
    endpoint: String,
    /// Run the non-rendering Bevy schedule runner.
    #[arg(long)]
    headless: bool,
    /// Exit after loading the workspace and a requested job or workflow.
    #[arg(long)]
    once: bool,
    /// Submit a supported scientific/manufacturing operation through the API.
    #[arg(long, requires = "input")]
    submit: Option<String>,
    /// Execute one retained computational workflow using the shared backend.
    #[arg(long)]
    run_workflow: Option<String>,
    /// JSON input object for --submit.
    #[arg(long, requires = "submit")]
    input: Option<PathBuf>,
    /// Await the submitted job or workflow and its retained results.
    #[arg(long, requires = "action")]
    wait: bool,
    #[arg(long, default_value_t = 120)]
    timeout_seconds: u64,
}

fn main() {
    let args = Args::parse();
    let submit = match (&args.submit, &args.input) {
        (Some(operation), Some(path)) => match read_input(path) {
            Ok(value) => Some((operation.clone(), value)),
            Err(error) => {
                eprintln!("POLYFORGE: {error}");
                std::process::exit(2);
            }
        },
        _ => None,
    };
    let gateway = match Gateway::connect_from_environment(&args.endpoint) {
        Ok(gateway) => gateway,
        Err(error) => {
            eprintln!("POLYFORGE: {error}");
            std::process::exit(2);
        }
    };
    let headless = args.headless || args.once || !cfg!(feature = "desktop");
    let mut app = App::new();
    if headless {
        app.add_plugins(
            MinimalPlugins.set(ScheduleRunnerPlugin::run_loop(Duration::from_millis(20))),
        );
    } else {
        #[cfg(feature = "desktop")]
        {
            app.add_plugins(DefaultPlugins.set(WindowPlugin {
                primary_window: Some(Window {
                    title: "POLYFORGE · Computational platform".into(),
                    resolution: (1440., 960.).into(),
                    ..default()
                }),
                ..default()
            }));
            app.add_plugins(polyforge_runner::desktop::PolyforgeDesktopPlugin);
        }
    }
    app.insert_resource(gateway)
        .insert_resource(RunnerState::new(args.endpoint))
        .insert_resource(RunnerOptions {
            headless,
            once: args.once,
            wait: args.wait,
            submit,
            run_workflow: args.run_workflow,
            timeout: Duration::from_secs(args.timeout_seconds),
            started: Instant::now(),
            ..default()
        })
        .add_plugins(PolyforgeCorePlugin);
    if let AppExit::Error(code) = app.run() {
        std::process::exit(code.get().into());
    }
}

fn read_input(path: &PathBuf) -> Result<Value, String> {
    let bytes = std::fs::read(path)
        .map_err(|error| format!("Could not read {}: {error}", path.display()))?;
    let value: Value =
        serde_json::from_slice(&bytes).map_err(|error| format!("Invalid input JSON: {error}"))?;
    if !value.is_object() {
        return Err("Job input must be a JSON object".into());
    }
    Ok(value)
}
