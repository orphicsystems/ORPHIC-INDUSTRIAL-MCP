//! Bounded geometry projection contracts. Values retain their source units.
//! Camera normalization is a display transform, never a scientific conversion.
use serde_json::Value;

pub const MAX_POSITIONS: usize = 10_000;
pub const MAX_TRIANGLES: usize = 50_000;
pub const MAX_FRAME_POSITIONS: usize = 1_000_000;

#[derive(Clone, Debug)]
pub struct GeometryFrame {
    pub positions: Vec<[f64; 3]>,
    pub time: Option<f64>,
}

#[derive(Clone, Debug)]
pub struct SceneGeometry {
    pub artifact_id: String,
    pub format: String,
    pub unit: String,
    pub nature: String,
    pub frames: Vec<GeometryFrame>,
    pub time_unit: Option<String>,
    pub triangles: Vec<[u32; 3]>,
    pub elements: Vec<String>,
    pub bounds_min: [f64; 3],
    pub bounds_max: [f64; 3],
    pub center: [f64; 3],
    pub display_scale: f64,
}

fn required_text(value: &Value, key: &str) -> Result<String, String> {
    value
        .get(key)
        .and_then(Value::as_str)
        .filter(|text| !text.trim().is_empty())
        .map(str::to_owned)
        .ok_or_else(|| format!("Geometry {key} must be nonempty text"))
}

fn point(value: &Value) -> Result<[f64; 3], String> {
    let array = value
        .as_array()
        .filter(|array| array.len() == 3)
        .ok_or("Every position/bound must have exactly three coordinates")?;
    let mut result = [0.; 3];
    for axis in 0..3 {
        result[axis] = array[axis]
            .as_f64()
            .filter(|x| x.is_finite())
            .ok_or("Geometry coordinates must be finite numbers")?;
    }
    Ok(result)
}

fn positions(value: &Value) -> Result<Vec<[f64; 3]>, String> {
    let array = value
        .as_array()
        .ok_or("Geometry positions must be an array")?;
    if array.is_empty() || array.len() > MAX_POSITIONS {
        return Err(format!("Geometry requires 1–{MAX_POSITIONS} positions"));
    }
    array.iter().map(point).collect()
}

impl SceneGeometry {
    pub fn from_payload(payload: &Value) -> Result<Self, String> {
        let artifact_id = required_text(payload, "artifact_id")?;
        let format = required_text(payload, "format")?;
        if !matches!(
            format.as_str(),
            "xyz" | "pdb" | "stl" | "obj" | "trajectory_json" | "openusd_projection"
        ) {
            return Err(
                "Scene format must be xyz, pdb, stl, obj, trajectory_json or openusd_projection"
                    .into(),
            );
        }
        let unit = required_text(payload, "unit")?;
        if !matches!(unit.as_str(), "angstrom" | "nm" | "mm" | "m") {
            return Err("Geometry units must be angstrom, nm, mm or m".into());
        }
        let nature = required_text(payload, "nature")?;
        let initial = positions(
            payload
                .get("positions")
                .ok_or("Geometry positions required")?,
        )?;
        let bounds = payload.get("bounds").ok_or("Geometry bounds required")?;
        let initial_min = point(bounds.get("min").ok_or("Minimum bounds required")?)?;
        let initial_max = point(bounds.get("max").ok_or("Maximum bounds required")?)?;
        for axis in 0..3 {
            if initial_min[axis] > initial_max[axis] {
                return Err("Geometry bounds are reversed".into());
            }
            if initial
                .iter()
                .any(|p| p[axis] < initial_min[axis] || p[axis] > initial_max[axis])
            {
                return Err(
                    "Declared geometry bounds do not contain the retained positions".into(),
                );
            }
        }
        let elements: Vec<String> = match payload.get("elements") {
            None | Some(Value::Null) => Vec::new(),
            Some(value) => value
                .as_array()
                .ok_or("Geometry elements must be an array")?
                .iter()
                .map(|item| {
                    item.as_str()
                        .filter(|s| s.len() <= 8)
                        .map(str::to_owned)
                        .ok_or_else(|| {
                            "Element labels must be strings of at most eight characters".to_owned()
                        })
                })
                .collect::<Result<_, _>>()?,
        };
        if !elements.is_empty() && elements.len() != initial.len() {
            return Err("Element labels must match the position count".into());
        }
        let triangles = match payload.get("triangles") {
            None | Some(Value::Null) => Vec::new(),
            Some(value) => {
                let array = value
                    .as_array()
                    .ok_or("Geometry triangles must be an array")?;
                if array.len() > MAX_TRIANGLES {
                    return Err("Geometry triangle preview limit exceeded".into());
                }
                let mut result = Vec::with_capacity(array.len());
                for triangle in array {
                    let indices = triangle
                        .as_array()
                        .filter(|indices| indices.len() == 3)
                        .ok_or("Triangles require exactly three indices")?;
                    let mut output = [0; 3];
                    for axis in 0..3 {
                        let index = indices[axis]
                            .as_u64()
                            .ok_or("Triangle indices must be nonnegative integers")?;
                        if index >= initial.len() as u64 {
                            return Err("Triangle index is outside retained positions".into());
                        }
                        output[axis] = index as u32;
                    }
                    result.push(output);
                }
                result
            }
        };
        let mut time_unit = payload
            .get("time_unit")
            .and_then(Value::as_str)
            .map(str::to_owned);
        let frames = match payload.get("frames") {
            None | Some(Value::Null) => vec![GeometryFrame {
                positions: initial.clone(),
                time: None,
            }],
            Some(value) => {
                let array = value
                    .as_array()
                    .filter(|array| !array.is_empty())
                    .ok_or("Retained frames must be a nonempty array")?;
                if array.len().saturating_mul(initial.len()) > MAX_FRAME_POSITIONS {
                    return Err("Trajectory preview exceeds the retained position budget".into());
                }
                let mut result = Vec::with_capacity(array.len());
                for frame in array {
                    let data = positions(
                        frame
                            .get("positions")
                            .ok_or("Every frame requires positions")?,
                    )?;
                    if data.len() != initial.len() {
                        return Err(
                            "All retained frames must preserve point count and index identity"
                                .into(),
                        );
                    }
                    let time = if let Some(value) = frame.get("time_s") {
                        if time_unit.as_deref().is_some_and(|unit| unit != "s") {
                            return Err(
                                "time_s cannot be combined with a different declared time unit"
                                    .into(),
                            );
                        }
                        time_unit = Some("s".into());
                        Some(
                            value
                                .as_f64()
                                .filter(|x| x.is_finite())
                                .ok_or("Frame time must be finite")?,
                        )
                    } else {
                        frame
                            .get("time")
                            .map(|value| {
                                value
                                    .as_f64()
                                    .filter(|x| x.is_finite())
                                    .ok_or("Frame time must be finite")
                            })
                            .transpose()?
                    };
                    if let Some(unit) = frame.get("time_unit").and_then(Value::as_str) {
                        if time_unit.as_deref().is_some_and(|old| old != unit) {
                            return Err("Retained frame time units must agree".into());
                        }
                        time_unit = Some(unit.into());
                    }
                    result.push(GeometryFrame {
                        positions: data,
                        time,
                    });
                }
                if result.iter().all(|frame| frame.time.is_some())
                    && result.windows(2).any(|pair| pair[1].time < pair[0].time)
                {
                    return Err("Retained trajectory times must be ordered".into());
                }
                result
            }
        };
        let mut bounds_min = initial_min;
        let mut bounds_max = initial_max;
        for frame in &frames {
            for position in &frame.positions {
                for axis in 0..3 {
                    bounds_min[axis] = bounds_min[axis].min(position[axis]);
                    bounds_max[axis] = bounds_max[axis].max(position[axis]);
                }
            }
        }
        let center = std::array::from_fn(|axis| bounds_min[axis] * 0.5 + bounds_max[axis] * 0.5);
        let extent = (0..3)
            .map(|axis| bounds_max[axis] - bounds_min[axis])
            .fold(0., f64::max);
        if !extent.is_finite() {
            return Err("Geometry extent exceeds the supported display range".into());
        }
        let display_scale = if extent > 1e-30 { 4. / extent } else { 1. };
        if !display_scale.is_finite() {
            return Err("Geometry scale exceeds the supported display range".into());
        }
        Ok(Self {
            artifact_id,
            format,
            unit,
            nature,
            frames,
            time_unit,
            triangles,
            elements,
            bounds_min,
            bounds_max,
            center,
            display_scale,
        })
    }

    pub fn display_positions(&self, frame: usize) -> Vec<[f32; 3]> {
        self.frames[frame.min(self.frames.len() - 1)]
            .positions
            .iter()
            .map(|point| {
                std::array::from_fn(|axis| {
                    ((point[axis] - self.center[axis]) * self.display_scale) as f32
                })
            })
            .collect()
    }

    pub fn supports_playback(&self) -> bool {
        self.frames.len() > 1
            && self
                .time_unit
                .as_deref()
                .is_some_and(|unit| !unit.is_empty())
            && self.frames.iter().all(|frame| frame.time.is_some())
            && self
                .frames
                .windows(2)
                .all(|pair| pair[1].time > pair[0].time)
    }
}

/// Preserve femtosecond-scale source times in the operator display.
pub fn source_time_label(time: f64, unit: &str) -> String {
    format!("t = {time:.5e} {unit}")
}
