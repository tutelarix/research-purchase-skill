"""Portable, self-contained view; display state never mutates the v1 packet."""
import argparse
import html
import json
import math
from decimal import Decimal
from pathlib import Path
from exchange import UNITS as _UNITS, quote_quantity, context_key, current_observations, exact_evidence
from urllib.parse import urlsplit
from reviews import records_from_packet, summarize_reviews


def safe_url(value):
    try:
        parsed = urlsplit(value)
        return value if parsed.scheme in ('https', 'http') and parsed.hostname and not parsed.username and not parsed.password else None
    except (ValueError, TypeError):
        return None


def _applicable(observation, requirement):
    if any(key in requirement and requirement[key] != observation.get(key)
           for key in ('variant', 'conditions', 'load_unit')):
        return False
    if requirement.get('load_required') or 'load' in requirement:
        load = requirement.get('load')
        if (type(load) not in (int, float) or not math.isfinite(load)
                or type(observation.get('load')) not in (int, float)
                or observation['load'] != load):
            return False
    return True


def compatible_units(unit, target):
    return unit == target or (unit in _UNITS and target in _UNITS and _UNITS[unit][0] == _UNITS[target][0])


def convert_unit(value, unit, target):
    """Convert a finite numeric measurement within one known unit family."""
    if type(value) not in (int, float) or not math.isfinite(value):
        return None
    if unit == target:
        return value
    if not compatible_units(unit, target):
        return None
    result = float(Decimal(str(value)) * _UNITS[unit][1] / _UNITS[target][1])
    if not math.isfinite(result):
        return None
    return int(result) if result.is_integer() else result


def _offer_gap(reason):
    return 'Ціна за запитом' if reason == 'price-on-request' else 'Немає підтвердженої пропозиції'


def _project_cell(rows, field, pid, config):
    """One result for both views. Reference original observations instead of copying text."""
    key = field['key']
    req = field.get('requirement', {})
    target = (config.get('row_units', {}).get(pid, {}).get(key) or field.get('unit')
              or req.get('unit') or ('g' if key == 'mass_g' else None))
    if 'selected_observation_ids' in config:
        chosen = config['selected_observation_ids'].get(pid, {}).get(key, [])
        rows = [o for o in rows if o['id'] in chosen]
    if key in config.get('conflicting_fields', {}).get(pid, []) or any(o['status']=='conflicting' for o in rows):
        return ['conflicting']
    verified = []
    for o in rows:
        if o.get('status') != 'verified' or o.get('value') is None:
            continue
        quantitative = (target in _UNITS or o.get('unit') in _UNITS or
                        'minimum' in req or 'maximum' in req or key == 'price' or o.get('kind') == 'offer')
        if quantitative and type(o['value']) not in (int, float):
            continue
        verified.append(o)
    if not target:
        units = {o.get('unit') or o.get('currency') or '' for o in verified}
        if len(units) > 1 and units.issubset(_UNITS):
            target = min(units, key=lambda u: (_UNITS[u][1], u))
    result = signature = None
    for o in verified:
        value = o['value']
        unit = o.get('unit') or o.get('currency') or ''
        cell = ['resolved', o['id'], unit]
        if target and target != unit:
            value = convert_unit(value, unit, target)
            if value is None:
                return ['conflicting']
            unit = target
            cell = ['resolved', o['id'], unit, value]
        context = context_key([value, unit, quote_quantity(o)] + [o.get(k) for k in (
            'conditions', 'load', 'load_unit', 'terms', 'condition', 'market', 'rule', 'seller', 'offer_id')])
        if signature is not None and context != signature:
            return ['conflicting']
        signature = context
        result = result or cell
    if result:
        return result
    offer_reason = config.get('offer_gaps', {}).get(pid, {}).get(key)
    if offer_reason:
        return ['unknown', _offer_gap(offer_reason)]
    reason = next((o['reason'] for o in rows if o.get('reason')), None)
    return ['unknown', reason]


def render_view(packet: dict, question: str, display_config=None) -> str:
    if packet.get('version') != 1: raise ValueError('version must be 1')
    assets = Path(__file__).parent / 'assets'
    payload = json.dumps(packet, ensure_ascii=False, allow_nan=False).replace('<', '\\u003c').replace('>', '\\u003e').replace('&', '\\u0026')
    config = display_config if display_config is not None else packet.get('task', {}).get('view', {})
    fields = config.get('fields')
    fields = [(f if isinstance(f, dict) else {'key': f, 'label': f}) for f in fields] if fields is not None else [{'key': f, 'label': f} for f in dict.fromkeys(o['field'] for o in packet.get('observations', []) if 'field' in o)]
    # Projection metadata and values are derived here, never trusted from view controls.
    config = dict(config)
    config.pop('review_summary', None)
    fields = [dict(f, **{'review_projection': None}) for f in fields]
    review_field = next((f for f in fields if f['key'] == 'review'), None)
    review_summary = {}
    if review_field is not None:
        records = records_from_packet(packet)
        for record in records:
            if not _applicable(record, review_field.get('requirement', {})):
                record['status'] = 'unchecked'
            selected = config.get('selected_observation_ids', {}).get(record.get('product_id'), {})
            if 'review' in selected and record['id'] not in selected['review']:
                record['status'] = 'unchecked'
        review_summary = summarize_reviews(records, [p['id'] for p in packet.get('products', [])])
        used = {f['key'] for f in fields} | {o.get('field') for o in packet.get('observations', [])}
        replacements = []
        for projection, label in [('rating', 'Оцінка (кількість)'), ('adjusted', 'Скоригований бал')]:
            key = 'review_' + projection
            while key in used:
                key += '_'
            used.add(key)
            replacements.append(dict(key=key, label=label, review_projection=projection,
                                     **{k: review_field[k] for k in ('priority', 'critical') if k in review_field}))
        fields = [replacement for f in fields for replacement in (replacements if f['key'] == 'review' else [f])]
        config['review_summary'] = [[pid, {**{k: summary[k] for k in ('rating', 'count', 'adjusted', 'reason')},
                                          **{k: [r['id'] for r in summary[k]] for k in ('positive', 'negative', 'related')},
                                          'exclusions': summary['exclusions']}]
                                    for pid, summary in review_summary.items()]
    config['fields'] = fields
    # Use the same evidence for the interactive view and its static fallback.
    indexed = {}
    requirements = {f['key']: f.get('requirement', {}) for f in fields}
    products = {p['id']: p for p in packet.get('products', [])}
    observations = packet.get('observations', [])
    inactive = {o['id'] for o in observations}
    for o in current_observations(observations, products.values()):
        pid, key = o.get('product_id'), o.get('field')
        if exact_evidence(products.get(pid, {}), o) and _applicable(o, requirements.get(key, {})):
            inactive.discard(o['id'])
            indexed.setdefault((pid, key), []).append(o)
    config = dict(config, inactive_observation_ids=sorted(inactive))
    field_map = {field['key']: field for field in fields}
    by_id = {o['id']: o for o in observations}
    keys = set(indexed)
    for pid, names in config.get('conflicting_fields', {}).items():
        keys.update((pid, name) for name in names)
    cells_by_key = {(pid, key): _project_cell(indexed.get((pid, key), []),
                    field_map.get(key, {'key': key}), pid, config) for pid, key in sorted(keys)}
    # Price selections narrow eligible evidence; they never override buyer boundaries.
    from prices import select_prices, supplied_price_rows
    offer_products = {}
    for observation in observations:
        if observation.get('kind') == 'offer':
            offer_products.setdefault(observation['field'], set()).add(observation.get('product_id'))
    offer_fields = set(offer_products)
    supplied = supplied_price_rows(packet, [o for rows in indexed.values() for o in rows
        if o.get('field') == 'price' or o.get('field') in offer_fields])
    supplied_ids = {o['id'] for o in supplied}
    for field in fields:
        key = field['key']
        if key != 'price' and key not in offer_fields:
            continue
        requirement = {k: v for k, v in field.get('requirement', {}).items()
                       if k not in ('minimum', 'maximum')}
        choices = config.get('selected_observation_ids')
        selected = select_prices(packet, requirements=requirement, price_field=key,
            selected_observation_ids=None if choices is None else
                {pid: names.get(key, []) for pid, names in choices.items()})
        for pid, result in selected.items():
            rows = indexed.get((pid, key), [])
            if pid not in offer_products.get(key, set()):
                cells_by_key[pid, key] = _project_cell([o for o in rows if o['id'] in supplied_ids], field, pid, config)
            elif result['conflicting']:
                cells_by_key[pid, key] = ['conflicting']
            elif result['selected_observation_ids']:
                selected_ids = result['selected_observation_ids']
                if not packet.get('task', {}).get('offer_scope'):
                    selected_ids = selected_ids + [o['id'] for o in result['alternatives']]
                cells_by_key[pid, key] = _project_cell(
                    [by_id[oid] for oid in selected_ids], field, pid, config)
            else:
                if (key in config.get('conflicting_fields', {}).get(pid, [])
                        or key in config.get('offer_gaps', {}).get(pid, {})):
                    cells_by_key[pid, key] = _project_cell([], field, pid, config)
                else:
                    cells_by_key[pid, key] = ['unknown', _offer_gap(result['reason'])]
    config['display_cells'] = [[pid, key, *cell] for (pid, key), cell in cells_by_key.items()]
    display_payload = json.dumps(config, ensure_ascii=False, allow_nan=False).replace('<', '\\u003c')
    rows = []
    for product in packet.get('products', []):
        cells = []
        for field in fields:
            cell = cells_by_key.get((product['id'], field['key']), ['unknown', None])
            summary = review_summary.get(product['id'], {})
            projection = field.get('review_projection')
            if projection:
                value = summary.get(projection)
                text = 'Немає даних' if value is None else (f"{value:.2f}/10 ({summary['count']})" if projection == 'rating' else f'{value:.2f}')
            elif cell[0] == 'resolved':
                value = cell[3] if len(cell) > 3 else by_id[cell[1]]['value']
                value = json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value
                text = f'{value} {cell[2]} [підтверджено]'
            elif cell[0] == 'conflicting':
                text = 'Суперечливі дані'
            else:
                text = str(cell[1] or config.get('labels',{}).get('unknown') or 'Немає даних')
            cells.append('<td>' + html.escape(text) + '</td>')
        name = html.escape(str(product.get('name',product['id'])) + ' · ' + str(product.get('variant','unknown')))
        url = safe_url(product.get('url'))
        if url: name = '<a rel="noopener noreferrer" href="' + html.escape(url, quote=True) + '">' + name + '</a>'
        name += '<small>' + html.escape(product['id']) + '</small>'
        warnings = []
        for cut in config.get('exclusions', []):
            if cut['id'] == product['id']:
                warnings.append('Виключено рішенням ' + cut['decision_id'] if cut.get('decision_id')
                                else 'Поза дозволеними джерелами')
        for pending in config.get('comparison_pending', {}).get(product['id'], []):
            warnings.append({'origin':'Походження кандидата потребує перевірки',
                             'possible_duplicate':'Можливий повтор. Звірте модель і версію перед порівнянням.',
                             'budget_currency':'Інша валюта, поза бюджетним порівнянням'}.get(
                                 pending, 'Незіставні одиниці або умови вимірів'))
        summary = review_summary.get(product['id'], {})
        for row in summary.get('negative', []):
            warnings.append('Негативний сигнал: ' + row['finding'])
        if summary.get('related'):
            warnings.append('Є відгуки про споріднену або непідтверджену версію; їх не включено до оцінки.')
        if summary.get('reason') == 'single-product-no-comparative-support':
            warnings.append('Лише одна модель має зіставну оцінку; скоригований бал не має порівняльної підтримки.')
        elif summary.get('reason'):
            warnings.append('Немає підтвердженої зіставної пари оцінка–кількість.')
        if summary.get('exclusions'):
            warnings.append('Частину відгуків не включено до розрахунку: ' + ', '.join(
                row['id'] + ' (' + row['reason'] + ')' for row in summary['exclusions']))
        if summary.get('provenance'):
            evidence = []
            for row in summary['provenance']:
                text = ' · '.join(str(row[k]) for k in ('id', 'date', 'finding', 'excerpt', 'text') if row.get(k))
                location = safe_url(row.get('location'))
                link = (' <a rel="noopener noreferrer" href="' + html.escape(location, quote=True) + '">Джерело</a>') if location else ''
                evidence.append('<p>' + html.escape(text) + link + '</p>')
            name += '<details><summary>Відгуки та джерела</summary>' + ''.join(evidence) + '</details>'
        for warning in dict.fromkeys(warnings):
            name += '<p class="warning">' + html.escape(warning) + '</p>'
        rows.append('<tr><th scope="row">' + name + '</th>' + ''.join(cells) + '</tr>')
    return ('<!doctype html><html lang="uk"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>' + html.escape(question) + '</title><style>' + assets.joinpath('table.css').read_text() + '</style><body><main><h1>' + html.escape(question) + '</h1>'
            '<div id="app"></div><div id="fallback"><p>Немає даних — невідоме значення, не нуль. Повний пакет доступний у файлі.</p><div class="scroll"><table><thead><tr><th>Модель · версія</th>' + ''.join('<th>' + html.escape(f.get('label', f['key'])) + '</th>' for f in fields) + '</tr></thead><tbody>' + ''.join(rows) + '</tbody></table></div></div>'
            '<script id="display-config" type="application/json">' + display_payload + '</script><script id="packet" type="application/json">' + payload + '</script><script>' + assets.joinpath('table.js').read_text() + '</script></main></body></html>')

if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('packet',type=Path); parser.add_argument('output',type=Path); parser.add_argument('--question',default='Порівняння моделей')
    args=parser.parse_args(); args.output.write_text(render_view(json.loads(args.packet.read_text()),args.question))
