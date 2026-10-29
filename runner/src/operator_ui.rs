//! Read-only operator display. Selection opens retained evidence or geometry;
//! this module has no gateway sender, solver, acquisition or control command.
use crate::RunnerState;
use crate::operator::{ChartPoint, DriftChart, OperatorWorkspace, Reference};
use bevy_egui::egui;
use std::collections::HashSet;

const ACCENT: egui::Color32 = egui::Color32::from_rgb(101, 213, 173);
const AMBER: egui::Color32 = egui::Color32::from_rgb(222, 180, 108);
const RED: egui::Color32 = egui::Color32::from_rgb(235, 146, 117);
const MUTED: egui::Color32 = egui::Color32::from_rgb(130, 148, 153);
const BLUE: egui::Color32 = egui::Color32::from_rgb(125, 177, 234);
const PAGE_SIZE: usize = 16;

#[derive(Default)]
pub struct OperatorPanelState {
    machine_id: String,
    drift_id: String,
    replay_id: String,
    replay_page: usize,
    cusum: bool,
}

pub enum OperatorAction {
    InspectRecord(String),
    OpenGeometry(String),
}

fn text(value: &Option<String>) -> &str {
    value.as_deref().unwrap_or("unknown")
}

fn numeric(value: Option<f64>) -> String {
    match value.filter(|number| number.is_finite()) {
        Some(number) if number != 0. && (number.abs() >= 10_000. || number.abs() < 0.001) => {
            format!("{number:.3e}")
        }
        Some(number) => format!("{number:.3}"),
        None => "unknown".into(),
    }
}

fn count(value: Option<u64>) -> String {
    value
        .map(|number| number.to_string())
        .unwrap_or_else(|| "unknown".into())
}

fn short(value: &str) -> String {
    let prefix: String = value.chars().take(36).collect();
    if prefix.len() < value.len() {
        format!("{prefix}…")
    } else {
        prefix
    }
}

fn inspect(ui: &mut egui::Ui, reference: &Reference, action: &mut Option<OperatorAction>) {
    if ui
        .link(&reference.title)
        .on_hover_text(&reference.id)
        .clicked()
    {
        *action = Some(OperatorAction::InspectRecord(reference.id.clone()));
    }
    ui.small(format!("Origin: {}", reference.nature));
}

fn issues(ui: &mut egui::Ui, values: &[String]) {
    for issue in values {
        ui.colored_label(AMBER, issue);
    }
}

fn in_scope(selected: &str, machine: Option<&str>) -> bool {
    selected.is_empty() || machine == Some(selected)
}

pub fn draw_operator(
    ui: &mut egui::Ui,
    workspace: &OperatorWorkspace,
    state: &RunnerState,
    panel: &mut OperatorPanelState,
) -> Option<OperatorAction> {
    let mut action = None;
    ui.horizontal_wrapped(|ui| {
        if let Some(received) = state.last_success {
            let age = received.elapsed().as_secs_f64();
            ui.colored_label(
                if state.last_error.is_some() || age > 5. {
                    AMBER
                } else {
                    ACCENT
                },
                format!("API snapshot received {age:.1} s ago"),
            );
        } else {
            ui.label("Awaiting an API snapshot");
        }
        if state.last_error.is_some() {
            ui.colored_label(AMBER, "Refresh failed · showing retained data");
        }
        ui.label("View only · machine controllers retain authority");
    });
    ui.small("API receipt time describes this display. Source clocks, evidence origin and frozen review times describe the observations.");
    if !workspace.integrity_confirmed {
        issues(ui, &workspace.issues);
        ui.label("Operator data is unavailable until the backend reports a valid ledger snapshot.");
        return None;
    }
    if !panel.machine_id.is_empty()
        && !workspace
            .machines
            .iter()
            .any(|m| m.reference.id == panel.machine_id)
    {
        panel.machine_id.clear();
    }
    ui.horizontal_wrapped(|ui| {
        ui.label("Machine scope");
        let selected = workspace
            .machines
            .iter()
            .find(|m| m.reference.id == panel.machine_id)
            .map(|m| m.reference.title.as_str())
            .unwrap_or("All retained scopes");
        egui::ComboBox::from_id_salt("operator_machine")
            .selected_text(selected)
            .width(360.)
            .show_ui(ui, |ui| {
                ui.selectable_value(&mut panel.machine_id, String::new(), "All retained scopes");
                for machine in &workspace.machines {
                    ui.selectable_value(
                        &mut panel.machine_id,
                        machine.reference.id.clone(),
                        &machine.reference.title,
                    );
                }
            });
    });
    ui.small(format!("{} machine declarations · {} advisory windows · {} recorded replays · {} drift assessments",
        workspace.machines.len(), workspace.windows.len(), workspace.replays.len(), workspace.drifts.len()));
    ui.add_space(8.);
    egui::ScrollArea::vertical().id_salt("operator_evidence_scroll").show(ui, |ui| {
        if !workspace.issues.is_empty() {
            ui.collapsing(format!("Unresolved projection context · {}", workspace.issues.len()), |ui| issues(ui, &workspace.issues));
        }
        egui::CollapsingHeader::new("Machine and interface declarations").default_open(true).show(ui, |ui| {
            for machine in workspace.machines.iter().filter(|m| in_scope(&panel.machine_id, Some(&m.reference.id))) {
                ui.group(|ui| {
                    inspect(ui, &machine.reference, &mut action);
                    ui.label(format!("Declared connection: {} · controller revision: {}", text(&machine.connection_status), text(&machine.controller_revision)));
                    if machine.interfaces.is_empty() { ui.small("No retained interface declaration for this machine."); }
                    for interface in &machine.interfaces {
                        ui.collapsing(format!("{} · {} · {}", interface.reference.title, text(&interface.protocol), text(&interface.mode)), |ui| {
                            inspect(ui, &interface.reference, &mut action);
                            ui.label(format!("Declared connection: {}", text(&interface.connection_status)));
                            if interface.sessions.is_empty() { ui.small("No retained acquisition session."); }
                            for session in &interface.sessions {
                                inspect(ui, &session.reference, &mut action);
                                ui.small(format!("Session record: {} · last recorded observation: {}", text(&session.status), text(&session.last_observed_at)));
                            }
                        });
                    }
                });
            }
            if workspace.machines.is_empty() { ui.label("No machine declaration is retained."); }
            ui.small("A declaration or an open acquisition session does not establish a currently connected physical machine.");
        });
        ui.add_space(12.);
        ui.strong("Recorded signal drift");
        let drifts: Vec<_> = workspace.drifts.iter().filter(|d| panel.machine_id.is_empty()
            || d.primary_machine_id.as_deref() == Some(panel.machine_id.as_str())
            || d.auxiliary_machine_id.as_deref() == Some(panel.machine_id.as_str())).collect();
        if !drifts.iter().any(|d| d.reference.id == panel.drift_id) {
            panel.drift_id = drifts.iter().rev().find(|d| d.status.as_deref() == Some("threshold_breach"))
                .or_else(|| drifts.last()).map(|d| d.reference.id.clone()).unwrap_or_default();
        }
        if let Some(drift) = drifts.iter().find(|d| d.reference.id == panel.drift_id) {
            egui::ComboBox::from_id_salt("operator_drift").selected_text(format!("{} · {}", text(&drift.status), short(&drift.reference.id)))
                .width(420.).show_ui(ui, |ui| {
                    for d in &drifts { ui.selectable_value(&mut panel.drift_id, d.reference.id.clone(),
                        format!("{} · {} · {}", text(&d.status), text(&d.as_of), short(&d.reference.id))); }
                });
        }
        if let Some(drift) = drifts.iter().find(|d| d.reference.id == panel.drift_id) {
            ui.group(|ui| {
                inspect(ui, &drift.reference, &mut action);
                ui.colored_label(if drift.status.as_deref() == Some("threshold_breach") { RED } else { AMBER },
                    format!("Retained result: {}", text(&drift.status)));
                ui.small(format!("Evaluated at: {} · retained unit: {}", text(&drift.as_of), text(&drift.unit)));
                ui.label(format!("Fixed declared baseline: target {} · sigma {} {}", numeric(drift.baseline_target), numeric(drift.baseline_sigma), text(&drift.unit)));
                ui.label(format!("{} original samples · {} evaluated · {} excluded · {} insufficient",
                    count(drift.sample_count), count(drift.evaluated_sample_count), count(drift.excluded_count), count(drift.insufficient_sample_count)));
                if !drift.reasons.is_empty() { ui.label(format!("Retained reasons: {}", drift.reasons.join(", "))); }
                issues(ui, &drift.issues);
                if let Some(chart) = &drift.chart {
                    ui.horizontal(|ui| {
                        ui.selectable_value(&mut panel.cusum, false, "EWMA and selected values");
                        ui.selectable_value(&mut panel.cusum, true, "Standardized CUSUM");
                    });
                    draw_chart(ui, chart, panel.cusum, text(&drift.unit));
                } else { ui.label("No eligible retained chart is available for this assessment."); }
                ui.small("The view does not refit the baseline or recompute the decision. Chart limits are not product specifications or material qualification.");
            });
        } else { ui.label("No drift assessment is retained for this scope."); }
        ui.add_space(12.);
        egui::CollapsingHeader::new("Advisory process windows").default_open(true).show(ui, |ui| {
            let mut visible = 0;
            for window in workspace.windows.iter().filter(|w| in_scope(&panel.machine_id, w.machine_id.as_deref())) {
                visible += 1;
                ui.group(|ui| {
                    inspect(ui, &window.reference, &mut action);
                    ui.label(format!("{} / {} · declared interval {} to {}", text(&window.parameter), text(&window.unit), numeric(window.min), numeric(window.max)));
                    ui.label(format!("Baseline {} · maximum step {} · advisory declaration: {}", numeric(window.baseline), numeric(window.max_step),
                        window.advisory_only.map(|value| value.to_string()).as_deref().unwrap_or("unknown")));
                    for (label, id) in [("Work order", &window.work_order_id), ("Recipe", &window.recipe_id)] {
                        if let Some(id) = id {
                            if ui.link(format!("{label}: {}", short(id))).on_hover_text(id).clicked() {
                                action = Some(OperatorAction::InspectRecord(id.clone()));
                            }
                        } else { ui.small(format!("{label}: unresolved")); }
                    }
                    issues(ui, &window.issues);
                });
            }
            if visible == 0 { ui.label("No advisory window is retained for this scope."); }
            ui.small("Displayed bounds belong to their exact work order and recipe. This view has no set-point or release action.");
        });
        ui.add_space(12.);
        egui::CollapsingHeader::new("Recorded digital-twin signals").default_open(true).show(ui, |ui| {
            let replays: Vec<_> = workspace.replays.iter().filter(|r| panel.machine_id.is_empty()
                || r.machine_ids.contains(&panel.machine_id)).collect();
            if !replays.iter().any(|r| r.reference.id == panel.replay_id) {
                panel.replay_id = replays.last().map(|r| r.reference.id.clone()).unwrap_or_default();
                panel.replay_page = 0;
            }
            let previous = panel.replay_id.clone();
            if let Some(replay) = replays.iter().find(|r| r.reference.id == panel.replay_id) {
                egui::ComboBox::from_id_salt("operator_replay").selected_text(short(&replay.reference.id)).width(420.).show_ui(ui, |ui| {
                    for r in &replays { ui.selectable_value(&mut panel.replay_id, r.reference.id.clone(),
                        format!("{} · {}", text(&r.as_of), short(&r.reference.id))); }
                });
            }
            if previous != panel.replay_id { panel.replay_page = 0; }
            if let Some(replay) = replays.iter().find(|r| r.reference.id == panel.replay_id) {
                inspect(ui, &replay.reference, &mut action);
                ui.label(format!("Mode: {} · synchronization: {}", text(&replay.mode), text(&replay.synchronization_status)));
                ui.colored_label(AMBER, format!("Freshness below is evaluated at the retained review time: {}", text(&replay.as_of)));
                issues(ui, &replay.issues);
                if let Some(id) = &replay.scene_id {
                    if ui.button("Open retained twin geometry →").clicked() { action = Some(OperatorAction::OpenGeometry(id.clone())); }
                }
                let pages = replay.rows.len().div_ceil(PAGE_SIZE).max(1);
                panel.replay_page = panel.replay_page.min(pages - 1);
                if pages > 1 {
                    ui.horizontal(|ui| {
                        if ui.add_enabled(panel.replay_page > 0, egui::Button::new("Previous rows")).clicked() { panel.replay_page -= 1; }
                        ui.label(format!("Page {} / {pages}", panel.replay_page + 1));
                        if ui.add_enabled(panel.replay_page + 1 < pages, egui::Button::new("Next rows")).clicked() { panel.replay_page += 1; }
                    });
                }
                ui.small(format!("{} original rows · values are displayed in each row's retained unit", replay.rows.len()));
                egui::ScrollArea::horizontal().id_salt("operator_signal_rows").show(ui, |ui| {
                    egui::Grid::new("operator_replay_grid").striped(true).min_col_width(110.).spacing([15., 9.]).show(ui, |ui| {
                        for header in ["Signal / clocks", "Retained value", "Replay value", "Quality", "Freshness at review", "Threshold / context"] { ui.strong(header); }
                        ui.end_row();
                        for row in replay.rows.iter().skip(panel.replay_page * PAGE_SIZE).take(PAGE_SIZE) {
                            ui.vertical(|ui| {
                                ui.set_min_width(250.);
                                if let Some(id) = &row.signal_id {
                                    if ui.link(short(id)).on_hover_text(id).clicked() { action = Some(OperatorAction::InspectRecord(id.clone())); }
                                } else { ui.label("Unresolved signal identity"); }
                                ui.small(format!("Source: {}", text(&row.source_timestamp)));
                                ui.small(format!("Capture: {}", text(&row.capture_timestamp)));
                            });
                            ui.label(format!("{} {}", numeric(row.retained_value), text(&row.unit)));
                            ui.label(format!("{} {}", numeric(row.replay_value), text(&row.unit)));
                            ui.vertical(|ui| {
                                ui.label(text(&row.quality));
                                ui.small(format!("Calibration: {}", text(&row.calibration_status)));
                            });
                            ui.label(text(&row.freshness));
                            ui.vertical(|ui| {
                                ui.label(text(&row.threshold_status));
                                ui.small(format!("Context complete: {}", row.context_complete.map(|value| value.to_string()).as_deref().unwrap_or("unknown")));
                            });
                            ui.end_row();
                        }
                    });
                });
                ui.small("Recorded replay is not a live clock or hardware connection. Missing source time and unknown quality remain visible.");
            } else { ui.label("No recorded twin replay is retained for this scope."); }
        });
        ui.add_space(12.);
        egui::CollapsingHeader::new("Geometry and simulation sources · all retained scopes").show(ui, |ui| {
            ui.small("Geometry keeps its own source units and identity. Sharing a scene does not bind a simulation or material to a machine.");
            for geometry in &workspace.geometries {
                ui.horizontal_wrapped(|ui| {
                    if ui.link(&geometry.reference.title).on_hover_text(&geometry.reference.id).clicked() {
                        action = Some(OperatorAction::InspectRecord(geometry.reference.id.clone()));
                    }
                    ui.small(format!("{} · {} · {} · {} retained frames", text(&geometry.format), text(&geometry.unit), geometry.reference.nature,
                        geometry.frame_count.map(|n| n.to_string()).unwrap_or_else(|| "unknown".into())));
                    if ui.button("Open 3D →").clicked() { action = Some(OperatorAction::OpenGeometry(geometry.reference.id.clone())); }
                });
            }
        });
    });
    action
}

fn draw_chart(ui: &mut egui::Ui, chart: &DriftChart, cusum: bool, unit: &str) {
    let points: Vec<&ChartPoint> = chart
        .segments
        .iter()
        .flat_map(|segment| segment.points.iter())
        .collect();
    if points.is_empty() {
        ui.label("No evaluated points in this retained chart.");
        return;
    }
    let values: Vec<f64> = points
        .iter()
        .flat_map(|p| {
            if cusum {
                vec![0., p.cusum_upper, p.cusum_lower, chart.cusum_h]
            } else {
                vec![p.value, p.ewma, p.lcl, p.ucl]
            }
        })
        .collect();
    let minimum = values.iter().copied().fold(f64::INFINITY, f64::min);
    let maximum = values.iter().copied().fold(f64::NEG_INFINITY, f64::max);
    // The projection bounds all numbers. Work in f64 until normalized so large
    // retained magnitudes cannot overflow the renderer's f32 coordinates.
    let padding = ((maximum - minimum).abs() * 0.08)
        .max(maximum.abs().max(minimum.abs()) * 1e-6)
        .max(1e-12);
    let low = minimum - padding;
    let high = maximum + padding;
    if !low.is_finite() || !high.is_finite() || high <= low {
        ui.label("Chart extent cannot be rendered; inspect the retained values.");
        return;
    }
    ui.small(if cusum {
        "Standardized CUSUM · upper / lower accumulators and fixed h".to_owned()
    } else {
        format!("EWMA / {unit} · selected values and retained lower / upper limits")
    });
    let (outer, response) = ui.allocate_exact_size(
        egui::vec2(ui.available_width().max(150.), 235.),
        egui::Sense::hover(),
    );
    let rect = egui::Rect::from_min_max(
        outer.min + egui::vec2(68., 12.),
        outer.max - egui::vec2(12., 30.),
    );
    let painter = ui.painter_at(outer);
    let plot = ui.painter_at(rect);
    let x_span = chart.sample_count.saturating_sub(1).max(1) as f64;
    let position = |index: u64, value: f64| {
        egui::pos2(
            rect.left()
                + (((index.saturating_sub(1) as f64) / x_span).clamp(0., 1.) as f32) * rect.width(),
            rect.bottom() - (((value - low) / (high - low)).clamp(0., 1.) as f32) * rect.height(),
        )
    };
    for fraction in [0., 0.5, 1.] {
        let y = rect.bottom() - fraction as f32 * rect.height();
        plot.line_segment(
            [egui::pos2(rect.left(), y), egui::pos2(rect.right(), y)],
            egui::Stroke::new(1., egui::Color32::from_rgb(45, 66, 67)),
        );
        painter.text(
            egui::pos2(rect.left() - 7., y),
            egui::Align2::RIGHT_CENTER,
            numeric(Some(low + fraction * (high - low))),
            egui::FontId::proportional(10.),
            MUTED,
        );
    }
    if cusum {
        plot.line_segment(
            [
                position(1, chart.cusum_h),
                position(chart.sample_count, chart.cusum_h),
            ],
            egui::Stroke::new(1., AMBER),
        );
    }
    // Each retained segment is a separate polyline. No point or line is
    // synthesized for excluded values, source gaps or insufficient segments.
    for segment in &chart.segments {
        let series: Vec<(Vec<egui::Pos2>, egui::Color32)> = if cusum {
            vec![
                (
                    segment
                        .points
                        .iter()
                        .map(|p| position(p.index, p.cusum_upper))
                        .collect(),
                    ACCENT,
                ),
                (
                    segment
                        .points
                        .iter()
                        .map(|p| position(p.index, p.cusum_lower))
                        .collect(),
                    BLUE,
                ),
            ]
        } else {
            vec![
                (
                    segment
                        .points
                        .iter()
                        .map(|p| position(p.index, p.value))
                        .collect(),
                    MUTED,
                ),
                (
                    segment
                        .points
                        .iter()
                        .map(|p| position(p.index, p.lcl))
                        .collect(),
                    AMBER,
                ),
                (
                    segment
                        .points
                        .iter()
                        .map(|p| position(p.index, p.ucl))
                        .collect(),
                    AMBER,
                ),
                (
                    segment
                        .points
                        .iter()
                        .map(|p| position(p.index, p.ewma))
                        .collect(),
                    ACCENT,
                ),
            ]
        };
        for (line, color) in series {
            for p in &line {
                plot.circle_filled(*p, 2., color);
            }
            if line.len() >= 2 {
                plot.add(egui::Shape::line(line, egui::Stroke::new(1.5, color)));
            }
        }
        for point in &segment.points {
            if (cusum && point.cusum_signal) || (!cusum && point.ewma_signal) {
                plot.circle_stroke(
                    position(
                        point.index,
                        if cusum {
                            point.cusum_upper.max(point.cusum_lower)
                        } else {
                            point.ewma
                        },
                    ),
                    5.,
                    egui::Stroke::new(2., RED),
                );
            }
        }
    }
    let evaluated: HashSet<_> = points.iter().map(|p| p.index).collect();
    for index in 1..=chart.sample_count {
        if !evaluated.contains(&index) {
            let x = position(index, low).x;
            painter.line_segment(
                [
                    egui::pos2(x, rect.bottom()),
                    egui::pos2(x, rect.bottom() + 5.),
                ],
                egui::Stroke::new(2., MUTED),
            );
        }
    }
    for index in [1, chart.sample_count] {
        painter.text(
            egui::pos2(position(index, low).x, rect.bottom() + 8.),
            egui::Align2::CENTER_TOP,
            index.to_string(),
            egui::FontId::proportional(11.),
            MUTED,
        );
    }
    if let Some(hover) = response.hover_pos().filter(|point| rect.contains(*point)) {
        let index =
            (1. + ((hover.x - rect.left()) as f64 / rect.width() as f64) * x_span).round() as u64;
        let description = points.iter().find(|p| p.index == index).map(|p| format!(
            "Original index {}\nSelected value: {} {}\nEWMA: {}\nLimits: {} to {}\nCUSUM upper/lower: {} / {}\nRetained signals: EWMA={} CUSUM={}",
            p.index, numeric(Some(p.value)), unit, numeric(Some(p.ewma)), numeric(Some(p.lcl)), numeric(Some(p.ucl)),
            numeric(Some(p.cusum_upper)), numeric(Some(p.cusum_lower)), p.ewma_signal, p.cusum_signal))
            .unwrap_or_else(|| format!("Original index {index}: no evaluated chart result"));
        response.on_hover_text(description);
    }
    ui.small(if cusum { "Original sample index · green / blue: upper / lower · gold: h · red ring: retained signal · ticks: no evaluated result" }
        else { "Original sample index · green: EWMA · gray: selected value · gold: limits · red ring: retained signal · ticks: no evaluated result" });
}
