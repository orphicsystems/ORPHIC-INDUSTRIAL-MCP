use polyforge_runner::geometry::SceneGeometry;
use serde_json::{Value, json};

fn atom_payload() -> Value {
    json!({"artifact_id":"artifact:xyz","format":"xyz","unit":"angstrom","nature":"simulation",
        "positions":[[10.0,0.0,0.0],[12.0,0.0,0.0]],"elements":["C","O"],
        "bounds":{"min":[10.0,0.0,0.0],"max":[12.0,0.0,0.0]}})
}

#[test]
fn source_coordinates_and_units_survive_camera_normalization() {
    let scene = SceneGeometry::from_payload(&atom_payload()).unwrap();
    assert_eq!(scene.unit, "angstrom");
    assert_eq!(scene.frames[0].positions[0], [10., 0., 0.]);
    assert_eq!(
        scene.display_positions(0),
        vec![[-2., 0., 0.], [2., 0., 0.]]
    );
    assert!(!scene.supports_playback());
}

#[test]
fn triangle_indices_must_address_retained_vertices() {
    let mut source = atom_payload();
    source["triangles"] = json!([[0, 1, 2]]);
    assert!(
        SceneGeometry::from_payload(&source)
            .unwrap_err()
            .contains("outside")
    );
    source["triangles"] = json!([[0, 1, 1]]);
    assert_eq!(
        SceneGeometry::from_payload(&source).unwrap().triangles,
        vec![[0, 1, 1]]
    );
}

#[test]
fn element_labels_cannot_reorder_or_drop_source_points() {
    let mut source = atom_payload();
    source["elements"] = json!(["C"]);
    assert!(
        SceneGeometry::from_payload(&source)
            .unwrap_err()
            .contains("count")
    );
}

#[test]
fn arbitrary_units_are_not_silently_assumed() {
    let mut source = atom_payload();
    source["unit"] = json!("unknown");
    assert!(
        SceneGeometry::from_payload(&source)
            .unwrap_err()
            .contains("units")
    );
}

#[test]
fn only_explicit_retained_times_enable_playback() {
    let mut source = atom_payload();
    source["frames"] = json!([
        {"positions":[[10.,0.,0.],[12.,0.,0.]]},
        {"positions":[[10.,0.,0.],[13.,0.,0.]]}]);
    assert!(
        !SceneGeometry::from_payload(&source)
            .unwrap()
            .supports_playback()
    );
    source["time_unit"] = json!("ps");
    source["frames"][0]["time"] = json!(0.);
    source["frames"][1]["time"] = json!(2.);
    let scene = SceneGeometry::from_payload(&source).unwrap();
    assert!(scene.supports_playback());
    assert_eq!(scene.frames[1].time, Some(2.));
    assert_eq!(scene.bounds_max[0], 13.);
}

#[test]
fn frame_times_must_be_ordered_and_units_consistent() {
    let mut source = atom_payload();
    source["frames"] = json!([
        {"positions":[[10.,0.,0.],[12.,0.,0.]],"time_s":1.},
        {"positions":[[10.,0.,0.],[13.,0.,0.]],"time_s":0.}]);
    assert!(
        SceneGeometry::from_payload(&source)
            .unwrap_err()
            .contains("ordered")
    );
    source["frames"][1]["time_s"] = json!(2.);
    source["time_unit"] = json!("ps");
    assert!(
        SceneGeometry::from_payload(&source)
            .unwrap_err()
            .contains("time_s")
    );
}

#[test]
fn retained_frames_preserve_vertex_identity_count() {
    let mut source = atom_payload();
    source["frames"] = json!([{"positions":[[10.,0.,0.]],"time_s":0.}]);
    assert!(
        SceneGeometry::from_payload(&source)
            .unwrap_err()
            .contains("identity")
    );
}

#[test]
fn source_bounds_and_numeric_values_are_checked_before_rendering() {
    let mut source = atom_payload();
    source["bounds"]["max"] = json!([11., 0., 0.]);
    assert!(
        SceneGeometry::from_payload(&source)
            .unwrap_err()
            .contains("contain")
    );
    source = atom_payload();
    source["positions"][0][0] = json!("NaN");
    assert!(
        SceneGeometry::from_payload(&source)
            .unwrap_err()
            .contains("finite")
    );
}

#[test]
fn huge_preview_is_rejected_without_allocating_render_entities() {
    let mut source = atom_payload();
    source["positions"] = json!(vec![[0., 0., 0.]; 10001]);
    assert!(
        SceneGeometry::from_payload(&source)
            .unwrap_err()
            .contains("10000")
    );
}

#[test]
fn degenerate_single_point_is_a_supported_display_not_fake_extent() {
    let source = json!({"artifact_id":"artifact:point","format":"xyz","unit":"nm","nature":"synthetic",
        "positions":[[2.,2.,2.]],"bounds":{"min":[2.,2.,2.],"max":[2.,2.,2.]}});
    let scene = SceneGeometry::from_payload(&source).unwrap();
    assert_eq!(scene.display_positions(0), vec![[0., 0., 0.]]);
}

#[test]
fn canonical_trajectory_json_and_unassigned_elements_are_preserved() {
    let mut source = atom_payload();
    source["format"] = json!("trajectory_json");
    source["elements"] = json!(["", "O"]);
    source["frames"] = json!([
        {"positions":[[10.,0.,0.],[12.,0.,0.]],"time_s":0.},
        {"positions":[[10.,0.,0.],[13.,0.,0.]],"time_s":0.}]);
    let scene = SceneGeometry::from_payload(&source).unwrap();
    assert_eq!(scene.elements[0], "");
    assert!(!scene.supports_playback());
    source["frames"][1]["time_s"] = json!(1e-12);
    assert!(
        SceneGeometry::from_payload(&source)
            .unwrap()
            .supports_playback()
    );
}

#[test]
fn femtosecond_source_time_remains_visible_in_operator_label() {
    assert_eq!(
        polyforge_runner::geometry::source_time_label(2e-14, "s"),
        "t = 2.00000e-14 s"
    );
}

#[test]
fn retained_openusd_projection_preserves_declared_geometry_and_validation() {
    // Actual CPU OpenUSD-export preview, retained by the seven-stage program.
    // This is canonical mesh JSON, not a native USDA/RTX rendering capability.
    let mut source: Value =
        serde_json::from_str(include_str!("fixtures/openusd_projection.json")).unwrap();
    let scene = SceneGeometry::from_payload(&source).unwrap();
    assert_eq!(scene.format, "openusd_projection");
    assert_eq!(scene.unit, "m");
    assert_eq!(scene.nature, "synthetic");
    assert_eq!(scene.frames[0].positions.len(), 8);
    assert_eq!(scene.triangles.len(), 12);
    assert_eq!(scene.frames[0].positions[0], [-0.02, -0.03, 0.99]);
    assert_eq!(scene.bounds_max, [0.02, 0.03, 1.01]);
    assert!(scene.elements.is_empty());
    assert!(!scene.supports_playback());
    source["triangles"][0][0] = json!(8);
    assert!(
        SceneGeometry::from_payload(&source)
            .unwrap_err()
            .contains("outside")
    );
}
