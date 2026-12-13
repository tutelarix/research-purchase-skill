"""Offline reconciliation of accepted v1 discovery packets. Never performs searches."""
import copy
import hashlib
import json
from exchange import declared_origin_sources, possible_duplicates, quote_quantity, read_project, context_key, COLLECTIONS, merge, exact_evidence, as_packet, allowed_origin_sources, current_observations, same_source_location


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


def _source_gaps(state, planned, mapped, allowed):
    """A permission alone is not a plan, and an attempt is not an inspection."""
    if not planned and not state['attempts']:
        return []
    checked = {sid for source in mapped if source['_inspected'] for sid in source['_origin_ids']}
    declared = declared_origin_sources(state)
    expected = dict.fromkeys(planned)
    def source_id(attempt):
        return attempt.get('source_id', attempt.get('scope'))
    attempts = {a['id']: a for a in state['attempts']}
    retired = {a['corrects'] for a in attempts.values() if 'corrects' in a
               and source_id(a) == source_id(attempts[a['corrects']])}
    for attempt in attempts.values():
        if attempt['id'] in retired:
            continue
        sid = source_id(attempt)
        if not isinstance(sid, str) or not sid.strip():
            continue
        if attempt.get('scope') not in ('catalogue', sid) or (
                attempt.get('scope') != 'catalogue' and sid not in expected and sid not in (declared or ())):
            continue
        if attempt.get('outcome') in ('inaccessible', 'no_result', 'unchecked'):
            expected[sid] = attempt
    gaps = []
    for sid, attempt in expected.items():
        if sid in checked:
            continue
        if declared is not None and sid not in declared and sid not in allowed:
            gaps.append(dict(source_id=sid, reason='outside approved origins',
                             next_check='Keep outside discovery unless the buyer expands scope'))
        else:
            gap = dict(source_id=sid, reason='planned catalogue not mapped',
                       next_check='Check catalogue access and scope before counting pages')
            if attempt:
                gap.update(reason=attempt['outcome'], attempt_id=attempt['id'],
                           next_check='Report the gap. Retry only with a new lead or changed access')
            gaps.append(gap)
    return gaps


def _decisive_checks(fields, candidates, by_field, conflicts, packet):
    """Surface even a completely absent observation. This is triage, never a score."""
    from prices import select_prices, supplied_price_rows
    prices = select_prices(packet) if 'price' in fields else {}
    supplied_ids = {o['id'] for o in supplied_price_rows(packet,
        [o for (pid, field), rows in by_field.items() if field == 'price' for o in rows])} if 'price' in fields else set()
    checks = []
    for pid in candidates:
        missing = []
        for field in fields:
            rows = by_field.get((pid, field), [])
            facts = [o for o in rows if exact_evidence(candidates[pid], o)]
            if field == 'price':
                if any(o.get('kind') == 'offer' for o in rows):
                    if prices[pid]['amount'] is None:
                        missing.append(field)
                    continue
                facts = [o for o in facts if o['id'] in supplied_ids]
            if ((pid, field) in conflicts or any(o['status'] == 'conflicting' for o in facts)
                    or not any(o['status'] == 'verified' and o.get('current') is not False
                               and o['value'] != 'price-on-request' for o in facts)):
                missing.append(field)
        if missing:
            checks.append(dict(product_id=pid, fields=missing))
    return sorted(checks, key=lambda item: len(item['fields']))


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
    initial_origins = allowed_origin_sources(state) if findings else None
    initial_ids = {row['id'] for row in state['products']}
    for finding in findings:
        # Discovery never silently changes an existing identity. Corrections
        # to product fields require a separate authorized project update.
        if any('before' in p for p in finding.get('products', [])):
            raise ValueError('identity updates require a separate authorized update')
        state = _apply(state, finding)
    result_packet = _clean(state)
    sources = {row['id']: row for row in state['sources']}
    products = {row['id']: row for row in state['products']}
    plan = state.get('task', {}).get('discovery', {})
    if not isinstance(plan, dict):
        raise ValueError('task.discovery must be an object')
    for key in ('source_ids', 'brands', 'decisive_fields'):
        values = plan.get(key, [])
        if not isinstance(values, list) or not all(isinstance(x, str) and x.strip() for x in values):
            raise ValueError('task.discovery.' + key + ' must list nonblank strings')
    allowed_sources = allowed_origin_sources(state)
    def origin_allowed(identifier):
        return allowed_sources is None or identifier in allowed_sources
    in_scope = set()
    for product in products.values():
        origins = product.get('origin_source_ids', [])
        if not isinstance(origins, list) or not all(isinstance(s, str) for s in origins):
            raise ValueError('origin_source_ids must list source IDs')
        if allowed_sources is None or set(origins) & allowed_sources:
            in_scope.add(product['id'])
        if initial_origins is not None and not set(origins) & initial_origins:
            initial_ids.discard(product['id'])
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
    coverage_rows, unknown, unexplored, mapped = [], [], [], []
    known_pages, inspected_pages = set(), set()
    for identifier, source in sources.items():
        discovery = source.get('discovery')
        if identifier in superseded_sources or not origin_allowed(identifier) or not discovery:
            continue
        if discovery.get('relevant') is not True or discovery.get('in_scope') is not True:
            continue
        # A corrected map may still cite products from its original catalogue.
        family = {identifier}
        child = source
        while child.get('corrects') in sources:
            parent = sources[child['corrects']]
            if not origin_allowed(parent['id']) or not same_source_location(child, parent):
                break
            family.add(parent['id'])
            child = parent
        pages = discovery.get('pages')
        inspected = discovery.get('inspected_pages', [])
        if not isinstance(inspected, list) or not all(isinstance(p,str) and p for p in inspected):
            raise ValueError('inspected_pages must contain stable page locations')
        if pages is None:
            mapped.append(dict(source, _origin_ids=family, _inspected=bool(inspected)))
            inspected_pages.update(inspected)
            unknown.append(identifier)
            coverage_rows.append(dict(source_id=identifier, known_pages=None, inspected=len(set(inspected))))
            unexplored.append(dict(source_id=identifier, reason='catalogue denominator unknown', next_check='Map in-scope catalogue pages'))
            continue
        if not isinstance(pages,list) or not all(isinstance(p,str) and p for p in pages):
            raise ValueError('pages must be a list or null')
        page_set = set(pages)
        done = page_set & set(inspected)
        mapped.append(dict(source, _origin_ids=family, _inspected=bool(done)))
        known_pages.update(page_set)
        inspected_pages.update(done)
        coverage_rows.append(dict(source_id=identifier, known_pages=len(page_set), inspected=len(done)))
        for page in sorted(page_set-done):
            unexplored.append(dict(source_id=identifier, page=page, reason='unchecked', next_check='Inspect this in-scope page'))
    # Partial maps can confirm a known page, but cannot enlarge its denominator.
    inspected_pages.intersection_update(known_pages)
    # The same inspected page listed by multiple source maps counts once.
    unexplored = [row for row in unexplored if 'page' not in row or row['page'] not in inspected_pages]
    unexplored.extend(_source_gaps(state, plan.get('source_ids', []), mapped, allowed_sources))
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
    follow_up=list(conflict_follow_up)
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
    # Prior decisions take precedence. A reference from outside the allowed
    # origins must not suppress the first matching in-scope listing.
    excluded_ids = {row['product_id'] for row in exclusions}
    duplicates = possible_duplicates(products.values(), preferred_ids=excluded_ids, in_scope_ids=in_scope)
    duplicate_ids = {row['product_id'] for row in duplicates}
    for pair in duplicates:
        follow_up.append(dict(pair, reason='possible duplicate identity',
            next_check='Verify whether these IDs identify the same exact product; retain buyer exclusions on their original IDs'))
    catalogue = catalogue_check(mapped, products, excluded_ids, duplicate_ids, plan.get('brands', []))
    decisive = []
    if plan.get('decisive_fields'):
        candidates = {pid: item for pid, item in products.items()
                      if pid in in_scope and pid not in excluded_ids and pid not in duplicate_ids
                      and exact_evidence(item, {}) and item.get('identity_confirmed') is True}
        conflicts = {(x['product_id'], x['field']) for x in conflict_follow_up if 'field' in x}
        decisive = _decisive_checks(dict.fromkeys(plan['decisive_fields']), candidates, by_field, conflicts, result_packet)
    return dict(packet=result_packet, catalogue=catalogue, priority_checks=decisive,
                coverage=dict(inspected=len(inspected_pages),known_pages=len(known_pages),
                fraction=len(inspected_pages)/len(known_pages) if known_pages else None,
                unknown_denominator_sources=unknown,sources=coverage_rows), exclusions=exclusions,
                new_candidates=[copy.deepcopy(p) for pid, p in products.items()
                                if pid in in_scope and pid not in initial_ids
                                and pid not in excluded_ids and pid not in duplicate_ids],
                duplicates=duplicates,unexplored=unexplored,follow_up=follow_up,
                search_value='Further checks may change the choice while unexplored areas or material follow-ups remain.'
                             if unexplored or follow_up or catalogue['gaps'] or decisive
                             else 'Assess omitted source families and potential finalists before proposing a stop.')


def catalogue_check(sources, products, excluded_ids, duplicate_ids, planned_brands):
    """Account explicit catalogue listings without inferring identity or completeness."""
    listings, gaps, resolved, seen = [], [], set(), set()
    source_counts, brand_products, seen_brands = [], set(), set()

    def gap(reason, next_check, **context):
        gaps.append(dict(context, reason=reason, next_check=next_check))

    for source in sources:
        sid, discovery = source['id'], source.get('discovery', {})
        manifest = discovery.get('listings')
        total = discovery.get('listing_count')
        inspected = source.get('_inspected', bool(discovery.get('inspected_pages')))
        brands = discovery.get('brands', [])
        if not isinstance(brands, list) or not all(isinstance(b, str) and b.strip() for b in brands):
            raise ValueError('discovery.brands must list nonblank strings')
        seen_brands.update(brands)
        local_brands = set()
        count = len(manifest) if isinstance(manifest, dict) else 0
        if not isinstance(manifest, dict):
            gap('listing manifest unknown', 'Inspect and map distinct catalogue listings', source_id=sid)
        if type(total) is not int or total < 0:
            total = None
            gap('listing denominator unknown', 'Verify the published catalogue listing total', source_id=sid)
        elif total != count:
            gap('listing count mismatch', 'Reconcile the published total with the listing manifest',
                source_id=sid, listing_count=total, mapped_listings=count)
        for lid, pid in (manifest.items() if isinstance(manifest, dict) else []):
            product = products.get(pid) if isinstance(pid, str) else None
            reason = None
            if not isinstance(lid, str) or not lid.strip():
                reason = 'listing identifier missing'
            elif not inspected:
                reason = 'source not inspected'
            elif pid is None:
                reason = 'listing identity unknown'
            elif product is None:
                reason = 'product row missing'
            elif not set(product.get('origin_source_ids', [])) & source.get('_origin_ids', {sid}):
                reason = 'listing origin unconfirmed'
            elif product.get('identity_confirmed') is not True or not exact_evidence(product, {}):
                reason = 'exact variant identity unconfirmed'
            elif pid in duplicate_ids:
                reason = 'possible duplicate identity'
            status = 'open'
            if reason is None:
                status = 'excluded' if pid in excluded_ids else ('repeated' if pid in seen else 'included')
                seen.add(pid)
                if status != 'excluded':
                    resolved.add(pid)
                # A documented exclusion also accounts for this brand.
                brand = product.get('brand')
                if isinstance(brand, str) and brand.strip():
                    local_brands.add(brand)
                    brand_products.add(brand)
                    seen_brands.add(brand)
            else:
                gap(reason, 'Verify this listing against its exact product and source', source_id=sid,
                    listing_id=lid, product_id=pid)
            listings.append(dict(source_id=sid, listing_id=lid, product_id=pid, status=status))
        for brand in dict.fromkeys(brands):
            if brand not in local_brands:
                gap('source brand without resolved product', 'Resolve catalogue products for this exact brand',
                    source_id=sid, brand=brand)
        source_counts.append(dict(source_id=sid, mapped_listings=count, listing_count=total))
    for brand in dict.fromkeys(planned_brands):
        if brand not in brand_products:
            gap('planned brand without resolved product', 'Inspect and resolve products for this exact brand', brand=brand)
    counts = {status: 0 for status in ('included', 'repeated', 'excluded', 'open')}
    for listing in listings:
        counts[listing['status']] += 1
    counts['mapped_listings'] = len(listings)
    return dict(listings=listings, unique_models=len(resolved), gaps=gaps, counts=counts,
                sources=source_counts, seen_brands=sorted(seen_brands))
