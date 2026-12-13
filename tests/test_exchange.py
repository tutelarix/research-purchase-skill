import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from scripts.exchange import validate, merge, save_project


def packet():
    return {'version': 1, 'products': [
        {'id': 'a', 'name': 'Model', 'variant': '20 L'},
        {'id': 'b', 'name': 'Model', 'variant': '25 L'}]}


def transfer(identifier='t1', base=0, **records):
    return dict(version=1, transfer_id=identifier, base_revision=base, **records)


class ExchangeTests(unittest.TestCase):
    def test_duplicate_identity_precedence_in_both_orders(self):
        from scripts.exchange import possible_duplicates
        exact = dict(id='exact', name='Model', variant='V', identity_confirmed=True)
        tentative = dict(exact, id='tentative', identity_confirmed=False)
        for products in ([tentative, exact], [exact, tentative]):
            self.assertEqual(possible_duplicates(products),
                             [dict(product_id='tentative', same_as='exact')])
            self.assertEqual(possible_duplicates(products, preferred_ids={'tentative'}),
                             [dict(product_id='exact', same_as='tentative')])
            self.assertEqual(possible_duplicates(products, in_scope_ids={'tentative'}),
                             [dict(product_id='exact', same_as='tentative')])
            self.assertEqual(possible_duplicates([products[0], dict(products[1], variant='other')]), [])

    def test_explicit_source_grant_replay_and_revocation(self):
        from scripts.exchange import declared_origin_sources, allowed_origin_sources
        task = dict(outcome='compare', restrictions={'origin_source_ids': ['s1']}, effort='normal', authorized_exclusions=[])
        sources = [dict(id=x, location='supplied:' + x, text=x, date='today') for x in ('s1', 's2', 's3')]
        state = merge({}, transfer(task=task, sources=sources, products=packet()['products']))
        original = copy.deepcopy(state)
        grant = dict(id='g1', kind='scope', buyer_words='Also use s2', product_ids=[], fields=['origin_source_ids'], rule={'add_origin_source_ids': ['s2']}, status='active', predecessor=None)
        patch = transfer('grant', 1, decisions=[grant])
        self.assertEqual(declared_origin_sources(state), {'s1'})
        state = merge(state, patch)
        self.assertEqual(declared_origin_sources(state), {'s1', 's2'})
        self.assertEqual(allowed_origin_sources(state), {'s1', 's2'})
        self.assertEqual(merge(state, patch), state)
        other = dict(grant, id='g2', buyer_words='Also use s3', rule={'add_origin_source_ids': ['s3']})
        state = merge(state, transfer('other', 1, decisions=[other]))
        revoked = dict(grant, id='r1', buyer_words='Stop using s2', status='revoked', predecessor='g1')
        state = merge(state, transfer('revoke', 3, decisions=[revoked]))
        self.assertEqual(declared_origin_sources(state), {'s1', 's3'})
        for key in ('task', 'products', 'sources'):
            self.assertEqual(state[key], original[key])
        self.assertEqual(state['decisions'], [grant, other, revoked])
        for change in ({'predecessor': 'g1'}, {'predecessor': 'r1'}, {'predecessor': 'missing'}):
            with self.assertRaises(ValueError):
                merge(state, transfer('bad', 4, decisions=[dict(grant, id='bad', **change)]))

    def test_source_grant_cannot_infer_or_broaden_scope(self):
        from scripts.exchange import declared_origin_sources, allowed_origin_sources
        base = dict(version=1, task={'restrictions': {'origin_source_ids': ['s1']}}, sources=[
            dict(id='s1', location='supplied:one'), dict(id='s2', location='supplied:two'),
            dict(id='same', location='supplied:two', corrects='s2'),
            dict(id='other', location='supplied:other', corrects='s2')])
        grant = dict(id='g', kind='scope', buyer_words='Also use s2', product_ids=[], fields=['origin_source_ids'], rule={'add_origin_source_ids': ['s2']}, status='active', predecessor=None)
        for change in ({'buyer_words': ' '}, {'fields': []}, {'fields': ['price']},
                       {'product_ids': ['a']}, {'kind': 'selection'}, {'rule': {}},
                       {'rule': {'add_origin_source_ids': []}}, {'rule': {'add_origin_source_ids': 's2'}},
                       {'rule': {'add_origin_source_ids': ['missing']}},
                       {'rule': {'add_origin_source_ids': ['s2'], 'other': True}}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                declared_origin_sources(dict(base, decisions=[dict(grant, **change)]))
        generic = dict(grant, fields=[], rule='Also use s2')
        self.assertEqual(declared_origin_sources(dict(base, decisions=[generic])), {'s1'})
        active = dict(base, decisions=[grant])
        self.assertEqual(declared_origin_sources(active), {'s1', 's2'})
        self.assertEqual(allowed_origin_sources(active), {'s1', 's2', 'same'})
        absent = copy.deepcopy(base); absent['task']['restrictions']['origin_source_ids'].append('absent')
        self.assertIn('absent', declared_origin_sources(absent))
        self.assertNotIn('absent', allowed_origin_sources(absent))
        self.assertIsNone(declared_origin_sources(dict(base, task={})))

    def test_buyer_list_and_evidence(self):
        self.assertEqual(validate(packet()), [])
        claim = dict(packet(), observations=[{'id': 'o', 'product_id': 'a', 'field': 'weight', 'status': 'verified', 'value': 10}])
        self.assertTrue(validate(claim))
        claim['sources'] = [{'id': 's', 'location': 'supplied:sheet', 'text': '10 kg', 'date': '2026-12-12'}]
        claim['observations'][0].update(source_id='s', date='2026-12-12')
        self.assertEqual(validate(claim), [])
        self.assertEqual(len(merge({}, transfer(**{k: v for k, v in claim.items() if k != 'version'}))['observations']), 1)

    def test_retry_correction_and_decision(self):
        original = transfer(products=packet()['products'])
        state = merge({}, original)
        state = merge(state, transfer('t2', 1, products=[{'id': 'a', 'variant': '20 L EU', 'before': {'variant': '20 L'}}]))
        self.assertEqual(merge(state, original), state)
        state = merge(state, transfer('t3', 2, decisions=[{'id': 'd1', 'kind': 'buyer_removal', 'buyer_words': 'Remove a', 'product_ids': ['a'], 'fields': [], 'rule': 'explicit removal', 'status': 'active', 'predecessor': None}]))
        priced = merge(state, transfer('t4', 3, observations=[{'id': 'gap', 'product_id': 'b', 'field': 'price', 'status': 'unchecked'}]))
        self.assertEqual(priced['decisions'], state['decisions'])
        self.assertEqual(priced['products'][1]['variant'], '25 L')

    def test_stale_disjoint_and_conflicting(self):
        state = merge({}, transfer(products=packet()['products']))
        state = merge(state, transfer('t2', 1, products=[{'id': 'a', 'name': 'New', 'before': {'name': 'Model'}}]))
        state = merge(state, transfer('t3', 1, products=[{'id': 'a', 'variant': 'EU', 'before': {'variant': '20 L'}}]))
        with self.assertRaises(ValueError):
            merge(state, transfer('t4', 1, products=[{'id': 'a', 'name': 'Other', 'before': {'name': 'Model'}}]))
        with self.assertRaises(ValueError):
            merge(state, transfer(products=[{'id': 'c', 'name': 'x', 'variant': 'unknown'}]))

    def test_conflict_evidence_and_history(self):
        state = merge({}, transfer(products=packet()['products']))
        observations = [{'id': x, 'product_id': 'a', 'field': 'weight', 'status': 'conflicting', 'value': v} for x, v in [('o1', 10), ('o2', 12)]]
        state = merge(state, transfer('t2', 1, observations=observations))
        self.assertEqual(len(state['observations']), 2)
        with self.assertRaises(ValueError):
            merge(state, transfer('t3', 2, observations=[dict(observations[0], value=99)]))

    def test_scoped_revocation_is_append_only(self):
        decision = {'id': 'd1', 'kind': 'buyer_removal', 'buyer_words': 'Remove a', 'product_ids': ['a'], 'fields': [], 'rule': 'explicit removal', 'status': 'active', 'predecessor': None}
        state = merge({}, transfer(products=packet()['products'], decisions=[decision]))
        revoked = dict(decision, id='d2', buyer_words='Restore a', status='revoked', predecessor='d1')
        state = merge(state, transfer('t2', 1, decisions=[revoked]))
        self.assertEqual(state['decisions'], [decision, revoked])
        with self.assertRaises(ValueError):
            merge(state, transfer('t3', 2, decisions=[dict(decision, status='revoked')]))

    def test_meaningful_verified_evidence(self):
        for value in (0, False):
            claim = transfer(products=packet()['products'], sources=[{'id': 's', 'location': 'supplied:sheet', 'text': 'measured', 'date': '2026-12-12'}], observations=[{'id': 'o', 'product_id': 'a', 'field': 'x', 'value': value, 'status': 'verified', 'source_id': 's', 'date': '2026-12-12'}])
            self.assertEqual(validate(claim), [])
            merge({}, claim)
            for field in ('location', 'text', 'date'):
                bad = copy.deepcopy(claim); bad['sources'][0][field] = '  '
                with self.assertRaises(ValueError):
                    merge({}, bad)
            for value in ('', '  ', None):
                bad = copy.deepcopy(claim); bad['observations'][0]['date'] = value
                with self.assertRaises(ValueError):
                    merge({}, bad)

    def test_revocation_scope_and_live_parent(self):
        decision = {'id': 'd1', 'kind': 'buyer_removal', 'buyer_words': 'Remove a', 'product_ids': ['a'], 'fields': [], 'rule': 'explicit removal', 'status': 'active', 'predecessor': None}
        state = merge({}, transfer(products=packet()['products'], decisions=[decision]))
        revoked = dict(decision, id='d2', buyer_words='Restore a', status='revoked', predecessor='d1')
        for change in ({'product_ids': ['b']}, {'fields': ['price']}, {'kind': 'criterion'}, {'rule': 'other'}, {'predecessor': None}):
            with self.assertRaises(ValueError):
                merge(state, transfer('t2', 1, decisions=[dict(revoked, **change)]))
        state = merge(state, transfer('t2', 1, decisions=[revoked]))
        with self.assertRaises(ValueError):
            merge(state, transfer('t3', 2, decisions=[dict(revoked, id='d3')]))
        with self.assertRaises(ValueError):
            merge(state, transfer('t3', 2, decisions=[dict(revoked, id='d3', predecessor='d2')]))
        with self.assertRaises(ValueError):
            merge({}, transfer(products=packet()['products'], decisions=[dict(decision, predecessor='d2'), dict(decision, id='d2', predecessor='d1')]))

    def test_correction_identity_and_unknown_collection(self):
        original = {'id': 'o1', 'product_id': 'a', 'field': 'weight', 'status': 'unchecked'}
        state = merge({}, transfer(products=packet()['products'], observations=[original]))
        for change in ({'product_id': 'b'}, {'field': 'price'}):
            with self.assertRaises(ValueError):
                merge(state, transfer('t2', 1, observations=[dict(original, id='o2', corrects='o1', **change)]))
        with self.assertRaises(ValueError):
            merge(state, transfer('t2', 1, offers=[{'id': 'offer'}]))

    def test_digest_and_product_history(self):
        state = merge({}, transfer(products=packet()['products']))
        state = merge(state, transfer('t2', 1, products=[{'id': 'a', 'variant': 'UK', 'before': {'variant': '20 L'}}]))
        self.assertEqual(len(state['transfers'][0]['sha256']), 64)
        self.assertNotIn('payload', state['transfers'][0])
        self.assertEqual(state['product_history'][0]['before'], {'variant': '20 L'})
        self.assertEqual(state['product_history'][0]['after'], {'variant': 'UK'})

    def test_save_retry_and_failed_replace(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'project.json'
            first = transfer(products=packet()['products'])
            state = save_project(path, first, 0)
            with patch('scripts.exchange.os.replace', side_effect=OSError('failure')):
                self.assertEqual(save_project(path, first, 0), state)
                with self.assertRaises(OSError):
                    save_project(path, transfer('t2', 1), 1)
            self.assertEqual(json.loads(path.read_text()), state)
            with self.assertRaises(ValueError):
                save_project(path, transfer('t3', 1), 0)

if __name__ == '__main__':
    unittest.main()

class SnapshotSafetyTests(unittest.TestCase):
    def test_snapshot_projection_preserves_input_and_write_strictness(self):
        from scripts.exchange import as_packet
        state = merge({}, transfer(products=packet()['products']))
        state = merge(state, transfer('edit', 1, products=[dict(id='a', variant='EU', before={'variant':'20 L'})]))
        original = copy.deepcopy(state)
        portable = as_packet(state)
        self.assertEqual(state, original)
        self.assertEqual(portable['products'], state['products'])
        self.assertNotIn('product_history', portable)
        self.assertEqual(as_packet(dict(portable, transfer_id='snapshot', base_revision=9)), portable)
        with self.assertRaisesRegex(ValueError, 'unsupported'):
            as_packet(dict(state, unexpected=[]))
        with self.assertRaisesRegex(ValueError, 'unsupported'):
            merge({}, state)
        with self.assertRaisesRegex(ValueError, 'future'):
            merge({}, transfer(base=9, products=packet()['products']))

    def test_identity_change_dependencies_and_stale_evidence(self):
        state = merge({}, transfer(products=packet()['products']))
        observation = dict(id='o',product_id='a',field='weight',status='unchecked')
        edit = transfer('edit',1,products=[dict(id='a',variant='EU',before={'variant':'20 L'})])
        populated = merge(state, transfer('evidence',1,observations=[observation]))
        with self.assertRaisesRegex(ValueError, 'new product ID'):
            merge(populated, edit)
        changed = merge(state, edit)
        with self.assertRaisesRegex(ValueError, 'stale dependent'):
            merge(changed, transfer('old-evidence',1,observations=[observation]))
        self.assertEqual(len(merge(changed, transfer('fresh',2,observations=[observation]))['observations']),1)

    def test_correction_cycles_and_malformed_links(self):
        for collection in ('sources','observations','attempts'):
            base = {'sources':dict(location='supplied:s',text='x',date='today'),
                    'observations':dict(product_id='a',field='x',status='unchecked'),
                    'attempts':dict(scope='x',outcome='none',date='today')}[collection]
            for predecessor in ([], {}, 3, None, 'missing'):
                with self.assertRaisesRegex(ValueError, 'invalid'):
                    merge({},transfer(products=packet()['products'], **{collection:[dict(base,id='x',corrects=predecessor)]}))
            with self.assertRaisesRegex(ValueError, 'cycle'):
                merge({},transfer(products=packet()['products'], **{collection:[dict(base,id='x',corrects='y'),dict(base,id='y',corrects='x')]}))

    def test_negative_identity_and_unknown_variant(self):
        from scripts.exchange import exact_evidence
        product=dict(id='a',name='x',variant='EU')
        for variant in ('', ' ', 'unknown', ' UNKNOWN ', 'unconfirmed', None):
            self.assertFalse(exact_evidence(dict(product,variant=variant),{}))
        self.assertFalse(exact_evidence(dict(product,exact_variant=False),{}))
        for flag in ('identity_confirmed','exact_variant'):
            self.assertFalse(exact_evidence(product,{flag:False}))

class CorrectionContextTests(unittest.TestCase):
    def test_scope_changes_preserve_previous_measurement(self):
        from scripts.exchange import current_observations
        base=dict(id='old',product_id='a',field='mass',conditions='loaded',variant='EU',load=5,load_unit='kg',related_version=False)
        for field,value in [('load',6),('load_unit','lb'),('related_version',True),('variant','US')]:
            correction=dict(base,id='new',corrects='old',**{field:value})
            self.assertEqual(len(current_observations([base,correction])),2)
        correction=dict(base,id='new',corrects='old',date='tomorrow',source_id='new-source',value=6)
        self.assertEqual(current_observations([base,correction]),[correction])
        for malformed in ([],{},None,5,'missing'):
            self.assertEqual(len(current_observations([base,dict(base,id='new',corrects=malformed)])),2)

    def test_price_scope_and_valid_correction(self):
        from scripts.exchange import current_observations
        base=dict(id='old',product_id='a',field='price',variant='EU',offer_id='offer',seller='seller',
                  status='unchecked',market='EU',currency='EUR',condition='new',terms='single',kind='offer',quantity=1,unit='item')
        for field,value in [('market','US'),('condition','used'),('kind','estimate')]:
            correction=dict(base,id='new',corrects='old',**{field:value})
            self.assertEqual(len(current_observations([base,correction])),2)
        for field,value in [('currency','USD'),('terms','membership'),('quantity',2),('unit','pack')]:
            correction=dict(base,id='new',corrects='old',**{field:value})
            self.assertEqual(current_observations([base,correction]),[correction])
        correction=dict(base,id='new',corrects='old',value=9,date='tomorrow')
        self.assertEqual(current_observations([base,correction]),[correction])


class AuthorityCorrectionTests(unittest.TestCase):
    def test_authority_requires_same_location_at_every_hop(self):
        from scripts.exchange import allowed_origin_sources
        p=dict(version=1,task={'restrictions':{'origin_source_ids':['s']}},sources=[
            dict(id='s',location='https://allowed.example/catalogue'),
            dict(id='same',location='https://allowed.example/catalogue',corrects='s'),
            dict(id='other',location='https://outside.example/catalogue',corrects='same'),
            dict(id='back',location='https://allowed.example/catalogue',corrects='other')])
        self.assertEqual(allowed_origin_sources(p),{'s','same'})
        p['task']['restrictions']['origin_source_ids'].append('other')
        self.assertEqual(allowed_origin_sources(p),{'s','same','other'})

    def test_identified_offer_correction_retracts_wrong_terms_even_unchecked(self):
        from scripts.exchange import current_observations
        old=dict(id='old',product_id='a',field='price',kind='offer',status='verified',identity='confirmed',variant='EU',seller='shop',offer_id='offer',market='EU',currency='EUR',condition='new',quantity=1,terms='single',unit='item',value=10)
        for field,value in [('quantity',2),('terms','membership'),('unit','pack'),('currency','USD')]:
            new=dict(old,id='new',corrects='old',status='unchecked',**{field:value})
            self.assertEqual(current_observations([old,new]),[new])
        for changes in ({'offer_id':'pack'},{'seller':'other'},{'variant':'US'},{'market':'US'},{'load':5},{'related_version':True}):
            new=dict(old,id='new',corrects='old',quantity=2,**changes)
            self.assertEqual(len(current_observations([old,new])),2)
        new=dict(old,id='pack',quantity=2)
        self.assertEqual(current_observations([old,new]),[old,new])

class IdentityCorrectionPortabilityTests(unittest.TestCase):
    def test_unconfirmed_correction_keeps_exact_parent_and_retractions_work(self):
        from scripts.exchange import current_observations
        old=dict(id='old',product_id='a',field='fit',variant='EU',identity='confirmed',status='verified',value=True)
        measured=dict(old,load=0)
        invalid=dict(measured,id='new',corrects='old',load=False)
        self.assertEqual(current_observations([measured,invalid]),[measured,invalid])
        for metadata in ({'identity':'unconfirmed'},{'identity_confirmed':False},{'exact_variant':False}):
            correction=dict(old,id='new',corrects='old',value=False,**metadata)
            self.assertEqual(current_observations([old,correction]),[old,correction])
            last=dict(old,id='last',corrects='new',value=False)
            self.assertIn(old,current_observations([old,correction,last]))
        for status in ('verified','unchecked'):
            correction=dict(old,id='new',corrects='old',value=False,status=status)
            self.assertEqual(current_observations([old,correction]),[correction])

    def test_unrelated_measurement_cannot_retract_evidence(self):
        from scripts.exchange import current_observations
        measured=dict(id='original',product_id='a',field='mass',unit='g',rule='limit',value=900,status='verified')
        for change in ({'rule':'preference'},{'unit':'kg'}):
            new=dict(measured,id='new',corrects='original',status='unchecked',**change)
            self.assertEqual(current_observations([measured,new]),[measured,new])

    def test_source_identity_cannot_bridge_authority(self):
        from scripts.exchange import allowed_origin_sources
        for metadata in ({'identity':'unconfirmed'},{'identity_confirmed':False},{'exact_variant':False}):
            p=dict(task={'restrictions':{'origin_source_ids':['root']}},sources=[dict(id='root',location='supplied:catalogue'),dict(id='bridge',location='supplied:catalogue',corrects='root',**metadata),dict(id='last',location='supplied:catalogue',corrects='bridge')])
            self.assertEqual(allowed_origin_sources(p),{'root'})

    def test_read_import_without_fcntl_and_explicit_write_error(self):
        import builtins
        import importlib.util
        original_import=builtins.__import__
        def without_fcntl(name,*args,**kwargs):
            if name=='fcntl':raise ImportError('not installed')
            return original_import(name,*args,**kwargs)
        with patch('builtins.__import__',side_effect=without_fcntl):
            spec=importlib.util.spec_from_file_location('portable_exchange',Path(__file__).resolve().parents[1]/'scripts/exchange.py')
            module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
            self.assertEqual(module.as_packet(packet()),packet())
            with self.assertRaisesRegex(RuntimeError,'unsupported'):
                module.save_project('/unused/project.json',transfer(),0)

class JsonPayloadEqualityTests(unittest.TestCase):
    def test_nested_false_zero_is_changed_record(self):
        for collection,row in [('observations',dict(id='o',product_id='a',field='fit',status='unchecked',value={'nested':[False]})),
                               ('sources',dict(id='s',location='supplied:s',text='x',date='today',metadata={'nested':[False]}))]:
            state=merge({},transfer(products=packet()['products'],**{collection:[row]}))
            changed=copy.deepcopy(row)
            changed['value' if collection=='observations' else 'metadata']['nested'][0]=0
            with self.assertRaisesRegex(ValueError,'record ID reused'):
                merge(state,transfer('next',1,**{collection:[changed]}))

    def test_task_and_stale_before_are_type_sensitive(self):
        task=dict(outcome='test',restrictions={'flag':[False]},effort={},authorized_exclusions=[])
        state=merge({},transfer(products=[dict(id='a',name='x',variant='EU',metadata={'flag':False})],task=task))
        changed=copy.deepcopy(task);changed['restrictions']['flag']=[0]
        with self.assertRaisesRegex(ValueError,'task is immutable'):
            merge(state,transfer('task',1,task=changed))
        with self.assertRaisesRegex(ValueError,'stale conflicting'):
            merge(state,transfer('before',1,products=[dict(id='a',metadata={'flag':True},before={'metadata':{'flag':0}})]))
        valid=transfer('valid',1,products=[dict(id='a',metadata={'flag':0},before={'metadata':{'flag':False}})])
        self.assertEqual(merge(state,valid)['products'][0]['metadata'],{'flag':0})

class ProductAwareCorrectionTests(unittest.TestCase):
    def test_known_product_normalizes_implicit_exact_identity(self):
        from scripts.exchange import current_observations
        product=dict(id='a',name='x',variant='EU',identity_confirmed=True)
        old=dict(id='old',product_id='a',field='mass',status='unchecked',unit='kg')
        new=dict(old,id='new',corrects='old',variant='EU',related_version=False)
        self.assertEqual(current_observations([old,new],[product]),[new])
        self.assertEqual(current_observations([old,new]),[old,new])
        reverse=dict(old,id='new',corrects='old')
        explicit=dict(old,variant='EU',related_version=False)
        self.assertEqual(current_observations([explicit,reverse],[product]),[reverse])
        for variant in ('unknown','',None):
            self.assertEqual(current_observations([old,new],[dict(product,variant=variant)]),[old,new])

    def test_unconfirmed_and_different_claims_never_retire(self):
        from scripts.exchange import current_observations
        product=dict(id='a',name='x',variant='EU')
        old=dict(id='old',product_id='a',field='mass',status='unchecked',unit='kg',load=5,load_unit='kg')
        for extra in ({'variant':'US'},{'identity':'unconfirmed'},{'identity_confirmed':False},{'exact_variant':False},{'related_version':True},{'conditions':'loaded'},{'condition':'used'},{'load':6},{'unit':'g'},{'rule':'other'}):
            new=dict(old,id='new',corrects='old',variant='EU');new.update(extra)
            self.assertEqual(current_observations([old,new],[product]),[old,new],extra)
        for extra in ({'identity':'unconfirmed'},{'exact_variant':False},{'related_version':True}):
            parent=dict(old,**extra)
            new=dict(old,id='new',corrects='old',variant='EU')
            self.assertEqual(current_observations([parent,new],[product]),[parent,new])

    def test_implicit_identified_offer_retraction_uses_product(self):
        from scripts.exchange import current_observations
        product=dict(id='a',name='x',variant='EU')
        old=dict(id='old',product_id='a',field='price',status='verified',kind='offer',seller='shop',offer_id='offer',quantity=1,terms='single')
        new=dict(old,id='new',corrects='old',variant='EU',quantity=2,terms='pack',status='unchecked')
        self.assertEqual(current_observations([old,new],[product]),[new])
        self.assertEqual(current_observations([old,new]),[old,new])
        self.assertEqual(current_observations([old,dict(new,offer_id='pack')],[product]),[old,dict(new,offer_id='pack')])
