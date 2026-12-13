"""Offline review evidence projection and conservative comparable-pair math."""
import argparse
import datetime
import json
import math
import statistics
from exchange import _check_links


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _number(value):
    return type(value) in (int, float) and math.isfinite(value)


def _evidence(row):
    try:
        date = row.get('date')
        dated = isinstance(date, str) and datetime.date.fromisoformat(date).isoformat() == date
    except ValueError:
        dated = False
    return (row.get('status') == 'verified' and dated and
            all(_text(row.get(k)) for k in ('source_id', 'location', 'text')))


def records_from_packet(packet):
    """Project v1 review observations; source evidence cannot be overridden."""
    if packet.get('version') != 1:
        raise ValueError('version 1 required')
    sources = {}
    for source in packet.get('sources', []):
        if source['id'] in sources:
            raise ValueError('duplicate source id')
        sources[source['id']] = source
    products={p['id']:p for p in packet.get('products',[])}
    rows = []
    for observation in packet.get('observations', []):
        if observation.get('field') != 'review':
            continue
        row = dict(observation)
        product=products.get(row.get('product_id'),{})
        variant = product.get('variant')
        if (not product or not _text(variant) or variant.strip().lower() in ('unknown', 'unconfirmed')
                or product.get('related_version')
                or product.get('identity_confirmed') is False
                or product.get('exact_variant') is False or row.get('exact_variant') is False
                or product.get('identity') not in (None, 'confirmed')
                or (row.get('variant') is not None and row.get('variant') != variant)):
            row['identity_confirmed']=False
        # Keep the supplied variant untouched in provenance; only packet-backed
        # exact identity permits omitted and explicit variants to share context.
        row.pop('_exact_variant_context', None)
        if (row.get('identity_confirmed') is not False and row.get('identity') == 'confirmed'
                and row.get('subject') == row.get('product_id')
                and row.get('scope') == 'exact-version' and not row.get('related_version')):
            row['_exact_variant_context'] = variant
        value = observation.get('value')
        if isinstance(value, dict):
            for key in ('rating', 'count', 'scale', 'finding', 'polarity', 'excerpt', 'severity', 'kind'):
                if key in value:
                    row[key] = value[key]
        source = sources.get(row.get('source_id'), {})
        row['location'] = source.get('location')
        row['text'] = source.get('text')
        # Both observation and source must have a valid date; do not manufacture one.
        if not _evidence(dict(row, date=source.get('date'))):
            row['status'] = 'unchecked' if row.get('status') == 'verified' else row.get('status')
        row['source_date'] = source.get('date')
        rows.append(row)
    return rows


def _pair(row):
    if not _evidence(row): return None, 'unverified-or-missing-evidence'
    if row.get('related_version') or row.get('identity_confirmed') is False or row.get('exact_variant') is False: return None, 'related-or-unconfirmed-version'
    if row.get('identity') != 'confirmed' or row.get('subject') != row.get('product_id'):
        return None, 'exact-subject-unconfirmed'
    if row.get('scope') != 'exact-version': return None, 'related-or-unknown-version'
    scale = row.get('scale', {})
    if not isinstance(scale, dict): return None, 'unknown-scale'
    low, high, rating = scale.get('minimum'), scale.get('maximum'), row.get('rating')
    if not all(_number(v) for v in (low, high, rating)) or not 0 <= low < high or not low <= rating <= high or scale.get('rule') != 'proportional':
        return None, 'unknown-or-incompatible-scale'
    if type(row.get('count')) is not int or row['count'] <= 0 or row.get('pair_confirmed') is not True:
        return None, 'rating-count-pair-unconfirmed'
    if not _text(row.get('population_id')) or row.get('independence') != 'confirmed':
        return None, 'population-independence-unconfirmed'
    return 10 * rating / high, None


def summarize_reviews(records: list, population_ids: list) -> dict:
    """Return each declared product, preserving exclusions and raw evidence.

    Same population means overlapping/syndicated sample, regardless of URL.
    overlaps links population IDs; each connected component contributes once.
    Unknown cross-population independence makes the product pair unusable.
    """
    if len(set(population_ids)) != len(population_ids) or not all(_text(p) for p in population_ids):
        raise ValueError('unique product population IDs required')
    ids = [r.get('id') for r in records]
    if not all(_text(i) for i in ids) or len(set(ids)) != len(ids):
        raise ValueError('unique record IDs required')
    _check_links(records, 'corrects', 'review correction')
    by_id = {r['id']: r for r in records}
    superseded = set()
    for row in records:
        if row.get('corrects'):
            prior = by_id.get(row['corrects'])
            if prior is None or prior.get('product_id') != row.get('product_id'):
                raise ValueError('correction must identify retained same-product record')
            # An unchecked correction may withdraw its exact claim, but a
            # different or unconfirmed version cannot withdraw exact evidence.
            if (row.get('identity') == 'confirmed'
                    and row.get('subject') == prior.get('subject')
                    and row.get('scope') == prior.get('scope')
                    and row.get('identity_confirmed') is not False
                    and row.get('exact_variant') is not False
                    and not row.get('related_version')
                    and row.get('_exact_variant_context', row.get('variant'))
                    == prior.get('_exact_variant_context', prior.get('variant'))):
                superseded.add(row['corrects'])
    grouped = {}
    for row in records:
        grouped.setdefault(row.get('product_id'), []).append(row)
    result = {}
    for product in population_ids:
        output = dict(rating=None, count=None, adjusted=None, samples=[], exclusions=[],
                      positive=[], negative=[], related=[], provenance=[], reason='no-comparable-pair')
        result[product] = output
        candidates = []
        relevant = grouped.get(product, [])
        for row in relevant:
            output['provenance'].append(dict(row))
            if row['id'] in superseded:
                output['exclusions'].append({'id': row['id'], 'reason':'superseded'})
                continue
            if _evidence(row) and row.get('subject') == product:
                if (row.get('scope') == 'related-version' or row.get('related_version')
                        or row.get('identity_confirmed') is False or row.get('exact_variant') is False
                        or row.get('identity') != 'confirmed'):
                    output['related'].append(dict(row))
                elif row.get('scope') == 'exact-version' and row.get('polarity') in ('positive', 'negative') and _text(row.get('finding')):
                    output[row['polarity']].append(dict(row))
            normalized, reason = _pair(row)
            if reason:
                output['exclusions'].append({'id':row['id'], 'reason':reason})
            else:
                candidates.append((row, normalized))
        # Refuse the whole numerical merge when a second plausible sample has
        # unknown independence. Qualitative evidence remains available.
        uncertain = [r for r in relevant if r['id'] not in superseded and _evidence(r)
                     and r.get('scope') == 'exact-version' and r.get('identity') == 'confirmed'
                     and r.get('subject') == product and not r.get('related_version')
                     and r.get('identity_confirmed') is not False and r.get('exact_variant') is not False and _number(r.get('rating'))
                     and type(r.get('count')) is int and r['count'] > 0
                     and r.get('independence') != 'confirmed']
        if candidates and uncertain:
            output['exclusions'].extend({'id':r['id'],'reason':'cross-population-independence-unconfirmed'} for r,v in candidates)
            candidates = []
        parent = {}
        def root(key):
            parent.setdefault(key,key)
            if parent[key] != key: parent[key] = root(parent[key])
            return parent[key]
        # Confirmed overlap evidence does not require a usable numeric pair.
        for row in relevant:
            if (row['id'] in superseded or not _evidence(row)
                    or row.get('scope') != 'exact-version' or row.get('identity') != 'confirmed'
                    or row.get('subject') != product or row.get('related_version')
                    or row.get('identity_confirmed') is False or row.get('exact_variant') is False
                    or not _text(row.get('population_id'))):
                continue
            key = row['population_id']; root(key)
            overlaps = row.get('overlaps', [])
            if not isinstance(overlaps,list) or not all(_text(i) for i in overlaps):
                raise ValueError('overlaps must list population IDs')
            for other in overlaps: parent[root(other)] = root(key)
        groups = {}
        for row,value in candidates:
            groups.setdefault(root(row['population_id']), []).append((row,value))
        selected = []
        for group in groups.values():
            maximum = max(r['count'] for r,v in group)
            best = [(r,v) for r,v in group if r['count'] == maximum]
            if len({v for r,v in best}) != 1:
                output['exclusions'].extend({'id':r['id'],'reason':'overlapping-pair-conflict'} for r,v in group)
                continue
            chosen = min(best,key=lambda pair:pair[0]['id'])
            selected.append(chosen)
            output['exclusions'].extend({'id':r['id'],'reason':'overlapping-or-syndicated-sample'} for r,v in group if r is not chosen[0])
        if selected:
            output['count'] = sum(r['count'] for r,v in selected)
            output['rating'] = math.fsum(v * (r['count']/output['count']) for r,v in selected)
            output['samples'] = [dict(r, normalized=v) for r,v in selected]
    usable = [v for v in result.values() if v['rating'] is not None]
    if usable:
        mean = math.fsum(v['rating']/len(usable) for v in usable)
        median = statistics.median(v['count'] for v in usable)
        for value in usable:
            n = value['count']
            value['adjusted'] = (n/(n+median))*value['rating'] + (median/(n+median))*mean
            value['reason'] = 'single-product-no-comparative-support' if len(usable)==1 else None
    for value in result.values():
        value['baseline'] = dict(usable_products=len(usable),
                                 mean=mean if usable else None, median_count=median if usable else None)
    return result


def display_rows(summary, visible_ids=None):
    """Two sortable columns; filtering never recalculates the population."""
    return [dict(product_id=p, rating_count='—' if s['rating'] is None else f"{s['rating']:.2f}/10 ({s['count']})",
                 rating_sort=s['rating'], count_sort=s['count'], adjusted=s['adjusted'], adjusted_sort=s['adjusted'])
            for p,s in summary.items() if visible_ids is None or p in visible_ids]


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('packet')
    parser.add_argument('--population', nargs='+', required=True)
    args = parser.parse_args()
    with open(args.packet, encoding='utf-8') as handle:
        packet = json.load(handle)
    print(json.dumps(summarize_reviews(records_from_packet(packet), args.population), ensure_ascii=False, indent=2, allow_nan=False))
