"""Offline reconciliation of accepted v1 discovery packets. Never performs searches."""
import copy
import hashlib
import json
from exchange import quote_quantity, read_project, context_key, COLLECTIONS, merge, exact_evidence, as_packet, allowed_origin_sources, current_observations, same_source_location


def _clean(state):
    return {key: copy.deepcopy(state[key]) for key in ('version', 'task') + COLLECTIONS if key in state}


def _apply(state, patch):
    patch = copy.deepcopy(patch)
    # Content-addressed IDs make identical accepted findings safe to replay.
    if 'transfer_id' not in patch:
        payload = json.dumps(patch, sort_keys=True, ensure_ascii=False, allow_nan=False)
        patch['transfer_id'] = 'discovery-' + hashlib.sha256(payload.encode()).hexdigest()
        if 'base_revision' not in patch:
            receipt = next((r for r in state.get('transfers', []) if r['id']==patch['transfer_id']),None)
            patch['base_revision'] = receipt['revision']-1 if receipt else state.get('revision',0)
    products={p['id']:p for p in state.get('products',[])}
    changed_ids={h['product_id'] for h in state.get('product_history',[])
                 if any(k in h.get('after',{}) and h.get('before',{}).get(k)!=h['after'][k] for k in ('name','variant'))}
    for observation in patch.get('observations',[]):
        product=products.get(observation.get('product_id'),{})
        if (observation.get('product_id') in changed_ids and not observation.get('related_version')
                and 'variant' in observation
                and observation['variant']!=product.get('variant')):
            raise ValueError('stale observation variant after product identity change')
    return merge(state, patch)


def reconcile_search(packet: dict, findings: list) -> dict:
    """Return packet, coverage, exclusions, duplicates, new_candidates and follow_up.

    Each finding is an accepted partial v1 packet, not raw search prose. Keep
    catalogue metadata in source.discovery: relevant/in_scope booleans, pages
    (list of stable page locations or null), inspected_pages (list). Append a
    source correction to change known coverage; never overwrite its ID.
    Products may declare origin_source_ids and identity_confirmed. Evidence
    source_id is independent of candidate origin. This helper does no fetching.
    """
    if not isinstance(findings, list):
        raise ValueError('findings must be a list of v1 packets')
    if isinstance(packet, dict) and 'revision' in packet:
        state = read_project(packet)
    else:
        state = _apply({}, as_packet(packet))
    initial_ids = {row['id'] for row in state.get('products', [])}
    for finding in findings:
        # Discovery never silently changes an existing identity. Corrections
        # to product fields require a separate authorized project update.
        if any('before' in p for p in finding.get('products', [])):
            raise ValueError('identity updates require a separate authorized update')
        state = _apply(state, finding)
    result_packet = _clean(state)
    sources = {row['id']: row for row in state['sources']}
    products = {row['id']: row for row in state['products']}
    allowed_sources = allowed_origin_sources(state)
    def origin_allowed(identifier):
        return allowed_sources is None or identifier in allowed_sources
    for product in products.values():
        origins = product.get('origin_source_ids', [])
        if not isinstance(origins, list) or not all(isinstance(s, str) for s in origins):
            raise ValueError('origin_source_ids must list source IDs')
    superseded_sources=set()
    for source in sources.values():
        if 'discovery' not in source:
            continue
        child=source
        seen={source['id']}
        while isinstance(child.get('corrects'),str) and child['corrects'] in sources:
            parent=sources[child['corrects']]
            if parent['id'] in seen or not same_source_location(child,parent):
                break
            seen.add(parent['id'])
            if 'discovery' in parent:
                superseded_sources.add(parent['id'])
                break
            child=parent
    coverage_rows, unknown, unexplored = [], [], []
    known_pages, inspected_pages = set(), set()
    for identifier, source in sources.items():
        discovery = source.get('discovery')
        if identifier in superseded_sources or not origin_allowed(identifier) or not discovery:
            continue
        if discovery.get('relevant') is not True or discovery.get('in_scope') is not True:
            continue
        pages = discovery.get('pages')
        inspected = discovery.get('inspected_pages', [])
        if not isinstance(inspected, list) or not all(isinstance(p,str) and p for p in inspected):
            raise ValueError('inspected_pages must contain stable page locations')
        if pages is None:
            inspected_pages.update(inspected)
            unknown.append(identifier)
            coverage_rows.append(dict(source_id=identifier, known_pages=None, inspected=len(set(inspected))))
            unexplored.append(dict(source_id=identifier, reason='catalogue denominator unknown', next_check='Map in-scope catalogue pages'))
            continue
        if not isinstance(pages,list) or not all(isinstance(p,str) and p for p in pages):
            raise ValueError('pages must be a list or null')
        page_set = set(pages)
        done = page_set & set(inspected)
        known_pages.update(page_set)
        inspected_pages.update(done)
        coverage_rows.append(dict(source_id=identifier, known_pages=len(page_set), inspected=len(done)))
        for page in sorted(page_set-done):
            unexplored.append(dict(source_id=identifier, page=page, reason='unchecked', next_check='Inspect this in-scope page'))
    # Partial maps can confirm a known page, but cannot enlarge its denominator.
    inspected_pages.intersection_update(known_pages)
    # The same inspected page listed by multiple source maps counts once.
    unexplored = [row for row in unexplored if 'page' not in row or row['page'] not in inspected_pages]
    observations = {o['id']:o for o in state['observations']}
    current_ids = {o['id'] for o in current_observations(list(observations.values()), state['products'])}
    superseded_obs = set(observations) - current_ids
    by_product={}
    by_field={}
    for observation in observations.values():
        if observation['id'] in superseded_obs:
            continue
        by_product.setdefault(observation['product_id'],[]).append(observation)
        by_field.setdefault((observation['product_id'],observation['field']),[]).append(observation)
    conflicting_fields=set()
    conflict_follow_up=[]
    for key,rows in by_field.items():
        rows=[o for o in rows if exact_evidence(products[key[0]],o)]
        verified_values={context_key([o.get('value')]) for o in rows if o['status']=='verified'}
        if len(verified_values)>1 or any(o['status']=='conflicting' for o in rows):
            conflicting_fields.add(key)
        # Follow-up concerns comparable measurements, not the mere existence
        # of multiple sellers, conditions or related versions for a field.
        groups={}
        context=('conditions','load','load_unit','unit','rule')
        for observation in rows:
            if observation['status']!='verified':
                continue
            keys=context
            if key[1]=='price' or observation.get('kind')=='offer':
                keys+=('offer_id','seller','market','currency','condition','terms','kind','quantity','date')
            signature=context_key(quote_quantity(observation) if k=='quantity' else observation.get(k)
                                  for k in keys)
            groups.setdefault(signature,[]).append(observation)
        for comparable in groups.values():
            values={context_key([o.get('value')]) for o in comparable}
            if len(values)>1:
                conflict_follow_up.append(dict(product_id=key[0],field=key[1],
                    observation_ids=[o['id'] for o in comparable],reason='conflicting verified measurements',
                    next_check='Resolve '+key[1]+' for this exact variant and measurement context'))
    superseded_decisions = {d['predecessor'] for d in state['decisions'] if d['predecessor']}
    exclusions=[]
    for decision in state['decisions']:
        if decision['id'] in superseded_decisions or decision['status'] != 'active':
            continue
        for product_id in decision['product_ids']:
            if decision['kind'] == 'buyer_removal':
                exclusions.append(dict(product_id=product_id, reason='buyer_removal', decision_id=decision['id'], observation_ids=[]))
            elif decision['kind'] == 'criterion':
                evidence=[]
                for oid in decision.get('observation_ids', []):
                    o=observations.get(oid,{})
                    if (oid not in superseded_obs and o.get('product_id')==product_id and o.get('field') in decision['fields']
                        and o.get('status')=='verified' and o.get('value') is False
                        and o.get('identity')=='confirmed' and exact_evidence(products[product_id],o)
                        and o.get('rule')==decision['rule'] and o.get('source_id') in sources):
                        # Competing current evidence blocks an automatic cut.
                        if (product_id,o['field']) not in conflicting_fields:
                            evidence.append(oid)
                if evidence:
                    exclusions.append(dict(product_id=product_id,reason='approved_criterion_failure',decision_id=decision['id'],observation_ids=evidence))
    follow_up=conflict_follow_up
    for product_id, product in products.items():
        origins=product.get('origin_source_ids',[])
        reason=None
        if any(s not in sources for s in origins):
            reason='candidate origin source missing'
        elif allowed_sources is not None and not set(origins) & allowed_sources:
            reason='candidate origin outside allowed sources or unconfirmed'
        elif product.get('identity_confirmed') is not True or not exact_evidence(product,{}):
            reason='exact variant identity unconfirmed'
        if reason:
            follow_up.append(dict(product_id=product_id,reason=reason,next_check='Verify exact version and allowed candidate origin'))
        for observation in by_product.get(product_id,[]):
            if not exact_evidence(product,observation):
                follow_up.append(dict(product_id=product_id,observation_id=observation['id'],reason='exact variant identity unconfirmed',next_check='Verify identity for this observation'))
            elif observation['status']!='verified':
                follow_up.append(dict(product_id=product_id,observation_id=observation['id'],reason=observation['status'],next_check='Resolve '+observation['field']+' for this exact variant'))
    identities={}; duplicates=[]
    for product in products.values():
        if product.get('identity_confirmed') is not True or not exact_evidence(product,{}): continue
        key=(product['name'],product['variant'])
        if key in identities:
            duplicates.append(dict(product_id=product['id'],same_as=identities[key]))
        else: identities[key]=product['id']
    excluded_ids={row['product_id'] for row in exclusions}
    return dict(packet=result_packet, coverage=dict(inspected=len(inspected_pages),known_pages=len(known_pages),
                fraction=len(inspected_pages)/len(known_pages) if known_pages else None,
                unknown_denominator_sources=unknown,sources=coverage_rows), exclusions=exclusions,
                new_candidates=[copy.deepcopy(p) for p in products.values() if p['id'] not in initial_ids and p['id'] not in excluded_ids
                                and (allowed_sources is None or set(p.get('origin_source_ids',[])) & allowed_sources)],
                duplicates=duplicates,unexplored=unexplored,follow_up=follow_up,
                search_value='Further checks may change the choice while unexplored areas or material follow-ups remain.'
                             if unexplored or follow_up else 'Mapped pages are inspected; assess omitted source families before proposing a stop.')
