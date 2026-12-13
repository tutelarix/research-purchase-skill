import copy
import json
import importlib.util
import sys
import unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('discovery', ROOT / 'skills/purchase-discovery/scripts/discovery.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def source(identifier='s', pages=None, inspected=None):
    return dict(id=identifier, location='supplied:'+identifier, text='Catalogue', date='2026-12-12',
                discovery=dict(relevant=True, in_scope=True, pages=pages, inspected_pages=inspected or []))


def packet():
    return dict(version=1, products=[dict(id='a', name='Example', variant='EU')],
                sources=[source(pages=['p1','p2'], inspected=['p1','p1'])])


class DiscoveryTests(unittest.TestCase):
    def test_decisive_price_respects_saved_scope_and_offer_requirements(self):
        p = json.loads((ROOT / 'tests/fixtures/offers.json').read_text())
        p['task']['discovery'] = {'decisive_fields': ['price']}
        p['task']['offer_scope'] = {'market': 'UA'}
        p['products'] = p['products'][:1]
        p['products'][0].update(identity_confirmed=True, origin_source_ids=['s4'])
        p['sources'] = [s for s in p['sources'] if s['id'] in ('s1', 's4')]
        next(s for s in p['sources'] if s['id'] == 's4')['discovery'] = dict(relevant=True, in_scope=True, pages=['p1'],
            inspected_pages=['p1'], listings={'item': 'A'}, listing_count=1)
        foreign = next(o for o in p['observations'] if o['id'] == 'o4')
        valid = copy.deepcopy(next(o for o in p['observations'] if o['id'] == 'o1'))
        p['observations'] = [foreign]
        self.assertEqual(module.reconcile_search(p, [])['priority_checks'],
                         [dict(product_id='A', fields=['price'])])
        p['observations'].append(valid)
        self.assertEqual(module.reconcile_search(p, [])['priority_checks'], [])
        p['task']['restrictions']['sellers'] = []
        self.assertEqual(module.reconcile_search(p, [])['priority_checks'],
                         [dict(product_id='A', fields=['price'])])

    def test_coverage_stop_and_unknown_denominator(self):
        p = packet()
        p['task'] = dict(outcome='expand', restrictions={}, effort={'buyer_stop':True}, authorized_exclusions=[])
        r = module.reconcile_search(p, [])
        self.assertEqual((r['coverage']['inspected'], r['coverage']['known_pages']), (1,2))
        finding = dict(version=1, products=[dict(id='b',name='New',variant='UK',origin_source_ids=['s2'])], sources=[source('s2')])
        r = module.reconcile_search(p, [finding])
        self.assertEqual(r['coverage']['unknown_denominator_sources'], ['s2'])
        self.assertEqual([x['id'] for x in r['new_candidates']], ['b'])
        self.assertTrue(any(x['product_id']=='b' for x in r['follow_up']))

    def test_new_known_source_lowers_coverage_replay_and_identity(self):
        p = packet()
        f = dict(version=1,sources=[source('s2',['q1','q2'],[])],products=[dict(id='b',name='Example',variant='US')])
        r = module.reconcile_search(p,[f,f])
        self.assertEqual(r['coverage']['fraction'], .25)
        self.assertEqual(len(r['packet']['products']),2)
        self.assertEqual(module.reconcile_search(r['packet'],[f])['packet'],r['packet'])
        with self.assertRaises(ValueError): module.reconcile_search(p,[dict(version=1,products=[dict(id='a',name='Example',variant='US')])])

    def test_scoped_criterion_and_unknown(self):
        p = packet()
        p['observations']=[dict(id='o',product_id='a',field='fit',status='verified',value=False,source_id='s',date='2026-12-12',identity='confirmed',rule='must-fit')]
        decision=dict(id='d',kind='criterion',buyer_words='Must fit',product_ids=['a'],fields=['fit'],rule='must-fit',status='active',predecessor=None,observation_ids=['o'])
        p['decisions']=[decision]
        self.assertEqual(module.reconcile_search(p,[])['exclusions'][0]['product_id'],'a')
        p['observations'][0]['status']='unchecked'
        self.assertEqual(module.reconcile_search(p,[])['exclusions'],[])

    def test_origins_separate_support_and_duplicates(self):
        p=packet()
        p['products'][0]['origin_source_ids']=['s']
        p['task']=dict(outcome='more like these', restrictions={'origin_source_ids':['s'],'supplied_data_only':True},effort={},authorized_exclusions=[])
        f=dict(version=1,sources=[dict(id='maker',location='supplied:maker',text='Exact EU spec',date='2026-12-12')],observations=[dict(id='spec',product_id='a',field='mass',status='verified',value=1,source_id='maker',date='2026-12-12')],products=[dict(id='b',name='Example',variant='EU',identity_confirmed=True)])
        p['products'][0]['identity_confirmed']=True
        r=module.reconcile_search(p,[f])
        self.assertEqual(len(r['packet']['observations']),1)
        self.assertEqual(r['duplicates'],[dict(product_id='b',same_as='a')])
        self.assertEqual(r['exclusions'],[])

    def test_restricted_origins_coverage_and_presented_candidates(self):
        p=packet()
        p['products'][0]['origin_source_ids']=['s']
        p['task']=dict(outcome='expand',restrictions={'origin_source_ids':['s']},effort={},authorized_exclusions=[])
        maker=source('maker',['maker-page'],['maker-page'])
        f=dict(version=1,sources=[maker],products=[dict(id='b',name='New',variant='EU',origin_source_ids=['maker'])],
               observations=[dict(id='spec',product_id='a',field='mass',status='verified',value=1,source_id='maker',date='2026-12-12')])
        r=module.reconcile_search(p,[f])
        self.assertEqual((r['coverage']['inspected'],r['coverage']['known_pages']),(1,2))
        self.assertEqual(r['new_candidates'],[])
        self.assertEqual(len(r['packet']['products']),2)
        self.assertEqual(len(r['packet']['observations']),1)
        self.assertTrue(any(x['product_id']=='b' for x in r['follow_up']))
        correction=source('s-new',['p1','p2','p3'],['p1'])
        correction['corrects']='s'
        correction['location']='supplied:s'
        r=module.reconcile_search(p,[dict(version=1,sources=[correction],products=[dict(id='c',name='New',variant='UK',origin_source_ids=['s-new'])])])
        self.assertEqual(r['coverage']['known_pages'],3)
        self.assertEqual([x['id'] for x in r['new_candidates']],['c'])
        removal=dict(id='remove',kind='buyer_removal',buyer_words='Remove c',product_ids=['c'],fields=[],rule='remove',status='active',predecessor=None)
        r=module.reconcile_search(r['packet'],[dict(version=1,products=[dict(id='d',name='Another',variant='UK',origin_source_ids=['s'])],decisions=[dict(removal,id='remove-d',product_ids=['d'])])])
        self.assertEqual(r['new_candidates'],[])
        self.assertTrue(any(x['product_id']=='d' for x in r['exclusions']))

if __name__=='__main__': unittest.main()

class PersistedDiscoveryTests(unittest.TestCase):
    def test_saved_project_and_unresolved_origin(self):
        import copy
        from exchange import merge
        p=packet()
        state=merge({},dict(p,transfer_id='first',base_revision=0))
        state=merge(state,dict(version=1,transfer_id='edit',base_revision=1,products=[dict(id='a',variant='UK',before={'variant':'EU'})]))
        original=copy.deepcopy(state)
        self.assertEqual(module.reconcile_search(state,[])['packet']['products'],state['products'])
        self.assertEqual(state,original)
        p['task']=dict(outcome='expand',restrictions={'origin_source_ids':['missing']},effort={},authorized_exclusions=[])
        result=module.reconcile_search(p,[dict(version=1,products=[dict(id='b',name='New',variant='EU',identity_confirmed=True,origin_source_ids=['missing'])])])
        self.assertEqual(result['new_candidates'],[])
        self.assertTrue(any(x['product_id']=='b' and 'missing' in x['reason'] for x in result['follow_up']))
        self.assertEqual(result['packet']['products'][-1]['origin_source_ids'],['missing'])

class CorrectionScopeTests(unittest.TestCase):
    def test_other_variant_correction_preserves_exact_counterevidence(self):
        p=packet()
        def observation(identifier,value,**extras):
            return dict(id=identifier,product_id='a',field='fit',status='verified',value=value,
                        source_id='s',date='2026-12-12',identity='confirmed',rule='must-fit',variant='EU',**extras)
        p['observations']=[observation('pass',True),observation('fail',False)]
        p['decisions']=[dict(id='d',kind='criterion',buyer_words='Must fit',product_ids=['a'],fields=['fit'],rule='must-fit',status='active',predecessor=None,observation_ids=['fail'])]
        correction=dict(p['observations'][0],id='us',variant='US',value=False,corrects='pass')
        result=module.reconcile_search(p,[dict(version=1,observations=[correction])])
        self.assertEqual(result['exclusions'],[])
        correction=dict(correction,id='eu',variant='EU')
        result=module.reconcile_search(p,[dict(version=1,observations=[correction])])
        self.assertEqual(result['exclusions'][0]['observation_ids'],['fail'])

class ContradictionFollowUpTests(unittest.TestCase):
    def complete_packet(self):
        p=packet()
        p['products'][0]['identity_confirmed']=True
        p['sources'][0]['discovery']['inspected_pages']=['p1','p2']
        p['observations']=[dict(id='one',product_id='a',field='mass',status='verified',value=10,source_id='s',date='today',variant='EU',conditions='dry',unit='kg'),
                           dict(id='two',product_id='a',field='mass',status='verified',value=12,source_id='s',date='today',variant='EU',conditions='dry',unit='kg')]
        return p

    def test_distinct_verified_measurements_are_follow_up_with_ids(self):
        import copy
        p=self.complete_packet(); original=copy.deepcopy(p)
        result=module.reconcile_search(p,[])
        conflict=[x for x in result['follow_up'] if x['reason']=='conflicting verified measurements']
        self.assertEqual(conflict[0]['observation_ids'],['one','two'])
        self.assertEqual(result['packet']['observations'],original['observations'])
        self.assertIn('Further checks',result['search_value'])

    def test_noncomparable_measurements_do_not_create_conflict_check(self):
        for changes in ({'conditions':'loaded'},{'load':5},{'unit':'g'},{'variant':'US'},{'related_version':True}):
            p=self.complete_packet();p['observations'][1].update(changes)
            result=module.reconcile_search(p,[])
            self.assertFalse(any(x['reason']=='conflicting verified measurements' for x in result['follow_up']))
        p=self.complete_packet()
        for i,o in enumerate(p['observations']):o.update(field='price',seller=str(i),offer_id=str(i))
        self.assertEqual(module.reconcile_search(p,[])['follow_up'],[])

    def test_negative_identity_flags_remain_unconfirmed(self):
        for flag in ('identity_confirmed','exact_variant'):
            p=self.complete_packet();p['observations'][1][flag]=False
            result=module.reconcile_search(p,[])
            self.assertTrue(any(x.get('observation_id')=='two' and x['reason']=='exact variant identity unconfirmed' for x in result['follow_up']))
            self.assertFalse(any(x['reason']=='conflicting verified measurements' for x in result['follow_up']))
            p['products'][0][flag]=False
            result=module.reconcile_search(p,[])
            self.assertTrue(any(x.get('product_id')=='a' and 'observation_id' not in x and x['reason']=='exact variant identity unconfirmed' for x in result['follow_up']))

class SourceCorrectionAuthorityTests(unittest.TestCase):
    def test_cross_location_correction_retains_original_coverage(self):
        p=packet()
        p['task']=dict(outcome='expand',restrictions={'origin_source_ids':['s']},effort={},authorized_exclusions=[])
        other=source('other',['q'],['q']);other['corrects']='s'
        back=source('back',['r'],['r']);back.update(corrects='other',location='supplied:s')
        finding=dict(version=1,sources=[other,back],products=[dict(id='b',name='Other',variant='EU',origin_source_ids=['other']),dict(id='c',name='Back',variant='EU',origin_source_ids=['back'])])
        result=module.reconcile_search(p,[finding])
        self.assertEqual(result['coverage']['known_pages'],2)
        self.assertEqual(result['coverage']['inspected'],1)
        self.assertEqual(result['new_candidates'],[])
        self.assertEqual(len(result['packet']['sources']),3)
        self.assertEqual({x['product_id'] for x in result['follow_up']},{'a','b','c'})

class PriceDateConflictTests(unittest.TestCase):
    def test_distinct_dates_are_history_same_date_remains_conflict(self):
        p=ContradictionFollowUpTests().complete_packet()
        for o in p['observations']:o.update(field='price',seller='shop',offer_id='offer',date='2026-12-11')
        p['observations'][1]['date']='2026-12-12'
        result=module.reconcile_search(p,[])
        self.assertEqual(result['follow_up'],[])
        p['observations'][1].update(date='2026-12-11',quantity=1.0)
        result=module.reconcile_search(p,[])
        self.assertEqual(result['follow_up'][0]['observation_ids'],['one','two'])

class StoredRevisionCoverageTests(unittest.TestCase):
    def test_saved_revision_and_receipts_preserved_for_replay(self):
        import copy
        from exchange import merge
        p=packet()
        state=merge({},dict(p,transfer_id='initial',base_revision=0))
        for revision in range(1,7):
            state=merge(state,dict(version=1,transfer_id='tick-'+str(revision),base_revision=revision))
        finding=dict(version=1,transfer_id='next',base_revision=7,products=[dict(id='b',name='New',variant='EU')])
        original=copy.deepcopy(state)
        result=module.reconcile_search(state,[finding])
        self.assertEqual(state,original)
        self.assertEqual(len(result['packet']['products']),2)
        accepted=merge(state,finding)
        self.assertEqual(module.reconcile_search(accepted,[finding])['packet'],result['packet'])
        self.assertNotIn('revision',result['packet'])
        self.assertNotIn('transfers',result['packet'])
        malformed=copy.deepcopy(accepted);malformed['observations']=[dict(id='broken',product_id='missing',field='x',status='unchecked')]
        with self.assertRaisesRegex(ValueError,'unknown observation product'):
            module.reconcile_search(malformed,[finding])
        malformed=copy.deepcopy(accepted);malformed['sources'][0]['text']=' '
        with self.assertRaisesRegex(ValueError,'nonblank'):
            module.reconcile_search(malformed,[])

    def test_union_inspections_removes_duplicate_unexplored_pages(self):
        p=packet();p['sources'][0]['discovery'].update(pages=['shared'],inspected_pages=['shared'])
        p['sources'].append(source('second',['shared','remaining'],[]))
        result=module.reconcile_search(p,[])
        self.assertEqual(result['coverage']['fraction'],.5)
        self.assertEqual([(x['source_id'],x.get('page')) for x in result['unexplored']],[('second','remaining')])
        p['sources'][1]['discovery']['pages']=['shared']
        result=module.reconcile_search(p,[])
        self.assertEqual(result['coverage']['fraction'],1)
        self.assertEqual(result['unexplored'],[])
        p['sources'].append(source('unknown',None,[]))
        self.assertEqual(module.reconcile_search(p,[])['unexplored'][0]['reason'],'catalogue denominator unknown')

class PartialMapInspectionTests(unittest.TestCase):
    def test_partial_map_shared_inspection_counts_only_known_pages(self):
        p=packet()
        p['sources'][0]['discovery'].update(pages=['shared'],inspected_pages=[])
        p['sources'].append(source('partial',None,['shared','outside']))
        result=module.reconcile_search(p,[])
        self.assertEqual((result['coverage']['known_pages'],result['coverage']['inspected'],result['coverage']['fraction']),(1,1,1))
        self.assertEqual(result['coverage']['unknown_denominator_sources'],['partial'])
        self.assertEqual(result['unexplored'],[dict(source_id='partial',reason='catalogue denominator unknown',next_check='Map in-scope catalogue pages')])
        p['sources'][0]['discovery']['pages']=[]
        result=module.reconcile_search(p,[])
        self.assertEqual(result['coverage']['inspected'],0)
        self.assertIsNone(result['coverage']['fraction'])

    def test_skipped_sources_and_out_of_bound_inspections_do_not_count(self):
        for kind in ('irrelevant','out-of-scope','disallowed','superseded','mapped-outside'):
            p=packet()
            p['sources'][0]['discovery'].update(pages=['shared'],inspected_pages=[])
            candidate=source('partial',None,['shared'])
            if kind=='irrelevant':candidate['discovery']['relevant']=False
            elif kind=='out-of-scope':candidate['discovery']['in_scope']=False
            elif kind=='disallowed':
                p['task']=dict(outcome='expand',restrictions={'origin_source_ids':['s']},effort={},authorized_exclusions=[])
            elif kind=='superseded':
                replacement=source('replacement',None,[]);replacement.update(location=candidate['location'],corrects='partial')
                p['sources'].append(replacement)
            else:candidate['discovery']['pages']=['different']
            p['sources'].append(candidate)
            result=module.reconcile_search(p,[])
            self.assertEqual(result['coverage']['inspected'],0,kind)
            self.assertTrue(any(x.get('page')=='shared' for x in result['unexplored']),kind)

class ImplicitRevisionAndMapTests(unittest.TestCase):
    def changed_state(self):
        from exchange import merge
        state=merge({},dict(packet(),transfer_id='initial',base_revision=0))
        return merge(state,dict(version=1,transfer_id='identity',base_revision=1,products=[dict(id='a',variant='UK',before={'variant':'EU'})]))

    def test_implicit_current_base_replay_and_explicit_stale_rejection(self):
        from exchange import merge
        state=self.changed_state()
        finding=dict(version=1,observations=[dict(id='o',product_id='a',field='mass',status='unchecked',variant='UK')])
        accepted=module._apply(state,finding)
        self.assertEqual(accepted['revision'],3)
        later=merge(accepted,dict(version=1,transfer_id='later',base_revision=3))
        self.assertEqual(module._apply(later,finding),later)
        self.assertEqual(module.reconcile_search(state,[finding])['packet']['observations'],finding['observations'])
        with self.assertRaisesRegex(ValueError,'stale dependent'):
            module._apply(state,dict(finding,base_revision=1))
        with self.assertRaisesRegex(ValueError,'stale observation variant'):
            module._apply(state,dict(version=1,observations=[dict(finding['observations'][0],variant='EU')]))
        related=dict(version=1,observations=[dict(finding['observations'][0],variant='US',related_version=True)])
        self.assertEqual(module._apply(state,related)['observations'],related['observations'])
        explicit=dict(finding,transfer_id='explicit',base_revision=2)
        accepted=module._apply(state,explicit)
        with self.assertRaisesRegex(ValueError,'transfer ID reused'):
            module._apply(accepted,dict(explicit,base_revision=3))

    def test_citation_preserves_map_and_later_map_replaces_through_chain(self):
        p=packet();p['sources'][0]['discovery'].update(pages=['p1'],inspected_pages=['p1'])
        citation=dict(id='cite',location='supplied:s',text='corrected citation',date='today',corrects='s')
        result=module.reconcile_search(p,[dict(version=1,sources=[citation])])
        self.assertEqual((result['coverage']['known_pages'],result['coverage']['inspected']),(1,1))
        replacement=source('next',['p1','p2'],['p1']);replacement.update(location='supplied:s',corrects='cite')
        result=module.reconcile_search(p,[dict(version=1,sources=[citation,replacement])])
        self.assertEqual([x['source_id'] for x in result['coverage']['sources']],['next'])
        self.assertEqual(result['coverage']['known_pages'],2)
        replacement['discovery']['in_scope']=False
        self.assertEqual(module.reconcile_search(p,[dict(version=1,sources=[citation,replacement])])['coverage']['known_pages'],0)
        for metadata in ({'location':'supplied:other'},{'identity':'unconfirmed'},{'exact_variant':False}):
            bridge=dict(citation,**metadata)
            result=module.reconcile_search(p,[dict(version=1,sources=[bridge,replacement])])
            self.assertEqual([x['source_id'] for x in result['coverage']['sources']],['s'])

class OfferFieldFollowUpTests(unittest.TestCase):
    def test_custom_offer_field_dates_and_null_single_quantity(self):
        p=ContradictionFollowUpTests().complete_packet()
        for o in p['observations']:
            o.update(field='delivered_price',kind='offer',offer_id='same',seller='shop',terms='single unit; no membership',date='today')
        p['observations'][0]['quantity']=None
        p['observations'][1]['quantity']=1
        result=module.reconcile_search(p,[])
        self.assertEqual(result['follow_up'][0]['observation_ids'],['one','two'])
        p['observations'][1]['date']='tomorrow'
        self.assertEqual(module.reconcile_search(p,[])['follow_up'],[])


class PossibleDuplicateIdentityTests(unittest.TestCase):
    def test_reintroduced_removed_model_keeps_stable_ids_and_raw_packet(self):
        import copy
        p=packet()
        p['products'][0].update(id='z',name=' Example  Model ',identity_confirmed=True)
        p['decisions']=[dict(id='remove',kind='buyer_removal',buyer_words='Remove z',product_ids=['z'],fields=[],rule='remove',status='active',predecessor=None)]
        new=dict(id='a',name='example model',variant=' eu ',identity_confirmed=True)
        original=copy.deepcopy(p)
        result=module.reconcile_search(p,[dict(version=1,products=[new])])
        self.assertEqual(result['duplicates'],[dict(product_id='a',same_as='z')])
        self.assertEqual(result['new_candidates'],[])
        self.assertEqual([x['product_id'] for x in result['exclusions']],['z'])
        self.assertTrue(any(x.get('same_as')=='z' and x['reason']=='possible duplicate identity' for x in result['follow_up']))
        self.assertEqual(result['packet']['products'],original['products']+[new])
        self.assertEqual(p,original)

    def test_conflicting_known_fields_and_unconfirmed_identity(self):
        from exchange import possible_duplicates
        base=dict(id='z',name=' Model ',variant=' EU ',brand=' Maker ',sku=' SKU 1 ',market=' UA ')
        same=dict(base,id='a',name='model',variant='eu',brand='maker',sku='sku 1',market='ua',identity_confirmed=False)
        self.assertEqual(possible_duplicates([base,same]),[dict(product_id='a',same_as='z')])
        for field in ('variant','brand','sku','market'):
            self.assertEqual(possible_duplicates([base,dict(same,**{field:'different'})]),[],field)
        self.assertEqual(possible_duplicates([dict(base,brand=None),dict(same,identity='unconfirmed')]),[dict(product_id='a',same_as='z')])

    def test_unknown_old_variant_does_not_block_identified_new_model(self):
        from exchange import possible_duplicates
        old=dict(id='z',name='Model',variant='unknown')
        new=dict(id='a',name='model',variant='EU',identity_confirmed=True)
        self.assertEqual(possible_duplicates([old,new]),[])
        self.assertEqual(possible_duplicates([old,dict(new,variant='unconfirmed')]),[dict(product_id='a',same_as='z')])
        same_sku = [dict(old, sku='same'), dict(new, sku=' SAME ')]
        for products in (same_sku, list(reversed(same_sku))):
            self.assertEqual(possible_duplicates(products), [dict(product_id='z', same_as='a')])
        self.assertEqual(possible_duplicates([dict(old,name=' '),dict(new,name=' ')]),[])

    def test_matching_brand_sku_across_seller_titles(self):
        from exchange import possible_duplicates
        first=dict(id='z',name='Manufacturer Model',variant='EU',brand='Maker',sku='123',market='UA')
        second=dict(first,id='a',name='Seller promotional title',brand=' MAKER ',sku=' 123 ')
        self.assertEqual(possible_duplicates([first,second]),[dict(product_id='a',same_as='z')])
        for field in ('brand','sku','variant','market'):
            self.assertEqual(possible_duplicates([first,dict(second,**{field:'other'})]),[],field)
        self.assertEqual(possible_duplicates([first,dict(second,brand=None)]),[])


class CatalogueCheckTests(unittest.TestCase):
    def test_manifest_identity_counts_and_brand_gaps(self):
        products = {pid: dict(id=pid, name=pid, variant='EU', identity_confirmed=True,
                             origin_source_ids=['s'], brand=brand)
                    for pid, brand in [('a', 'A'), ('b', 'B'), ('x', 'X'), ('d', 'D')]}
        s = source('s', ['page'], ['page'])
        s['discovery'].update(listings={'A': 'a', 'B': 'b', 'C': 'c', 'repeat A': 'a',
                                        'excluded': 'x', 'unknown': None, 'suspect': 'd'},
                              listing_count=8, brands=['A', 'B', 'C'])
        result = module.catalogue_check([s], products, {'x'}, {'d'}, ['A', 'B', 'C'])
        self.assertEqual(result['unique_models'], 2)
        self.assertEqual(result['counts'], dict(included=2, repeated=1, excluded=1, open=3, mapped_listings=7))
        rows = {row['listing_id']: row for row in result['listings']}
        self.assertEqual(rows['repeat A']['status'], 'repeated')
        self.assertEqual(rows['C']['product_id'], 'c')
        reasons = {row['reason'] for row in result['gaps']}
        self.assertTrue({'listing count mismatch', 'product row missing', 'listing identity unknown',
                         'possible duplicate identity', 'planned brand without resolved product',
                         'source brand without resolved product'} <= reasons)

    def test_pages_only_and_borrowed_uninspected_evidence(self):
        p = dict(id='a', variant='EU', identity_confirmed=True, origin_source_ids=['other'], brand='A')
        s = source('s', ['page'], ['page'])
        r = module.catalogue_check([s], {'a': p}, set(), set(), [])
        self.assertEqual(r['unique_models'], 0)
        self.assertEqual({g['reason'] for g in r['gaps']},
                         {'listing manifest unknown', 'listing denominator unknown'})
        s['discovery'].update(listings={'a': 'a'}, listing_count=1)
        r = module.catalogue_check([s], {'a': p}, set(), set(), [])
        self.assertEqual(r['listings'][0]['status'], 'open')
        self.assertEqual(r['gaps'][0]['reason'], 'listing origin unconfirmed')
        p['origin_source_ids'] = ['s']
        s['discovery']['inspected_pages'] = []
        r = module.catalogue_check([s], {'a': p}, set(), set(), [])
        self.assertEqual(r['gaps'][0]['reason'], 'source not inspected')

    def test_corrected_source_preserves_authorized_origin(self):
        s = source('corrected', ['page'], ['page'])
        s['_origin_ids'] = {'old', 'corrected'}
        s['discovery'].update(listings={'a': 'a'}, listing_count=1)
        p = dict(id='a', variant='EU', identity_confirmed=True, origin_source_ids=['old'])
        r = module.catalogue_check([s], {'a': p}, set(), set(), [])
        self.assertEqual(r['unique_models'], 1)
        self.assertNotIn('_origin_ids', r['sources'][0])

class DiscoveryAccountingTests(unittest.TestCase):
    def test_full_pages_missing_card_unavailable_source_and_decisive_fact(self):
        p = packet()
        p['task'] = dict(outcome='find tents', effort='supplied', authorized_exclusions=[],
                         restrictions={'origin_source_ids':['s','blocked','optional']},
                         discovery=dict(source_ids=['s','blocked'], brands=['North','South'],
                                        decisive_fields=['mass','price']))
        p['sources'][0].update(text='A, B, C. Three listings. A costs 90.')
        p['sources'][0]['discovery'].update(inspected_pages=['p1','p2'], listing_count=3,
                                            listings={'A':'a', 'B':'b', 'C':'c'})
        p['products'] = [dict(id=pid, name=pid, variant='EU', brand='North',
                              identity_confirmed=True, origin_source_ids=['s']) for pid in ('b','a')]
        p['observations'] = [dict(id='price-a', product_id='a', field='price', value=90,
                                  status='verified', source_id='s', date='today')]
        p['attempts'] = [dict(id='try', scope='catalogue', source_id='blocked',
                              outcome='inaccessible', date='today')]
        r = module.reconcile_search(p, [])
        self.assertEqual(r['coverage']['fraction'], 1)
        self.assertEqual(r['catalogue']['unique_models'], 2)
        self.assertEqual(r['catalogue']['counts']['open'], 1)
        self.assertTrue(any(g.get('listing_id')=='C' for g in r['catalogue']['gaps']))
        self.assertTrue(any(g.get('brand')=='South' for g in r['catalogue']['gaps']))
        self.assertEqual([g['source_id'] for g in r['unexplored']], ['blocked'])
        self.assertEqual(r['unexplored'][0]['attempt_id'], 'try')
        self.assertEqual(r['priority_checks'], [dict(product_id='a',fields=['mass']),
                                                dict(product_id='b',fields=['mass','price'])])
        extra = dict(p['products'][0], id='c', name='c', brand='South')
        retry = source('blocked', ['p3'], ['p3'])
        retry['discovery'].update(listing_count=0, listings={})
        updated = module.reconcile_search(p, [dict(version=1, products=[extra], sources=[retry])])
        self.assertEqual(updated['catalogue']['gaps'], [])
        self.assertEqual(updated['unexplored'], [])
        self.assertEqual(updated['packet']['attempts'], p['attempts'])
        self.assertEqual(updated['catalogue']['unique_models'], 3)

    def test_permission_alone_is_not_a_plan_and_off_page_cannot_confirm_listing(self):
        p = packet()
        p['task'] = dict(outcome='expand', effort={}, authorized_exclusions=[],
                         restrictions={'origin_source_ids':['s','extra','optional']})
        p['products'][0].update(identity_confirmed=True, origin_source_ids=['s'])
        p['attempts'] = [dict(id='try', scope='extra', outcome='inaccessible', date='today')]
        p['sources'][0]['discovery'].update(inspected_pages=['elsewhere'], listings={'A':'a'}, listing_count=1)
        r = module.reconcile_search(p, [])
        self.assertEqual(r['catalogue']['counts']['open'], 1)
        self.assertEqual([g['source_id'] for g in r['unexplored'] if 'page' not in g], ['extra'])

    def test_outside_seller_cannot_suppress_the_first_authorized_listing(self):
        p = packet()
        p['task'] = dict(outcome='expand', effort={}, authorized_exclusions=[],
                         restrictions={'origin_source_ids':['s']})
        p['sources'].append(source('other', ['p0'], ['p0']))
        p['sources'][0]['discovery'].update(listings={'S-EU':'b'}, listing_count=1)
        p['products'][0].update(identity_confirmed=True, origin_source_ids=['other'])
        permitted = dict(p['products'][0], id='b', origin_source_ids=['s'])
        result = module.reconcile_search(p, [dict(version=1, products=[permitted])])
        self.assertEqual(result['new_candidates'], [permitted])
        self.assertEqual(result['catalogue']['counts']['included'], 1)
        self.assertEqual(result['catalogue']['unique_models'], 1)
        self.assertEqual(len(result['packet']['products']), 2)
