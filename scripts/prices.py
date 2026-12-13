"""Select comparable supplied offers; no network access or currency conversion."""
import argparse
import json
import math
import ipaddress
import re
from pathlib import Path
from urllib.parse import urlparse, parse_qsl
from exchange import quote_quantity, context_key, numeric_load, exact_evidence, current_observations


def _direct_offer_url(location):
    """Reject malformed/catalogue roots without fetching supplied evidence."""
    if not isinstance(location, str) or any(c.isspace() for c in location):
        return False
    try:
        parsed = urlparse(location)
        host = parsed.hostname
        parsed.port  # Validate a supplied port, including malformed text/ranges.
        if parsed.scheme not in ('http', 'https') or not host or parsed.username or parsed.password:
            return False
        try:
            ipaddress.ip_address(host)
        except ValueError:
            ascii_host = host.encode('idna').decode('ascii').rstrip('.')
            labels = ascii_host.split('.')
            if len(labels) < 2 or len(ascii_host) > 253 or any(
                not re.fullmatch(r'[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?', label)
                for label in labels
            ):
                return False
        return bool(parsed.path.strip('/')) or any(
            key.strip() and value.strip() for key, value in parse_qsl(parsed.query)
        )
    except (ValueError, UnicodeError):
        return False


def quote_key(row, *, variant=None):
    """Same dated quote; JSON numeric spellings agree, booleans stay distinct."""
    quantity=quote_quantity(row)
    return context_key([row.get('offer_id'),row.get('seller'),row.get('date'),row.get('variant') or variant,
                row.get('market'),row.get('currency',row.get('unit')),row.get('condition'),
                row.get('terms'),row.get('conditions'),quantity,row.get('load'),row.get('load_unit')])


def contradictory_quantity(row):
    terms=row.get('terms','')
    if not isinstance(terms,str):return True
    terms=' '.join(terms.casefold().split())
    counts=re.findall(r'\b(?:pack of\s+)?(\d+(?:\.\d+)?)\s+units?\b|\bpack of\s+(\d+(?:\.\d+)?)\b',terms)
    explicit=[float(a or b) for a,b in counts]
    if re.search(r'\b(?:single|one) unit\b',terms):explicit.append(1)
    return any(count!=quote_quantity(row) for count in explicit)


def effective_offer_scope(task, scope=None):
    """Intersect explicit saved authorization with caller filters; never infer prose."""
    def normalize(value):
        value = {} if value is None else value
        if not isinstance(value, dict):
            raise ValueError('unsupported offer scope filter')
        value = dict(value)
        if 'unit' in value:
            if 'currency' in value and value['unit'] != value['currency']:
                raise ValueError('contradictory unit and currency')
            value['currency'] = value.pop('unit')
        supported = {'quantity', 'market', 'currency', 'condition', 'availability',
                     'seller', 'date', 'terms', 'offer_id', 'source_id', 'variant'}
        if set(value) - supported:
            raise ValueError('unsupported offer scope filter')
        for key, item in value.items():
            if key == 'quantity':
                if not numeric_load(item) or item <= 0:
                    raise ValueError('scope quantity must be a finite positive number')
            elif not isinstance(item, str) or not item.strip():
                raise ValueError('offer scope requires nonblank ' + key)
        return value
    if not isinstance(task, dict):
        raise ValueError('task must be an object')
    if 'offer_scope' in task and not isinstance(task['offer_scope'], dict):
        raise ValueError('task.offer_scope must be an object')
    saved = normalize(task.get('offer_scope', {}))
    caller = normalize(scope)
    if any(key in saved and saved[key] != value for key, value in caller.items()):
        raise ValueError('caller offer scope conflicts with task.offer_scope')
    return dict(saved, **caller)


def select_prices(packet: dict, scope=None, *, requirements=None, price_field='price', selected_observation_ids=None) -> dict:
    if not isinstance(packet, dict) or packet.get('version') != 1:
        raise ValueError('version 1 packet required')
    scope = effective_offer_scope(packet.get('task', {}), scope)
    requirements = {} if requirements is None else requirements
    if not isinstance(requirements, dict):raise ValueError('price requirements must be an object')
    requirements=dict(requirements)
    if 'unit' in requirements:
        if 'currency' in requirements and requirements['unit']!=requirements['currency']:raise ValueError('contradictory unit and currency')
        requirements['currency']=requirements.pop('unit')
    task = packet.get('task', {})
    restrictions = task.get('restrictions', {})
    if not isinstance(restrictions, dict):
        raise ValueError('task.restrictions must be an object; see SKILL.md')
    for key in ('availability', 'sellers', 'allowed_sites'):
        if key in restrictions and (not isinstance(restrictions[key], list) or any(not isinstance(v, str) or not v.strip() for v in restrictions[key])):
            raise ValueError('restriction ' + key + ' must be a list of nonblank strings')
    quantity=restrictions.get('quantity',1)
    if type(quantity) not in (int,float) or not math.isfinite(quantity) or quantity<=0:
        raise ValueError('quantity must be a finite positive number')
    default_terms='single unit; no membership'
    def matches(row):
        def value(key):return quote_quantity(row) if key=='quantity' else row.get(key)
        if 'availability' in restrictions and row.get('availability') not in restrictions['availability']:return 'availability-requirement'
        if 'sellers' in restrictions and row.get('seller') not in restrictions['sellers']:return 'seller-restriction'
        if 'allowed_sites' in restrictions and urlparse(sources.get(row.get('source_id'),{}).get('location','')).hostname not in restrictions['allowed_sites']:return 'source-restriction'
        if any(value(k)!=v for k,v in scope.items()):return 'offer-scope-mismatch'
        if requirements.get('load_required') or 'load' in requirements:
            if not numeric_load(requirements.get('load')):return 'buyer-load-required'
            if not numeric_load(row.get('load')):return 'price-requirement-mismatch'
        if any(value(k)!=v for k,v in requirements.items() if k!='load_required'):return 'price-requirement-mismatch'
        return None
    sources = {s['id']: s for s in packet.get('sources', [])}
    if len(sources) != len(packet.get('sources', [])):
        raise ValueError('duplicate source id')
    observations = packet.get('observations', [])
    if len({o['id'] for o in observations}) != len(observations):
        raise ValueError('duplicate observation id')
    index={o['id']:o for o in observations}
    current_ids={o['id'] for o in current_observations(observations, packet.get('products', []))}
    superseded={o['id'] for o in observations if o['id'] not in current_ids}
    by_product = {}
    for observation in observations:
        if observation.get('field') == price_field:
            by_product.setdefault(observation.get('product_id'), []).append(observation)
    result = {}
    for product in packet.get('products', []):
        offers, rejected, provenance, inquiries = [], [], [], []
        # A single offer may have several snapshots. Conflicting current
        # evidence for the same seller, terms and date blocks that snapshot.
        disputed = set()
        for row in by_product.get(product['id'], []):
            if (row['id'] not in superseded and row.get('status') == 'conflicting'
                    and row.get('current') is not False and exact_evidence(product, row)):
                disputed.add(quote_key(row,variant=product['variant']))
            source = sources.get(row.get('source_id'), {})
            detail = {k: row.get(k) for k in ('id', 'offer_id', 'value', 'currency', 'seller', 'condition', 'variant', 'market', 'availability', 'date', 'terms', 'source_id', 'status', 'conditions', 'load', 'load_unit', 'quantity')}
            detail.update(location=source.get('location'), source_text=source.get('text'), source_date=source.get('date'))
            provenance.append(detail)
            reason = None
            if row['id'] in superseded:
                reason = 'superseded'
            elif row.get('status') != 'verified':
                reason = 'unverified-or-conflicting'
            elif not all(isinstance(source.get(k), str) and source[k].strip() for k in ('location', 'text', 'date')) or not isinstance(row.get('date'), str) or not row['date'].strip():
                reason = 'missing-source'
            elif not _direct_offer_url(source['location']):
                reason = 'not-direct-web-offer'
            elif row.get('current') is not True:
                reason = 'not-current'
            elif not exact_evidence(product,row) or row.get('identity') != 'confirmed' or not isinstance(product.get('variant'), str) or not product['variant'].strip() or product['variant'].strip() == 'unknown' or row.get('variant') != product['variant']:
                reason = 'identity-mismatch-or-unconfirmed'
            elif row.get('kind') != 'offer' or not isinstance(row.get('offer_id'), str) or not row['offer_id'].strip() or not isinstance(row.get('seller'), str) or not row['seller'].strip():
                reason = 'not-direct-offer'
            elif not task.get('market') or row.get('market') != task['market']:
                reason = 'market-mismatch-or-missing'
            elif (not restrictions.get('currency') or row.get('currency') != restrictions['currency']
                  or row.get('unit', row['currency']) != row['currency']):
                reason = 'incomparable-currency'
            elif row.get('condition') != restrictions.get('condition', 'new'):
                reason = 'incomparable-condition'
            elif (type(quote_quantity(row)) not in (int,float) or not math.isfinite(quote_quantity(row))
                  or quote_quantity(row)<=0 or quote_quantity(row)!=quantity):
                reason = 'incomparable-quantity'
            elif contradictory_quantity(row):
                reason = 'contradictory-quantity-terms'
            elif row.get('terms') != restrictions.get('terms', default_terms):
                reason = 'incomparable-terms'
            elif restrictions.get('date') is not None and row.get('date') != restrictions['date']:
                reason = 'date-restriction'
            elif row.get('value') != 'price-on-request' and (type(row.get('value')) not in (int, float) or not math.isfinite(row['value']) or row['value'] < 0):
                reason = 'invalid-price'
            if reason:
                rejected.append(dict(detail, reason=reason))
            else:
                offers.append(detail)
        amounts = {}
        for offer in offers:
            if offer['value']=='price-on-request':continue
            key = quote_key(offer)
            if amounts.setdefault(key, offer['value']) != offer['value']:
                disputed.add(key)
        if disputed:
            rejected.extend(dict(o, reason='offer-price-conflict') for o in offers if quote_key(o) in disputed)
            offers = [o for o in offers if quote_key(o) not in disputed]
        selected=[]
        for offer in offers:
            row=index[offer['id']]
            if selected_observation_ids is not None and row['id'] not in selected_observation_ids.get(row['product_id'], []):
                continue
            reason=matches(row)
            if reason:rejected.append(dict(offer,reason=reason))
            elif offer['value']=='price-on-request':
                inquiries.append(offer)
                rejected.append(dict(offer,reason='price-on-request'))
            else:selected.append(offer)
        corroborations={}
        proposals={}
        for offer in selected:
            key=quote_key(offer)
            proposals.setdefault(key,offer)
            corroborations.setdefault(key,[]).append(offer['id'])
        offers=list(proposals.values())
        offers.sort(key=lambda o: (o['value'], o['offer_id']))
        chosen = offers[0] if offers else None
        result[product['id']] = {
            'selected_observation_id': chosen['id'] if chosen else None,
            'conflicting': not chosen and any(
                o['reason']=='offer-price-conflict' and matches(index[o['id']]) is None
                for o in rejected),
            'selected_observation_ids': corroborations[quote_key(chosen)] if chosen else [],
            'selected_offer_id': chosen['offer_id'] if chosen else None,
            'amount': chosen['value'] if chosen else None,
            'currency': chosen['currency'] if chosen else None,
            'reason': 'qualifying-minimum' if chosen else 'price-on-request' if inquiries else 'no-qualifying-offer',
            'spread': offers[-1]['value'] - offers[0]['value'] if len(offers) > 1 else None,
            'alternatives': offers[1:], 'rejected': rejected, 'provenance': provenance,
            'availability_checked': bool(chosen and chosen['availability'] in ('in-stock', 'out-of-stock', 'preorder', 'inquiry')),
        }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('packet', type=Path)
    parser.add_argument('--product', help='Return only this supplied product ID')
    args = parser.parse_args()
    packet = json.loads(args.packet.read_text(encoding='utf-8'))
    if args.product:
        packet['products'] = [p for p in packet.get('products', []) if p['id'] == args.product]
        if not packet['products']:
            parser.error('unknown product ID')
    print(json.dumps(select_prices(packet), ensure_ascii=False, indent=2, allow_nan=False))

def supplied_price_rows(packet, rows):
    """Apply saved buyer boundaries to supplied measurements, without inventing offers."""
    task = packet.get('task', {})
    scope = effective_offer_scope(task)
    restrictions = task.get('restrictions', {})
    price_keys = {'currency', 'condition', 'date', 'terms', 'quantity', 'sellers', 'availability', 'allowed_sites'}
    if not task.get('market') and not scope and not price_keys.intersection(restrictions):
        return list(rows)
    sources = ({s['id']: s for s in packet.get('sources', [])}
               if 'allowed_sites' in restrictions else {})
    result = []
    for row in rows:
        currency = row.get('currency', row.get('unit'))
        attrs = dict(row, currency=currency, quantity=quote_quantity(row))
        if row.get('current') is False or row.get('unit', currency) != currency:
            continue
        if task.get('market') and row.get('market') != task['market']:
            continue
        if any(attrs.get(k) != v for k, v in scope.items()):
            continue
        if any(attrs.get(k) != restrictions[k] for k in ('currency', 'condition', 'date', 'terms') if k in restrictions):
            continue
        if not numeric_load(attrs['quantity']) or attrs['quantity'] != restrictions.get('quantity', 1) or contradictory_quantity(row):
            continue
        if any(key in restrictions and row.get(attr) not in restrictions[key]
               for key, attr in (('sellers', 'seller'), ('availability', 'availability'))):
            continue
        if 'allowed_sites' in restrictions:
            try:
                site = urlparse(sources.get(row.get('source_id'), {}).get('location', '')).hostname
            except ValueError:
                continue
            if site not in restrictions['allowed_sites']:
                continue
        if row.get('status') == 'conflicting':
            result.append(row)
            continue
        if not row.get('source_id') or not row.get('date'):
            continue
        if type(row.get('value')) not in (int, float) or not math.isfinite(row['value']) or row['value'] < 0:
            continue
        result.append(row)
    return result


if __name__ == '__main__':
    main()
