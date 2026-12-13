"""Read-only comparison and explicit decision recording for v1 packets."""
import argparse
import copy
import hashlib
import html
import json
import math
from pathlib import Path
from urllib.parse import urlsplit
from exchange import possible_duplicates, quote_quantity, context_key, numeric_load, merge, exact_evidence, allowed_origin_sources, current_observations, as_packet, read_table_choice
from view import render_view, compatible_units, convert_unit
from prices import effective_offer_scope, select_prices, quote_key, contradictory_quantity


def _state(packet):
    patch=as_packet(packet)
    patch['transfer_id']='compare-input'; patch['base_revision']=0
    return merge({},patch)


def apply_choice(packet: dict, decision: dict) -> dict:
    """Record an explicitly buyer-authorized scoped decision, never a chart click."""
    if 'table_scope' in decision or decision.get('rule') in ('table-selection', 'table-removal'):
        decision = read_table_choice(packet, {'version': 1, 'decisions': [decision]})
    state=_state(packet)
    digest=hashlib.sha256(json.dumps(decision,sort_keys=True,allow_nan=False).encode()).hexdigest()
    state=merge(state,dict(version=1,transfer_id='choice-'+digest,base_revision=state['revision'],decisions=[copy.deepcopy(decision)]))
    return {k:copy.deepcopy(state[k]) for k in ('version','task','products','sources','observations','attempts','decisions') if k in state}


def _context(observation, is_price):
    context = [observation.get('unit'), observation.get('conditions'),
               observation.get('load'), observation.get('load_unit')]
    if is_price:
        context[0] = observation.get('currency', observation.get('unit'))
        context.extend([observation.get('market'), observation.get('condition'),
                        observation.get('terms'), quote_quantity(observation)])
    return context_key(context)


def _allowed_price(state, row, restrictions, *, narrow=True):
    # Supplied price measurements still respect buyer boundaries even when
    # they are not complete current retail offers.
    market = state.get('task', {}).get('market')
    if market and row.get('market') != market:
        return False
    if row.get('current') is False:
        return False
    for key in ('condition', 'date', 'terms'):
        if key in restrictions and row.get(key) != restrictions[key]:
            return False
    if not narrow:return True
    for key, attr in (('sellers','seller'), ('availability','availability'), ('allowed_sites','site')):
        if key not in restrictions:
            continue
        if not isinstance(restrictions[key],list):
            raise ValueError('restriction ' + key + ' must be a list')
        value = row.get(attr)
        if attr == 'site':
            try:
                value = urlsplit(state['_sources'].get(row.get('source_id'), '')).hostname
            except ValueError:
                return False
        if not value or value not in restrictions[key]:
            return False
    return True


def _resolve(state,product,field,scenario):
    """Return a comparable value, selected evidence IDs and any unresolved conflict."""
    missing = (None, [], False)
    conflict = (None, [], True)
    rows=state['_groups'].get((product['id'],field),[])
    if not exact_evidence(product, {}): return missing
    requirement=dict(scenario.get('requirements',{}).get(field,{}))
    needs_load=bool(requirement.get('load_required')) or 'load' in requirement
    if needs_load and not numeric_load(requirement.get('load')):return missing
    if field==scenario.get('price_field','price') and product['id'] in state['_offers']:
        selected=state['_offers'][product['id']]
        if not scenario.get('offer_scope') and selected['alternatives']: return missing
        if selected['amount'] is None:return conflict if selected['conflicting'] else missing
        return selected['amount'],selected['selected_observation_ids'],False
    is_price=field==scenario.get('price_field','price')
    if field == 'mass_g' and not is_price:
        if requirement.get('unit', 'g') != 'g':
            return missing
        requirement['unit'] = 'g'
    target = None if is_price else requirement.get('unit')
    if is_price:
        restrictions=state.get('task',{}).get('restrictions',{})
        quantity=restrictions.get('quantity',1)
        if type(quantity) not in (int,float) or not math.isfinite(quantity) or quantity<=0:
            raise ValueError('quantity must be a finite positive number')
        scope=scenario.get('offer_scope') or {}
        if 'currency' in scope and 'unit' in scope and scope['currency']!=scope['unit']:
            raise ValueError('contradictory unit and currency')
    disputed=set()
    if is_price:
        amounts={}
        for o in rows:
            if not exact_evidence(product,o) or not _allowed_price(state,o,restrictions,narrow=False):continue
            if not o.get('source_id') or not o.get('date'):continue
            currency=o.get('currency',o.get('unit'))
            if not currency or o.get('unit',currency)!=currency or restrictions.get('currency',currency)!=currency:continue
            if type(quote_quantity(o)) not in (int,float) or quote_quantity(o)!=quantity or contradictory_quantity(o):continue
            key=quote_key(o,variant=product['variant'])
            if o['status']=='conflicting':disputed.add(key)
            elif o['status']=='verified' and type(o.get('value')) in (int,float) and math.isfinite(o['value']) and o['value']>=0:
                if amounts.setdefault(key,o['value'])!=o['value']:disputed.add(key)
    matched_dispute=False
    values=[]
    for o in rows:
        if not exact_evidence(product,o): continue
        if needs_load and not numeric_load(o.get('load')):continue
        attrs=o
        if is_price:
            if not _allowed_price(state,o,restrictions):continue
            currency=o.get('currency',o.get('unit'))
            if not currency or o.get('unit',currency)!=currency:continue
            if restrictions.get('currency',currency)!=currency:continue
            if type(quote_quantity(o)) not in (int,float) or quote_quantity(o)!=quantity or contradictory_quantity(o):continue
            attrs=dict(o,unit=currency,currency=currency,quantity=quantity)
            if any(attrs.get(k)!=v for k,v in scope.items()):continue
        if target and o.get('unit') != target:
            if not compatible_units(o.get('unit'), target):
                continue
            attrs = dict(o, value=convert_unit(o.get('value'), o.get('unit'), target), unit=target)
        if any(attrs.get(k)!=v for k,v in requirement.items() if k!='load_required'):continue
        if is_price and quote_key(o,variant=product['variant']) in disputed:
            matched_dispute=True
            continue
        if o['status']=='conflicting': return conflict
        if o['status']!='verified' or not o.get('source_id') or not o.get('date'): continue
        v=attrs.get('value')
        if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v): continue
        if is_price and v<0:continue
        values.append(attrs)
    if not values:return conflict if matched_dispute else missing
    if len({_context(o,is_price) for o in values})!=1:return missing
    if is_price and scope:
        selected=min(values,key=lambda o:(o['value'],o['id']))
        return selected['value'],[selected['id']],False
    signatures={(o['value'],o.get('seller'),o.get('offer_id')) for o in values}
    if len(signatures)!=1:return missing if is_price else conflict
    return values[0]['value'],[o['id'] for o in values],False


def compare(packet: dict, scenario: dict) -> dict:
    state=_state(packet); scenario=copy.deepcopy(scenario)
    state['_groups']={}
    current=current_observations(state['observations'], state['products'])
    for o in current:
        state['_groups'].setdefault((o['product_id'],o['field']),[]).append(o)
    state['_offers']={}
    price_field=scenario.get('price_field','price')
    scenario['offer_scope'] = effective_offer_scope(state.get('task', {}), scenario.get('offer_scope'))
    if any(o.get('kind')=='offer' and o.get('field')==price_field for o in state['observations']):
        requirement=scenario.get('requirements',{}).get(price_field,{})
        offers=select_prices(state,scenario.get('offer_scope',{}),requirements=requirement,price_field=price_field)
        offer_products={o['product_id'] for o in state['observations'] if o.get('kind')=='offer' and o['field']==price_field}
        state['_offers']={pid:offer for pid,offer in offers.items() if pid in offer_products}
    state['_sources']={s['id']:s['location'] for s in state['sources']}
    sources=set(state['_sources'])
    superseded={d['predecessor'] for d in state['decisions'] if d.get('predecessor')}
    current_ids={o['id'] for o in current}
    excluded=[]
    observation_index={o['id']:o for o in state['observations']}
    for d in state['decisions']:
        if d['id'] in superseded or d['status']!='active':continue
        for pid in d['product_ids']:
            evidence=[]
            if d['kind']=='criterion':
                for o in (observation_index[oid] for oid in d.get('observation_ids',[]) if oid in observation_index):
                    if (o['id'] in d.get('observation_ids',[]) and o['id'] in current_ids and o['product_id']==pid and o['field'] in d['fields'] and o['status']=='verified' and o.get('value') is False and o.get('identity')=='confirmed' and exact_evidence(next(p for p in state['products'] if p['id']==pid),o) and o.get('rule')==d['rule'] and o.get('source_id') in sources and o.get('date')):
                        rivals=[r for r in state['_groups'].get((pid,o['field']),[]) if exact_evidence(next(p for p in state['products'] if p['id']==pid),r) and (r['status']=='conflicting' or (r['status']=='verified' and r.get('value') is not False))]
                        if not rivals:evidence.append(o['id'])
            if d['kind']=='buyer_removal' or evidence:
                excluded.append(dict(id=pid,decision_id=d['id'],reason=d['kind'],observation_ids=evidence))
    weights=scenario.get('weights')
    objective=scenario.get('minimize')
    if weights:
        if scenario.get('scoring_approved') is not True:raise ValueError('weights require explicit scoring_approved')
        if not all(isinstance(w,(int,float)) and not isinstance(w,bool) and math.isfinite(w) and w>0 for w in weights.values()):raise ValueError('weights must be finite positive numbers')
        if any(scenario.get('directions',{}).get(f) not in ('min','max') for f in weights):raise ValueError('each weighted field needs min/max direction')
    elif not objective:raise ValueError('supply a named objective or agreed weights')
    price=scenario.get('price_field','price'); fields=list(dict.fromkeys(([price] if scenario.get('budget_uah') is not None or objective==price else [])+list(weights or {objective:1})))
    allowed=allowed_origin_sources(state)
    pending_origins=set()
    for p in state['products']:
        origins=p.get('origin_source_ids',[])
        if allowed is not None and not set(origins) & allowed & sources:
            if origins and set(origins)<=sources and not set(origins)&allowed: excluded.append(dict(id=p['id'],reason='candidate origin outside allowed sources',observation_ids=[],source_ids=origins))
            else: pending_origins.add(p['id'])
    excluded_ids={x['id'] for x in excluded}; rows=[]
    # Check already removed IDs first, even when a portable packet is reordered.
    # Never let an out-of-scope source disqualify an in-scope candidate.
    decided = {cut['id'] for cut in excluded if cut.get('decision_id')}
    candidates = [p for p in state['products'] if p['id'] in decided or
                  (p['id'] not in excluded_ids and p['id'] not in pending_origins)]
    repeats = {pair['product_id']: pair['same_as'] for pair in possible_duplicates(candidates, preferred_ids=decided)}
    for p in state['products']:
        vals={}; refs={}; conflicts=[]
        for f in fields:
            vals[f],refs[f],disputed=_resolve(state,p,f,scenario)
            if disputed:conflicts.append(f)
        units={}
        signatures={}
        for f in fields:
            selected=[observation_index[oid] for oid in refs[f]]
            if not selected:
                units[f], signatures[f] = '', None
                continue
            source = selected[0]
            if f == price:
                units[f] = source.get('currency', source.get('unit', ''))
            else:
                target = scenario.get('requirements', {}).get(f, {}).get('unit')
                units[f] = 'g' if f == 'mass_g' else target or source.get('unit', '')
            signatures[f] = _context(dict(source, unit=units[f]), f == price)
        pending=['origin'] if p['id'] in pending_origins else []
        if p['id'] in repeats and p['id'] not in excluded_ids:
            pending.append('possible_duplicate')
        if scenario.get('budget_uah') is not None and vals.get(price) is not None and units.get(price)!='UAH': pending.append('budget_currency')
        rows.append(dict(id=p['id'],name=p['name'],variant=p['variant'],values=vals,units=units,conflicts=conflicts,comparison_pending=pending,observation_ids=refs,signatures=signatures,excluded=p['id'] in excluded_ids))
        if 'possible_duplicate' in pending:
            rows[-1]['possible_duplicate_of'] = repeats[p['id']]
        offer = state['_offers'].get(p['id'])
        if price in fields and offer and offer['amount'] is None and not offer['conflicting']:
            rows[-1]['offer_gap'] = offer['reason']
    budget=scenario.get('budget_uah')
    if budget is not None and (not isinstance(budget,(float,int)) or isinstance(budget,bool) or not math.isfinite(budget) or budget<0):raise ValueError('budget must be finite and nonnegative')
    available=[r for r in rows if not r['excluded']]
    # Only complete, eligible weighted candidates establish the feasible context.
    # Unresolved rows retain their evidence and pending state without setting it.
    comparable=([r for r in available if not r['comparison_pending'] and
                 all(v is not None for v in r['values'].values()) and r['values'][price]<=budget]
                if weights and budget is not None else available)
    for f in fields:
        signatures={r['signatures'][f] for r in comparable if r['signatures'][f] and not r['comparison_pending']}
        if len(signatures)>1:
            for r in comparable:
                if r['values'][f] is not None and not r['comparison_pending']:r['comparison_pending'].append('incomparable_'+f)
    for row in rows: row.pop('signatures')
    unplotted=[r['id'] for r in available if r['comparison_pending'] or any(v is None for v in r['values'].values())]
    complete=[r for r in available if r['id'] not in unplotted]
    eligible=[r for r in complete if budget is None or r['values'][price]<=budget]
    sensitivity=[]
    if weights:
        bounds={f:(min((r['values'][f] for r in eligible),default=0),max((r['values'][f] for r in eligible),default=0)) for f in weights}
        def score(row,ws):
            total=0
            for f,w in ws.items():
                low,high=bounds[f]; v=row['values'][f]; n=(v-low)/(high-low) if high!=low else .5
                total+=w*(1-n if scenario['directions'][f]=='min' else n)
            return total/sum(ws.values())
        for r in eligible:r['score']=score(r,weights)
        ordered=sorted(eligible,key=lambda r:(-r['score'],r['id']))
        for f in weights:
            for factor in (.9,1.1):
                ws=dict(weights);ws[f]*=factor
                best=max((score(r,ws) for r in eligible),default=None)
                sensitivity.append(dict(field=f,factor=factor,picks=[r['id'] for r in eligible if math.isclose(score(r,ws),best,abs_tol=1e-9)]))
        ties=[r['id'] for r in ordered if math.isclose(r['score'],ordered[0]['score'],abs_tol=1e-9)] if ordered else []
    else:
        ordered=sorted(eligible,key=lambda r:(r['values'][objective],r['values'].get(price,0),r['id']))
        ties=[r['id'] for r in ordered if r['values'][objective]==ordered[0]['values'][objective]] if ordered else []
    pick=ordered[0] if ordered else None; nxt=None
    if pick and not weights and objective!=price and price in fields:
        better=[r for r in complete if r['values'][price]>pick['values'][price] and r['values'][objective]<pick['values'][objective]]
        if better:
            n=min(better,key=lambda r:(r['values'][price],r['values'][objective],r['id']))
            nxt=dict(id=n['id'],extra_uah=n['values'][price]-pick['values'][price])
            nxt['saved_g' if objective=='mass_g' else 'benefit']=pick['values'][objective]-n['values'][objective]
    alternatives=[]
    for alternate in scenario.get('alternatives',[]):
        alternate=dict(alternate);alternate.pop('alternatives',None)
        alternatives.append(compare(packet,alternate))
    return dict(pick=pick['id'] if pick else None,ties=ties,next=nxt,unplotted=unplotted,rows=rows,exclusions=excluded,ranking=[r['id'] for r in ordered],sensitivity=sensitivity,alternatives=alternatives,uncertainty='Missing decisive information can change the choice.' if unplotted else None,tradeoffs=[dict(id=r['id'],values=r['values']) for r in ordered],near_tie_gap=(ordered[0]['score']-ordered[1]['score']) if weights and len(ordered)>1 else None)


def render_comparison(packet,scenario):
    scenario=dict(scenario)
    if scenario.get('budget_uah') is None:scenario.pop('budget_uah',None)
    result=compare(packet,scenario)
    packet=as_packet(packet)
    original_config=copy.deepcopy(packet.get('task',{}).get('view',{}))
    fieldmap={f['key']:f for f in original_config.get('fields',[]) if isinstance(f,dict)}
    price=scenario.get('price_field','price')
    keys=list(dict.fromkeys(list(scenario.get('weights') or {scenario.get('minimize'):1})+([price] if scenario.get('budget_uah') is not None else [])))
    keys=[k for k in keys if k]
    config=original_config
    currency=packet.get('task',{}).get('restrictions',{}).get('currency','UAH')
    config['fields']=[fieldmap.get(k,dict(key=k,label={'price':'Ціна','mass_g':'Маса'}.get(k,k),critical=True,unit=currency if k==price else 'g' if k=='mass_g' else '')) for k in keys]
    for field in config['fields']:
        # Scenario-selected evidence takes precedence over an older saved view.
        field.pop('requirement',None)
        actual={row['units'].get(field['key'],'') for row in result['rows'] if row['values'].get(field['key']) is not None}
        field['unit']=next(iter(actual)) if len(actual)==1 else '' if actual else field.get('unit','')
    # Explicitly requested owner evidence is context, never a new ranking criterion.
    if 'review' not in keys and any((f.get('key') if isinstance(f, dict) else f) == 'review'
                                    for f in packet.get('task', {}).get('view', {}).get('fields', [])):
        config['fields'].append(fieldmap.get('review', {'key': 'review'}))
    config['selected_observation_ids']={row['id']:{k:row['observation_ids'].get(k,[]) for k in keys} for row in result['rows']}
    config['conflicting_fields']={row['id']:row['conflicts'] for row in result['rows'] if row['conflicts']}
    config['row_units']={row['id']:row['units'] for row in result['rows']}
    config['comparison_pending']={row['id']:row['comparison_pending'] for row in result['rows']}
    config['offer_gaps'] = {r['id']: {price: r['offer_gap']} for r in result['rows'] if 'offer_gap' in r}
    config['exclusions']=result['exclusions']
    document=render_view(packet,'Порівняння моделей',display_config=config)
    labels={f['key']:f.get('label',f['key']) for f in config['fields']}
    units={f['key']:f.get('unit','') for f in config['fields']}
    payload=json.dumps(dict(result=result,scenario=scenario,labels=labels,units=units),ensure_ascii=False,allow_nan=False).replace('<','\\u003c')
    panel='<section id="comparison" aria-label="Результат порівняння"><strong id="comparison-scope">Рекомендація для всього списку</strong><small>Фільтри й позначки не змінюють цей розрахунок.</small><p id="demo"></p><label id="budget-control">Бюджет <input id="budget" type="range" min="0" step="any"><output id="budget-value"></output></label><p id="finding" class="warning" aria-live="polite"></p><div id="plot"></div><p id="gaps"></p></section>'
    js=Path(__file__).with_name('comparison.js').read_text()
    return document.replace('<div id="app">',panel+'<div id="app">').replace('</body>','<script id="comparison-data" type="application/json">'+payload+'</script><script>'+js+'</script></body>')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('packet',type=Path);parser.add_argument('output',type=Path);parser.add_argument('--budget',type=float,default=11000);parser.add_argument('--minimize',default='mass_g');args=parser.parse_args()
    args.output.write_text(render_comparison(json.loads(args.packet.read_text()),dict(budget_uah=args.budget,minimize=args.minimize)))
