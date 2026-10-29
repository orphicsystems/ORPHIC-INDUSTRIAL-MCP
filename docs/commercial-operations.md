# Internal commercial operations

POLYFORGE now performs exact source-linked internal journal calculations, prepares draft invoice HTML/CSV files, and records internal allocations against declared lot stock. These operations use the existing ledger, original-source ancestry and artifact store. They do not contact a bank, accounting provider, customer, carrier or warehouse.

`CommercialOperations(service)` exposes the module through the existing service registry. Its registerable inputs are `commercial_account`, `draft_invoice_plan` and `internal_stock_declaration`; derived entries, documents, allocations, releases and checks cannot be registered directly through those contracts.

| Operation | Input and effect |
| --- | --- |
| `post_journal_entry` | Posts a source-declared balanced internal entry with an exact reference, posting date, description, account/debit/credit lines and source IDs. |
| `reverse_journal_entry` | Appends a dated reversal of an exact original entry, preserving the original; repeated reversal under another reference is refused. |
| `assess_journal_balance` | Computes debit/credit totals and account net debits for one declared currency/minor-unit convention at an explicit date. |
| `generate_draft_invoice` | Reconstructs a frozen invoice plan and retains deterministic HTML and CSV documents with exact line/tax totals. |
| `reserve_internal_stock` | Atomically records an internal hold against the latest source-declared lot/location stock balance. |
| `release_internal_stock` | Releases an explicit quantity from an exact outstanding internal hold. |
| `assess_internal_stock` | Replays the pool history and reports known/unknown stock, outstanding allocations, available quantity and any source-count shortfall. |
| `verify_commercial_operation` | Replays an entry, invoice or allocation/release result against its original inputs, source hashes and artifacts. |

## Exact financial quantities

Amounts are **plain decimal strings**, not JSON floats, exponent notation, NaN or infinity. A journal account explicitly declares a three-letter currency and minor-unit exponent from zero through six. Accounts for the same currency must share that exponent. Currency metadata is declared by the caller; the module does not provide exchange rates or interpret a legal currency standard.

```json
{
  "name": "Declared cash account",
  "code": "1000",
  "account_type": "asset",
  "currency": "CAD",
  "minor_unit_exponent": 2,
  "source_ids": ["source:EXACT_SOURCE"]
}
```

Account types are asset, liability, equity, income and expense. Codes are unique within the workspace. Posting lines contain exactly `account_id`, `debit` and `credit`; one side must be positive and the other zero. Two through 64 lines must balance exactly in one currency/minor unit. Nonrepresentable fractions of a minor unit are refused rather than rounded. Minor-unit integers are serialized as strings so client numeric limits cannot erase digits.

Journal references are immutable and globally unique within internal entries. Repeating the same original request returns the same entry without another append; changed requests under that reference fail. A reversal swaps original debits and credits, requires a source-linked reason and a date at or after the original posting, and cannot reverse a reversal. Trial balances retain gross debits/credits as well as signed account net debits. A balanced internal ledger does not establish a bank balance, receipt authenticity, revenue recognition, tax treatment or financial-statement accuracy.

## Draft invoice contract

`draft_invoice_plan` requires `name`, `customer_account_id` (an existing `market_account`), explicitly nullable `offer_id`, `invoice_reference`, `currency`, `minor_unit_exponent`, `issue_date`, nullable `due_date`, `seller`, `lines` and `source_ids`. Seller fields are `name`, `address` and nullable `tax_identifier`. Each line declares description, positive decimal quantity, exact currency unit price and a tax-rate fraction from zero through one. Tax rates and identifiers are supplied declarations; no tax eligibility or registration is inferred.

When an existing `offer_revision` is bound, the current supported profile requires one line with exactly that offer's quantity, price and currency. The module does not silently reinterpret multiple invoice lines as an offer. A null offer or due date remains an explicit gap.

Line net is rounded **ROUND_HALF_UP** to the declared minor unit; line tax is then calculated from that rounded line net and rounded the same way. Totals sum those exact per-line minor units. This policy is retained with the result. For example, two lines of 0.5 × CAD 0.05 each have net CAD 0.03 each and total net CAD 0.06. The module does not replace that policy with invoice-wide rounding.

Invoice HTML escapes all source text. CSV descriptions that could be interpreted as spreadsheet formulas receive a protective quote in the display export; original descriptions remain in the frozen plan. Both files retain source/plan identities, content hashes and research/use rights. Replaying checks exact expected bytes. `draft_prepared` keeps `invoice_issued`, `payment_requested`, `message_sent` and all external-action flags false. Preparing a draft does not post a corresponding journal entry automatically.

## Declared stock and internal allocation

`internal_stock_declaration` requires `name`, exact `lot_id`, `location`, decimal `quantity` or null, canonical `unit` (`kg` or `count`), source `as_of` date, nullable `supersedes_id` and `source_ids`. The lot's grade and material are checked; known source scope contradictions fail. Count quantities must be whole units.

One pool is the exact lot/location pair. Its unit cannot change across revisions. A new count must explicitly supersede the latest declaration and cannot move the source date backwards. This prevents two independent declarations from silently doubling one pool's available stock. Separate locations remain separate source declarations and are not authenticated warehouse balances.

Reservations require `stock_id`, positive decimal `quantity`, `reservation_reference`, declared `owner` and `source_ids`. Releases require `reservation_id`, positive decimal `quantity`, `release_reference`, declared `actor`, `reason` and `source_ids`. References are immutable/idempotent, and a release cannot exceed that reservation's outstanding quantity. Both mutations run inside the ledger's immediate SQLite transaction, so concurrent requests cannot oversubscribe the same declared stock.

New stock-count revisions preserve existing allocations. A missing quantity remains null and cannot support another reservation. A revised finite count below outstanding holds is retained as `overallocated_source_stock`, with an explicit negative available quantity. Releases remain possible while stock is unknown; they reduce the internal hold without fabricating an available balance.

The pool history is replayed in ledger order, checking exact declaration/revision links, original operation inputs, prior-event links, unit identity, source hashes, capacity and releases. Historical successful reservations remain unchanged after a release or count revision. Use a current assessment for the latest balance. The current profile limits a pool to 1,024 events and a trial balance to 4,096 matching entries; larger operational retention/period-closing profiles remain separate work.

## Access, provenance and boundaries

The module exports `ADMIN_RECORD_KINDS` and `ADMIN_OPERATIONS`: chart-account and stock-declaration registration, journal posting/reversal, and reservation/release should require an administrator in the optional access layer, including when queued through jobs or workflows. Invoice drafts and read-style assessments remain research preparation. A caller-supplied owner/actor is a declaration, not independent authentication.

Default purpose is `research`; explicit `internal_operations` is also supported when every ancestor permits it. All records retain their original normalized input snapshot, exact source/ancestor hashes, inherited use restrictions and origin. Any synthetic ancestor keeps a derived result synthetic. Record hashing and replay detect corruption and inconsistent computations; they do not authenticate source statements or external books/counts.

No operation enables procurement, production, controller writes, physical execution, external payments, order placement, message sending, carrier booking or external inventory reservation. An internal allocation is an OS record, not a warehouse API transaction. The existing cost/quote/service records remain available; this module adds exact internal bookkeeping and draft artifacts without representing an ERP, bank-feed integration or complete accounting product.

`seed_commercial_operations(service)` in `polyforge/commercial_operations_demo.py` prepares eight synthetic program stages and their exact inputs without executing them. The control prepares a CAD 22.71 draft invoice, records a balanced CAD 100.01 entry, allocates six of ten declared kg, releases two kg and verifies the resulting four-kg hold/six-kg availability. Focused tests use independent arithmetic expectations, real SQLite transactions, concurrent requests, source conflicts, tamper cases and exact artifact replay.
