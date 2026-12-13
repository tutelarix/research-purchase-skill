"""Small JSON handoffs. Call only after the lead authorizes the scoped write."""
import copy
import hashlib
import json
import math
import os
import tempfile
from pathlib import Path

# Multipliers to a common base, shared by specs, the table and comparison.
UNITS = {'kg': ('mass', 1000), 'g': ('mass', 1), 'mm': ('length', 1),
         'cm': ('length', 10), 'm': ('length', 1000)}
COLLECTIONS = ('products', 'sources', 'attempts', 'observations', 'decisions')
STATUSES = {'unchecked', 'inaccessible', 'no_result', 'conflicting', 'verified'}


def validate(packet: dict) -> list[str]:
    """Check supplied fields; references may be resolved by the receiving project."""
    errors = []
    if not isinstance(packet, dict):
        return ['packet must be an object']
    unsupported = set(packet) - set(COLLECTIONS) - {'version', 'task', 'transfer_id', 'base_revision'}
    if unsupported:
        errors.append('unsupported packet keys: ' + ', '.join(sorted(unsupported)))
    if packet.get('version') != 1:
        errors.append('version must be 1')
    if 'transfer_id' in packet and (not isinstance(packet['transfer_id'], str) or not packet['transfer_id']):
        errors.append('transfer_id must be a nonempty string')
    if 'transfer_id' in packet and (type(packet.get('base_revision')) is not int or packet['base_revision'] < 0):
        errors.append('base_revision must be a nonnegative integer')
    if 'task' in packet:
        task = packet['task']
        if not isinstance(task, dict) or any(k not in task for k in ('outcome', 'restrictions', 'effort', 'authorized_exclusions')):
            errors.append('task requires outcome, restrictions, effort, authorized_exclusions; market when relevant')
    for collection in COLLECTIONS:
        records = packet.get(collection, [])
        if not isinstance(records, list):
            errors.append(collection + ' must be a list'); continue
        seen = set()
        for row in records:
            if not isinstance(row, dict) or not isinstance(row.get('id'), str) or not row['id']:
                errors.append(collection + ': nonempty id required'); continue
            label = collection + '/' + row['id']
            if row['id'] in seen:
                errors.append(label + ': duplicate id')
            seen.add(row['id'])
            required = {'products': ('name', 'variant'), 'sources': ('location', 'text', 'date'),
                        'attempts': ('scope', 'outcome', 'date'),
                        'observations': ('product_id', 'field', 'status'),
                        'decisions': ('kind', 'buyer_words', 'product_ids', 'fields', 'rule', 'status', 'predecessor')}[collection]
            # Product updates supply only changed fields and their previous values.
            if collection == 'products' and 'before' in row:
                if not isinstance(row['before'], dict):
                    errors.append(label + ': before must be an object')
                required = ()
            for key in required:
                if key not in row:
                    errors.append(label + ': missing ' + key)
            if collection == 'sources':
                for key in ('location', 'text', 'date'):
                    if not isinstance(row.get(key), str) or not row[key].strip():
                        errors.append(label + ': nonblank ' + key + ' required')
            if collection == 'observations':
                if row.get('status') not in STATUSES:
                    errors.append(label + ': invalid evidence status')
                if row.get('status') == 'verified' and (
                    'value' not in row or row['value'] is None
                    or isinstance(row.get('value'), str) and not row['value'].strip()
                    or any(not isinstance(row.get(k), str) or not row[k].strip() for k in ('source_id', 'date'))
                ):
                    errors.append(label + ': verified value requires source_id and date')
            if collection == 'decisions':
                if row.get('status') not in {'active', 'revoked'} or row.get('kind') not in {'buyer_removal', 'criterion', 'selection', 'scope'}:
                    errors.append(label + ': invalid decision status or kind')
                if not isinstance(row.get('buyer_words'), str) or not row['buyer_words'].strip():
                    errors.append(label + ': explicit buyer wording required')
                for key in ('product_ids', 'fields', 'observation_ids'):
                    entries = row.get(key, [])
                    if not isinstance(entries, list) or any(not isinstance(x, str) or not x.strip() for x in entries):
                        errors.append(label + ': ' + key + ' must be a list of nonblank strings')
                if row.get('kind') == 'criterion' and (
                        not isinstance(row.get('rule'), str) or not row['rule'].strip()):
                    errors.append(label + ': criterion requires an explicit nonblank rule')
    return errors


def as_packet(value):
    """Read a portable snapshot or stored project without exposing write metadata.

    This projection never mutates the input. It is for analysis, not patches:
    merge/validate still reject persisted metadata and future patch revisions.
    """
    if not isinstance(value, dict):
        raise ValueError('packet must be an object')
    metadata = {'revision', 'transfers', 'product_history'}
    unknown = set(value) - set(COLLECTIONS) - metadata - {'version', 'task', 'transfer_id', 'base_revision'}
    if unknown:
        raise ValueError('unsupported packet keys: ' + ', '.join(sorted(unknown)))
    if 'revision' in value and (type(value['revision']) is not int or value['revision'] < 0):
        raise ValueError('revision must be a nonnegative integer')
    for key in ('transfers', 'product_history'):
        if key in value and not isinstance(value[key], list):
            raise ValueError(key + ' must be a list')
    packet = {k: copy.deepcopy(value[k]) for k in ('version', 'task') + COLLECTIONS if k in value}
    errors = validate(packet)
    if errors:
        raise ValueError('; '.join(errors))
    _check_active_table_identity(packet)
    return packet


def _table_scope(packet, ids):
    products = {p['id']: p for p in packet.get('products', [])}
    task = packet.get('task', {})
    return {'project_id': task.get('view', {}).get('project_id'),
            'products': [[i, products[i]['name'], products[i]['variant'],
                          products[i].get('brand'), products[i].get('sku'),
                          products[i].get('market') if products[i].get('market') is not None
                          else task.get('market')] for i in ids]}


def _check_active_table_identity(packet):
    """Keep live scoped choices bound to their exact portable identity."""
    rows = packet.get('decisions', [])
    superseded = {d.get('predecessor') for d in rows}
    for row in rows:
        if row.get('status') != 'active' or row['id'] in superseded or 'table_scope' not in row:
            continue
        try:
            matches = _json_equal(row['table_scope'], _table_scope(packet, row['product_ids']))
        except KeyError:
            matches = False
        if not matches:
            raise ValueError('active table decision identity changed; revoke first or use a new product ID')


def read_table_choice(current, handoff):
    """Return one scoped buyer choice for review; never merge or grant permission."""
    packet = as_packet(current)
    if not isinstance(handoff, dict) or set(handoff) != {'version', 'decisions'}:
        raise ValueError('table handoff requires only version and decisions')
    errors = validate(handoff)
    if errors:
        raise ValueError('; '.join(errors))
    if type(handoff['version']) is not int or len(handoff['decisions']) != 1:
        raise ValueError('table handoff requires version 1 and one decision')
    row = handoff['decisions'][0]
    keys = {'id', 'kind', 'buyer_words', 'product_ids', 'fields', 'rule',
            'status', 'predecessor', 'table_scope'}
    if set(row) != keys or not row['id'].strip():
        raise ValueError('invalid table decision fields or id')
    rules = {'selection': 'table-selection', 'buyer_removal': 'table-removal'}
    if row['kind'] not in rules or row['rule'] != rules[row['kind']] or row['fields'] != []:
        raise ValueError('invalid table choice kind, rule or fields')
    ids = row['product_ids']
    products = {p['id']: p for p in packet.get('products', [])}
    if not ids or len(set(ids)) != len(ids) or any(i not in products for i in ids):
        raise ValueError('table choice requires unique known product ids')
    scope = row['table_scope']
    expected = _table_scope(packet, ids)
    if not _json_equal(scope, expected):
        raise ValueError('table choice project or exact product identity changed')
    rows = packet.get('decisions', [])
    existing = next((d for d in rows if d['id'] == row['id']), None)
    if existing is not None:
        if not _json_equal(existing, row):
            raise ValueError('table decision id reused with changed payload')
        return copy.deepcopy(row)
    parent_id = row['predecessor']
    if row['status'] == 'active':
        if parent_id is not None:
            raise ValueError('active table choice cannot replace a predecessor')
    else:
        parent = next((d for d in rows if d['id'] == parent_id), None)
        if (parent is None or parent['status'] != 'active'
                or any(d.get('predecessor') == parent_id for d in rows)
                or 'table_scope' not in parent
                or any(not _json_equal(row[k], parent.get(k))
                       for k in ('kind', 'product_ids', 'fields', 'rule', 'table_scope'))):
            raise ValueError('revocation requires an unsuperseded exact table choice')
    return copy.deepcopy(row)


def _check_links(rows, field, label):
    index = {row['id']: row for row in rows}
    for row in rows:
        predecessor = row.get(field)
        if field in row and predecessor is not None:
            if not isinstance(predecessor, str) or predecessor not in index:
                raise ValueError('invalid ' + label + ' link')
        elif field == 'corrects' and field in row:
            raise ValueError('invalid ' + label + ' link')
    _check_cycles(index, field, label)


def _check_cycles(index, field, label):
    finished = set()
    for row in index.values():
        seen = set()
        predecessor = row['id']
        while isinstance(predecessor, str) and predecessor in index and predecessor not in finished:
            if predecessor in seen:
                raise ValueError(label + ' cycle')
            seen.add(predecessor)
            predecessor = index[predecessor].get(field)
        finished.update(seen)



def _fingerprint(packet):
    canonical = json.dumps(packet, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(',', ':'))
    return hashlib.sha256(canonical.encode('utf-8')).hexdigest()


def _json_equal(left, right):
    """Compare JSON payloads without Python's bool/number equivalence."""
    if type(left) is not type(right):
        return False
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(_json_equal(left[k], right[k]) for k in left)
    if isinstance(left, list):
        return len(left) == len(right) and all(_json_equal(a, b) for a, b in zip(left, right))
    return left == right


def merge(current: dict, patch: dict) -> dict:
    """Return a new state. Evidence/decisions are append-only; products use CAS fields."""
    errors = validate(patch)
    if errors:
        raise ValueError('; '.join(errors))
    if not patch.get('transfer_id'):
        raise ValueError('merge requires transfer_id and base_revision')
    fingerprint = _fingerprint(patch)
    state = copy.deepcopy(current) if current else {'version': 1, 'revision': 0}
    receipts = state.setdefault('transfers', [])
    for receipt in receipts:
        if receipt['id'] == patch['transfer_id']:
            if receipt['sha256'] != fingerprint:
                raise ValueError('transfer ID reused with changed payload')
            return state
    revision = state.get('revision', 0)
    if patch['base_revision'] > revision:
        raise ValueError('future base_revision')
    if 'task' in patch:
        if 'task' in state and not _json_equal(state['task'], patch['task']):
            raise ValueError('task is immutable; establish a new scoped project')
        state['task'] = copy.deepcopy(patch['task'])
    for collection in COLLECTIONS:
        rows = state.setdefault(collection, [])
        index = {row['id']: row for row in rows}
        for incoming in patch.get(collection, []):
            row = copy.deepcopy(incoming)
            existing = index.get(row['id'])
            if existing is None:
                if 'before' in row:
                    raise ValueError('field update targets missing product')
                rows.append(row); index[row['id']] = row
            elif not _json_equal(existing, row):
                if collection != 'products' or 'before' not in row:
                    raise ValueError('record ID reused; append a correction with corrects/predecessor')
                before = row.pop('before')
                changes = {k: v for k, v in row.items() if k != 'id'}
                if not changes or set(before) != set(changes):
                    raise ValueError('before must cover exactly changed fields')
                if any(not _json_equal(existing.get(k), before[k]) for k in changes):
                    raise ValueError('stale conflicting field update')
                if any(k in changes and not _json_equal(existing.get(k), changes[k]) for k in ('name', 'variant')):
                    if (any(o.get('product_id') == row['id'] for o in state.get('observations', []) + patch.get('observations', []))
                            or any(row['id'] in d.get('product_ids', []) for d in state.get('decisions', []) + patch.get('decisions', []))):
                        raise ValueError('identity change with dependent evidence or decisions requires a new product ID')
                state.setdefault('product_history', []).append({
                    'product_id': row['id'], 'transfer_id': patch['transfer_id'],
                    'revision': revision + 1, 'before': copy.deepcopy(before),
                    'after': copy.deepcopy(changes)})
                existing.update(changes)
    _validate_state(state, patch)
    state['revision'] = revision + 1
    receipts.append({'id': patch['transfer_id'], 'revision': state['revision'], 'sha256': fingerprint})
    return state


def _validate_state(state, patch):
    # Resolve identities only after all records have been merged.
    ids = {c: {r['id'] for r in state[c]} for c in COLLECTIONS}
    for row in state['observations']:
        if row['product_id'] not in ids['products']:
            raise ValueError('unknown observation product')
        if 'source_id' in row and row['source_id'] not in ids['sources']:
            raise ValueError('unknown observation source')
    for collection in ('observations', 'sources', 'attempts'):
        _check_links(state[collection], 'corrects', collection + ' correction')
    changed_since_base = {h['product_id'] for h in state.get('product_history', [])
                          if h['revision'] > patch['base_revision']
                          and any(k in h['after'] and not _json_equal(h['before'].get(k), h['after'][k]) for k in ('name', 'variant'))}
    if (any(o.get('product_id') in changed_since_base for o in patch.get('observations', []))
            or any(changed_since_base.intersection(d.get('product_ids', [])) for d in patch.get('decisions', []))):
        raise ValueError('stale dependent patch after product identity change')
    _check_active_table_identity(state)
    observations = {row['id']: row for row in state['observations']}
    for row in state['observations']:
        if 'corrects' in row:
            parent = observations[row['corrects']]
            if any(not _json_equal(row[k], parent[k]) for k in ('product_id', 'field')):
                raise ValueError('correction changes observation identity or field')
    for row in state['decisions']:
        if any(identifier not in ids['products'] for identifier in row['product_ids']):
            raise ValueError('unknown decision product')
    if state.get('task', {}).get('restrictions', {}).get('origin_source_ids') is None:
        _decision_predecessors(state['decisions'])
    else:
        declared_origin_sources(state)

def read_project(value):
    """Validate a materialized project and preserve its write revision/receipts."""
    as_packet(value)
    if 'revision' not in value:
        raise ValueError('stored project revision required')
    state = copy.deepcopy(value)
    for collection in COLLECTIONS:
        state.setdefault(collection, [])
    for receipt in state.get('transfers', []):
        if (not isinstance(receipt, dict) or not isinstance(receipt.get('id'), str)
                or not isinstance(receipt.get('sha256'), str)
                or type(receipt.get('revision')) is not int
                or not 0 < receipt['revision'] <= state['revision']):
            raise ValueError('invalid transfer receipt')
    _validate_state(state, {'base_revision': state['revision']})
    return state


def save_project(path, patch, expected_revision):
    """Authorized single writer only. POSIX advisory lock; atomically replace JSON."""
    try:
        import fcntl
    except ImportError as error:
        raise RuntimeError('project writes require POSIX fcntl locking; unsupported on this platform') from error
    path = Path(path)
    with open(str(path) + '.lock', 'a', encoding='utf-8') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        current = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
        # Recognize accepted retries before checking the caller's now-old revision.
        accepted = next((r for r in current.get('transfers', []) if r['id'] == patch.get('transfer_id')), None)
        if accepted:
            return merge(current, patch)
        if current.get('revision', 0) != expected_revision:
            raise ValueError('project revision changed')
        result = merge(current, patch)
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as handle:
                temporary = handle.name
                json.dump(result, handle, ensure_ascii=False, indent=2, allow_nan=False)
                handle.write('\n'); handle.flush(); os.fsync(handle.fileno())
            os.replace(temporary, path)
        finally:
            if temporary and os.path.exists(temporary):
                os.unlink(temporary)
        return result


def numeric_load(value):
    """A JSON boolean is not a measured load, even though False equals 0 in Python."""
    return type(value) is int or (type(value) is float and math.isfinite(value))


def quote_quantity(row):
    """Only explicit single-unit terms imply quantity for a retail offer."""
    value = row.get('quantity')
    if value is None and row.get('terms') == 'single unit; no membership':
        return 1
    if 'quantity' not in row and row.get('kind') != 'offer':
        return 1
    return value


def context_key(values):
    """Match 1 and 1.0 as measurements without equating booleans and numbers."""
    return json.dumps([int(v) if isinstance(v, float) and v.is_integer() else v
                       for v in values], sort_keys=True, ensure_ascii=False)


def _identity_allows_exact(row):
    return (row.get('identity_confirmed') is not False
            and row.get('exact_variant') is not False
            and row.get('identity') in (None, 'confirmed')
            and not row.get('related_version'))


def possible_duplicates(products, preferred_ids=(), in_scope_ids=()):
    """Return review pairs, never equivalence or inherited buyer decisions.

    Equal normalized names or brand/SKU and compatible identity fields are only a lead.
    Missing/unconfirmed identity cannot resolve it; known conflicts keep rows apart.
    Buyer removals and source scope take precedence; verified identity anchors unsure rows.
    Equally unconfirmed rows retain their established order.
    """
    def normalized(value):
        return ' '.join(value.split()).casefold() if isinstance(value, str) else ''

    def known(value):
        value = normalized(value)
        return '' if value in ('unknown', 'unconfirmed') else value

    preferred_ids, in_scope_ids = set(preferred_ids), set(in_scope_ids)
    def priority(product):
        confirmed = (exact_evidence(product, {}) and
                     (product.get('identity_confirmed') is True or
                      product.get('identity') == 'confirmed' or product.get('exact_variant') is True))
        unsure = not _identity_allows_exact(product)
        return (product['id'] not in preferred_ids, bool(in_scope_ids) and product['id'] not in in_scope_ids,
                -int(confirmed), int(unsure), product['id'] if confirmed else '')
    by_name, by_sku, pairs = {}, {}, []
    for position, product in enumerate(sorted(products, key=priority)):
        name = known(product.get('name'))
        sku_key = (known(product.get('brand')), known(product.get('sku')))
        sku_known = all(sku_key)
        candidates = dict(by_name.get(name, []) if name else [])
        if sku_known:
            candidates.update(by_sku.get(sku_key, []))
        if candidates:
            for _, previous in sorted(candidates.items()):
                if any(known(product.get(field)) and known(previous.get(field))
                       and known(product.get(field)) != known(previous.get(field))
                       for field in ('variant', 'brand', 'sku', 'market')):
                    continue
                matched = any(known(product.get(field)) and
                              known(product.get(field)) == known(previous.get(field))
                              for field in ('variant', 'sku'))
                unidentified = all(not known(row.get(field)) for row in (product, previous)
                                   for field in ('variant', 'sku'))
                if not matched and not unidentified:
                    continue
                pairs.append(dict(product_id=product['id'], same_as=previous['id']))
                break
        if name:
            by_name.setdefault(name, []).append((position, product))
        if sku_known:
            by_sku.setdefault(sku_key, []).append((position, product))
    return pairs


def exact_evidence(product, observation):
    """Optional identity metadata may corroborate, but cannot contradict exactness."""
    variant = product.get('variant')
    return (isinstance(variant, str) and variant.strip().lower() not in ('', 'unknown', 'unconfirmed')
            and _identity_allows_exact(product) and _identity_allows_exact(observation)
            and observation.get('variant') in (None, variant))


def current_observations(observations, products=None):
    """Retire same-context claims; optional product records resolve implicit exact variants."""
    product_index = None if products is None else {p['id']: p for p in products}
    index = {o['id']: o for o in observations}
    _check_cycles(index, 'corrects', 'observation correction')
    context = ('product_id', 'field', 'conditions', 'condition', 'variant', 'seller', 'offer_id',
               'load', 'load_unit', 'related_version', 'rule')
    price_context = ('market', 'currency', 'condition', 'terms', 'kind', 'quantity', 'unit')
    old = set()
    for observation in observations:
        predecessor = observation.get('corrects')
        if not isinstance(predecessor, str) or predecessor not in index:
            continue
        parent = index[predecessor]
        if not _identity_allows_exact(observation) or not _identity_allows_exact(parent):
            continue
        product = None if product_index is None else product_index.get(observation.get('product_id'))
        if product_index is not None and (product is None or not exact_evidence(product, observation)
                                          or not exact_evidence(product, parent)):
            continue
        def claim_value(row, key):
            if key == 'variant' and product is not None:
                return row.get(key) or product['variant']
            if key == 'related_version':
                # Both rows have already passed the explicit related-version guard.
                return False
            if key == 'quantity':
                return quote_quantity(row)
            return row.get(key)
        if numeric_load(parent.get('load')) and not numeric_load(observation.get('load')):
            continue
        price = observation.get('field') == 'price' or 'offer' in (observation.get('kind'), parent.get('kind'))
        keys = context + (price_context if price else ('unit', 'market', 'currency'))
        # An explicit correction to an identified offer can retract misstated
        # quantity/terms/unit, even before replacement evidence is verified.
        identified_offer = (observation.get('kind') == parent.get('kind') == 'offer'
            and all(isinstance(claim_value(observation,k), str) and claim_value(observation,k).strip()
                    and claim_value(observation,k) == claim_value(parent,k) for k in ('variant','seller','offer_id'))
            and exact_evidence({'variant': claim_value(observation,'variant')}, observation)
            and exact_evidence({'variant': claim_value(parent,'variant')}, parent))
        if identified_offer:
            keys = context + ('market', 'condition', 'kind')
        if context_key(claim_value(observation,k) for k in keys) == context_key(claim_value(parent,k) for k in keys):
            old.add(predecessor)

    return [o for o in observations if o['id'] not in old]


def same_source_location(source, predecessor):
    """Only an exact retained location identifies the same source authority."""
    location = source.get('location')
    return (isinstance(location, str) and bool(location.strip()) and location == predecessor.get('location')
            and _identity_allows_exact(source) and _identity_allows_exact(predecessor))


def _decision_predecessors(rows):
    """Validate decision chains and return IDs that no longer grant authority."""
    _check_links(rows, 'predecessor', 'decision predecessor')
    decisions = {row['id']: row for row in rows}
    used = set()
    for row in rows:
        parent_id = row['predecessor']
        if row['status'] == 'revoked' and parent_id is None:
            raise ValueError('revocation requires a live predecessor')
        if parent_id is not None:
            parent = decisions[parent_id]
            if parent_id in used or parent['status'] != 'active':
                raise ValueError('predecessor is revoked or already superseded')
            used.add(parent_id)
            if row['status'] == 'revoked' and any(not _json_equal(row[k], parent[k]) for k in ('kind', 'product_ids', 'fields', 'rule')):
                raise ValueError('revocation must retain the exact decision scope')
    return used


def declared_origin_sources(packet):
    """Declared restriction plus explicit live buyer grants, before corrections."""
    allowed = packet.get('task', {}).get('restrictions', {}).get('origin_source_ids')
    if allowed is None: return None
    if not isinstance(allowed, list) or not all(isinstance(s, str) and s.strip() for s in allowed):
        raise ValueError('origin_source_ids restriction must list source IDs')
    rows = packet.get('decisions', [])
    errors = validate({'version': 1, 'decisions': rows})
    if errors:
        raise ValueError('; '.join(errors))
    used = _decision_predecessors(rows)
    result = set(allowed)
    retained = {s['id'] for s in packet.get('sources', [])}
    for row in rows:
        parent_id = row['predecessor']
        rule = row['rule']
        addition = isinstance(rule, dict) and 'add_origin_source_ids' in rule
        if addition or 'origin_source_ids' in row['fields']:
            ids = rule.get('add_origin_source_ids') if isinstance(rule, dict) else None
            if (row['kind'] != 'scope' or row['product_ids'] != []
                    or row['fields'] != ['origin_source_ids']
                    or not isinstance(rule, dict) or set(rule) != {'add_origin_source_ids'}
                    or not isinstance(ids, list) or not ids
                    or any(not isinstance(x, str) or not x.strip() or x not in retained for x in ids)
                    or row['status'] == 'active' and parent_id is not None):
                raise ValueError('source expansion requires an explicit initial scope grant of retained source IDs')
            if row['status'] == 'active' and row['id'] not in used:
                result.update(ids)
    return result


def allowed_origin_sources(packet):
    allowed = declared_origin_sources(packet)
    if allowed is None: return None
    sources = {s['id']: s for s in packet.get('sources', [])}
    retained = set(sources)
    allowed = set(allowed) & retained
    while True:
        expanded = allowed | {s['id'] for s in sources.values()
                              if isinstance(s.get('corrects'), str) and s['corrects'] in allowed
                              and same_source_location(s, sources[s['corrects']])}
        if expanded == allowed: return allowed
        allowed = expanded
