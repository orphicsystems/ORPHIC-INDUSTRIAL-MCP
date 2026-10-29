use polyforge_runner::core::sha256;
use polyforge_runner::signal_analysis::{
    ALGORITHM_REVISION, MAX_INPUT_BYTES, MAX_SAMPLES, MAX_SEGMENTS, REQUEST_SCHEMA, RESULT_SCHEMA,
    SignalAnalysisPolicy, SignalAnalysisRequest, SignalAnalysisSegment, analyze, analyze_json,
    kernel_source_sha256,
};
use serde_json::{Value, json};
use std::io::Write;
use std::process::{Command, Output, Stdio};

fn policy() -> SignalAnalysisPolicy {
    SignalAnalysisPolicy {
        target: 0.0,
        sigma: 1.0,
        lambda: 0.2,
        l_factor: 3.0,
        k: 0.5,
        h: 4.77,
    }
}

fn request(values: &[f64]) -> SignalAnalysisRequest {
    SignalAnalysisRequest {
        schema: REQUEST_SCHEMA.into(),
        policy: policy(),
        segments: vec![SignalAnalysisSegment {
            id: 3,
            indices: (1..=values.len()).collect(),
            values: values.to_vec(),
        }],
    }
}

fn close(actual: f64, expected: f64) {
    assert!(
        (actual - expected).abs() <= 2.0e-13 * expected.abs().max(1.0),
        "actual {actual:.17e}; expected {expected:.17e}"
    );
}

fn worker(input: &[u8], arguments: &[&str]) -> Output {
    let mut child = Command::new(env!("CARGO_BIN_EXE_polyforge-signal-worker"))
        .args(arguments)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .unwrap();
    if arguments.is_empty() {
        child.stdin.take().unwrap().write_all(input).unwrap();
    }
    child.wait_with_output().unwrap()
}

#[test]
fn ewma_matches_independent_finite_sample_oracle() {
    let result = analyze(&request(&[1.0, 1.0, 1.0])).unwrap();
    let rows = &result.segments[0].rows;
    for (row, expected) in rows.iter().zip([0.2, 0.36, 0.488]) {
        close(row.ewma, expected);
    }
    // Direct finite geometric sums: Var(Z_t) = sigma² lambda² sum(a^(2j)).
    // These constants do not reuse the kernel's expm1/log1p evaluation.
    close(rows[0].ucl, 0.6);
    close(rows[1].ucl, 3.0 * 0.0656_f64.sqrt());
    close(rows[2].ucl, 3.0 * 0.081984_f64.sqrt());
    close(rows[2].lcl, -3.0 * 0.081984_f64.sqrt());
    assert!(rows.iter().all(|row| !row.ewma_signal));
}

#[test]
fn two_sided_cusum_matches_oracle_and_does_not_reset_after_signal() {
    for direction in [1.0, -1.0] {
        let result = analyze(&request(&[direction * 1.5; 7])).unwrap();
        for (ordinal, row) in result.segments[0].rows.iter().enumerate() {
            let (growing, zero) = if direction > 0.0 {
                (row.cusum_upper, row.cusum_lower)
            } else {
                (row.cusum_lower, row.cusum_upper)
            };
            close(growing, (ordinal + 1) as f64);
            close(zero, 0.0);
            assert_eq!(row.cusum_signal, ordinal >= 4);
        }
    }
}

#[test]
fn segment_gaps_reset_all_state_and_preserve_original_indices() {
    let mut input = request(&[1.5, 1.5]);
    input.segments[0].indices = vec![12, 13];
    input.segments.push(SignalAnalysisSegment {
        id: 8,
        indices: vec![42],
        values: vec![1.5],
    });
    let result = analyze(&input).unwrap();
    assert_eq!(result.sample_count, 3);
    assert_eq!(result.segments[0].id, 3);
    assert_eq!(result.segments[1].id, 8);
    let a = &result.segments[0].rows[0];
    let b = &result.segments[0].rows[1];
    let reset = &result.segments[1].rows[0];
    assert_eq!((a.index, b.index, reset.index), (12, 13, 42));
    assert_eq!((a.sample_ordinal, b.sample_ordinal), (0, 1));
    assert_eq!((reset.segment_id, reset.sample_ordinal), (8, 0));
    close(reset.ewma, a.ewma);
    close(reset.cusum_upper, a.cusum_upper);
    close(reset.ucl, a.ucl);
    close(b.ewma, 0.54);
    close(b.cusum_upper, 2.0);
}

#[test]
fn limits_and_cusum_threshold_use_strict_inequalities() {
    let mut input = request(&[3.0, -3.0, 4.0]);
    input.policy.lambda = 1.0;
    input.policy.k = 0.0;
    input.policy.h = 3.0;
    let result = analyze(&input).unwrap();
    for row in &result.segments[0].rows[..2] {
        assert!(!row.ewma_signal);
        assert!(!row.cusum_signal);
        close(row.lcl, -3.0);
        close(row.ucl, 3.0);
    }
    assert!(result.segments[0].rows[2].ewma_signal);
    assert!(result.segments[0].rows[2].cusum_signal);
    close(result.segments[0].rows[2].ewma, 4.0);
}

#[test]
fn affine_unit_change_preserves_signals_and_standardized_cusum() {
    let input = request(&[0.0, 0.1, -0.5, 3.0, 4.0, 5.0]);
    let mut converted = input.clone();
    let scale = 7.0;
    let offset = 273.15;
    converted.policy.target = input.policy.target * scale + offset;
    converted.policy.sigma = input.policy.sigma * scale;
    for value in &mut converted.segments[0].values {
        *value = *value * scale + offset;
    }
    let original = analyze(&input).unwrap();
    let changed = analyze(&converted).unwrap();
    for (a, b) in original.segments[0]
        .rows
        .iter()
        .zip(&changed.segments[0].rows)
    {
        close(b.ewma, a.ewma * scale + offset);
        close(b.ucl, a.ucl * scale + offset);
        close(b.lcl, a.lcl * scale + offset);
        close(b.cusum_upper, a.cusum_upper);
        close(b.cusum_lower, a.cusum_lower);
        assert_eq!(b.ewma_signal, a.ewma_signal);
        assert_eq!(b.cusum_signal, a.cusum_signal);
    }
}

#[test]
fn small_lambda_matches_geometric_sum_and_single_point_limit() {
    let mut input = request(&[0.0; 32]);
    input.policy.lambda = 1.0e-6;
    let result = analyze(&input).unwrap();
    let a_squared = (1.0_f64 - 1.0e-6).powi(2);
    let mut variance_sum = 0.0;
    let mut term = 1.0;
    for row in &result.segments[0].rows {
        variance_sum += term;
        term *= a_squared;
        close(row.ucl, 3.0e-6 * variance_sum.sqrt());
    }
    close(result.segments[0].rows[0].ucl, 3.0e-6);
}

#[test]
fn accepts_exact_budgets_and_finite_numeric_extremes() {
    let mut input = request(&vec![1.0e12; MAX_SAMPLES]);
    input.policy.target = -1.0e12;
    input.policy.sigma = 1.0e-12;
    input.policy.lambda = 1.0;
    input.policy.l_factor = 100.0;
    input.policy.k = 100.0;
    input.policy.h = 100.0;
    let result = analyze(&input).unwrap();
    assert_eq!(result.sample_count, MAX_SAMPLES);
    assert!(
        result.segments[0].rows[MAX_SAMPLES - 1]
            .cusum_upper
            .is_finite()
    );
    input.segments = (0..MAX_SEGMENTS)
        .map(|id| SignalAnalysisSegment {
            id,
            indices: vec![id],
            values: vec![0.0],
        })
        .collect();
    assert_eq!(analyze(&input).unwrap().segments.len(), MAX_SEGMENTS);
}

#[test]
fn sample_and_segment_budgets_fail_before_any_result() {
    let input = request(&vec![0.0; MAX_SAMPLES + 1]);
    assert_eq!(analyze(&input).unwrap_err().code, "sample_bound");
    let mut input = request(&[0.0]);
    input.segments = (0..=MAX_SEGMENTS)
        .map(|id| SignalAnalysisSegment {
            id,
            indices: vec![id],
            values: vec![0.0],
        })
        .collect();
    assert_eq!(analyze(&input).unwrap_err().code, "segment_bound");
    input.segments.clear();
    assert_eq!(analyze(&input).unwrap_err().code, "segment_bound");
}

#[test]
fn empty_or_mismatched_segments_and_global_reordering_are_rejected() {
    let mut input = request(&[1.0, 2.0]);
    input.segments[0].indices.pop();
    assert_eq!(analyze(&input).unwrap_err().code, "segment_shape");
    input.segments[0].values.clear();
    input.segments[0].indices.clear();
    assert_eq!(analyze(&input).unwrap_err().code, "segment_shape");
    for indices in [vec![1, 1], vec![2, 1]] {
        let mut input = request(&[1.0, 2.0]);
        input.segments[0].indices = indices;
        assert_eq!(analyze(&input).unwrap_err().code, "index_order");
    }
    let mut input = request(&[1.0, 2.0]);
    input.segments.push(SignalAnalysisSegment {
        id: 7,
        indices: vec![2],
        values: vec![3.0],
    });
    assert_eq!(analyze(&input).unwrap_err().code, "index_order");
    input.segments[1].indices[0] = 3;
    for id in [3, 2] {
        input.segments[1].id = id;
        assert_eq!(analyze(&input).unwrap_err().code, "segment_order");
    }
}

#[test]
fn policy_numeric_domains_and_nonfinite_typed_values_are_enforced() {
    let good = policy();
    let bad_policies = [
        SignalAnalysisPolicy {
            target: f64::NAN,
            ..good.clone()
        },
        SignalAnalysisPolicy {
            target: 1.0e12 + 1.0,
            ..good.clone()
        },
        SignalAnalysisPolicy {
            sigma: 0.0,
            ..good.clone()
        },
        SignalAnalysisPolicy {
            sigma: 0.5e-12,
            ..good.clone()
        },
        SignalAnalysisPolicy {
            sigma: 1.0e12 + 1.0,
            ..good.clone()
        },
        SignalAnalysisPolicy {
            lambda: 0.5e-6,
            ..good.clone()
        },
        SignalAnalysisPolicy {
            lambda: 1.0001,
            ..good.clone()
        },
        SignalAnalysisPolicy {
            l_factor: 0.0,
            ..good.clone()
        },
        SignalAnalysisPolicy {
            l_factor: 100.0001,
            ..good.clone()
        },
        SignalAnalysisPolicy {
            k: -0.0001,
            ..good.clone()
        },
        SignalAnalysisPolicy {
            k: 100.0001,
            ..good.clone()
        },
        SignalAnalysisPolicy {
            h: 0.0,
            ..good.clone()
        },
        SignalAnalysisPolicy {
            h: f64::INFINITY,
            ..good.clone()
        },
        SignalAnalysisPolicy {
            h: 100.0001,
            ..good.clone()
        },
    ];
    for bad in bad_policies {
        let mut input = request(&[0.0]);
        input.policy = bad;
        assert_eq!(analyze(&input).unwrap_err().code, "invalid_policy");
    }
    for value in [f64::NAN, f64::INFINITY, f64::NEG_INFINITY, 1.0e12 + 1.0] {
        assert_eq!(
            analyze(&request(&[value])).unwrap_err().code,
            "invalid_value"
        );
    }
}

#[test]
fn positive_variance_underflow_is_a_typed_error() {
    let mut input = request(&[0.0]);
    input.policy.sigma = 1.0e-12;
    input.policy.lambda = 1.0e-6;
    input.policy.l_factor = f64::from_bits(1);
    assert_eq!(analyze(&input).unwrap_err().code, "numerical_bound");
}

#[test]
fn strict_json_denies_duplicates_unknown_fields_nonfinite_and_wrong_types() {
    let valid = serde_json::to_vec(&request(&[1.0])).unwrap();
    let text = String::from_utf8(valid.clone()).unwrap();
    let invalid = [
        text.replacen("\"sigma\":1.0", "\"sigma\":1.0,\"sigma\":2.0", 1),
        text.replacen("\"sigma\":1.0", "\"sigma\":1.0,\"sig\\u006da\":2.0", 1),
        text.replacen("\"values\":[1.0]", "\"values\":[1.0],\"values\":[2.0]", 1),
        text.replacen("\"sigma\":1.0", "\"sigma\":NaN", 1),
        text.replacen("\"sigma\":1.0", "\"sigma\":1e999", 1),
        text.replacen("\"sigma\":1.0", "\"sigma\":true", 1),
        text.replacen("\"sigma\":1.0", "\"sigma\":null", 1),
        text.replacen("\"id\":3", "\"id\":-1", 1),
        text.replacen("\"indices\":[1]", "\"indices\":[1.5]", 1),
        format!("{text}\n{{}}"),
    ];
    for bytes in &invalid {
        assert!(analyze_json(bytes.as_bytes()).is_err(), "{bytes}");
    }
    for pointer in ["", "/policy", "/segments/0"] {
        let mut input: Value = serde_json::from_slice(&valid).unwrap();
        input
            .pointer_mut(pointer)
            .unwrap()
            .as_object_mut()
            .unwrap()
            .insert(
                "unselected_command".into(),
                json!("untrusted_marker_do_not_echo"),
            );
        let error = analyze_json(&serde_json::to_vec(&input).unwrap()).unwrap_err();
        assert_eq!(error.code, "invalid_request");
        assert!(!error.to_string().contains("untrusted_marker"));
    }
    let mut wrong_schema = request(&[0.0]);
    wrong_schema.schema = "unselected".into();
    assert_eq!(analyze(&wrong_schema).unwrap_err().code, "invalid_schema");
}

#[test]
fn input_byte_bound_and_compile_time_source_identity_are_verified() {
    assert_eq!(analyze_json(&[]).unwrap_err().code, "input_bound");
    assert_eq!(
        analyze_json(&vec![b' '; MAX_INPUT_BYTES + 1])
            .unwrap_err()
            .code,
        "input_bound"
    );
    let compiled_source = include_bytes!("../src/signal_analysis.rs");
    assert_eq!(kernel_source_sha256(), sha256(compiled_source));
    let input = request(&[0.0, 1.0]);
    let first = analyze(&input).unwrap();
    let second = analyze(&input).unwrap();
    assert_eq!(first, second);
    assert_eq!(first.schema, RESULT_SCHEMA);
    assert_eq!(first.algorithm_revision, ALGORITHM_REVISION);
    assert!(first.computational_only);
    assert_eq!(first.kernel_source_sha256.len(), 64);
}

#[test]
fn actual_binary_accepts_one_request_and_emits_only_computational_metadata() {
    let input = serde_json::to_vec(&request(&[1.5; 5])).unwrap();
    let output = worker(&input, &[]);
    assert!(output.status.success(), "{:?}", output);
    assert!(output.stderr.is_empty());
    let result: Value = serde_json::from_slice(&output.stdout).unwrap();
    assert_eq!(result.as_object().unwrap().len(), 6);
    assert_eq!(result["schema"], RESULT_SCHEMA);
    assert_eq!(result["sample_count"], 5);
    assert_eq!(result["computational_only"], true);
    assert_eq!(result["kernel_source_sha256"], kernel_source_sha256());
    assert_eq!(result["algorithm_revision"], ALGORITHM_REVISION);
    let row = &result["segments"][0]["rows"][4];
    assert_eq!(row["index"], 5);
    assert_eq!(row["segment_id"], 3);
    assert_eq!(row["sample_ordinal"], 4);
    assert_eq!(row["cusum_signal"], true);
    assert!(result.get("qualification").is_none());
    assert!(result.get("machine_write_enabled").is_none());
}

#[test]
fn actual_binary_fails_closed_without_echoing_input_or_interpreting_arguments() {
    let mut input = serde_json::to_value(request(&[0.0])).unwrap();
    input["command"] = json!("untrusted_marker_do_not_echo");
    let output = worker(&serde_json::to_vec(&input).unwrap(), &[]);
    assert_eq!(output.status.code(), Some(1));
    assert!(output.stderr.is_empty());
    assert!(!String::from_utf8_lossy(&output.stdout).contains("untrusted_marker"));
    let error: Value = serde_json::from_slice(&output.stdout).unwrap();
    assert_eq!(error["ok"], false);
    assert_eq!(error["error"]["code"], "invalid_request");
    assert!(output.stdout.len() < 512);
    let output = worker(&[], &["--file", "unselected"]);
    assert_eq!(output.status.code(), Some(1));
    let error: Value = serde_json::from_slice(&output.stdout).unwrap();
    assert_eq!(error["error"]["code"], "invalid_arguments");
}
