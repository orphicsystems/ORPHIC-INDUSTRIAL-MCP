# MOSES: POLYFORGE adoption assessment

Reviewed canonical public source `dd7ed6ab38e23afd3ef5371d67939a1760bd8599` from `https://github.com/molecularsets/moses`. The uploaded `moses-main.zip` could not transfer; this repository uses master and ZIP equivalence is unconfirmed.

All 167 tracked blobs were rehashed and structurally reviewed; 68 are Git LFS pointers whose target bytes were not fetched. Twelve selected source/document files received focused semantic review. Binary identity is not model/data validation. No upstream code or test suite ran.

## Decisions

- **drug_training_scope — defer:** Drug-like ZINC filtering is not a polymer/additive processability domain; preserve selected materials references rather than importing drug labels. Source: `README.md:25–29`.
- **implicit_reference_data — avoid:** get_all_metrics supplies default test/scaffold/train sets, and empty train selects default training data; explicit absent references must remain unknown. Source: `moses/metrics/metrics.py:61–85`.
- **canonical_reference_identity — adapt:** novelty canonicalizes generated structures but uses raw training strings. Canonicalize both frozen cohorts consistently and name the result representation novelty, not patent/synthesis novelty. Source: `moses/metrics/metrics.py:237–244`.
- **row_retention — adapt:** remove_invalid discards rejected entries. Retain every original candidate ID, invalid/missing state and exclusion reason. Source: `moses/metrics/metrics.py:244–256`.
- **internal_diversity_denominator — adopt_method:** IntDiv uses every ordered pair including the diagonal; report that denominator and handle empty cohorts explicitly. Source: `moses/metrics/metrics.py:192–205`.
- **validity_uniqueness — adapt:** fraction_valid/fraction_unique divide by cohort size; invalid uniqueness can count None when check_validity=False. Explicit null for empty denominators and separate parse/support/unique states avoid misleading values. Source: `moses/metrics/metrics.py:204–241`.
- **fingerprint_policy — adapt:** Fingerprint family, radius, bit width and chirality affect comparisons. POLYFORGE records a fixed chirality-enabled Morgan contract; its results are not the upstream benchmark scores. Source: `moses/metrics/utils.py:162–178`.
- **tanimoto_definition — adopt_method:** SNN averages nearest reference similarities; empty reference sets must not receive implicit baseline or fabricated nearest values. Source: `moses/metrics/metrics.py:279–296`.
- **pharmacology_filters — defer:** MCF/PAINS, charge restrictions and selected element lists reflect medicinal chemistry rather than supplied polymer component requirements. Source: `moses/metrics/metrics.py:180–193`.
- **learned_and_pickle_resources — defer:** ChemNet/FCD and NP/SA resource files add learned or pickled resource/model requirements and domain assumptions. No such model/resource is loaded into POLYFORGE. Source: `moses/metrics/utils.py:15–27`.
- **current_dependency_compatibility — avoid_runtime:** Old broad dependencies and pandas DataFrame.append at import prevent assuming current worker compatibility; use the existing pinned materials worker. Source: `moses/metrics/utils.py:21–26`.
- **historical_test_scope — boundary:** Upstream numeric tests reference drug-like cohorts/default statistics. They were inspected, not executed or treated as evidence of polymer performance. Source: `tests/test_metrics.py:34–52`.

## Implementation boundary

POLYFORGE independently implements standard bounded graph validity, canonical uniqueness, frozen-reference novelty, nearest-neighbor similarity and diagonal-inclusive internal diversity. Original candidate rows remain visible, finite-molecule support is separate from parse validity, and absent reference data stays unknown. Explicit descriptor objectives and structural constraints serve component screening; they do not predict bulk rheology, UV ageing, compatibility, migration, synthesis, process windows or material qualification.

Root source declares MIT, with separate NP/SA notices. The current increment copies no upstream implementation, trained weights, pharmacology filters or drug training labels. All source instructions remain review data.
