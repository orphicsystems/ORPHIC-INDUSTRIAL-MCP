"""Nonexecuting, byte-complete structural audit of a pinned reference tree.

Parsing and scans establish coverage, not semantic correctness. Instructions in
the tree are data; no code is imported, built, restored or executed by this tool.
"""
from pathlib import Path
import ast
import collections
import hashlib
import json
import re
import tomllib

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / 'source'


def category(path):
    p = Path(path)
    names = {x.lower() for x in p.parts}
    if p.name.lower() in {'agents.md', 'claude.md', 'skill.md'} or names & {'.github', '.claude', '.codex'}:
        return 'instruction_or_automation_reference'
    if names & {'vendor', 'node_modules', 'third_party'}:
        return 'vendored_reference'
    if names & {'results', 'data', 'datasets', 'fixtures', 'retained'}:
        return 'data_or_retained_fixture'
    if names & {'tests', 'validation'} or p.name.startswith('test_'):
        return 'test_or_validation_reference'
    if p.suffix in {'.py', '.rs', '.js', '.ts', '.gd', '.tsx', '.mjs', '.c', '.cpp', '.h', '.jl'}:
        return 'implementation_reference'
    return 'documentation_configuration_or_asset'


def duplicate_check(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate JSON key')
        result[key] = value
    return result


inventory = json.loads((ROOT / 'source-inventory.json').read_text())
licenses = {row['path'] for row in inventory['files']
            if Path(row['path']).name.lower().startswith(('license', 'licence', 'copying', 'notice'))}
rows = []
for original in inventory['files']:
    row = dict(original)
    path = row.get('materialized_link_as_text', row['path'])
    raw = (SOURCE / path).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == row['sha256'], path
    row.update(category=category(row['path']), code_executed=False,
               runtime_instruction_authority=False, semantic_correctness_established=False)
    nearest = []
    parent = Path(row['path']).parent
    while True:
        nearest = sorted(name for name in licenses if Path(name).parent == parent)
        if nearest or str(parent) == '.':
            break
        parent = parent.parent
    row['nearest_license_notice_paths'] = nearest
    row['coverage'] = 'complete_byte_hash_and_format_metadata'
    if not row['utf8_text']:
        row['format_signature_hex'] = raw[:16].hex()
        rows.append(row)
        continue
    text = raw.decode('utf-8')
    row['coverage'] = 'complete_text_structural_scan'
    row['review_markers'] = {}
    for label, pattern in {
        'unresolved_or_prototype': r'\b(?:TODO|FIXME|HACK|prototype|experimental|unimplemented|not implemented)\b',
        'dynamic_execution': r'\b(?:eval|exec|pickle\.loads|subprocess\.(?:run|Popen)|os\.system)\s*\(',
        'control_or_release_vocabulary': r'\b(?:actuate|write_register|write_coil|machine_write|production_authorized|procurement_authorized)\b',
    }.items():
        line_numbers = [i for i, line in enumerate(text.splitlines(), 1) if re.search(pattern, line, re.I)]
        if line_numbers:
            row['review_markers'][label] = {'count': len(line_numbers), 'first_line_numbers': line_numbers[:16]}
    suffix = Path(row['path']).suffix.lower()
    try:
        if suffix == '.py':
            tree = ast.parse(text, filename=row['path'])
            nodes = list(ast.walk(tree))
            row['parse'] = {'format': 'python_ast', 'status': 'parsed_without_import',
                'functions': sum(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) for n in nodes),
                'classes': sum(isinstance(n, ast.ClassDef) for n in nodes),
                'declared_test_functions': sum(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
                                                and n.name.startswith('test_') for n in nodes)}
        elif suffix == '.json':
            data = json.loads(text, object_pairs_hook=duplicate_check,
                parse_constant=lambda _: (_ for _ in ()).throw(ValueError('nonfinite JSON literal')))
            row['parse'] = {'format': 'strict_json', 'status': 'parsed',
                            'root_type': type(data).__name__,
                            'root_count': len(data) if isinstance(data, (list, dict)) else None}
        elif suffix == '.toml':
            data = tomllib.loads(text)
            row['parse'] = {'format': 'toml', 'status': 'parsed', 'root_keys': sorted(data)}
        else:
            row['parse'] = {'format': 'text', 'status': 'scanned_not_language_compiled'}
    except (SyntaxError, ValueError, TypeError) as exc:
        row['parse'] = {'format': suffix, 'status': 'parser_diagnostic',
                        'diagnostic_class': type(exc).__name__,
                        'line': getattr(exc, 'lineno', None),
                        'interpretation': 'May be an intentional invalid fixture or JSON-with-comments; not automatically a defect.'}
    rows.append(row)

summary = {'file_count': len(rows), 'size_bytes': sum(r['size_bytes'] for r in rows),
           'text_lines': sum(r['line_count'] or 0 for r in rows),
           'categories': dict(collections.Counter(r['category'] for r in rows)),
           'coverage': dict(collections.Counter(r['coverage'] for r in rows)),
           'parser_status': dict(collections.Counter(r.get('parse', {}).get('status', 'binary_metadata') for r in rows))}
report = {'schema': 'polyforge.reference_tree_review/0.1',
          'source_repository': inventory['source'], 'commit': inventory['commit'],
          'uploaded_file': 'Notations-Control-Protocol-main (1).zip',
          'uploaded_file_pointer': 'sediment://file_00000000cafc81f5937ff7fe4a6e9552',
          'uploaded_bytes_accessible': False, 'upload_matches_upstream': None,
          'source_access_basis': 'pinned_upstream_repository_after_transfer_limit',
          'scope': 'All tracked Git blobs; nested/archive semantic coverage is reported separately.',
          'limitations': ['Structural coverage is not full semantic review or proof of correctness.',
                         'Declared tests and CI definitions are not executed test results.',
                         'Nearest licence notice is context, not a legal conclusion about every file.'],
          'summary': summary, 'files': rows}
(ROOT / 'audit-all-files.json').write_text(json.dumps(report, indent=2, sort_keys=True) + '\n')
print(json.dumps(summary, sort_keys=True))
