//! Bounded, computational-only statistics over already selected scalar segments.
//!
//! These independent implementations follow Roberts' finite-sample EWMA
//! variance (1959) and Page's two-sided standardized CUSUM (1954). The supplied
//! u-analytics source was reviewed as a method reference; no code or dependency
//! from it is included. The host retains responsibility for source quality,
//! clocks, physical units, gap segmentation, baseline provenance and applicability.
//! This module neither qualifies a material nor authorizes any machine action.

use crate::core::{parse_json_strict, sha256};
use serde::{Deserialize, Serialize};
use std::fmt;

pub const REQUEST_SCHEMA: &str = "polyforge.signal_analysis_request/0.1";
pub const RESULT_SCHEMA: &str = "polyforge.signal_analysis_result/0.1";
pub const ALGORITHM_REVISION: &str = "polyforge.ewma_cusum/0.1";
pub const MAX_INPUT_BYTES: usize = 1024 * 1024;
pub const MAX_SEGMENTS: usize = 64;
pub const MAX_SAMPLES: usize = 1024;
pub const MAX_SCALAR_ABS: f64 = 1.0e12;
pub const MIN_SIGMA: f64 = 1.0e-12;
pub const MIN_LAMBDA: f64 = 1.0e-6;

/// Hashes the exact kernel module bytes included when this executable compiled.
/// This is a source identity, not a claim about a binary or its dependencies.
pub fn kernel_source_sha256() -> String {
    sha256(include_bytes!("signal_analysis.rs"))
}

#[derive(Clone, Debug, Deserialize, Serialize, PartialEq)]
#[serde(deny_unknown_fields)]
pub struct SignalAnalysisPolicy {
    pub target: f64,
    pub sigma: f64,
    pub lambda: f64,
    pub l_factor: f64,
    pub k: f64,
    pub h: f64,
}

#[derive(Clone, Debug, Deserialize, Serialize, PartialEq)]
#[serde(deny_unknown_fields)]
pub struct SignalAnalysisSegment {
    pub id: usize,
    pub indices: Vec<usize>,
    pub values: Vec<f64>,
}

#[derive(Clone, Debug, Deserialize, Serialize, PartialEq)]
#[serde(deny_unknown_fields)]
pub struct SignalAnalysisRequest {
    pub schema: String,
    pub policy: SignalAnalysisPolicy,
    pub segments: Vec<SignalAnalysisSegment>,
}

#[derive(Clone, Debug, Serialize, PartialEq)]
pub struct SignalAnalysisRow {
    /// Original host-provided sample index, with no renumbering across gaps.
    pub index: usize,
    pub segment_id: usize,
    /// Zero-based ordinal within this independently resetting segment.
    pub sample_ordinal: usize,
    pub ewma: f64,
    pub lcl: f64,
    pub ucl: f64,
    pub ewma_signal: bool,
    pub cusum_upper: f64,
    pub cusum_lower: f64,
    pub cusum_signal: bool,
}

#[derive(Clone, Debug, Serialize, PartialEq)]
pub struct SignalAnalysisSegmentResult {
    pub id: usize,
    pub rows: Vec<SignalAnalysisRow>,
}

#[derive(Clone, Debug, Serialize, PartialEq)]
pub struct SignalAnalysisResult {
    pub schema: String,
    pub sample_count: usize,
    pub segments: Vec<SignalAnalysisSegmentResult>,
    pub algorithm_revision: String,
    pub kernel_source_sha256: String,
    pub computational_only: bool,
}

/// Error messages are fixed and bounded; rejected input is never echoed.
#[derive(Clone, Debug, Serialize, PartialEq, Eq)]
pub struct SignalAnalysisError {
    pub code: &'static str,
    pub message: &'static str,
}

impl SignalAnalysisError {
    pub fn new(code: &'static str, message: &'static str) -> Self {
        Self { code, message }
    }
}

impl fmt::Display for SignalAnalysisError {
    fn fmt(&self, formatter: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(formatter, "{}: {}", self.code, self.message)
    }
}

impl std::error::Error for SignalAnalysisError {}

type Result<T> = std::result::Result<T, SignalAnalysisError>;

fn bounded_scalar(value: f64) -> bool {
    value.is_finite() && value.abs() <= MAX_SCALAR_ABS
}

fn validate(request: &SignalAnalysisRequest) -> Result<usize> {
    if request.schema != REQUEST_SCHEMA {
        return Err(SignalAnalysisError::new(
            "invalid_schema",
            "The fixed signal analysis request schema is required",
        ));
    }
    let policy = &request.policy;
    if ![
        policy.target,
        policy.sigma,
        policy.lambda,
        policy.l_factor,
        policy.k,
        policy.h,
    ]
    .into_iter()
    .all(bounded_scalar)
        || policy.sigma < MIN_SIGMA
        || !(MIN_LAMBDA..=1.0).contains(&policy.lambda)
        || policy.l_factor <= 0.0
        || policy.l_factor > 100.0
        || !(0.0..=100.0).contains(&policy.k)
        || policy.h <= 0.0
        || policy.h > 100.0
    {
        return Err(SignalAnalysisError::new(
            "invalid_policy",
            "Policy parameters must satisfy the fixed finite numeric bounds",
        ));
    }
    if request.segments.is_empty() || request.segments.len() > MAX_SEGMENTS {
        return Err(SignalAnalysisError::new(
            "segment_bound",
            "A request requires one to sixty-four nonempty segments",
        ));
    }
    let mut sample_count = 0usize;
    let mut previous_id = None;
    let mut previous_index = None;
    for segment in &request.segments {
        if previous_id.is_some_and(|id| segment.id <= id) {
            return Err(SignalAnalysisError::new(
                "segment_order",
                "Segment identifiers must be strictly increasing",
            ));
        }
        previous_id = Some(segment.id);
        if segment.values.is_empty() || segment.values.len() != segment.indices.len() {
            return Err(SignalAnalysisError::new(
                "segment_shape",
                "Each segment requires equal nonempty index and value arrays",
            ));
        }
        sample_count = sample_count
            .checked_add(segment.values.len())
            .filter(|count| *count <= MAX_SAMPLES)
            .ok_or_else(|| {
                SignalAnalysisError::new(
                    "sample_bound",
                    "The total sample count exceeds one thousand twenty-four",
                )
            })?;
        for (&index, &value) in segment.indices.iter().zip(&segment.values) {
            if previous_index.is_some_and(|previous| index <= previous) {
                return Err(SignalAnalysisError::new(
                    "index_order",
                    "Original sample indices must be globally strictly increasing",
                ));
            }
            previous_index = Some(index);
            if !bounded_scalar(value) {
                return Err(SignalAnalysisError::new(
                    "invalid_value",
                    "Every selected value must satisfy the fixed finite scalar bound",
                ));
            }
        }
    }
    Ok(sample_count)
}

/// Decode exactly one finite, duplicate-free request before typed validation.
pub fn analyze_json(bytes: &[u8]) -> Result<SignalAnalysisResult> {
    let value = parse_json_strict(bytes, MAX_INPUT_BYTES).map_err(|error| {
        if error.code == "input_bound" {
            SignalAnalysisError::new(
                "input_bound",
                "A nonempty request of at most one MiB is required",
            )
        } else {
            SignalAnalysisError::new(
                "invalid_json",
                "A single finite duplicate-free JSON request is required",
            )
        }
    })?;
    let request = serde_json::from_value(value).map_err(|_| {
        SignalAnalysisError::new(
            "invalid_request",
            "Request fields and scalar types must match the fixed contract exactly",
        )
    })?;
    analyze(&request)
}

/// Analyze finite, preselected segments. Every segment starts at target/zero.
/// No baseline is estimated or adapted from the monitoring samples.
pub fn analyze(request: &SignalAnalysisRequest) -> Result<SignalAnalysisResult> {
    let sample_count = validate(request)?;
    let policy = &request.policy;
    let mut segments = Vec::with_capacity(request.segments.len());
    for segment in &request.segments {
        let mut ewma = policy.target;
        let mut cusum_upper = 0.0;
        let mut cusum_lower = 0.0;
        let mut rows = Vec::with_capacity(segment.values.len());
        for (sample_ordinal, (&index, &value)) in
            segment.indices.iter().zip(&segment.values).enumerate()
        {
            ewma = policy.lambda.mul_add(value - ewma, ewma);
            // expm1/log1p preserve early finite-sample variance for small lambda.
            // lambda==1 has zero carry-over and exactly unit variance factor.
            let variance_factor = if policy.lambda == 1.0 {
                1.0
            } else {
                let exponent = 2.0 * (sample_ordinal + 1) as f64 * (-policy.lambda).ln_1p();
                policy.lambda / (2.0 - policy.lambda) * -exponent.exp_m1()
            };
            let half_width = policy.l_factor * policy.sigma * variance_factor.sqrt();
            let lcl = policy.target - half_width;
            let ucl = policy.target + half_width;
            let standardized = (value - policy.target) / policy.sigma;
            cusum_upper = (cusum_upper + standardized - policy.k).max(0.0);
            cusum_lower = (cusum_lower - standardized - policy.k).max(0.0);
            if half_width <= 0.0
                || ![
                    variance_factor,
                    half_width,
                    ewma,
                    lcl,
                    ucl,
                    standardized,
                    cusum_upper,
                    cusum_lower,
                ]
                .into_iter()
                .all(f64::is_finite)
            {
                return Err(SignalAnalysisError::new(
                    "numerical_bound",
                    "Derived statistics cannot be represented as finite bounded results",
                ));
            }
            rows.push(SignalAnalysisRow {
                index,
                segment_id: segment.id,
                sample_ordinal,
                ewma,
                lcl,
                ucl,
                ewma_signal: ewma < lcl || ewma > ucl,
                cusum_upper,
                cusum_lower,
                cusum_signal: cusum_upper > policy.h || cusum_lower > policy.h,
            });
        }
        segments.push(SignalAnalysisSegmentResult {
            id: segment.id,
            rows,
        });
    }
    Ok(SignalAnalysisResult {
        schema: RESULT_SCHEMA.into(),
        sample_count,
        segments,
        algorithm_revision: ALGORITHM_REVISION.into(),
        kernel_source_sha256: kernel_source_sha256(),
        computational_only: true,
    })
}
