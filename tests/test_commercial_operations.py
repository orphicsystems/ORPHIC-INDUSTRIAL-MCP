"""Exact internal accounting, draft artifacts and concurrent stock allocation."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import csv
from decimal import Decimal, localcontext
import io
from pathlib import Path
import hashlib
import json
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import zipfile

from polyforge.commercial_operations import CommercialOperations, FLAGS, KINDS, OPERATIONS
from polyforge.commercial_operations_demo import seed_commercial_operations
from polyforge.jobs import JobManager, TERMINAL
from polyforge.ledger import canonical
from polyforge.service import Service
from polyforge.workflows import Workflows


class CommercialOperationTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.s = Service(Path(self.directory.name) / 'books.sqlite3')
        self.c = CommercialOperations(self.s)
        self.source = self.s.record('source', {'title': 'Synthetic commercial control',
            'content': 'Invented accounts, prices and stock. No invoice, payment or order was sent.',
            'origin': 'local', 'nature': 'synthetic', 'permitted_uses': ['research', 'internal_operations']})
        self.material = self.s.record('material', {'name': 'Synthetic stock material', 'family': 'thermoplastic',
            'nature': 'synthetic'}, [self.source['id']])
        self.grade = self.s.record('grade', {'name': 'Declared grade', 'supplier': 'Fictional supplier',
            'specification_revision': 'fixture/1', 'material_id': self.material['id'], 'nature': 'synthetic'})
        self.lot = self.s.record('lot', {'name': 'Declared lot', 'grade_id': self.grade['id'], 'nature': 'synthetic'})
        self.customer = self.s.lifecycle.record('market_account', {'name': 'Fictional customer',
            'canonical_identity': 'fictional-commercial-customer', 'aliases': [],
            'sites': [{'name': 'Declared site', 'jurisdiction': 'Ontario', 'role': 'research buyer'}],
            'source_ids': [self.source['id']]})
        self.cash = self.account('1000', 'asset')
        self.income = self.account('4000', 'income')

    def tearDown(self):
        self.directory.cleanup()

    def account(self, code, kind='asset', **updates):
        data = {'name': 'Fixture account ' + code, 'code': code, 'account_type': kind,
                'currency': 'CAD', 'minor_unit_exponent': 2, 'source_ids': [self.source['id']]}
        data.update(updates)
        return self.c.record('commercial_account', data)

    def entry(self, **updates):
        data = {'reference': 'sale-1', 'posted_on': '2026-10-29', 'description': 'Declared internal control',
            'lines': [{'account_id': self.cash['id'], 'debit': '100.01', 'credit': '0'},
                      {'account_id': self.income['id'], 'debit': '0', 'credit': '100.01'}],
            'source_ids': [self.source['id']]}
        data.update(updates)
        return self.c.operate('post_journal_entry', data)

    def balance(self, **updates):
        p = {'currency': 'CAD', 'minor_unit_exponent': 2, 'as_of': '2026-10-29'}
        p.update(updates)
        return self.c.operate('assess_journal_balance', p)

    def stock(self, **updates):
        p = {'name': 'Declared source stock', 'lot_id': self.lot['id'], 'location': 'Sample rack',
             'quantity': '10', 'unit': 'kg', 'as_of': '2026-10-29', 'supersedes_id': None,
             'source_ids': [self.source['id']]}
        p.update(updates)
        return self.c.record('internal_stock_declaration', p)

    def reserve(self, stock, reference='trial-1', quantity='6', **updates):
        p = {'stock_id': stock['id'], 'quantity': quantity, 'reservation_reference': reference,
             'owner': 'Declared experiment owner', 'source_ids': [self.source['id']]}
        p.update(updates)
        return self.c.operate('reserve_internal_stock', p)

    def release(self, reservation, reference='release-1', quantity='2', **updates):
        p = {'reservation_id': reservation['record']['id'], 'quantity': quantity,
             'release_reference': reference, 'actor': 'Declared stock operator',
             'reason': 'Release unused internal allocation', 'source_ids': [self.source['id']]}
        p.update(updates)
        return self.c.operate('release_internal_stock', p)

    def assess(self, stock):
        return self.c.operate('assess_internal_stock', {'stock_id': stock['id']})['result']

    def invoice_plan(self, **updates):
        p = {'name': 'Draft short-run invoice control', 'customer_account_id': self.customer['id'],
             'offer_id': None, 'invoice_reference': 'DRAFT-001', 'currency': 'CAD', 'minor_unit_exponent': 2,
             'issue_date': '2026-10-29', 'due_date': '2026-11-28',
             'seller': {'name': 'Fictional seller', 'address': 'Declared Ontario site', 'tax_identifier': 'DECLARED-ID'},
             'lines': [{'description': 'Declared technical part', 'quantity': '2', 'unit_price': '10.05', 'tax_rate': '0.13'}],
             'source_ids': [self.source['id']]}
        p.update(updates)
        return self.c.record('draft_invoice_plan', p)

    def verify(self, record):
        return self.c.operate('verify_commercial_operation', {'record_id': record['id']})['result']

    def test_entry_balances_in_exact_minor_units_and_has_no_external_authority(self):
        entry = self.entry()
        p = entry['result']
        self.assertEqual(p['total_debit_minor'], '10001')
        self.assertEqual(p['total_credit_minor'], '10001')
        self.assertEqual(p['lines'][0]['debit'], '100.01')
        self.assertTrue(all(p[key] is False for key in FLAGS))
        self.assertEqual(p['nature'], 'synthetic')
        balance = self.balance()['result']
        rows = {row['account_id']: row for row in balance['accounts']}
        self.assertTrue(balance['balanced'])
        self.assertEqual(rows[self.cash['id']]['net_debit'], '100.01')
        self.assertEqual(rows[self.income['id']]['net_debit'], '-100.01')
        self.assertEqual(self.verify(entry['record'])['status'], 'verified_internal_computation')

    def test_float_nonminor_unbalanced_zero_and_dual_sided_lines_refuse_without_append(self):
        original = self.entry()['result']['input_snapshot']
        malformed = []
        for value in (100.01, True, 'NaN', 'Infinity', '-1', '1e2', '00.50', '0.001'):
            p = deepcopy(original)
            p['lines'][0]['debit'] = value
            malformed.append(p)
        p = deepcopy(original)
        p['lines'][1]['credit'] = '100.02'
        malformed.append(p)
        p = deepcopy(original)
        p['lines'][0]['credit'] = '1'
        malformed.append(p)
        p = deepcopy(original)
        p['lines'][0]['debit'] = '0'
        malformed.append(p)
        before = self.s.ledger.list()
        for data in malformed:
            with self.subTest(data=data):
                with self.assertRaises(ValueError):
                    self.c.operate('post_journal_entry', data)
                self.assertEqual(self.s.ledger.list(), before)

    def test_account_codes_minor_unit_conventions_and_foreign_exchange_are_explicit(self):
        with self.assertRaises(ValueError):
            self.account('1000')
        with self.assertRaises(ValueError):
            self.account('1100', minor_unit_exponent=3)
        usd = self.account('USD-1000', currency='USD')
        with self.assertRaisesRegex(ValueError, 'currency'):
            self.entry(lines=[{'account_id': self.cash['id'], 'debit': '1', 'credit': '0'},
                              {'account_id': usd['id'], 'debit': '0', 'credit': '1'}])

    def test_whole_unit_currency_and_empty_balance_keep_the_declared_convention(self):
        empty = self.balance()['result']
        self.assertEqual(empty['status'], 'no_entries')
        self.assertTrue(empty['balanced'])
        jpy_cash = self.account('JPY-CASH', currency='JPY', minor_unit_exponent=0)
        jpy_income = self.account('JPY-INCOME', 'income', currency='JPY', minor_unit_exponent=0)
        entry = self.entry(reference='JPY-1', lines=[
            {'account_id': jpy_cash['id'], 'debit': '123.0', 'credit': '0'},
            {'account_id': jpy_income['id'], 'debit': '0', 'credit': '123'}])
        self.assertEqual(entry['result']['total_debit_minor'], '123')
        self.assertEqual(entry['result']['lines'][0]['debit'], '123')
        with self.assertRaises(ValueError):
            self.entry(reference='JPY-2', lines=[
                {'account_id': jpy_cash['id'], 'debit': '123.5', 'credit': '0'},
                {'account_id': jpy_income['id'], 'debit': '0', 'credit': '123.5'}])

    def test_posting_reference_is_exactly_idempotent_and_changed_input_conflicts(self):
        first = self.entry()
        before = self.s.ledger.list()
        self.assertEqual(self.entry()['record']['id'], first['record']['id'])
        self.assertEqual(self.s.ledger.list(), before)
        with self.assertRaises(ValueError):
            self.entry(description='Changed request under same reference')
        self.assertEqual(self.s.ledger.list(), before)

    def test_reversal_preserves_original_and_cannot_reverse_twice_or_reverse_a_reversal(self):
        original = self.entry()['record']
        request = {'entry_id': original['id'], 'reference': 'reverse-sale-1', 'posted_on': '2026-10-30',
                   'reason': 'Declared correction', 'source_ids': [self.source['id']]}
        reversal = self.c.operate('reverse_journal_entry', request)
        self.assertEqual(reversal['result']['lines'][0]['credit_minor'], '10001')
        self.assertEqual(self.s.ledger.get(original['id']), original)
        self.assertEqual(self.c.operate('reverse_journal_entry', request)['record']['id'], reversal['record']['id'])
        with self.assertRaises(ValueError):
            self.c.operate('reverse_journal_entry', dict(request, reference='another-reversal'))
        with self.assertRaises(ValueError):
            self.c.operate('reverse_journal_entry', dict(request, entry_id=reversal['record']['id'], reference='reverse-reverse'))
        self.assertEqual({r['net_debit_minor'] for r in self.balance(as_of='2026-10-30')['result']['accounts']}, {'0'})
        self.assertEqual(self.balance()['result']['total_debit_minor'], '10001')

    def test_concurrent_same_reference_posts_one_entry(self):
        barrier = threading.Barrier(2)
        def post():
            barrier.wait()
            return self.entry()['record']['id']
        with ThreadPoolExecutor(max_workers=2) as executor:
            ids = list(executor.map(lambda _: post(), range(2)))
        self.assertEqual(ids[0], ids[1])
        self.assertEqual(len(self.s.ledger.list('commercial_journal_entry')), 1)
        self.assertTrue(self.s.ledger.verify_chain()['valid'])

    def test_unknown_stock_remains_unknown_and_cannot_reserve(self):
        stock = self.stock(quantity=None)
        assessment = self.assess(stock)
        self.assertEqual(assessment['status'], 'unknown_stock')
        self.assertIsNone(assessment['available_quantity'])
        self.assertIsNone(assessment['declared_quantity'])
        self.assertEqual(assessment['reserved_quantity'], '0')
        before = self.s.ledger.list()
        with self.assertRaisesRegex(ValueError, 'Unknown'):
            self.reserve(stock)
        self.assertEqual(self.s.ledger.list(), before)

    def test_reservation_release_and_retry_preserve_exact_decimal_quantities(self):
        stock = self.stock(quantity='0.300000000003')
        first = self.reserve(stock, quantity='0.100000000001')
        self.assertEqual(first['result']['available_after'], '0.200000000002')
        before = self.s.ledger.list()
        self.assertEqual(self.reserve(stock, quantity='0.100000000001')['record']['id'], first['record']['id'])
        self.assertEqual(self.s.ledger.list(), before)
        with self.assertRaises(ValueError):
            self.reserve(stock, quantity='0.100000000002')
        release = self.release(first, quantity='0.000000000001')
        self.assertEqual(release['result']['available_after'], '0.200000000003')
        before = self.s.ledger.list()
        self.assertEqual(self.release(first, quantity='0.000000000001')['record']['id'], release['record']['id'])
        self.assertEqual(before, self.s.ledger.list())
        self.assertEqual(self.assess(stock)['reserved_quantity'], '0.1')
        self.assertEqual(self.verify(first['record'])['status'], 'verified_internal_computation')
        self.assertEqual(self.verify(release['record'])['status'], 'verified_internal_computation')

    def test_revised_stock_counts_preserve_holds_and_expose_shortfalls(self):
        stock = self.stock()
        reservation = self.reserve(stock)
        revised = self.stock(quantity='8', supersedes_id=stock['id'])
        self.assertEqual(self.assess(revised)['available_quantity'], '2')
        with self.assertRaisesRegex(ValueError, 'latest'):
            self.reserve(stock, reference='old-count')
        with self.assertRaises(ValueError):
            self.stock(quantity='100')
        unknown = self.stock(quantity=None, supersedes_id=revised['id'])
        self.release(reservation, quantity='2')
        self.assertIsNone(self.assess(unknown)['available_quantity'])
        reduced = self.stock(quantity='3', supersedes_id=unknown['id'])
        assessment = self.assess(reduced)
        self.assertEqual(assessment['status'], 'overallocated_source_stock')
        self.assertEqual(assessment['available_quantity'], '-1')
        with self.assertRaises(ValueError):
            self.reserve(reduced, reference='overdraw', quantity='1')

    def test_unit_changes_fractional_counts_and_over_release_refuse(self):
        stock = self.stock(unit='count', quantity='10')
        with self.assertRaises(ValueError):
            self.reserve(stock, quantity='1.5')
        reservation = self.reserve(stock, quantity='6')
        with self.assertRaises(ValueError):
            self.release(reservation, quantity='7')
        with self.assertRaises(ValueError):
            self.stock(unit='kg', supersedes_id=stock['id'])
        with self.assertRaises(ValueError):
            self.stock(unit='count', quantity='1.5', location='Other shelf')

    def test_concurrent_reservations_cannot_oversubscribe(self):
        stock = self.stock()
        barrier = threading.Barrier(2)
        def reserve(reference):
            barrier.wait()
            try:
                return self.reserve(stock, reference=reference, quantity='7')['record']['id']
            except ValueError:
                return None
        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(reserve, ['parallel-1', 'parallel-2']))
        self.assertEqual(sum(value is not None for value in results), 1)
        self.assertEqual(self.assess(stock)['available_quantity'], '3')
        self.assertTrue(self.s.ledger.verify_chain()['valid'])

    def test_stock_sources_cannot_hide_another_lot_or_material(self):
        other = self.s.record('lot', {'name': 'Other lot', 'grade_id': self.grade['id']})
        source = self.s.record('source', {'title': 'Conflicting stock declaration', 'origin': 'local',
            'content': 'Another lot', 'scope': {'lot_id': other['id']}, 'permitted_uses': ['research']})
        before = self.s.ledger.list()
        with self.assertRaisesRegex(ValueError, 'lot_id'):
            self.stock(source_ids=[source['id']])
        self.assertEqual(before, self.s.ledger.list())

    def test_invoice_rounding_is_per_line_with_retained_html_and_csv(self):
        plan = self.invoice_plan(lines=[{'description': 'Fractional sample', 'quantity': '0.5',
            'unit_price': '0.05', 'tax_rate': '0.13'}] * 2)
        invoice = self.c.operate('generate_draft_invoice', {'plan_id': plan['id']})
        p = invoice['result']
        self.assertEqual(p['totals'], {'subtotal_minor': '6', 'tax_minor': '0', 'total_minor': '6',
                                      'subtotal': '0.06', 'tax': '0.00', 'total': '0.06'})
        self.assertEqual(p['status'], 'draft_prepared')
        self.assertFalse(p['invoice_issued'])
        page = self.s.artifacts.read(p['html_artifact_id']).decode()
        self.assertIn('DRAFT INVOICE', page)
        self.assertIn('DECLARED-ID', page)
        rows = list(csv.reader(io.StringIO(self.s.artifacts.read(p['csv_artifact_id']).decode())))
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[1][-3:], ['0.03', '0.00', '0.03'])
        self.assertEqual(self.verify(invoice['record'])['status'], 'verified_internal_computation')
        before = self.s.ledger.list()
        self.assertEqual(self.c.operate('generate_draft_invoice', {'plan_id': plan['id']})['record']['id'], invoice['record']['id'])
        self.assertEqual(before, self.s.ledger.list())

    def test_invoice_retains_unknown_due_date_and_offer_as_explicit_gaps(self):
        plan = self.invoice_plan(due_date=None)
        p = self.c.operate('generate_draft_invoice', {'plan_id': plan['id']})['result']
        self.assertEqual(p['gaps'], ['offer_id', 'due_date'])
        self.assertTrue(all(p[key] is False for key in FLAGS))

    def test_invoice_html_and_spreadsheet_descriptions_are_non_executing(self):
        plan = self.invoice_plan(lines=[{'description': '=WEBSERVICE("<script>bad()</script>")',
            'quantity': '1', 'unit_price': '1', 'tax_rate': '0'}])
        p = self.c.operate('generate_draft_invoice', {'plan_id': plan['id']})['result']
        page = self.s.artifacts.read(p['html_artifact_id']).decode()
        self.assertNotIn('<script>', page)
        self.assertIn('&lt;script&gt;', page)
        rows = list(csv.reader(io.StringIO(self.s.artifacts.read(p['csv_artifact_id']).decode())))
        self.assertTrue(rows[1][2].startswith("'="))

    def test_large_invoice_amounts_preserve_all_minor_digits(self):
        quantity, price = '999999999999999', '999999999999.99'
        plan = self.invoice_plan(lines=[{'description': 'Exact large arithmetic fixture', 'quantity': quantity,
            'unit_price': price, 'tax_rate': '0'}])
        p = self.c.operate('generate_draft_invoice', {'plan_id': plan['id']})['result']
        with localcontext() as ctx:
            ctx.prec = 64
            expected = int(Decimal(quantity) * Decimal(price) * 100)
        self.assertEqual(p['totals']['total_minor'], str(expected))

    def test_invoice_reference_cannot_rebind_a_different_plan(self):
        first = self.invoice_plan()
        self.c.operate('generate_draft_invoice', {'plan_id': first['id']})
        second = self.invoice_plan(name='Another draft revision')
        before = self.s.ledger.list()
        with self.assertRaisesRegex(ValueError, 'another exact plan'):
            self.c.operate('generate_draft_invoice', {'plan_id': second['id']})
        self.assertEqual(before, self.s.ledger.list())

    def test_invoice_offer_binding_uses_exact_source_price_quantity_and_currency(self):
        part = self.s.manufacturing.record('part', {'name': 'Declared part', 'family': 'thermoplastic',
            'grade_id': self.grade['id'], 'process': 'injection_moulding'})
        assembly = self.s.manufacturing.record('assembly', {'name': 'Declared assembly',
            'application_profile': 'outdoor_sensor', 'components': [{'part_id': part['id'], 'quantity': 1}]})
        sku = self.s.lifecycle.record('sku_configuration', {'name': 'Declared SKU', 'assembly_id': assembly['id'],
            'options': {'seal': 'declared'}, 'claim_scope': {'assembly_id': assembly['id'], 'grade_ids': [self.grade['id']]}})
        cost = self.s.lifecycle.record('cost_snapshot', {'name': 'Declared cost', 'currency': 'CAD',
            'yield_fraction': 1, 'lines': [{'category': 'Fixture cost', 'value': 1, 'basis': 'per_good_part',
                                        'source_id': self.source['id']}]})
        offer = self.s.lifecycle.record('offer_revision', {'name': 'Declared offer', 'sku_id': sku['id'],
            'quantity': 2, 'currency': 'CAD', 'unit_price': 10.05, 'cost_snapshot_id': cost['id']})
        self.invoice_plan(offer_id=offer['id'])
        with self.assertRaises(ValueError):
            self.invoice_plan(offer_id=offer['id'], lines=[{'description': 'Changed price', 'quantity': '2',
                'unit_price': '10.06', 'tax_rate': '0.13'}])

    def test_corrupt_source_rejects_new_entries_before_append(self):
        with self.s.ledger.connect() as database:
            database.execute('UPDATE records SET payload=? WHERE id=?',
                (canonical(dict(self.source['payload'], content='Changed after retention.')), self.source['id']))
        before = self.s.ledger.list()
        with self.assertRaisesRegex(ValueError, 'hash'):
            self.entry()
        self.assertEqual(before, self.s.ledger.list())

    def test_rehashed_wrong_journal_or_reservation_values_fail_replay(self):
        entry = self.entry()['record']
        forged = self.s.ledger.append(entry['kind'], dict(entry['payload'], total_debit_minor='0'), entry['parents'])
        before = self.s.ledger.list()
        with self.assertRaises(ValueError):
            self.verify(forged)
        self.assertEqual(before, self.s.ledger.list())
        stock = self.stock()
        reservation = self.reserve(stock)['record']
        self.s.ledger.append(reservation['kind'], dict(reservation['payload'], available_after='999'), reservation['parents'])
        before = self.s.ledger.list()
        with self.assertRaises(ValueError):
            self.assess(stock)
        self.assertEqual(before, self.s.ledger.list())

    def test_invoice_restricted_original_is_refused_before_read(self):
        plan = self.invoice_plan()
        invoice = self.c.operate('generate_draft_invoice', {'plan_id': plan['id']})['record']
        original = self.s.artifacts.read(invoice['payload']['html_artifact_id'])
        restricted = self.s.artifacts.put(original, 'restricted.html', 'text/html', [],
            {'nature': 'synthetic', 'permitted_uses': ['internal_operations']})
        fake = self.s.ledger.append('commercial_invoice',
            dict(invoice['payload'], html_artifact_id=restricted['id']), invoice['parents'])
        with patch.object(self.s.artifacts, 'read', side_effect=AssertionError('Rights checked too late')) as read:
            with self.assertRaisesRegex(ValueError, 'permit'):
                self.verify(fake)
            read.assert_not_called()

    def test_malformed_contracts_and_owned_fields_cannot_be_injected(self):
        for bad in (None, [], {'name': 'Partial'}, {'name': 'Unknown', 'purpose': 'shipment'}):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    self.c.record('commercial_account', bad)
        with self.assertRaises(ValueError):
            self.entry(machine_write_enabled=True)
        with self.assertRaises(ValueError):
            self.stock(physical_authenticity_established=True)
        self.assertIn('verify_commercial_operation', OPERATIONS)
        self.assertEqual(KINDS, {'commercial_account', 'draft_invoice_plan', 'internal_stock_declaration'})

    def test_public_eight_stage_control_exports_all_outputs_and_original_invoice_bytes(self):
        # A fresh isolated ledger avoids colliding with this test's intentionally
        # declared stock/customer fixtures and exercises only public contracts.
        with tempfile.TemporaryDirectory() as directory:
            s = Service(Path(directory) / 'program.sqlite3')
            ids = seed_commercial_operations(s)
            before = {r['id']: r['hash'] for r in s.ledger.list()}
            self.assertFalse(seed_commercial_operations(s)['created'])
            self.assertEqual(before, {r['id']: r['hash'] for r in s.ledger.list()})
            program = s.record('computational_program', {'name': 'Internal commercial software control',
                'objective': 'Check exact internal bookkeeping and source-declared allocation.',
                'material_ids': [ids['material_id']], 'source_ids': [ids['source_id']], 'stages': ids['stages']})
            compiled = s.operate('compile_computational_program', {'program_id': program['id']})['result']
            self.assertEqual(compiled['status'], 'ready', compiled['diagnostics'])
            jobs = JobManager(s)
            workflows = Workflows(s, jobs)
            try:
                run = workflows.submit(compiled['workflow_plan_id'])
                deadline = time.monotonic() + 30
                while run['status'] not in TERMINAL:
                    self.assertLess(time.monotonic(), deadline)
                    time.sleep(.01)
                    run = workflows.get(run['id'])
                self.assertEqual(run['status'], 'succeeded', run)
                self.assertEqual(len(run['nodes']), 16)
                result = s.operate('export_material_package',
                    {'record_id': run['latest_event_id'], 'requested_use': 'research'})['result']
                with zipfile.ZipFile(io.BytesIO(s.artifacts.read(result['package_artifact_id']))) as archive:
                    manifest = json.loads(archive.read('manifest.json'))
                    self.assertTrue({n['result_record_id'] for n in run['nodes'].values()} <=
                                    {r['id'] for r in manifest['records']})
                    for item in manifest['files']:
                        self.assertEqual(hashlib.sha256(archive.read(item['path'])).hexdigest(), item['sha256'])
                self.assertEqual(s.state()['physical_observations'], 0)
                self.assertTrue(all(s.ledger.get(key)['hash'] == value for key, value in before.items()))
            finally:
                workflows.close()
                jobs.close()


if __name__ == '__main__':
    unittest.main()
