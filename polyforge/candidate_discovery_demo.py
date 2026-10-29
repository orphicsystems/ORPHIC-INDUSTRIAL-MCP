"""Synthetic finite-molecule screening and evidence-bound proposal controls.

Named structures are software inputs, not recommended additives or formulations.
No pretrained model, source package, external agent or physical test is invoked.
"""
from copy import deepcopy

from .ledger import canonical
from .manufacturing_demo import seed_manufacturing

KEY = 'polyforge.candidate_discovery_demo/0.1'


def seed_candidate_discovery(service, audit_artifact_ids=None):
    s = service
    with s.ledger.transaction():
        prior = [r for r in s.ledger.list('candidate_discovery_demo')
                 if r['payload'].get('demo_key') == KEY]
        if prior:
            ids = prior[-1]['payload']['ids']
            if audit_artifact_ids is not None and audit_artifact_ids != ids['audit_artifact_ids']:
                raise ValueError('Retained candidate discovery binds different audit artifacts')
            return dict(ids, created=False)
        if audit_artifact_ids is not None and (not isinstance(audit_artifact_ids, list)
                or len(audit_artifact_ids) > 16
                or any(not isinstance(x, str) for x in audit_artifact_ids)
                or len(set(audit_artifact_ids)) != len(audit_artifact_ids)):
            raise ValueError('Declare at most sixteen distinct source audit artifacts')
        audits = list(audit_artifact_ids or [])
        for key in audits:
            if s.ledger.get(key)['kind'] != 'evidence_artifact':
                raise ValueError('Source audit attachments require retained artifacts')
            s.artifacts.require_use(key, 'research')
        old = seed_manufacturing(s)
        grade = s.ledger.get(old['grade_id'])
        material_id = grade['payload']['material_id']
        source = s.record('source', {
            'title': 'Synthetic molecular-candidate and scientific-review control',
            'origin': 'local', 'nature': 'synthetic', 'permitted_uses': ['research'],
            'content': 'Invented screening and proposal controls, independently implemented using '
                       'standard graph/descriptor methods and the existing RDKit worker. Source '
                       'reviews cover molecular-design, SciAgentsDiscovery, GT4SD, MOSES and '
                       'scientific-agent-skills. The last two are pinned repository reviews; '
                       'uploaded ZIP identity is unconfirmed. No upstream model, skill, code or '
                       'drug-discovery training labels execute. These inputs establish no '
                       'formulation, synthesis, processability or outdoor performance.',
        }, audits)
        definition = s.record('material_definition', {
            'name': 'Fictional housing matrix as candidate research context',
            'material_id': material_id, 'grade_id': grade['id'],
            'source_ids': [source['id']], 'input_quantities': {},
        })
        sentences = [
            'Finite-molecule structure and descriptor comparisons are declared research screens.',
            'The proposed components require independent formulation, rheology and ageing evidence.',
            'A molecular similarity or descriptor score does not establish migration, compatibility or UV performance.',
        ]
        citation_source = s.record('source', {
            'title': 'Synthetic scoped planning statements; no experimental observations',
            'origin': 'local', 'nature': 'synthetic', 'permitted_uses': ['research'],
            'material_definition_id': definition['id'], 'material_id': material_id,
            'content': '\n'.join(sentences),
        }, [definition['id'], source['id']])
        claims = []
        for sentence in sentences:
            offset = citation_source['payload']['content'].index(sentence)
            claims.append(s.operate('register_claim', {
                'source_id': citation_source['id'], 'text': sentence,
                'scope': {'material_definition_id': definition['id'], 'material_id': material_id},
                'span': {'start': offset, 'end': offset + len(sentence), 'quote': sentence},
            })['record'])
        profile = {
            'fingerprint': {'radius': 2, 'n_bits': 2048},
            'required_smarts': [{'id': 'hydroxyl', 'smarts': '[OX2H]'}],
            'forbidden_smarts': [{'id': 'halogen', 'smarts': '[F,Cl,Br,I]'}],
            'descriptor_bounds': [{'descriptor': 'MolWt', 'unit': 'g/mol', 'lower': 75., 'upper': 200.}],
            'objectives': [
                {'descriptor': 'MolWt', 'unit': 'g/mol', 'goal': 'target', 'target': 100.,
                 'tolerance': 100., 'weight': 3.},
                {'descriptor': 'TPSA', 'unit': 'angstrom^2', 'goal': 'target', 'target': 30.,
                 'tolerance': 30., 'weight': 1.},
            ],
            'selection': {'budget': 3, 'max_pair_similarity': .75, 'require_novel': False},
        }
        plan = s.record('molecular_screening_plan', {
            'name': 'Declared finite-molecule descriptor control for housing research',
            'material_definition_id': definition['id'], 'process': 'injection_moulding',
            'machine_id': old['machine_id'], 'reference_state': 'conditioned_23C',
            'component_role': 'additive', 'profile': profile,
            'source_ids': [citation_source['id']],
        })
        candidate_rows = [{'row_id': key, 'smiles': smiles} for key, smiles in [
            ('phenol', 'Oc1ccccc1'), ('phenol_alias', 'c1ccc(O)cc1'),
            ('pcresol', 'Cc1ccc(O)cc1'), ('hydroquinone', 'Oc1ccc(O)cc1'),
            ('tbutylphenol', 'CC(C)(C)c1ccc(O)cc1'), ('naphthol', 'Oc1cccc2ccccc12'),
            ('anisole', 'COc1ccccc1'), ('chlorophenol', 'Oc1ccc(Cl)cc1'),
            ('repeat_graph', '*CC*'), ('invalid', 'not_a_structure'),
            ('missing', None), ('mixture', 'CCO.O'),
        ]]

        def original(role, rows):
            body = {'schema': 'polyforge.molecular_candidate_rows/0.1', 'plan_id': plan['id'],
                    'plan_hash': plan['hash'], 'material_definition_id': definition['id'],
                    'role': role, 'origin': 'synthetic',
                    'producer': {'name': 'POLYFORGE synthetic software control',
                                 'revision': KEY, 'model_artifact_id': None}, 'rows': rows}
            return s.artifacts.put(canonical(body).encode(), role + '-molecules.json',
                'application/json', [source['id'], plan['id']],
                {'nature': 'synthetic', 'capture_channel': 'synthetic_generator',
                 'permitted_uses': ['research']})

        candidates = original('candidates', candidate_rows)
        reference = original('reference', [{'row_id': 'known_phenol', 'smiles': 'Oc1ccccc1'},
                                           {'row_id': 'known_ethanol', 'smiles': 'CCO'}])
        requirements = s.record('requirement_revision', {
            'name': 'Invented outdoor component confirmation requirements',
            'source_ids': [citation_source['id']], 'criteria': [
                {'property': 'modulus_retention', 'unit': 'fraction', 'min': .8,
                 'method_revision': 'synthetic-uv-retention/1'},
                {'property': 'mass_change_fraction', 'unit': 'fraction', 'max': .02,
                 'method_revision': 'synthetic-immersion/1'},
            ],
        })
        question = s.record('research_question', {
            'name': 'Plan independent confirmation for a component-screening hypothesis',
            'question': 'Which discriminating tests would be needed before a screened component '
                        'could be considered for this fictional outdoor housing matrix?',
            'requirement_refs': [requirements['id']],
        })
        hypothesis = s.record('hypothesis', {
            'name': 'Unreviewed component-screening hypothesis',
            'statement': 'The selected finite molecules are candidates for a separately scoped '
                         'formulation study; no performance improvement is established.',
            'scope': {'material_definition_id': definition['id'], 'material_id': material_id},
            'supporting_ids': [claims[0]['id']], 'conflicting_ids': [],
        })
        sections = {
            'hypothesis': {'text': hypothesis['payload']['statement'], 'claim_ids': [claims[0]['id']]},
            'mechanism': {'text': 'Chemical mechanism remains a proposed interpretation requiring evidence.',
                          'claim_ids': [claims[1]['id']]},
            'comparison': {'text': 'Compare to the same matrix lot and preparation without the proposed component.',
                           'claim_ids': [claims[1]['id']]},
            'novelty': {'text': 'Novelty is limited to canonical representation absence from the supplied reference.',
                        'claim_ids': [claims[0]['id']]},
            'test_plan': {'text': 'Plan matched conditioning and independent ageing/immersion controls.', 'claim_ids': []},
            'expected_outcomes': {'text': 'Any physical outcome remains unknown until scoped tests return evidence.',
                                  'claim_ids': [claims[2]['id']]},
            'limitations': {'text': 'This is a synthetic planning control, not additive, resin or mould qualification.',
                            'claim_ids': []},
        }
        tests = []
        for index, criterion in enumerate(requirements['payload']['criteria']):
            tests.append({'id': 'test_' + str(index), 'requirement_id': requirements['id'],
                'criterion_index': index, 'operation': 'compile_lab_protocol',
                'method_revision': criterion['method_revision'], 'unit': criterion['unit'],
                'conditions': {'conditioning_temperature': {'value': 23., 'unit': 'C'},
                               'conditioning_state': 'synthetic_protocol_control'},
                'controls': ['Same matrix lot without proposed component', 'Matched preparation and conditioning'],
                'rival_hypothesis': 'Preparation or migration rather than the proposed mechanism explains a change.',
                'falsifier': 'A separately measured matched control shows no improvement under the declared method.'})
        complete = {'name': 'Complete declared brief awaiting scientific interpretation',
                    'question_id': question['id'], 'hypothesis_id': hypothesis['id'],
                    'sections': sections, 'tests': tests,
                    'relations': [{'id': 'method_context', 'from_section': 'mechanism',
                                   'to_section': 'test_plan', 'relation': 'contextual',
                                   'claim_ids': [claims[1]['id']]}]}
        incomplete = deepcopy(complete)
        incomplete['name'] = 'Incomplete brief preserves a challenge and missing test context'
        incomplete['sections']['mechanism']['text'] = None
        incomplete['tests'][1].update(conditions=None, controls=[], rival_hypothesis=None, falsifier=None)
        incomplete['relations'].append({'id': 'interpretation_challenge', 'from_section': 'limitations',
            'to_section': 'hypothesis', 'relation': 'challenges', 'claim_ids': [claims[2]['id']]})

        def port(stage, path=None):
            return {'stage': stage, 'path': path or ['record', 'id']}

        stages = []
        for key, ref in [('screen', reference['id']), ('unknown_reference', None)]:
            stages.append({'id': key, 'kind': 'operation', 'name': 'Screen with ' + key,
                'operation': 'screen_molecular_candidates',
                'input': {'plan_id': plan['id'], 'candidate_artifact_id': candidates['id'], 'reference_artifact_id': ref},
                'criteria': [{'path': ['status'], 'equals': 'screened'},
                             {'path': ['metrics', 'submitted_count'], 'equals': 12}]})
            stages.append({'id': key + '_verify', 'kind': 'operation', 'name': 'Recompute ' + key,
                'operation': 'verify_molecular_screening', 'input': {}, 'depends_on': [key],
                'bindings': {'screening_id': port(key)},
                'criteria': [{'path': ['status'], 'equals': 'verified_computation'}]})
        for key, body, expected in [('brief', incomplete, 'incomplete'),
                                    ('complete_brief', complete, 'ready_for_scientific_review')]:
            stages.append({'id': key, 'name': body['name'], 'kind': 'operation',
                'operation': 'compile_discovery_brief', 'input': body, 'depends_on': ['screen'],
                'bindings': {'screening_id': port('screen'),
                             'selected_candidate_ids': port('screen', ['result', 'selected_ids'])}})
            stages.append({'id': key + '_review', 'name': 'Review declared evidence and test coverage',
                'kind': 'operation', 'operation': 'review_discovery_brief', 'input': {},
                'depends_on': [key, 'screen_verify'],
                'bindings': {'brief_id': port(key), 'screening_verification_id': port('screen_verify')},
                'criteria': [{'path': ['status'], 'equals': expected},
                             {'path': ['truth_established'], 'equals': False}]})
        program = s.record('computational_program', {
            'name': 'POLYFORGE · molecular candidates and scientific review',
            'objective': 'Preserve original candidates, explicit descriptor constraints, frozen references '
                         'and independent recomputation, then distinguish missing evidence from readiness '
                         'for scientific review. No material or process qualification follows.',
            'material_ids': [material_id], 'source_ids': [source['id']], 'stages': stages,
        })
        ids = {'program_id': program['id'], 'source_id': source['id'], 'material_definition_id': definition['id'],
               'plan_id': plan['id'], 'candidate_artifact_id': candidates['id'],
               'reference_artifact_id': reference['id'], 'question_id': question['id'],
               'hypothesis_id': hypothesis['id'], 'requirement_id': requirements['id'],
               'claim_ids': [c['id'] for c in claims], 'audit_artifact_ids': audits}
        s.ledger.append('candidate_discovery_demo', {'demo_key': KEY, 'ids': ids, 'nature': 'synthetic'},
                        [program['id'], source['id']])
        return dict(ids, created=True)
