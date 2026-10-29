"""Exact internal books, draft invoices and source-declared stock allocations.

This module performs local bookkeeping and document preparation. It does not
send invoices, request payments, place orders or authenticate external balances.
"""
from copy import deepcopy
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP, localcontext
import csv
import hashlib
import html
import io
import re

from .ledger import canonical, digest
from .materials import derived_nature, require_use

KINDS = frozenset({'commercial_account', 'draft_invoice_plan', 'internal_stock_declaration'})
OPERATIONS = frozenset({'post_journal_entry', 'reverse_journal_entry', 'assess_journal_balance',
    'generate_draft_invoice', 'reserve_internal_stock', 'release_internal_stock',
    'assess_internal_stock', 'verify_commercial_operation'})
ADMIN_RECORD_KINDS = frozenset({'commercial_account', 'internal_stock_declaration'})
ADMIN_OPERATIONS = frozenset({'post_journal_entry', 'reverse_journal_entry',
                             'reserve_internal_stock', 'release_internal_stock'})
REVISION = 'polyforge.commercial_operations/0.1'
SOURCE_KINDS = frozenset({'source', 'claim', 'evidence_artifact'})
FLAGS = {'machine_write_enabled': False, 'physical_execution_authorized': False,
    'production_authorized': False, 'procurement_authorized': False,
    'physical_qualification_established': False, 'physical_authenticity_established': False,
    'external_balance_authenticated': False, 'external_action_performed': False,
    'payment_requested': False, 'payment_executed': False, 'message_sent': False,
    'order_placed': False, 'shipment_booked': False, 'external_inventory_reserved': False}
DECIMAL = re.compile(r'(?:0|[1-9][0-9]{0,14})(?:\.[0-9]{1,12})?\Z')
IDENTIFIER = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.:/-]{0,99}\Z')


def _text(value, name, maximum=1000):
    if (not isinstance(value, str) or not value.strip() or len(value) > maximum or
            any(ord(c) < 32 or ord(c) == 127 or 0xD800 <= ord(c) <= 0xDFFF for c in value)):
        raise ValueError(name + ' requires bounded nonblank text without controls')
    return value


def _identifier(value, name):
    if not isinstance(value, str) or not IDENTIFIER.fullmatch(value):
        raise ValueError(name + ' requires a bounded ASCII reference')
    return value


def _shape(value, required, optional=(), name='Commercial input'):
    if not isinstance(value, dict) or not set(required) <= set(value) or set(value) - set(required) - set(optional):
        raise ValueError(name + ' requires exactly its declared fields')
    if len(canonical(value).encode()) > 1024 * 1024:
        raise ValueError(name + ' exceeds its byte budget')
    return value


def _date(value, name, nullable=False):
    if value is None and nullable:
        return None
    if not isinstance(value, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
        raise ValueError(name + ' requires an ISO date')
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(name + ' requires an ISO date') from exc


def _currency(value, exponent):
    if not isinstance(value, str) or not re.fullmatch('[A-Z]{3}', value):
        raise ValueError('Currency requires an explicit three-letter code')
    if type(exponent) is not int or not 0 <= exponent <= 6:
        raise ValueError('Minor-unit exponent requires an integer from zero through six')


def _decimal(value, name, positive=False):
    if not isinstance(value, str) or not DECIMAL.fullmatch(value):
        raise ValueError(name + ' requires a plain nonnegative decimal string')
    try:
        result = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError(name + ' requires exact decimal data') from exc
    if positive and result <= 0:
        raise ValueError(name + ' must be positive')
    return result


def _plain(value):
    text = format(value, 'f')
    return text.rstrip('0').rstrip('.') if '.' in text else text


def _money(value, exponent, name, rounded=False):
    if not isinstance(value, (str, Decimal)):
        raise ValueError(name + ' requires a plain decimal string')
    number = _decimal(value, name) if isinstance(value, str) else value
    unit = Decimal(1).scaleb(-exponent)
    with localcontext() as ctx:
        ctx.prec = 64
        result = number.quantize(unit, rounding=ROUND_HALF_UP)
    if not rounded and result != number:
        raise ValueError(name + ' is not representable in the declared minor unit')
    if abs(result.scaleb(exponent)) >= Decimal(10) ** 30:
        raise ValueError(name + ' exceeds the bounded amount domain')
    return format(result, '.' + str(exponent) + 'f')


def _minor(value, exponent):
    with localcontext() as ctx:
        ctx.prec = 64
        return int(Decimal(value).scaleb(exponent))


def _minor_text(value, exponent):
    with localcontext() as ctx:
        ctx.prec = 64
        return format(Decimal(value).scaleb(-exponent), '.' + str(exponent) + 'f')


class CommercialOperations:
    def __init__(self, service):
        self.service = service
        self.ledger = service.ledger
        self.artifacts = service.artifacts

    def ref(self, key, kind=None):
        record = self.ledger.get(_text(key, 'Record ID', 300))
        if digest({k: v for k, v in record.items() if k not in {'sequence', 'hash'}}) != record['hash']:
            raise ValueError('Commercial reference hash differs from its retained contents')
        kinds = {kind} if isinstance(kind, str) else kind
        if kinds is not None and record['kind'] not in kinds:
            raise ValueError('Commercial reference has the wrong record kind')
        return record

    def _ancestry(self, roots):
        pending, records = list(dict.fromkeys(roots)), {}
        while pending:
            key = pending.pop(0)
            if key in records:
                continue
            if len(records) >= 4096:
                raise ValueError('Commercial source ancestry exceeds its record budget')
            record = self.ref(key)
            records[key] = record
            pending.extend(record['parents'])
        return records

    def _sources(self, keys):
        if (not isinstance(keys, list) or not 1 <= len(keys) <= 32 or
                any(not isinstance(key, str) for key in keys) or len(set(keys)) != len(keys)):
            raise ValueError('source_ids requires one through 32 distinct source references')
        for key in keys:
            self.ref(key, SOURCE_KINDS)
        return keys[:]

    def _purpose(self, data):
        purpose = data.get('purpose', 'research')
        if not isinstance(purpose, str) or purpose not in {'research', 'internal_operations'}:
            raise ValueError('Commercial operation requires research or internal_operations purpose')
        return purpose

    def _payload(self, result, inputs, parents, purpose):
        parents = list(dict.fromkeys(parents))
        records = self._ancestry(parents)
        require_use(self.ledger, parents, purpose)
        return dict(result, revision=REVISION, purpose=purpose, permitted_uses=[purpose],
            input_snapshot=deepcopy(inputs), input_digest=digest(inputs),
            bound_record_hashes={key: record['hash'] for key, record in records.items()},
            nature=derived_nature(self.ledger, parents, default='reported'),
            qualification='NOT_QUALIFIED', **FLAGS), parents

    def _retain(self, kind, result, inputs, parents, purpose):
        payload, parents = self._payload(result, inputs, parents, purpose)
        record = self.ledger.append(kind, payload, parents)
        return self._response(record)

    @staticmethod
    def _response(record):
        return {'record': record, 'result': record['payload']}

    def _check(self, record, expected, inputs, parents, purpose):
        payload, parents = self._payload(expected, inputs, parents, purpose)
        if canonical(payload) != canonical(record['payload']) or parents != record['parents']:
            raise ValueError('Commercial record does not reproduce its retained inputs and source bindings')
        return record

    def _config_data(self, kind, original, declared_parents, prior_event_id=None):
        if not isinstance(original, dict):
            raise ValueError('Commercial configuration requires an object')
        data = deepcopy(original)
        purpose = self._purpose(data)
        data.setdefault('purpose', purpose)
        sources = self._sources(data.get('source_ids'))
        parents = list(declared_parents) + sources
        if kind == 'commercial_account':
            _shape(data, {'name', 'code', 'account_type', 'currency', 'minor_unit_exponent', 'source_ids', 'purpose'})
            _text(data['name'], 'Account name', 200)
            _identifier(data['code'], 'Account code')
            if data['account_type'] not in {'asset', 'liability', 'equity', 'income', 'expense'}:
                raise ValueError('Unsupported journal account type')
            _currency(data['currency'], data['minor_unit_exponent'])
            result = dict(data, schema='polyforge.commercial_account/0.1', status='source_declared_account')
        elif kind == 'internal_stock_declaration':
            _shape(data, {'name', 'lot_id', 'location', 'quantity', 'unit', 'as_of', 'supersedes_id', 'source_ids', 'purpose'})
            _text(data['name'], 'Stock declaration name', 200)
            _text(data['location'], 'Stock location', 200)
            lot = self.ref(data['lot_id'], 'lot')
            grade = self.ref(lot['payload'].get('grade_id'), 'grade')
            material = self.ref(grade['payload'].get('material_id'), 'material')
            parents += [lot['id'], grade['id'], material['id']]
            _date(data['as_of'], 'Stock as_of')
            if data['unit'] not in {'kg', 'count'}:
                raise ValueError('Stock quantity uses canonical kg or count units')
            quantity = None if data['quantity'] is None else _decimal(data['quantity'], 'Stock quantity')
            if quantity is not None and data['unit'] == 'count' and quantity != quantity.to_integral_value():
                raise ValueError('Count inventory requires whole units')
            expected_scope = {'lot_id': lot['id'], 'grade_id': grade['id'], 'material_id': material['id']}
            for source in self._ancestry(sources).values():
                if source['kind'] not in SOURCE_KINDS:
                    continue
                for container in (source['payload'], source['payload'].get('scope', {})):
                    if not isinstance(container, dict):
                        raise ValueError('Stock source scope must be an object')
                    for field, expected in expected_scope.items():
                        if container.get(field) is not None and container[field] != expected:
                            raise ValueError('Stock source contradicts exact ' + field)
            pool = digest({'lot_id': lot['id'], 'location': data['location']})
            if data['supersedes_id'] is not None:
                previous = self.ref(data['supersedes_id'], kind)
                if previous['payload'].get('pool_key') != pool or previous['payload'].get('unit') != data['unit']:
                    raise ValueError('Stock revision must preserve the exact lot/location/unit pool')
                parents.append(previous['id'])
            if prior_event_id is not None:
                self.ref(prior_event_id, {'internal_stock_declaration', 'internal_stock_reservation', 'internal_stock_release'})
                parents.append(prior_event_id)
            result = dict(data, schema='polyforge.internal_stock_declaration/0.1',
                quantity=None if quantity is None else _plain(quantity), pool_key=pool,
                prior_event_id=prior_event_id, scope=expected_scope, status='source_declared_stock')
        elif kind == 'draft_invoice_plan':
            _shape(data, {'name', 'customer_account_id', 'offer_id', 'invoice_reference', 'currency',
                'minor_unit_exponent', 'issue_date', 'due_date', 'seller', 'lines', 'source_ids', 'purpose'})
            _text(data['name'], 'Invoice plan name', 200)
            _identifier(data['invoice_reference'], 'Invoice reference')
            _currency(data['currency'], data['minor_unit_exponent'])
            issued = _date(data['issue_date'], 'Issue date')
            due = _date(data['due_date'], 'Due date', True)
            if due is not None and due < issued:
                raise ValueError('Due date cannot precede issue date')
            customer = self.ref(data['customer_account_id'], 'market_account')
            parents.append(customer['id'])
            _shape(data['seller'], {'name', 'address', 'tax_identifier'}, name='Seller declaration')
            _text(data['seller']['name'], 'Seller name', 200)
            _text(data['seller']['address'], 'Seller address', 1000)
            if data['seller']['tax_identifier'] is not None:
                _text(data['seller']['tax_identifier'], 'Declared tax identifier', 100)
            lines, totals = self._invoice_lines(data['lines'], data['minor_unit_exponent'])
            if data['offer_id'] is not None:
                offer = self.ref(data['offer_id'], 'offer_revision')
                parents.append(offer['id'])
                o = offer['payload']
                if (o.get('currency') != data['currency'] or len(lines) != 1 or
                        Decimal(lines[0]['quantity']) != Decimal(str(o.get('quantity'))) or
                        Decimal(lines[0]['unit_price']) != Decimal(str(o.get('unit_price')))):
                    raise ValueError('Invoice line quantity/price/currency differs from its exact offer')
            result = dict(data, schema='polyforge.draft_invoice_plan/0.1', lines=lines,
                totals=totals, status='draft_preparation_plan',
                rounding='ROUND_HALF_UP_per_line_net_then_per_line_tax',
                gaps=[key for key in ('offer_id', 'due_date') if data[key] is None])
        else:
            raise ValueError('Unsupported commercial configuration kind')
        result['declared_parent_ids'] = list(declared_parents)
        return result, data, parents, purpose

    def _config(self, key, kind):
        record = self.ref(key, kind)
        p = record['payload']
        try:
            result, inputs, parents, purpose = self._config_data(kind, p['input_snapshot'],
                p['declared_parent_ids'], p.get('prior_event_id'))
        except (KeyError, TypeError, RecursionError) as exc:
            raise ValueError('Retained commercial configuration is incomplete') from exc
        return self._check(record, result, inputs, parents, purpose)

    def record(self, kind, data, parents=None):
        with localcontext() as ctx:
            ctx.prec = 64
            return self._record(kind, data, parents)

    def _record(self, kind, data, parents=None):
        if kind not in KINDS:
            raise ValueError('Unsupported commercial record kind')
        declared = [] if parents is None else parents
        if (not isinstance(declared, list) or len(declared) > 32 or
                any(not isinstance(key, str) for key in declared) or len(set(declared)) != len(declared)):
            raise ValueError('Commercial parents require bounded distinct IDs')
        for key in declared:
            self.ref(key)
        with self.ledger.transaction():
            prior = None
            if kind == 'internal_stock_declaration':
                basic, _, _, _ = self._config_data(kind, data, declared)
                state = self._stock_history(basic['pool_key'])
                if data.get('supersedes_id') != state['stock_id']:
                    raise ValueError('Stock revision requires the latest exact declaration')
                if state['stock_id'] is not None:
                    old = self._config(state['stock_id'], kind)['payload']
                    if old['unit'] != basic['unit'] or _date(data['as_of'], 'as_of') < _date(old['as_of'], 'as_of'):
                        raise ValueError('Stock revision cannot change units or move its source date backwards')
                prior = state['prior_event_id']
            result, inputs, links, purpose = self._config_data(kind, data, declared, prior)
            if kind == 'commercial_account':
                for existing in self.ledger.list(kind):
                    account = self._config(existing['id'], kind)['payload']
                    if account['code'] == result['code']:
                        raise ValueError('Commercial account code already exists')
                    if account['currency'] == result['currency'] and account['minor_unit_exponent'] != result['minor_unit_exponent']:
                        raise ValueError('Currency already has another declared minor-unit exponent')
            return self._retain(kind, result, inputs, links, purpose)['record']

    def _journal_data(self, original, reversing=False):
        data = deepcopy(original)
        purpose = self._purpose(data)
        data.setdefault('purpose', purpose)
        required = {'entry_id', 'reference', 'posted_on', 'reason', 'source_ids', 'purpose'} if reversing else {
            'reference', 'posted_on', 'description', 'lines', 'source_ids', 'purpose'}
        _shape(data, required)
        _identifier(data['reference'], 'Journal reference')
        posted = _date(data['posted_on'], 'Posting date')
        parents = self._sources(data['source_ids'])
        if reversing:
            original_entry = self._entry(data['entry_id'])
            entry = original_entry['payload']
            if entry['entry_type'] != 'posting':
                raise ValueError('Only an original journal posting can be reversed')
            if posted < _date(entry['posted_on'], 'Original posting date'):
                raise ValueError('Reversal date cannot precede original posting')
            _text(data['reason'], 'Reversal reason', 2000)
            parents.append(original_entry['id'])
            rows = [{'account_id': row['account_id'], 'debit': row['credit'], 'credit': row['debit']}
                    for row in entry['lines']]
            description = data['reason']
        else:
            _text(data['description'], 'Journal description', 2000)
            rows = data['lines']
            description = data['description']
        if not isinstance(rows, list) or not 2 <= len(rows) <= 64:
            raise ValueError('Journal needs two through 64 lines')
        normalized, currency, exponent = [], None, None
        debit_total = credit_total = 0
        for row in rows:
            _shape(row, {'account_id', 'debit', 'credit'}, name='Journal line')
            account = self._config(row['account_id'], 'commercial_account')
            a = account['payload']
            parents.append(account['id'])
            if currency is None:
                currency, exponent = a['currency'], a['minor_unit_exponent']
            if (a['currency'], a['minor_unit_exponent']) != (currency, exponent):
                raise ValueError('Journal lines require one exact currency/minor unit; no implicit FX')
            debit = _money(row['debit'], exponent, 'Debit')
            credit = _money(row['credit'], exponent, 'Credit')
            d, c = _minor(debit, exponent), _minor(credit, exponent)
            if (d > 0) == (c > 0):
                raise ValueError('Each journal line requires exactly one positive debit or credit')
            normalized.append({'account_id': account['id'], 'debit': debit, 'credit': credit,
                               'debit_minor': str(d), 'credit_minor': str(c)})
            debit_total += d
            credit_total += c
        if debit_total != credit_total or debit_total <= 0:
            raise ValueError('Journal debits and credits must balance exactly and be nonzero')
        result = {'schema': 'polyforge.commercial_journal_entry/0.1', 'entry_type': 'reversal' if reversing else 'posting',
            'reference': data['reference'], 'posted_on': data['posted_on'], 'description': description,
            'currency': currency, 'minor_unit_exponent': exponent, 'lines': normalized,
            'total_debit_minor': str(debit_total), 'total_credit_minor': str(credit_total),
            'reversal_of': data['entry_id'] if reversing else None,
            'status': 'internal_entry_recorded', 'external_general_ledger_posted': False}
        return result, data, parents, purpose

    def _entry(self, key):
        record = self.ref(key, 'commercial_journal_entry')
        p = record['payload']
        if p.get('entry_type') not in {'posting', 'reversal'}:
            raise ValueError('Retained journal entry type is unsupported')
        try:
            result, inputs, parents, purpose = self._journal_data(p['input_snapshot'], p['entry_type'] == 'reversal')
        except (KeyError, TypeError, RecursionError) as exc:
            raise ValueError('Retained journal entry is incomplete') from exc
        return self._check(record, result, inputs, parents, purpose)

    def _post(self, data, reversing=False):
        with self.ledger.transaction():
            result, inputs, parents, purpose = self._journal_data(data, reversing)
            for prior in self.ledger.list('commercial_journal_entry'):
                prior = self._entry(prior['id'])
                p = prior['payload']
                if p['reference'] == result['reference']:
                    if canonical(p['input_snapshot']) != canonical(inputs) or p['entry_type'] != result['entry_type']:
                        raise ValueError('Journal reference already binds different original input')
                    return self._response(prior)
                if reversing and p.get('reversal_of') == result['reversal_of']:
                    raise ValueError('Original entry already has a recorded reversal')
            return self._retain('commercial_journal_entry', result, inputs, parents, purpose)

    def _trial_balance(self, original):
        p = deepcopy(original)
        _shape(p, {'currency', 'minor_unit_exponent', 'as_of'}, {'purpose'})
        purpose = self._purpose(p)
        p.setdefault('purpose', purpose)
        _currency(p['currency'], p['minor_unit_exponent'])
        cutoff = _date(p['as_of'], 'Trial balance as_of')
        accounts, parents, entries, refs, reversals = {}, [], [], set(), set()
        for record in self.ledger.list('commercial_account'):
            account = self._config(record['id'], 'commercial_account')
            a = account['payload']
            if (a['currency'], a['minor_unit_exponent']) == (p['currency'], p['minor_unit_exponent']):
                accounts[account['id']] = {'account_id': account['id'], 'code': a['code'],
                    'name': a['name'], 'account_type': a['account_type'], 'debit_minor': 0, 'credit_minor': 0}
                parents.append(account['id'])
        for record in self.ledger.list('commercial_journal_entry'):
            record = self._entry(record['id'])
            entry = record['payload']
            if entry['reference'] in refs or entry['reversal_of'] is not None and entry['reversal_of'] in reversals:
                raise ValueError('Retained journal contains duplicate references or reversals')
            refs.add(entry['reference'])
            if entry['reversal_of'] is not None:
                reversals.add(entry['reversal_of'])
            if entry['currency'] != p['currency'] or _date(entry['posted_on'], 'Posting date') > cutoff:
                continue
            if entry['minor_unit_exponent'] != p['minor_unit_exponent']:
                raise ValueError('Journal currency has inconsistent minor units')
            parents.append(record['id'])
            entries.append(record['id'])
            for line in entry['lines']:
                accounts[line['account_id']]['debit_minor'] += int(line['debit_minor'])
                accounts[line['account_id']]['credit_minor'] += int(line['credit_minor'])
            if len(entries) > 4096:
                raise ValueError('Trial balance exceeds its 4096-entry budget')
        rows = []
        for account in accounts.values():
            debit, credit = account['debit_minor'], account['credit_minor']
            rows.append(dict(account, debit_minor=str(debit), credit_minor=str(credit),
                net_debit_minor=str(debit - credit), net_debit=_minor_text(debit - credit, p['minor_unit_exponent'])))
        total_d = sum(int(row['debit_minor']) for row in rows)
        total_c = sum(int(row['credit_minor']) for row in rows)
        result = {'schema': 'polyforge.commercial_trial_balance/0.1', 'currency': p['currency'],
            'minor_unit_exponent': p['minor_unit_exponent'], 'as_of': p['as_of'], 'accounts': rows,
            'entry_ids': entries, 'total_debit_minor': str(total_d), 'total_credit_minor': str(total_c),
            'balanced': total_d == total_c, 'status': 'internal_balance_computed' if entries else 'no_entries',
            'comparison_scope': 'retained_source_declared_internal_entries_only'}
        return self._retain('commercial_trial_balance', result, p, parents, purpose)

    @staticmethod
    def _invoice_lines(lines, exponent):
        if not isinstance(lines, list) or not 1 <= len(lines) <= 64:
            raise ValueError('Invoice requires one through 64 lines')
        normalized, subtotal_minor, tax_minor = [], 0, 0
        for row in lines:
            _shape(row, {'description', 'quantity', 'unit_price', 'tax_rate'}, name='Invoice line')
            _text(row['description'], 'Invoice description', 1000)
            quantity = _decimal(row['quantity'], 'Invoice quantity', True)
            price = _money(row['unit_price'], exponent, 'Unit price')
            rate = _decimal(row['tax_rate'], 'Declared tax rate')
            if rate > 1:
                raise ValueError('Declared tax rate must be a fraction from zero through one')
            with localcontext() as ctx:
                ctx.prec = 64
                net = _money(quantity * Decimal(price), exponent, 'Line net', True)
                tax = _money(Decimal(net) * rate, exponent, 'Line tax', True)
            n, t = _minor(net, exponent), _minor(tax, exponent)
            normalized.append(dict(row, quantity=_plain(quantity), unit_price=price, tax_rate=_plain(rate),
                net=net, tax=tax, total=_minor_text(n + t, exponent), net_minor=str(n), tax_minor=str(t)))
            subtotal_minor += n
            tax_minor += t
        return normalized, {'subtotal_minor': str(subtotal_minor), 'tax_minor': str(tax_minor),
            'total_minor': str(subtotal_minor + tax_minor),
            'subtotal': _minor_text(subtotal_minor, exponent), 'tax': _minor_text(tax_minor, exponent),
            'total': _minor_text(subtotal_minor + tax_minor, exponent)}

    def _invoice_documents(self, plan):
        p = plan['payload']
        customer = self.ref(p['customer_account_id'], 'market_account')['payload']
        _text(customer.get('name'), 'Invoice customer name', 1000)
        esc = lambda value: html.escape(str(value), quote=True)
        rows = ''.join('<tr><td>' + esc(row['description']) + '</td><td>' + esc(row['quantity']) +
            '</td><td>' + esc(row['unit_price']) + '</td><td>' + esc(row['net']) + '</td><td>' +
            esc(row['tax']) + '</td><td>' + esc(row['total']) + '</td></tr>' for row in p['lines'])
        body = ('<!doctype html><html lang="en"><meta charset="utf-8"><title>Draft invoice ' +
            esc(p['invoice_reference']) + '</title><style>body{font:16px sans-serif;max-width:1000px;margin:3em auto}'
            'table{border-collapse:collapse;width:100%}td,th{padding:.6em;border-bottom:1px solid #ddd;text-align:left}'
            '</style><h1>DRAFT INVOICE</h1><p>Prepared for review</p><h2>' + esc(p['seller']['name']) +
            '</h2><p>' + esc(p['seller']['address']) + '</p>' +
            ('<p>Declared tax identifier: ' + esc(p['seller']['tax_identifier']) + '</p>'
             if p['seller']['tax_identifier'] is not None else '') + '<p>Customer: ' + esc(customer['name']) +
            '</p><p>Reference: ' + esc(p['invoice_reference']) + ' · Issue: ' + esc(p['issue_date']) +
            ' · Due: ' + esc(p['due_date'] or 'Unspecified') + '</p><table><thead><tr><th>Description</th>'
            '<th>Quantity</th><th>Unit price</th><th>Net</th><th>Tax</th><th>Total</th></tr></thead><tbody>' +
            rows + '</tbody></table><p>Subtotal: ' + esc(p['totals']['subtotal']) + ' · Tax: ' +
            esc(p['totals']['tax']) + ' · Total: ' + esc(p['totals']['total']) + ' ' + esc(p['currency']) +
            '</p><p>Plan: ' + esc(plan['id']) + '</p></html>').encode()
        stream = io.StringIO(newline='')
        writer = csv.writer(stream)
        writer.writerow(['invoice_reference', 'currency', 'description', 'quantity', 'unit_price', 'net', 'tax', 'total'])
        def cell(value):
            text = str(value)
            return "'" + text if text.startswith(('=', '+', '-', '@', '\t', '\r', '\n')) else text
        for row in p['lines']:
            writer.writerow([cell(p['invoice_reference']), p['currency'], cell(row['description']),
                row['quantity'], row['unit_price'], row['net'], row['tax'], row['total']])
        return body, stream.getvalue().encode()

    def _invoice(self, key):
        record = self.ref(key, 'commercial_invoice')
        p = record['payload']
        inputs = deepcopy(p.get('input_snapshot'))
        _shape(inputs, {'plan_id', 'purpose'})
        plan = self._config(inputs['plan_id'], 'draft_invoice_plan')
        if inputs['purpose'] != plan['payload']['purpose']:
            raise ValueError('Invoice purpose differs from its frozen plan')
        expected_html, expected_csv = self._invoice_documents(plan)
        for field, expected in [('html_artifact_id', expected_html), ('csv_artifact_id', expected_csv)]:
            artifact = self.ref(p.get(field), 'evidence_artifact')
            require_use(self.ledger, [artifact['id'], plan['id']], inputs['purpose'])
            if self.artifacts.read(artifact['id']) != expected:
                raise ValueError('Draft invoice artifact differs from its frozen calculation')
        result = self._invoice_result(plan, p['html_artifact_id'], p['csv_artifact_id'])
        return self._check(record, result, inputs,
            [plan['id'], p['html_artifact_id'], p['csv_artifact_id']], inputs['purpose'])

    def _invoice_result(self, plan, html_id, csv_id):
        p = plan['payload']
        return {'schema': 'polyforge.commercial_invoice/0.1', 'plan_id': plan['id'], 'plan_hash': plan['hash'],
            'invoice_reference': p['invoice_reference'], 'customer_account_id': p['customer_account_id'],
            'offer_id': p['offer_id'], 'currency': p['currency'], 'minor_unit_exponent': p['minor_unit_exponent'],
            'lines': deepcopy(p['lines']), 'totals': deepcopy(p['totals']), 'gaps': p['gaps'][:],
            'html_artifact_id': html_id, 'csv_artifact_id': csv_id,
            'html_sha256': self.ref(html_id, 'evidence_artifact')['payload']['sha256'],
            'csv_sha256': self.ref(csv_id, 'evidence_artifact')['payload']['sha256'],
            'rounding': p['rounding'], 'status': 'draft_prepared', 'invoice_issued': False}

    def _generate_invoice(self, original):
        inputs = deepcopy(original)
        _shape(inputs, {'plan_id'}, {'purpose'})
        purpose = self._purpose(inputs)
        inputs.setdefault('purpose', purpose)
        with self.ledger.transaction():
            plan = self._config(inputs['plan_id'], 'draft_invoice_plan')
            if purpose != plan['payload']['purpose']:
                raise ValueError('Invoice purpose differs from frozen plan')
            for previous in self.ledger.list('commercial_invoice'):
                previous = self._invoice(previous['id'])
                if previous['payload']['invoice_reference'] == plan['payload']['invoice_reference']:
                    if previous['payload']['input_snapshot'] != inputs:
                        raise ValueError('Invoice reference already binds another exact plan')
                    return self._response(previous)
            documents = self._invoice_documents(plan)
            meta = {'nature': derived_nature(self.ledger, [plan['id']], default='reported'),
                    'permitted_uses': [purpose], 'capture_channel': 'transformation'}
            h = self.artifacts.put(documents[0], 'draft-invoice.html', 'text/html', [plan['id']], meta)
            c = self.artifacts.put(documents[1], 'draft-invoice.csv', 'text/csv', [plan['id']], meta)
            return self._retain('commercial_invoice', self._invoice_result(plan, h['id'], c['id']),
                inputs, [plan['id'], h['id'], c['id']], purpose)

    def _reservation_data(self, original):
        p = deepcopy(original)
        _shape(p, {'stock_id', 'quantity', 'reservation_reference', 'owner', 'source_ids'}, {'purpose'})
        purpose = self._purpose(p)
        p.setdefault('purpose', purpose)
        stock = self._config(p['stock_id'], 'internal_stock_declaration')
        quantity = _decimal(p['quantity'], 'Reservation quantity', True)
        if stock['payload']['unit'] == 'count' and quantity != quantity.to_integral_value():
            raise ValueError('Count reservation requires whole units')
        _identifier(p['reservation_reference'], 'Reservation reference')
        _text(p['owner'], 'Declared reservation owner', 200)
        parents = [stock['id']] + self._sources(p['source_ids'])
        return p, stock, quantity, parents, purpose

    def _release_data(self, original):
        p = deepcopy(original)
        _shape(p, {'reservation_id', 'quantity', 'release_reference', 'actor', 'reason', 'source_ids'}, {'purpose'})
        purpose = self._purpose(p)
        p.setdefault('purpose', purpose)
        reservation = self.ref(p['reservation_id'], 'internal_stock_reservation')
        quantity = _decimal(p['quantity'], 'Release quantity', True)
        _identifier(p['release_reference'], 'Release reference')
        _text(p['actor'], 'Declared release actor', 200)
        _text(p['reason'], 'Release reason', 1000)
        parents = [reservation['id']] + self._sources(p['source_ids'])
        return p, reservation, quantity, parents, purpose

    def _stock_history(self, pool_key, until=None):
        declarations, reservations, releases = [], [], []
        for record in self.ledger.list('internal_stock_declaration'):
            record = self._config(record['id'], 'internal_stock_declaration')
            if record['payload']['pool_key'] == pool_key and (until is None or record['sequence'] <= until):
                declarations.append(record)
        declaration_ids = {r['id'] for r in declarations}
        for record in self.ledger.list('internal_stock_reservation'):
            record = self.ref(record['id'], 'internal_stock_reservation')
            p = record['payload']
            if (p.get('stock_id') in declaration_ids or p.get('input_snapshot', {}).get('stock_id') in declaration_ids or
                    p.get('pool_key') == pool_key) and (until is None or record['sequence'] <= until):
                reservations.append(record)
        reservation_ids = {r['id'] for r in reservations}
        for record in self.ledger.list('internal_stock_release'):
            record = self.ref(record['id'], 'internal_stock_release')
            p = record['payload']
            if (p.get('reservation_id') in reservation_ids or p.get('input_snapshot', {}).get('reservation_id') in reservation_ids or
                    p.get('pool_key') == pool_key) and (until is None or record['sequence'] <= until):
                releases.append(record)
        events = sorted(declarations + reservations + releases, key=lambda r: r['sequence'])
        if len(events) > 1024:
            raise ValueError('Internal stock pool exceeds its 1024-event budget')
        state = {'stock_id': None, 'quantity': None, 'unit': None, 'holds': {},
                 'prior_event_id': None, 'event_ids': [], 'last_as_of': None}
        refs = set()
        for record in events:
            p = record['payload']
            if record['kind'] == 'internal_stock_declaration':
                raw = p['input_snapshot']
                if (raw['supersedes_id'] != state['stock_id'] or p['prior_event_id'] != state['prior_event_id'] or
                        state['unit'] is not None and p['unit'] != state['unit'] or
                        state['last_as_of'] is not None and _date(p['as_of'], 'as_of') < state['last_as_of']):
                    raise ValueError('Stock declaration does not follow exact pool revision history')
                state.update(stock_id=record['id'], quantity=None if p['quantity'] is None else Decimal(p['quantity']),
                             unit=p['unit'], last_as_of=_date(p['as_of'], 'as_of'))
            elif record['kind'] == 'internal_stock_reservation':
                inputs, stock, quantity, parents, purpose = self._reservation_data(p['input_snapshot'])
                if stock['id'] != state['stock_id'] or stock['payload']['pool_key'] != pool_key:
                    raise ValueError('Reservation must bind the current exact stock declaration')
                if inputs['reservation_reference'] in refs:
                    raise ValueError('Duplicate retained internal reservation reference')
                refs.add(inputs['reservation_reference'])
                before = None if state['quantity'] is None else state['quantity'] - sum(state['holds'].values(), Decimal(0))
                if before is None or quantity > before:
                    raise ValueError('Retained reservation exceeds source-declared available stock')
                result = self._reservation_result(inputs, stock, quantity, before, state['prior_event_id'])
                self._check(record, result, inputs, parents + [state['prior_event_id']], purpose)
                state['holds'][record['id']] = quantity
            else:
                inputs, reservation, quantity, parents, purpose = self._release_data(p['input_snapshot'])
                if reservation['id'] not in state['holds'] or quantity > state['holds'][reservation['id']]:
                    raise ValueError('Retained release exceeds its exact outstanding reservation')
                if inputs['release_reference'] in refs:
                    raise ValueError('Duplicate retained internal release reference')
                refs.add(inputs['release_reference'])
                if state['unit'] == 'count' and quantity != quantity.to_integral_value():
                    raise ValueError('Count release requires whole units')
                before = None if state['quantity'] is None else state['quantity'] - sum(state['holds'].values(), Decimal(0))
                result = self._release_result(inputs, reservation, quantity, before, pool_key, state['prior_event_id'])
                self._check(record, result, inputs, parents + [state['prior_event_id']], purpose)
                state['holds'][reservation['id']] -= quantity
            state['prior_event_id'] = record['id']
            state['event_ids'].append(record['id'])
        return state

    @staticmethod
    def _reservation_result(p, stock, quantity, before, prior):
        return {'schema': 'polyforge.internal_stock_reservation/0.1', 'stock_id': stock['id'],
            'stock_hash': stock['hash'], 'pool_key': stock['payload']['pool_key'],
            'reservation_reference': p['reservation_reference'], 'owner': p['owner'],
            'quantity': _plain(quantity), 'unit': stock['payload']['unit'],
            'available_before': _plain(before), 'available_after': _plain(before - quantity),
            'prior_event_id': prior, 'status': 'internal_allocation_recorded'}

    @staticmethod
    def _release_result(p, reservation, quantity, before, pool_key, prior):
        return {'schema': 'polyforge.internal_stock_release/0.1', 'reservation_id': reservation['id'],
            'reservation_hash': reservation['hash'], 'pool_key': pool_key,
            'release_reference': p['release_reference'], 'actor': p['actor'], 'reason': p['reason'],
            'quantity': _plain(quantity), 'unit': reservation['payload']['unit'],
            'available_before': None if before is None else _plain(before),
            'available_after': None if before is None else _plain(before + quantity),
            'prior_event_id': prior, 'status': 'internal_allocation_released'}

    def _reserve(self, original):
        with self.ledger.transaction():
            p, stock, quantity, parents, purpose = self._reservation_data(original)
            state = self._stock_history(stock['payload']['pool_key'])
            for prior in self.ledger.list('internal_stock_reservation'):
                prior = self.ref(prior['id'], 'internal_stock_reservation')
                if prior['payload'].get('reservation_reference') == p['reservation_reference']:
                    self._stock_history(prior['payload']['pool_key'])
                    if prior['payload']['input_snapshot'] != p:
                        raise ValueError('Reservation reference already binds another exact request')
                    return self._response(prior)
            if state['stock_id'] != stock['id']:
                raise ValueError('Reservation requires the latest stock declaration')
            before = None if state['quantity'] is None else state['quantity'] - sum(state['holds'].values(), Decimal(0))
            if before is None:
                raise ValueError('Unknown stock quantity cannot support an internal reservation')
            if quantity > before:
                raise ValueError('Reservation exceeds source-declared available stock')
            prior = state['prior_event_id']
            return self._retain('internal_stock_reservation', self._reservation_result(p, stock, quantity, before, prior),
                                p, parents + [prior], purpose)

    def _release(self, original):
        with self.ledger.transaction():
            p, reservation, quantity, parents, purpose = self._release_data(original)
            state = self._stock_history(reservation['payload']['pool_key'])
            for prior in self.ledger.list('internal_stock_release'):
                prior = self.ref(prior['id'], 'internal_stock_release')
                if prior['payload'].get('release_reference') == p['release_reference']:
                    self._stock_history(prior['payload']['pool_key'])
                    if prior['payload']['input_snapshot'] != p:
                        raise ValueError('Release reference already binds another exact request')
                    return self._response(prior)
            if quantity > state['holds'].get(reservation['id'], Decimal(0)):
                raise ValueError('Release exceeds the exact outstanding reservation')
            if state['unit'] == 'count' and quantity != quantity.to_integral_value():
                raise ValueError('Count release requires whole units')
            before = None if state['quantity'] is None else state['quantity'] - sum(state['holds'].values(), Decimal(0))
            prior = state['prior_event_id']
            result = self._release_result(p, reservation, quantity, before, reservation['payload']['pool_key'], prior)
            return self._retain('internal_stock_release', result, p, parents + [prior], purpose)

    def _assess_stock(self, original):
        p = deepcopy(original)
        _shape(p, {'stock_id'}, {'purpose'})
        purpose = self._purpose(p)
        p.setdefault('purpose', purpose)
        with self.ledger.transaction():
            stock = self._config(p['stock_id'], 'internal_stock_declaration')
            state = self._stock_history(stock['payload']['pool_key'])
            if state['stock_id'] != stock['id']:
                raise ValueError('Stock assessment requires the latest declaration')
            reserved = sum(state['holds'].values(), Decimal(0))
            available = None if state['quantity'] is None else state['quantity'] - reserved
            result = {'schema': 'polyforge.internal_stock_assessment/0.1', 'stock_id': stock['id'],
                'stock_hash': stock['hash'], 'pool_key': stock['payload']['pool_key'], 'unit': state['unit'],
                'declared_quantity': None if state['quantity'] is None else _plain(state['quantity']),
                'reserved_quantity': _plain(reserved), 'available_quantity': None if available is None else _plain(available),
                'active_reservations': [{'reservation_id': key, 'quantity': _plain(value)}
                    for key, value in state['holds'].items() if value > 0],
                'state_event_ids': state['event_ids'], 'status': 'unknown_stock' if available is None else
                    'overallocated_source_stock' if available < 0 else 'source_declared_stock_assessed'}
            return self._retain('internal_stock_assessment', result, p, state['event_ids'], purpose)

    def _verify(self, original):
        p = deepcopy(original)
        _shape(p, {'record_id'}, {'purpose'})
        purpose = self._purpose(p)
        p.setdefault('purpose', purpose)
        record = self.ref(p['record_id'])
        require_use(self.ledger, [record['id']], purpose)
        if record['payload'].get('purpose') != purpose:
            raise ValueError('Verification purpose differs from the exact operation')
        if record['kind'] == 'commercial_journal_entry':
            self._entry(record['id'])
        elif record['kind'] == 'commercial_invoice':
            self._invoice(record['id'])
        elif record['kind'] in {'internal_stock_reservation', 'internal_stock_release'}:
            state = self._stock_history(record['payload']['pool_key'])
            if record['id'] not in state['event_ids']:
                raise ValueError('Allocation is outside its exact stock history')
        else:
            raise ValueError('Unsupported commercial verification result kind')
        return self._retain('commercial_operation_verification', {
            'schema': 'polyforge.commercial_operation_verification/0.1', 'record_id': record['id'],
            'record_hash': record['hash'], 'verified_result_digest': digest(record['payload']),
            'status': 'verified_internal_computation',
            'verification_scope': 'original_record_sources_and_exact_internal_calculations'}, p, [record['id']], purpose)

    def operate(self, operation, data):
        with localcontext() as ctx:
            ctx.prec = 64
            return self._operate(operation, data)

    def _operate(self, operation, data):
        if operation not in OPERATIONS or not isinstance(data, dict):
            raise ValueError('Unsupported commercial operation')
        if len(canonical(data).encode()) > 1024 * 1024:
            raise ValueError('Commercial operation exceeds its byte budget')
        method = {'post_journal_entry': lambda d: self._post(d),
            'reverse_journal_entry': lambda d: self._post(d, True),
            'assess_journal_balance': self._trial_balance, 'generate_draft_invoice': self._generate_invoice,
            'reserve_internal_stock': self._reserve, 'release_internal_stock': self._release,
            'assess_internal_stock': self._assess_stock, 'verify_commercial_operation': self._verify}[operation]
        return method(data)

    def state(self):
        kinds = sorted(KINDS | {'commercial_journal_entry', 'commercial_trial_balance', 'commercial_invoice',
            'internal_stock_reservation', 'internal_stock_release', 'internal_stock_assessment',
            'commercial_operation_verification'})
        return {'schema': REVISION, 'collections': {kind: self.ledger.list(kind) for kind in kinds},
                'qualification': 'NOT_QUALIFIED', **FLAGS}
