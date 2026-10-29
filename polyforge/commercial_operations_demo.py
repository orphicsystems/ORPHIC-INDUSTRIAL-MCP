"""Synthetic internal books and stock controls; prepares no external action."""
from copy import deepcopy

from .commercial_operations import CommercialOperations

KEY = 'polyforge.commercial_operations_demo/0.1'


def seed_commercial_operations(service):
    s = service
    c = CommercialOperations(s)
    with s.ledger.transaction():
        prior = [r for r in s.ledger.list('commercial_operations_demo')
                 if r['payload'].get('demo_key') == KEY]
        if prior:
            return dict(deepcopy(prior[-1]['payload']['ids']), created=False)
        source = s.record('source', {'title': 'Synthetic internal accounting and allocation control',
            'content': 'Invented seller, customer, prices, accounts and stock counts exercise internal '
                       'bookkeeping and draft document preparation. No invoice, payment, order, '
                       'shipment or external inventory reservation is made.',
            'origin': 'local', 'nature': 'synthetic', 'permitted_uses': ['research']})
        material = s.record('material', {'name': 'Fictional short-run housing stock',
            'family': 'thermoplastic', 'nature': 'synthetic'}, [source['id']])
        grade = s.record('grade', {'name': 'Fictional declared housing grade', 'material_id': material['id'],
            'supplier': 'Fictional supplier', 'specification_revision': KEY, 'nature': 'synthetic'})
        lot = s.record('lot', {'name': 'Fictional material stock lot', 'grade_id': grade['id'], 'nature': 'synthetic'})
        customer = s.lifecycle.record('market_account', {'name': 'Fictional commercial-control customer',
            'canonical_identity': 'polyforge-commercial-control-customer', 'aliases': [],
            'sites': [{'name': 'Declared example site', 'jurisdiction': 'Ontario', 'role': 'research buyer'}],
            'source_ids': [source['id']]})
        accounts = []
        for code, kind in [('DEMO-CASH', 'asset'), ('DEMO-INCOME', 'income')]:
            accounts.append(c.record('commercial_account', {'name': code + ' synthetic account',
                'code': code, 'account_type': kind, 'currency': 'CAD', 'minor_unit_exponent': 2,
                'source_ids': [source['id']]}))
        stock = c.record('internal_stock_declaration', {'name': 'Ten kg source-declared control',
            'lot_id': lot['id'], 'location': 'Fictional sample rack', 'quantity': '10', 'unit': 'kg',
            'as_of': '2026-10-29', 'supersedes_id': None, 'source_ids': [source['id']]})
        invoice = c.record('draft_invoice_plan', {'name': 'Fictional short-run draft invoice',
            'customer_account_id': customer['id'], 'offer_id': None, 'invoice_reference': 'DEMO-DRAFT-001',
            'currency': 'CAD', 'minor_unit_exponent': 2, 'issue_date': '2026-10-29', 'due_date': None,
            'seller': {'name': 'Fictional POLYFORGE seller control', 'address': 'Unassigned example site',
                       'tax_identifier': None},
            'lines': [{'description': 'Declared sample preparation control', 'quantity': '2',
                       'unit_price': '10.05', 'tax_rate': '0.13'}], 'source_ids': [source['id']]})
        def port(stage):
            return {'stage': stage, 'path': ['record', 'id']}
        stages = [
            {'id': 'commercial_invoice', 'kind': 'operation', 'name': 'Prepare exact draft invoice artifacts',
             'operation': 'generate_draft_invoice', 'input': {'plan_id': invoice['id']},
             'criteria': [{'path': ['status'], 'equals': 'draft_prepared'},
                          {'path': ['totals', 'total'], 'equals': '22.71'},
                          {'path': ['invoice_issued'], 'equals': False}]},
            {'id': 'commercial_invoice_verify', 'kind': 'operation', 'name': 'Replay original invoice calculations',
             'operation': 'verify_commercial_operation', 'input': {}, 'depends_on': ['commercial_invoice'],
             'bindings': {'record_id': port('commercial_invoice')},
             'criteria': [{'path': ['status'], 'equals': 'verified_internal_computation'}]},
            {'id': 'commercial_journal', 'kind': 'operation', 'name': 'Record balanced source-declared entries',
             'operation': 'post_journal_entry', 'input': {'reference': 'DEMO-ENTRY-001',
                 'posted_on': '2026-10-29', 'description': 'Synthetic bookkeeping arithmetic control',
                 'lines': [{'account_id': accounts[0]['id'], 'debit': '100.01', 'credit': '0'},
                           {'account_id': accounts[1]['id'], 'debit': '0', 'credit': '100.01'}],
                 'source_ids': [source['id']]},
             'criteria': [{'path': ['total_debit_minor'], 'equals': '10001'},
                          {'path': ['total_credit_minor'], 'equals': '10001'}]},
            {'id': 'commercial_balance', 'kind': 'operation', 'name': 'Compute exact internal trial balance',
             'operation': 'assess_journal_balance', 'input': {'currency': 'CAD', 'minor_unit_exponent': 2,
                 'as_of': '2026-10-29'}, 'depends_on': ['commercial_journal'],
             'criteria': [{'path': ['balanced'], 'equals': True}]},
            {'id': 'commercial_reserve', 'kind': 'operation', 'name': 'Allocate six kg internally',
             'operation': 'reserve_internal_stock', 'input': {'stock_id': stock['id'], 'quantity': '6',
                 'reservation_reference': 'DEMO-ALLOCATE-001', 'owner': 'Declared fixture researcher',
                 'source_ids': [source['id']]},
             'criteria': [{'path': ['available_after'], 'equals': '4'},
                          {'path': ['external_inventory_reserved'], 'equals': False}]},
            {'id': 'commercial_release', 'kind': 'operation', 'name': 'Release two unused allocated kg',
             'operation': 'release_internal_stock', 'input': {'quantity': '2', 'release_reference': 'DEMO-RELEASE-001',
                 'actor': 'Declared fixture operator', 'reason': 'Release unused allocation',
                 'source_ids': [source['id']]}, 'depends_on': ['commercial_reserve'],
             'bindings': {'reservation_id': port('commercial_reserve')},
             'criteria': [{'path': ['available_after'], 'equals': '6'}]},
            {'id': 'commercial_stock', 'kind': 'operation', 'name': 'Preserve declared and reserved quantities',
             'operation': 'assess_internal_stock', 'input': {'stock_id': stock['id']},
             'depends_on': ['commercial_release'],
             'criteria': [{'path': ['reserved_quantity'], 'equals': '4'},
                          {'path': ['available_quantity'], 'equals': '6'}]},
            {'id': 'commercial_stock_verify', 'kind': 'operation', 'name': 'Replay exact allocation history',
             'operation': 'verify_commercial_operation', 'input': {},
             'depends_on': ['commercial_reserve', 'commercial_release'],
             'bindings': {'record_id': port('commercial_release')},
             'criteria': [{'path': ['status'], 'equals': 'verified_internal_computation'}]},
        ]
        ids = {'source_id': source['id'], 'material_id': material['id'], 'grade_id': grade['id'],
            'lot_id': lot['id'], 'customer_account_id': customer['id'], 'invoice_plan_id': invoice['id'],
            'stock_id': stock['id'], 'account_ids': [r['id'] for r in accounts], 'stages': stages}
        s.ledger.append('commercial_operations_demo', {'demo_key': KEY, 'ids': ids, 'nature': 'synthetic'},
            [source['id'], invoice['id'], stock['id']] + [r['id'] for r in accounts])
        return dict(deepcopy(ids), created=True)
