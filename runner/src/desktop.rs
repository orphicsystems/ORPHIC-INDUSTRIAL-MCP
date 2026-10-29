//! Native Bevy workbench. Scientific execution stays in the gateway workers.
use crate::operator::OperatorWorkspace;
use crate::operator_ui::{OperatorAction, OperatorPanelState, draw_operator};
use crate::programs::ComputationalPlatform;
use crate::scene::{GeometryScenePlugin, GeometrySceneState, draw_scene};
use crate::{Command, Gateway, Record, RunnerState, StableRecordId, operation_names};
use bevy::prelude::*;
use bevy_egui::{
    EguiContexts, EguiGlobalSettings, EguiPlugin, EguiPrimaryContextPass, PrimaryEguiContext, egui,
};
use serde_json::json;
use std::time::{Duration, Instant};

pub struct PolyforgeDesktopPlugin;

impl Plugin for PolyforgeDesktopPlugin {
    fn build(&self, app: &mut App) {
        app.add_plugins(EguiPlugin::default())
            .insert_resource(EguiGlobalSettings {
                auto_create_primary_context: false,
                ..default()
            })
            .add_plugins(GeometryScenePlugin)
            .init_resource::<DesktopState>()
            .add_systems(Startup, setup)
            .add_systems(EguiPrimaryContextPass, workbench);
    }
}

fn setup(mut commands: Commands) {
    commands.spawn((Camera2d, PrimaryEguiContext));
}

#[derive(Default, Clone, Copy, PartialEq, Eq)]
enum Tab {
    #[default]
    Programs,
    Operator,
    Research,
    Manufacturing,
    Scene,
    Lifecycle,
    Jobs,
    Evidence,
}

#[derive(Resource)]
struct DesktopState {
    tab: Tab,
    selected: Option<String>,
    search: String,
    program: String,
    operator: OperatorPanelState,
    temperature: f64,
    duration: f64,
    lag: f64,
    work_order: String,
    dataset: String,
    model: String,
    envelope: String,
    target_value: f64,
    target_unit: String,
    operation: String,
    input_json: String,
    message: Option<String>,
    styled: bool,
}

impl Default for DesktopState {
    fn default() -> Self {
        Self {
            tab: Tab::Programs,
            selected: None,
            search: String::new(),
            program: String::new(),
            operator: OperatorPanelState::default(),
            temperature: 150.,
            duration: 600.,
            lag: 30.,
            work_order: String::new(),
            dataset: String::new(),
            model: String::new(),
            envelope: String::new(),
            target_value: 12.,
            target_unit: "g".into(),
            operation: "propose_experiments".into(),
            input_json: "{\n  \"temperatures_c\": [140,160,180],\n  \"durations_s\": [300,600,900],\n  \"target_alpha\": 0.9,\n  \"budget\": 5\n}".into(),
            message: None,
            styled: false,
        }
    }
}

fn style(ctx: &egui::Context) {
    let mut visuals = egui::Visuals::dark();
    visuals.panel_fill = egui::Color32::from_rgb(17, 27, 31);
    visuals.window_fill = egui::Color32::from_rgb(23, 36, 40);
    visuals.extreme_bg_color = egui::Color32::from_rgb(11, 21, 24);
    visuals.selection.bg_fill = egui::Color32::from_rgb(31, 101, 85);
    visuals.hyperlink_color = egui::Color32::from_rgb(100, 206, 174);
    visuals.widgets.active.bg_fill = egui::Color32::from_rgb(36, 121, 100);
    visuals.widgets.hovered.bg_fill = egui::Color32::from_rgb(37, 66, 65);
    ctx.set_visuals(visuals);
    let mut style = (*ctx.style()).clone();
    style.spacing.item_spacing = egui::vec2(12., 10.);
    style.spacing.button_padding = egui::vec2(12., 7.);
    style.spacing.window_margin = egui::Margin::same(18);
    style
        .text_styles
        .insert(egui::TextStyle::Heading, egui::FontId::proportional(24.));
    style
        .text_styles
        .insert(egui::TextStyle::Body, egui::FontId::proportional(14.));
    style
        .text_styles
        .insert(egui::TextStyle::Small, egui::FontId::proportional(11.));
    ctx.set_style(style);
}

fn workbench(
    mut contexts: EguiContexts,
    gateway: Res<Gateway>,
    mut state: ResMut<RunnerState>,
    mut desktop: ResMut<DesktopState>,
    records_query: Query<&StableRecordId>,
    mut scene: ResMut<GeometrySceneState>,
    operator_view: Res<OperatorWorkspace>,
) {
    let Ok(ctx) = contexts.ctx_mut() else {
        return;
    };
    if !desktop.styled {
        style(ctx);
        desktop.styled = true;
    }
    let mut actions = Vec::new();
    let operations = operation_names(state.snapshot.as_ref());
    scene.active = false;
    let records = state
        .snapshot
        .as_ref()
        .map(|snapshot| snapshot.records.as_slice())
        .unwrap_or(&[]);
    if desktop.work_order.is_empty() {
        if let Some(order) = records.iter().find(|record| record.kind == "work_order") {
            desktop.work_order = order.id.clone();
        }
    }
    if desktop.dataset.is_empty() {
        desktop.dataset = records
            .iter()
            .rev()
            .find(|record| record.kind == "dataset_snapshot")
            .map(|record| record.id.clone())
            .unwrap_or_default();
    }
    if desktop.model.is_empty() {
        desktop.model = records
            .iter()
            .rev()
            .find(|record| record.kind == "process_model")
            .map(|record| record.id.clone())
            .unwrap_or_default();
    }
    if !records.iter().any(|record| {
        record.id == desktop.envelope
            && record
                .payload
                .get("work_order_id")
                .and_then(|value| value.as_str())
                == Some(&desktop.work_order)
    }) {
        desktop.envelope = records
            .iter()
            .find(|record| {
                record.kind == "adjustment_envelope"
                    && record
                        .payload
                        .get("work_order_id")
                        .and_then(|value| value.as_str())
                        == Some(&desktop.work_order)
            })
            .map(|record| record.id.clone())
            .unwrap_or_default();
    }
    egui::TopBottomPanel::top("brand_bar").show(ctx, |ui| {
        ui.add_space(9.);
        ui.horizontal(|ui| {
            ui.label(
                egui::RichText::new("PF")
                    .size(26.)
                    .strong()
                    .color(egui::Color32::from_rgb(101, 213, 173)),
            );
            ui.heading("POLYFORGE");
            ui.label(
                egui::RichText::new("MATERIAL RESEARCH · DEVELOPMENT · MANUFACTURING")
                    .small()
                    .weak(),
            );
            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                if ui.button("Refresh").clicked() {
                    desktop.message = Some("Refresh requested".into());
                    actions.push(Command::Poll);
                }
                let status = match (state.last_error.as_ref(), state.last_success) {
                    (Some(_), _) => "Gateway error".to_string(),
                    (None, Some(when)) => format!("Connected · {} s ago", when.elapsed().as_secs()),
                    _ => "Connecting…".to_string(),
                };
                ui.label(
                    egui::RichText::new(status).color(if state.last_error.is_some() {
                        egui::Color32::from_rgb(235, 146, 117)
                    } else {
                        egui::Color32::from_rgb(101, 213, 173)
                    }),
                );
            });
        });
        ui.add_space(7.);
    });
    egui::TopBottomPanel::bottom("footer").show(ctx, |ui| {
        ui.horizontal(|ui| {
            ui.small(format!("ORPHIC SYSTEMS  /  {}", state.endpoint));
            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                ui.small(format!(
                    "{} ECS records · {} jobs · Computational platform",
                    records_query.iter().count(),
                    state.jobs.len()
                ));
            });
        });
    });
    egui::SidePanel::left("navigation").default_width(240.).resizable(false).show(ctx, |ui| {
        ui.add_space(18.);
        ui.label(egui::RichText::new("WORKSPACE").small().weak());
        for (tab, label) in [
            (Tab::Programs, "Computational programs"),
            (Tab::Operator, "Digital twin & cell"),
            (Tab::Research, "Research campaigns"),
            (Tab::Manufacturing, "Manufacturing cell"),
            (Tab::Scene, "Geometry & trajectories"),
            (Tab::Lifecycle, "Qualification & business"),
            (Tab::Jobs, "Operations & jobs"),
            (Tab::Evidence, "Evidence & lineage"),
        ] {
            let selected = desktop.tab == tab;
            if ui.selectable_label(selected, label).clicked() {
                desktop.tab = tab;
                desktop.search.clear();
            }
        }
        ui.add_space(18.);
        ui.separator();
        ui.label(egui::RichText::new("SCIENTIFIC OPERATIONS").small().weak());
        ui.collapsing("Fictional cure simulation", |ui| {
            ui.label("Temperature / °C");
            ui.add(egui::DragValue::new(&mut desktop.temperature).range(0. ..=250.).speed(1.));
            ui.label("Duration / s");
            ui.add(egui::DragValue::new(&mut desktop.duration).range(0.1 ..=86400.).speed(10.));
            ui.label("Thermal lag / s");
            ui.add(egui::DragValue::new(&mut desktop.lag).range(0. ..=10000.).speed(1.));
            if ui.add_enabled(operations.iter().any(|op|op=="simulate_cure"),egui::Button::new("Queue simulation →")).clicked() {
                actions.push(Command::Submit {
                    operation: "simulate_cure".into(),
                    input: json!({"temperature_c":desktop.temperature,"duration_s":desktop.duration,"thermal_lag_s":desktop.lag}),
                });
                desktop.message = Some("Synthetic simulation queued for submission".into());
            }
            ui.small("Invented model parameters; no physical qualification.");
        });
        ui.add_space(8.);
        ui.collapsing("Analyze work order", |ui| {
            let orders: Vec<_> = records.iter().filter(|record| record.kind == "work_order").collect();
            let selected_title = orders.iter().find(|order| order.id == desktop.work_order)
                .map(|order| order.title()).unwrap_or_else(|| "Select work order".into());
            egui::ComboBox::from_id_salt("work_order_selector").selected_text(selected_title).width(200.).show_ui(ui, |ui| {
                for order in orders {
                    ui.selectable_value(&mut desktop.work_order, order.id.clone(), order.title());
                }
            });
            if ui.add_enabled(!desktop.work_order.is_empty() && operations.iter().any(|op|op=="analyze_cycles"), egui::Button::new("Queue cycle analysis →")).clicked() {
                actions.push(Command::Submit { operation:"analyze_cycles".into(), input:json!({"work_order_id":desktop.work_order}) });
                desktop.message = Some("Cycle analysis queued for submission".into());
            }
        });
        ui.add_space(8.);
        ui.collapsing("Fit process model", |ui| {
            let title = records.iter().find(|record| record.id == desktop.dataset).map(|record| record.title()).unwrap_or_else(|| "Select dataset".into());
            egui::ComboBox::from_id_salt("dataset_selector").selected_text(title).width(200.).show_ui(ui, |ui| {
                for record in records.iter().filter(|record| record.kind == "dataset_snapshot") {
                    ui.selectable_value(&mut desktop.dataset, record.id.clone(), record.title());
                }
            });
            if ui.add_enabled(!desktop.dataset.is_empty() && operations.iter().any(|op|op=="fit_process_model"), egui::Button::new("Queue model fit →")).clicked() {
                actions.push(Command::Submit { operation:"fit_process_model".into(), input:json!({"dataset_id":desktop.dataset}) });
                desktop.message=Some("Model fit queued for submission".into());
            }
            ui.small("One-feature linear association with retained held-out lot results.");
        });
        ui.add_space(8.);
        ui.collapsing("Bounded recommendation", |ui| {
            let title=records.iter().find(|record| record.id==desktop.model).map(|record| record.title()).unwrap_or_else(|| "Select process model".into());
            egui::ComboBox::from_id_salt("model_selector").selected_text(title).width(200.).show_ui(ui, |ui| {
                for record in records.iter().filter(|record| record.kind=="process_model") {
                    ui.selectable_value(&mut desktop.model,record.id.clone(),record.title());
                }
            });
            ui.small("Uses selected analysis work order and its adjustment envelope.");
            ui.label("Target response");
            ui.horizontal(|ui| {
                ui.add(egui::DragValue::new(&mut desktop.target_value).speed(0.01));
                ui.add(egui::TextEdit::singleline(&mut desktop.target_unit).desired_width(45.));
            });
            if ui.add_enabled(!desktop.model.is_empty() && !desktop.envelope.is_empty() && operations.iter().any(|op|op=="recommend_adjustment"),egui::Button::new("Queue recommendation →")).clicked() {
                actions.push(Command::Submit { operation:"recommend_adjustment".into(), input:json!({"model_id":desktop.model,"work_order_id":desktop.work_order,"envelope_id":desktop.envelope,"target_value":desktop.target_value,"target_unit":desktop.target_unit}) });
                desktop.message=Some("Advisory recommendation queued for submission".into());
            }
            ui.small("Advisory only; never applies a machine setting.");
        });
        ui.add_space(18.);
        ui.separator();
        ui.small("The ledger retains authoritative revisions. Bevy entities mirror those records.");
        ui.add_space(8.);
        ui.colored_label(egui::Color32::from_rgb(222, 180, 108), "Equipment controllers retain machine control");
        ui.small("Gateway records distinguish device status from this service connection.");
    });
    if let Some(selected) = &desktop.selected.clone() {
        if let Some(record) = records.iter().find(|record| record.id == *selected) {
            egui::SidePanel::right("record_inspector")
                .default_width(360.)
                .min_width(280.)
                .resizable(true)
                .show(ctx, |ui| {
                    ui.add_space(18.);
                    ui.horizontal(|ui| {
                        ui.label(egui::RichText::new("EVIDENCE INSPECTOR").small().weak());
                        if ui.small_button("Close").clicked() {
                            desktop.selected = None;
                        }
                    });
                    ui.heading(record.title());
                    ui.monospace(&record.id);
                    ui.small(format!("{} · {}", record.kind, record.created_at));
                    ui.separator();
                    ui.label("Input lineage");
                    if record.parents.is_empty() {
                        ui.small("No parent references");
                    }
                    for parent in &record.parents {
                        if ui.button(format!("↳ {}", short_id(parent))).clicked() {
                            desktop.selected = Some(parent.clone());
                        }
                    }
                    ui.separator();
                    egui::ScrollArea::vertical()
                        .id_salt("inspector_scroll")
                        .show(ui, |ui| {
                            let data = serde_json::to_string_pretty(&record.payload)
                                .unwrap_or_else(|_| "Invalid payload".into());
                            ui.add(
                                egui::Label::new(egui::RichText::new(data).monospace().size(11.))
                                    .wrap(),
                            );
                            if !record.hash.is_empty() {
                                ui.small(format!("SHA-256: {}", record.hash));
                            }
                        });
                });
        }
    }
    egui::CentralPanel::default().show(ctx, |ui| {
        ui.add_space(18.);
        let (title, subtitle) = match desktop.tab {
            Tab::Programs => ("One program. Connected computation.", "Material research, supply context, scientific engines and retained outcomes."),
            Tab::Operator => ("Digital twin & cell", "Machine declarations, recorded signals, drift evidence and advisory process windows."),
            Tab::Research => ("From possibility to evidence.", "Campaigns, material representations, models, and scientific results."),
            Tab::Manufacturing => ("A connected manufacturing workspace.", "Parts, assemblies, machines, recipes, lots, cycles, and inspections."),
            Tab::Scene => ("Inspect the retained geometry.", "Native 3D views of molecular coordinates, part meshes and recorded trajectories."),
            Tab::Lifecycle => ("From requirement to released scope.", "Application, qualification, catalog, cost, funding and transfer records."),
            Tab::Jobs => ("Operations & jobs", "Asynchronous scientific work with retained inputs and outcomes."),
            Tab::Evidence => ("Trace a result to its inputs.", "Immutable records, provenance, and scoped decisions."),
        };
        ui.heading(title);
        ui.label(egui::RichText::new(subtitle).weak());
        ui.add_space(15.);
        if let Some(error) = state.action_error.as_ref().or(state.last_error.as_ref()) {
            ui.colored_label(egui::Color32::from_rgb(235,146,117), error);
        }
        if let Some(message) = &desktop.message {
            ui.colored_label(egui::Color32::from_rgb(101,213,173), message);
        }
        if !matches!(desktop.tab, Tab::Programs | Tab::Operator) {ui.horizontal_wrapped(|ui| {
            for (kind, label) in [("campaign","Campaigns"),("part","Parts"),("work_order","Work orders"),("cycle","Cycles"),("inspection","Inspections")] {
                let count = records.iter().filter(|record| record.kind == kind).count();
                ui.group(|ui| {
                    ui.label(egui::RichText::new(count.to_string()).size(25.).strong());
                    ui.small(label);
                });
            }
        });}
        ui.add_space(15.);
        ui.separator();
        if desktop.tab == Tab::Programs {
            draw_programs(ui, &state, &mut desktop, &mut actions, &operations);
        } else if desktop.tab == Tab::Operator {
            if let Some(action) = draw_operator(ui, &operator_view, &state, &mut desktop.operator) {
                match action {
                    OperatorAction::InspectRecord(id) => desktop.selected = Some(id),
                    OperatorAction::OpenGeometry(id) => {
                        scene.selected = id;
                        desktop.tab = Tab::Scene;
                    }
                }
            }
        } else if desktop.tab == Tab::Scene {
            draw_scene(ui, records, &mut scene, &mut desktop.selected);
        } else if desktop.tab == Tab::Jobs {
            draw_jobs(ui, &state, &mut desktop, &mut actions, &operations);
        } else {
            if desktop.tab == Tab::Research {
                if let Some(model) = records.iter().rev().find(|record|record.kind.contains("model") && record.payload.get("holdout").is_some()) {
                    draw_model_summary(ui,model,&mut desktop.selected);
                } else if let Some(simulation) = records.iter().rev().find(|record| record.kind == "simulation") {
                    draw_curve(ui, simulation);
                }
            }
            if desktop.tab == Tab::Lifecycle {
                ui.horizontal_wrapped(|ui| {
                    for (fragment,label) in [("qualification","Qualification"),("catalog","Catalog"),("cost","Cost"),("funding","Funding"),("release","Release")] {
                        ui.group(|ui| {ui.strong(records.iter().filter(|record|record.kind.contains(fragment)).count().to_string());ui.small(label);});
                    }
                });
                ui.small("Each decision retains its exact scope and supporting records. Funding assessments and cost estimates remain their declared source records.");
            }
            ui.horizontal(|ui| {
                ui.label("Search");
                ui.add(egui::TextEdit::singleline(&mut desktop.search).desired_width(300.).hint_text("Name, kind or record ID…"));
            });
            let query = desktop.search.to_lowercase();
            let visible: Vec<_> = records.iter().rev().filter(|record| {
                let tab_match = match desktop.tab {
                    Tab::Research => matches!(record.kind.as_str(), "campaign"|"compiled_plan"|"simulation"|"proposal"|"dataset_snapshot") || ["model","prediction","feature","computation","analysis","experiment"].iter().any(|part|record.kind.contains(part)),
                    Tab::Lifecycle => ["application","qualification","release","transfer","catalog","sku","cost","quote","funding","logistics","customer","commercial","supplier","production"].iter().any(|part|record.kind.contains(part)),
                    Tab::Manufacturing => matches!(record.kind.as_str(), "part"|"assembly"|"machine"|"tool"|"recipe"|"work_order"|"cycle"|"inspection"|"change_proposal"|"change_disposition"|"adjustment_envelope"),
                    _ => true,
                };
                tab_match && (query.is_empty() || format!("{} {} {}", record.title(), record.id, record.kind).to_lowercase().contains(&query))
            }).collect();
            ui.small(format!("{} records · select a row to inspect inputs and provenance", visible.len()));
            egui::ScrollArea::both().id_salt("record_table_scroll").show(ui, |ui| {
                egui::Grid::new("record_table").num_columns(3).striped(true).spacing([20.,13.]).show(ui, |ui| {
                    ui.strong("Record"); ui.strong("Kind"); ui.strong("Origin / status"); ui.end_row();
                    for record in visible {
                        if ui.selectable_label(desktop.selected.as_deref()==Some(&record.id), record.title()).clicked() {
                            desktop.selected = Some(record.id.clone());
                        }
                        ui.small(&record.kind);
                        let qualifier = match record.payload.get("status").and_then(|value| value.as_str()) {
                            Some(status) if record.nature() != "record" => format!("{} / {}", record.nature(), status),
                            Some(status) => status.to_owned(),
                            None => record.nature().to_owned(),
                        };
                        ui.small(qualifier);
                        ui.end_row();
                    }
                });
            });
            if records.is_empty() {
                ui.add_space(30.);
                ui.label("Start the POLYFORGE service and create a campaign or load a demonstration workspace.");
                ui.small("No physical machines are connected by this runner.");
            }
        }
    });
    for action in actions {
        let is_poll = matches!(action, Command::Poll);
        match gateway.send(action) {
            Ok(()) => {
                state.requests_pending += 1;
                if is_poll {
                    state.poll_pending = true;
                    state.last_poll = Instant::now();
                }
            }
            Err(error) => {
                desktop.message = Some(error);
            }
        }
    }
    ctx.request_repaint_after(Duration::from_millis(100));
}

fn draw_programs(
    ui: &mut egui::Ui,
    state: &RunnerState,
    desktop: &mut DesktopState,
    actions: &mut Vec<Command>,
    operations: &[String],
) {
    let platform = match ComputationalPlatform::from_snapshot(state.snapshot.as_ref()) {
        Ok(Some(platform)) => platform,
        Ok(None) => {
            ui.label("The connected backend has not supplied a computational platform projection.");
            ui.small("Programs appear here after they are retained by the platform API or CLI.");
            return;
        }
        Err(error) => {
            ui.colored_label(egui::Color32::from_rgb(235, 146, 117), error);
            return;
        }
    };
    ui.horizontal_wrapped(|ui| {
        for (label, count) in [
            ("Programs", platform.programs.len()),
            ("Computational domains", platform.domains.len()),
            ("Registered operations", operations.len()),
        ] {
            ui.group(|ui| {
                ui.label(egui::RichText::new(count.to_string()).size(25.).strong());
                ui.small(label);
            });
        }
    });
    ui.add_space(10.);
    ui.small("Each run uses a frozen workflow and the shared workers. Scientific result checks remain separate from job completion and physical qualification.");
    if !platform
        .programs
        .iter()
        .any(|program| program.id == desktop.program)
    {
        desktop.program = platform
            .preferred_program()
            .map(|program| program.id.clone())
            .unwrap_or_default();
    }
    egui::ComboBox::from_id_salt("computational_program_selector")
        .selected_text(
            platform
                .programs
                .iter()
                .find(|program| program.id == desktop.program)
                .map(|program| program.name.as_str())
                .unwrap_or("Select a program"),
        )
        .width(420.)
        .show_ui(ui, |ui| {
            for program in platform.programs.iter().rev() {
                ui.selectable_value(
                    &mut desktop.program,
                    program.id.clone(),
                    format!("{} · {}", program.name, program.status),
                );
            }
        });
    ui.add_space(10.);
    egui::ScrollArea::vertical().id_salt("computational_program_scroll").show(ui, |ui| {
        if let Some(program) = platform.programs.iter().find(|program| program.id == desktop.program) {
            ui.group(|ui| {
                ui.heading(&program.name);
                ui.label(&program.objective);
                ui.label(format!("{} · {}", program.nature, program.status));
                ui.horizontal_wrapped(|ui| {
                    if ui.button("Inspect program").clicked() {desktop.selected = Some(program.id.clone());}
                    if ui.add_enabled(operations.iter().any(|operation|operation == "compile_computational_program") && !state.user_action_pending(),
                        egui::Button::new("Compile program →")).clicked() {
                        actions.push(Command::Submit {operation:"compile_computational_program".into(),input:json!({"program_id":program.id})});
                        desktop.message = Some("Program compilation queued for submission".into());
                    }
                    if ui.add_enabled(program.runnable() && !state.user_action_pending(), egui::Button::new("Run frozen workflow →")).clicked() {
                        if let Some(plan_id) = &program.workflow_plan_id {
                            actions.push(Command::RunWorkflow {plan_id:plan_id.clone()});
                            desktop.message = Some("Program workflow execution requested".into());
                        }
                    }
                    if let Some(compilation_id) = &program.compilation_id {
                        if ui.button("Compilation").clicked() {desktop.selected = Some(compilation_id.clone());}
                    }
                    if let Some(plan_id) = &program.workflow_plan_id {
                        if ui.button("Frozen plan").clicked() {desktop.selected = Some(plan_id.clone());}
                    }
                });
                if let Some(run) = &program.latest_run {
                    ui.horizontal_wrapped(|ui| {
                        ui.strong(format!("Workflow: {}", run.status));
                        if ui.small_button("Inspect run").clicked() {desktop.selected = Some(run.id.clone());}
                        if let Some(event_id) = run.extra.get("latest_event_id").and_then(|value|value.as_str()) {
                            if ui.small_button("Run evidence").clicked() {desktop.selected = Some(event_id.to_owned());}
                        }
                        if ui.add_enabled(run.active() && !state.user_action_pending(), egui::Button::new("Request cancellation")).clicked() {
                            actions.push(Command::CancelWorkflow {id:run.id.clone()});
                            desktop.message = Some("Workflow cancellation requested; active computations retain their outcomes".into());
                        }
                    });
                    if let Some(error) = run.extra.get("error").and_then(|value|value.as_str()) {
                        ui.colored_label(egui::Color32::from_rgb(235, 146, 117), error);
                    }
                }
            });
            ui.add_space(12.);
            ui.strong("Stages and retained results");
            for (index, stage) in program.stages.iter().enumerate() {
                ui.group(|ui| {
                    ui.horizontal_wrapped(|ui| {
                        ui.strong(format!("{:02}  {}",index+1,stage.name));
                        ui.label(&stage.status);
                    });
                    ui.small(format!("{} · {}",stage.id,stage.kind));
                    if !stage.depends_on.is_empty() {ui.small(format!("After: {}",stage.depends_on.join(", ")));}
                    ui.horizontal_wrapped(|ui| {
                        if let Some(record_id) = &stage.output_record_id {
                            if ui.button("Scientific output →").clicked() {desktop.selected = Some(record_id.clone());}
                        } else {ui.small("No retained stage output yet");}
                        if let Some(record_id) = &stage.check_record_id {
                            if ui.button("Result check →").clicked() {desktop.selected = Some(record_id.clone());}
                        }
                    });
                });
            }
            if !program.diagnostics.is_empty() {
                ui.collapsing("Compilation diagnostics", |ui| {
                    for diagnostic in &program.diagnostics {
                        ui.label(serde_json::to_string_pretty(diagnostic).unwrap_or_else(|_|"Invalid diagnostic".into()));
                    }
                });
            }
            if !program.output_record_ids.is_empty() {
                ui.collapsing("All retained program outputs", |ui| {
                    for record_id in &program.output_record_ids {
                        if ui.button(short_id(record_id)).clicked() {desktop.selected = Some(record_id.clone());}
                    }
                });
            }
        } else {
            ui.label("Create a computational program through the platform workspace or CLI.");
            ui.small("Existing campaigns, work orders, sources and results remain available in the other tabs.");
        }
        ui.add_space(18.);
        ui.separator();
        ui.strong("Shared computational engines");
        for domain in &platform.domains {
            ui.collapsing(format!("{} · {} operations",domain.name,domain.operations.len()), |ui| {
                ui.label(&domain.description);
                for operation in &domain.operations {
                    if ui.add_enabled(operations.contains(operation),egui::Button::new(operation)).clicked() {
                        desktop.operation = operation.clone();
                        desktop.input_json = "{}".into();
                        desktop.tab = Tab::Jobs;
                    }
                }
            });
        }
    });
}

fn draw_jobs(
    ui: &mut egui::Ui,
    state: &RunnerState,
    desktop: &mut DesktopState,
    actions: &mut Vec<Command>,
    operations: &[String],
) {
    ui.add_space(10.);
    ui.collapsing("Submit a structured operation", |ui| {
        egui::ComboBox::from_id_salt("operation_selector")
            .selected_text(&desktop.operation)
            .show_ui(ui, |ui| {
                for operation in operations {
                    ui.selectable_value(
                        &mut desktop.operation,
                        operation.to_string(),
                        operation.as_str(),
                    );
                }
            });
        ui.add(
            egui::TextEdit::multiline(&mut desktop.input_json)
                .code_editor()
                .desired_rows(7)
                .desired_width(f32::INFINITY),
        );
        if operations.is_empty() {
            ui.small("The gateway has not advertised any operation capabilities.");
        }
        if ui
            .add_enabled(
                operations.contains(&desktop.operation),
                egui::Button::new("Queue operation →"),
            )
            .clicked()
        {
            match serde_json::from_str::<serde_json::Value>(&desktop.input_json) {
                Ok(input) if input.is_object() => {
                    actions.push(Command::Submit {
                        operation: desktop.operation.clone(),
                        input,
                    });
                    desktop.message = Some("Operation queued for submission".into());
                }
                Ok(_) => desktop.message = Some("Operation input must be a JSON object".into()),
                Err(error) => desktop.message = Some(format!("Invalid operation input: {error}")),
            }
        }
    });
    ui.add_space(15.);
    egui::ScrollArea::vertical()
        .id_salt("jobs_scroll")
        .show(ui, |ui| {
            for job in state.jobs.iter().rev() {
                ui.group(|ui| {
                    ui.horizontal(|ui| {
                        ui.strong(&job.operation);
                        ui.label(egui::RichText::new(&job.status).color(
                            if matches!(job.status.as_str(), "succeeded" | "completed") {
                                egui::Color32::from_rgb(101, 213, 173)
                            } else {
                                egui::Color32::from_rgb(222, 180, 108)
                            },
                        ));
                        if !job.terminal() && ui.small_button("Cancel").clicked() {
                            actions.push(Command::Cancel { id: job.id.clone() });
                        }
                        if let Some(id) = &job.result_record_id {
                            if ui.small_button("Inspect result →").clicked() {
                                desktop.selected = Some(id.clone());
                            }
                        }
                    });
                    ui.small(&job.id);
                    if let Some(error) = &job.error {
                        ui.colored_label(egui::Color32::from_rgb(235, 146, 117), error);
                    }
                });
                ui.add_space(8.);
            }
            if state.jobs.is_empty() {
                ui.label(
                    "No operations submitted yet. Queue a simulation or manufacturing analysis.",
                );
            }
        });
}

fn draw_model_summary(ui: &mut egui::Ui, record: &Record, selected: &mut Option<String>) {
    ui.group(|ui| {
        ui.horizontal_wrapped(|ui| {
            ui.strong(record.title());
            ui.colored_label(egui::Color32::from_rgb(222,180,108),format!("Origin: {}",record.nature()));
            if ui.small_button("Inspect model →").clicked(){*selected=Some(record.id.clone());}
        });
        if let Some(model_type)=record.payload.get("model_type").and_then(|value|value.as_str()) {ui.small(model_type);}
        let property=record.payload.get("property").and_then(|value|value.as_str()).unwrap_or("response");
        let unit=record.payload.get("unit").and_then(|value|value.as_str()).unwrap_or("");
        if let Some(held)=record.payload.get("holdout") {
            ui.horizontal_wrapped(|ui| {
                if let Some(count)=held.get("count").and_then(|value|value.as_u64()){ui.label(format!("{count} held-out observations"));}
                if let Some(rmse)=held.get("rmse").and_then(|value|value.as_f64()){ui.label(format!("{property} RMSE: {rmse:.5} {unit}"));}
                if let Some(bias)=held.get("bias").and_then(|value|value.as_f64()){ui.label(format!("Bias: {bias:.5} {unit}"));}
                if let Some(coverage)=held.get("coverage_95").and_then(|value|value.as_f64()){ui.label(format!("Nominal 95% interval coverage: {:.1}%",coverage*100.));}
            });
        }
        ui.small("Metrics are retained model results; product qualification and release are separately scoped decisions.");
    });
    ui.add_space(12.);
}

fn draw_curve(ui: &mut egui::Ui, record: &Record) {
    let Some(curve) = record
        .payload
        .get("curve")
        .and_then(|value| value.as_array())
    else {
        return;
    };
    let points: Vec<_> = curve
        .iter()
        .filter_map(|point| {
            Some((
                point.get("time_s")?.as_f64()?,
                point.get("alpha_proxy")?.as_f64()?,
            ))
        })
        .collect();
    if points.len() < 2 {
        return;
    }
    ui.group(|ui| {
        ui.horizontal(|ui| {
            ui.strong("Latest cure proxy");
            ui.colored_label(egui::Color32::from_rgb(222,180,108), "SYNTHETIC · NOT QUALIFIED");
            if let Some(value)=record.payload.get("alpha_proxy").and_then(|value| value.as_f64()) { ui.label(format!("{:.1}%", value*100.)); }
        });
        let (rect,_) = ui.allocate_exact_size(egui::vec2(ui.available_width(),125.),egui::Sense::hover());
        let painter=ui.painter_at(rect);
        let time_max=points.last().map(|point| point.0).unwrap_or(1.).max(1e-9);
        for fraction in [0.,0.5,1.] {
            let y=rect.bottom()-fraction*rect.height();
            painter.line_segment([egui::pos2(rect.left(),y),egui::pos2(rect.right(),y)],egui::Stroke::new(1.,egui::Color32::from_rgb(45,66,67)));
        }
        let screen:Vec<_>=points.iter().map(|(time,alpha)|egui::pos2(rect.left()+(*time/time_max) as f32*rect.width(),rect.bottom()-*alpha as f32*rect.height())).collect();
        painter.add(egui::Shape::line(screen,egui::Stroke::new(2.,egui::Color32::from_rgb(101,213,173))));
        ui.small("Fictional thermal-dose model; not measured conversion or a production process specification.");
    });
    ui.add_space(12.);
}

fn short_id(value: &str) -> String {
    let shortened: String = value.chars().take(42).collect();
    if value.chars().count() > 42 {
        format!("{shortened}…")
    } else {
        shortened
    }
}
