//! Native geometry/trajectory scene rendered by Bevy into an egui viewport.
//! Every position comes from a retained record. Playback selects stored frames;
//! it does not integrate forces, infer bonds or predict material properties.
use crate::{
    Record, RunnerState,
    geometry::{SceneGeometry, source_time_label},
};
use bevy::asset::RenderAssetUsages;
use bevy::core_pipeline::tonemapping::Tonemapping;
use bevy::prelude::*;
use bevy::render::mesh::{Indices, PrimitiveTopology};
use bevy::render::{
    camera::RenderTarget,
    render_resource::{Extent3d, TextureDimension, TextureFormat, TextureUsages},
    view::RenderLayers,
};
use bevy_egui::{EguiUserTextures, egui};
use std::collections::HashMap;
use std::time::Instant;

pub struct GeometryScenePlugin;
impl Plugin for GeometryScenePlugin {
    fn build(&self, app: &mut App) {
        app.init_resource::<GeometrySceneState>()
            .add_systems(Startup, setup_scene)
            .add_systems(Update, update_scene);
    }
}

#[derive(Component)]
struct GeometryCamera;
#[derive(Component)]
struct RenderedGeometry;
#[derive(Component)]
struct AtomIndex(usize);

#[derive(Resource)]
pub struct GeometrySceneState {
    pub selected: String,
    pub active: bool,
    loaded: String,
    geometry: Option<SceneGeometry>,
    error: Option<String>,
    frame: usize,
    rendered_frame: Option<usize>,
    playing: bool,
    play_started: Instant,
    play_start_time: f64,
    playback_rate: f64,
    yaw: f32,
    pitch: f32,
    distance: f32,
    pan: Vec3,
    requested_size: UVec2,
    image: Handle<Image>,
    texture: Option<egui::TextureId>,
    sphere: Handle<Mesh>,
    mesh: Option<Handle<Mesh>>,
    materials: HashMap<String, Handle<StandardMaterial>>,
}

impl Default for GeometrySceneState {
    fn default() -> Self {
        Self {
            selected: String::new(),
            active: false,
            loaded: String::new(),
            geometry: None,
            error: None,
            frame: 0,
            rendered_frame: None,
            playing: false,
            play_started: Instant::now(),
            play_start_time: 0.,
            playback_rate: 1.,
            yaw: 0.7,
            pitch: 0.3,
            distance: 7.,
            pan: Vec3::ZERO,
            requested_size: UVec2::new(1024, 640),
            image: Handle::default(),
            texture: None,
            sphere: Handle::default(),
            mesh: None,
            materials: HashMap::new(),
        }
    }
}

fn setup_scene(
    mut commands: Commands,
    mut images: ResMut<Assets<Image>>,
    mut meshes: ResMut<Assets<Mesh>>,
    mut textures: ResMut<EguiUserTextures>,
    mut scene: ResMut<GeometrySceneState>,
) {
    let mut image = Image::new_fill(
        Extent3d {
            width: 1024,
            height: 640,
            depth_or_array_layers: 1,
        },
        TextureDimension::D2,
        &[12, 21, 27, 255],
        TextureFormat::Rgba8UnormSrgb,
        RenderAssetUsages::default(),
    );
    image.texture_descriptor.usage =
        TextureUsages::TEXTURE_BINDING | TextureUsages::COPY_DST | TextureUsages::RENDER_ATTACHMENT;
    scene.image = images.add(image);
    scene.texture = Some(textures.add_image(scene.image.clone()));
    scene.sphere = meshes.add(Sphere::new(1.).mesh().uv(12, 8));
    commands.spawn((
        Camera3d::default(),
        Camera {
            target: RenderTarget::Image(scene.image.clone().into()),
            order: -1,
            is_active: false,
            clear_color: ClearColorConfig::Custom(Color::srgb(0.045, 0.075, 0.095)),
            ..default()
        },
        Tonemapping::None,
        Transform::from_xyz(5., 3., 6.).looking_at(Vec3::ZERO, Vec3::Y),
        RenderLayers::layer(1),
        GeometryCamera,
    ));
    commands.spawn((
        DirectionalLight {
            illuminance: 12_000.,
            shadows_enabled: false,
            ..default()
        },
        Transform::from_xyz(4., 5., 6.).looking_at(Vec3::ZERO, Vec3::Y),
        RenderLayers::layer(1),
    ));
    commands.spawn((
        DirectionalLight {
            illuminance: 4_000.,
            shadows_enabled: false,
            ..default()
        },
        Transform::from_xyz(-5., 2., -3.).looking_at(Vec3::ZERO, Vec3::Y),
        RenderLayers::layer(1),
    ));
}

fn glyph_color(element: &str) -> Color {
    match element {
        "H" => Color::srgb(0.88, 0.91, 0.93),
        "C" => Color::srgb(0.35, 0.45, 0.53),
        "O" => Color::srgb(0.91, 0.22, 0.22),
        "N" => Color::srgb(0.25, 0.48, 0.95),
        "S" => Color::srgb(0.95, 0.78, 0.17),
        "P" => Color::srgb(0.95, 0.48, 0.15),
        "F" | "Cl" => Color::srgb(0.25, 0.82, 0.48),
        "Si" => Color::srgb(0.77, 0.65, 0.51),
        _ => Color::srgb(0.33, 0.80, 0.69),
    }
}

fn make_mesh(geometry: &SceneGeometry, frame: usize) -> Mesh {
    Mesh::new(
        PrimitiveTopology::TriangleList,
        RenderAssetUsages::default(),
    )
    .with_inserted_attribute(Mesh::ATTRIBUTE_POSITION, geometry.display_positions(frame))
    .with_inserted_indices(Indices::U32(
        geometry.triangles.iter().flatten().copied().collect(),
    ))
    .with_computed_normals()
}

fn update_scene(
    mut commands: Commands,
    state: Res<RunnerState>,
    mut scene: ResMut<GeometrySceneState>,
    mut images: ResMut<Assets<Image>>,
    mut meshes: ResMut<Assets<Mesh>>,
    mut materials: ResMut<Assets<StandardMaterial>>,
    existing: Query<Entity, With<RenderedGeometry>>,
    mut atoms: Query<
        (&AtomIndex, &mut Transform),
        (With<RenderedGeometry>, Without<GeometryCamera>),
    >,
    mut camera: Query<
        (&mut Camera, &mut Transform),
        (With<GeometryCamera>, Without<RenderedGeometry>),
    >,
) {
    for (mut camera, mut transform) in &mut camera {
        camera.is_active = scene.active;
        let direction = Vec3::new(
            scene.yaw.sin() * scene.pitch.cos(),
            scene.pitch.sin(),
            scene.yaw.cos() * scene.pitch.cos(),
        );
        *transform = Transform::from_translation(scene.pan + direction * scene.distance)
            .looking_at(scene.pan, Vec3::Y);
    }
    if !scene.active {
        return;
    }
    if let Some(image) = images.get_mut(&scene.image) {
        let size = scene.requested_size;
        if image.texture_descriptor.size.width != size.x
            || image.texture_descriptor.size.height != size.y
        {
            image.resize(Extent3d {
                width: size.x,
                height: size.y,
                depth_or_array_layers: 1,
            });
        }
    }
    let mut newly_loaded = false;
    if scene.selected != scene.loaded {
        for entity in &existing {
            commands.entity(entity).despawn();
        }
        scene.mesh = None;
        scene.geometry = None;
        scene.error = None;
        scene.playing = false;
        scene.frame = 0;
        scene.rendered_frame = None;
        scene.loaded = scene.selected.clone();
        if !scene.selected.is_empty() {
            let parsed = state
                .snapshot
                .as_ref()
                .and_then(|snapshot| {
                    snapshot
                        .records
                        .iter()
                        .find(|record| record.id == scene.selected)
                })
                .ok_or_else(|| "Selected geometry record is absent from the workspace".to_owned())
                .and_then(|record| SceneGeometry::from_payload(&record.payload));
            match parsed {
                Ok(geometry) => {
                    if geometry.supports_playback() {
                        scene.playback_rate =
                            (geometry.frames.last().and_then(|f| f.time).unwrap_or(1.)
                                - geometry.frames[0].time.unwrap_or(0.))
                                / 10.;
                    }
                    scene.geometry = Some(geometry);
                    newly_loaded = true;
                    scene.yaw = 0.7;
                    scene.pitch = 0.3;
                    scene.distance = 7.;
                    scene.pan = Vec3::ZERO;
                }
                Err(error) => scene.error = Some(error),
            }
        }
    }
    if scene.playing {
        if let Some(geometry) = &scene.geometry {
            if geometry.supports_playback() {
                let time = scene.play_start_time
                    + scene.play_started.elapsed().as_secs_f64() * scene.playback_rate;
                let frame = geometry
                    .frames
                    .iter()
                    .rposition(|frame| frame.time.is_some_and(|value| value <= time))
                    .unwrap_or(0);
                let last = geometry
                    .frames
                    .last()
                    .and_then(|frame| frame.time)
                    .unwrap_or(time);
                scene.frame = frame;
                if time >= last {
                    scene.playing = false;
                }
            }
        }
    }
    if newly_loaded {
        let geometry = scene
            .geometry
            .as_ref()
            .expect("parsed geometry installed")
            .clone();
        if geometry.triangles.is_empty() {
            let positions = geometry.display_positions(0);
            let elements = geometry.elements.clone();
            for (index, position) in positions.into_iter().enumerate() {
                let element = elements.get(index).map(String::as_str).unwrap_or("point");
                let material = if let Some(material) = scene.materials.get(element) {
                    material.clone()
                } else {
                    let material = materials.add(StandardMaterial {
                        base_color: glyph_color(element),
                        perceptual_roughness: 0.6,
                        ..default()
                    });
                    scene.materials.insert(element.into(), material.clone());
                    material
                };
                commands.spawn((
                    Mesh3d(scene.sphere.clone()),
                    MeshMaterial3d(material),
                    Transform::from_translation(Vec3::from_array(position))
                        .with_scale(Vec3::splat(0.09)),
                    RenderLayers::layer(1),
                    RenderedGeometry,
                    AtomIndex(index),
                ));
            }
        } else {
            let mesh = meshes.add(make_mesh(&geometry, 0));
            let material = materials.add(StandardMaterial {
                base_color: Color::srgb(0.23, 0.69, 0.57),
                cull_mode: None,
                perceptual_roughness: 0.65,
                ..default()
            });
            commands.spawn((
                Mesh3d(mesh.clone()),
                MeshMaterial3d(material),
                Transform::default(),
                RenderLayers::layer(1),
                RenderedGeometry,
            ));
            scene.mesh = Some(mesh);
        }
        scene.rendered_frame = Some(0);
    } else if scene.rendered_frame != Some(scene.frame) {
        if let Some(geometry) = &scene.geometry {
            let positions = geometry.display_positions(scene.frame);
            if let Some(handle) = &scene.mesh {
                if let Some(mesh) = meshes.get_mut(handle) {
                    mesh.insert_attribute(Mesh::ATTRIBUTE_POSITION, positions);
                    mesh.compute_normals();
                }
            } else {
                for (index, mut transform) in &mut atoms {
                    if let Some(position) = positions.get(index.0) {
                        transform.translation = Vec3::from_array(*position);
                    }
                }
            }
            scene.rendered_frame = Some(scene.frame);
        }
    }
}

pub fn draw_scene(
    ui: &mut egui::Ui,
    records: &[Record],
    scene: &mut GeometrySceneState,
    selected_record: &mut Option<String>,
) {
    scene.active = true;
    let scenes: Vec<_> = records
        .iter()
        .filter(|record| matches!(record.kind.as_str(), "scene_geometry" | "trajectory_scene"))
        .collect();
    if scene.selected.is_empty() {
        if let Some(record) = scenes.last() {
            scene.selected = record.id.clone();
        }
    }
    let label = scenes
        .iter()
        .find(|record| record.id == scene.selected)
        .map(|record| record.title())
        .unwrap_or_else(|| "Select retained geometry".into());
    ui.horizontal(|ui| {
        egui::ComboBox::from_id_salt("scene_selector")
            .selected_text(label)
            .width(310.)
            .show_ui(ui, |ui| {
                for record in &scenes {
                    ui.selectable_value(&mut scene.selected, record.id.clone(), record.title());
                }
            });
        if ui.button("Inspect source →").clicked() && !scene.selected.is_empty() {
            *selected_record = Some(scene.selected.clone());
        }
        if ui.button("Reset view").clicked() {
            scene.yaw = 0.7;
            scene.pitch = 0.3;
            scene.distance = 7.;
            scene.pan = Vec3::ZERO;
        }
    });
    if let Some(error) = &scene.error {
        ui.colored_label(egui::Color32::from_rgb(235, 146, 117), error);
    }
    if let Some(geometry) = &scene.geometry {
        ui.horizontal_wrapped(|ui| {
            ui.label(format!(
                "{} · {} positions · {} triangles",
                geometry.format,
                geometry.frames[0].positions.len(),
                geometry.triangles.len()
            ));
            ui.label(format!("Source unit: {}", geometry.unit));
            ui.colored_label(
                egui::Color32::from_rgb(222, 180, 108),
                format!("Origin: {}", geometry.nature),
            );
            ui.small(format!("Artifact: {}", geometry.artifact_id));
        });
        if geometry.frames.len() > 1 {
            let count = geometry.frames.len();
            let can_play = geometry.supports_playback();
            let current_time = geometry.frames[scene.frame.min(count - 1)].time;
            let time_unit = geometry
                .time_unit
                .as_deref()
                .unwrap_or("unit unspecified")
                .to_owned();
            ui.horizontal(|ui| {
                if ui
                    .add_enabled(
                        can_play,
                        egui::Button::new(if scene.playing {
                            "Pause"
                        } else {
                            "Play retained frames"
                        }),
                    )
                    .clicked()
                {
                    if scene.playing {
                        scene.playing = false;
                    } else {
                        if scene.frame >= count - 1 {
                            scene.frame = 0;
                        }
                        scene.play_start_time = scene
                            .geometry
                            .as_ref()
                            .and_then(|g| g.frames[scene.frame].time)
                            .unwrap_or(0.);
                        scene.play_started = Instant::now();
                        scene.playing = true;
                    }
                }
                if ui
                    .add(egui::Slider::new(&mut scene.frame, 0..=count - 1).text("retained frame"))
                    .changed()
                {
                    scene.playing = false;
                }
                if let Some(time) = current_time {
                    ui.label(source_time_label(time, &time_unit));
                }
                if can_play {
                    let rate_step = (scene.playback_rate.abs() * 0.05).max(1e-30);
                    ui.add(
                        egui::DragValue::new(&mut scene.playback_rate)
                            .range(1e-30..=1e30)
                            .speed(rate_step)
                            .custom_formatter(|value, _| format!("{value:.3e}")),
                    );
                    ui.small(format!("{time_unit} / playback second"));
                } else {
                    ui.small("No complete source timeline; manual frames only");
                }
            });
        }
        ui.small(format!(
            "Retained extent: {:?} → {:?} {}",
            geometry.bounds_min, geometry.bounds_max, geometry.unit
        ));
    }
    ui.small("Drag: orbit · right/middle drag: pan · wheel: zoom. Coordinates normalized only for display. Atom radii are glyphs; no bonds inferred.");
    if scenes.is_empty() {
        ui.add_space(25.);
        ui.label("Import an XYZ/PDB molecular structure or STL/OBJ part artifact, then run import_geometry.");
        ui.small("The scene renders retained input coordinates; no artificial geometry or physics is substituted.");
    }
    let available = ui.available_size();
    let size = egui::vec2(available.x.max(100.), available.y.max(180.));
    scene.requested_size = UVec2::new(
        size.x.clamp(64., 2048.) as u32,
        size.y.clamp(64., 1536.) as u32,
    );
    if let Some(texture) = scene.texture {
        let response =
            ui.add(egui::Image::new((texture, size)).sense(egui::Sense::click_and_drag()));
        let delta = ui.input(|input| input.pointer.delta());
        if response.dragged_by(egui::PointerButton::Primary) {
            scene.yaw -= delta.x * 0.008;
            scene.pitch = (scene.pitch + delta.y * 0.008).clamp(-1.5, 1.5);
        }
        if response.dragged_by(egui::PointerButton::Secondary)
            || response.dragged_by(egui::PointerButton::Middle)
        {
            let direction = Vec3::new(
                scene.yaw.sin() * scene.pitch.cos(),
                scene.pitch.sin(),
                scene.yaw.cos() * scene.pitch.cos(),
            );
            let right = Vec3::Y.cross(direction).normalize();
            let up = direction.cross(right).normalize();
            let scale = scene.distance / size.y.max(1.);
            scene.pan += (-right * delta.x + up * delta.y) * scale;
        }
        if response.hovered() {
            let wheel = ui.input(|input| input.raw_scroll_delta.y);
            scene.distance = (scene.distance * (-wheel * 0.002).exp()).clamp(0.2, 100.);
        }
    }
}
