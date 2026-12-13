"""Focused regressions for exact, restricted and current evidence handoffs."""
import copy
import importlib.util
import json
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
for path in ('scripts','skills/purchase-prices/scripts','skills/purchase-compare/scripts',
             'skills/purchase-discovery/scripts','skills/purchase-specs/scripts','skills/purchase-reviews/scripts'):
    sys.path.insert(0,str(ROOT/path))
import compare, discovery, prices, specs, view, reviews

class IntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tents=json.loads((ROOT/'skills/purchase-compare/examples/tents.json').read_text())
        self.offers=json.loads((ROOT/'tests/fixtures/offers.json').read_text())

    def test_tentative_duplicate_cannot_suppress_exact_ranked_candidate(self):
        p = self.tents
        exact = dict(p['products'][0], identity_confirmed=True)
        tentative = dict(exact, id='tentative', identity_confirmed=False)
        p['observations'] = [o for o in p['observations'] if o['product_id'] == exact['id']]
        original_observations = copy.deepcopy(p['observations'])
        for products in ([tentative, exact], [exact, tentative]):
            p['products'] = products
            result = compare.compare(p, {'minimize': 'mass_g'})
            self.assertEqual(result['pick'], exact['id'])
            self.assertEqual(next(r for r in result['rows'] if r['id'] == 'tentative')['possible_duplicate_of'], exact['id'])
            self.assertEqual(p['observations'], original_observations)
            self.assertEqual(len(result['rows']), 2)

    def test_origin_scope_survives_discovery_and_source_correction(self):
        p=self.tents
        p['task']['restrictions']['origin_source_ids']=['fixture']
        for product in p['products']: product['origin_source_ids']=['fixture']
        p['products'][-2]['origin_source_ids']=['other']
        p['sources'].append(dict(p['sources'][0],id='other'))
        result=compare.compare(discovery.reconcile_search(p,[])['packet'],{'minimize':'mass_g'})
        self.assertEqual(result['pick'],'E')
        self.assertEqual(len(result['rows']),len(p['products']))
        self.assertTrue(result['exclusions'])
        p['sources'][-1]['corrects']='fixture'
        old_location=p['sources'][-1]['location']
        p['sources'][-1]['location']='https://different.example/catalogue'
        self.assertEqual(compare.compare(p,{'minimize':'mass_g'})['pick'],'E')
        p['sources'][-1]['location']=old_location
        self.assertEqual(compare.compare(p,{'minimize':'mass_g'})['pick'],'F')
        p['products'][-2].pop('origin_source_ids')
        result=compare.compare(p,{'minimize':'mass_g'})
        self.assertIn('F',result['unplotted'])
        self.assertFalse(result['exclusions'])

    def test_contrary_identity_and_related_evidence_cannot_decide(self):
        p=self.tents
        for changes in ({'variant':'3P'},{'related_version':'UK'}):
            q=copy.deepcopy(p)
            for o in q['observations']:
                if o['product_id']=='F': o.update(changes)
            self.assertEqual(compare.compare(q,{'minimize':'mass_g'})['pick'],'E')
        p['products'][-2]['identity_confirmed']=False
        self.assertEqual(compare.compare(p,{'minimize':'mass_g'})['pick'],'E')
        p['observations'].append(dict(id='wrong',product_id='C',field='fit',status='verified',value=False,source_id='fixture',date='2026-12-12',identity='confirmed',variant='3P',rule='fit'))
        p['decisions']=[dict(id='cut',kind='criterion',buyer_words='Must fit',product_ids=['C'],fields=['fit'],rule='fit',status='active',predecessor=None,observation_ids=['wrong'])]
        for flags in ({'variant':'3P'},{'variant':'2P','related_version':'UK'}):
            p['observations'][-1].update(flags)
            self.assertFalse(compare.compare(p,{'minimize':'mass_g'})['exclusions'])
            self.assertFalse(discovery.reconcile_search(p,[])['exclusions'])
        self.offers['observations'][0]['related_version']='UK'
        self.assertEqual(prices.select_prices(self.offers)['A']['amount'],11600)
        record=dict(id='r',product_id='A',identity='confirmed',related_version='UK')
        self.assertIsNone(reviews.summarize_reviews([record],['A'])['A']['rating'])

    def test_scope_before_minimum_and_currency(self):
        p=self.offers
        p['observations'][1]['date']='2026-12-13'
        result=compare.compare(p,{'minimize':'price','offer_scope':{'date':'2026-12-13'}})
        self.assertEqual(result['rows'][0]['values']['price'],11600)
        self.assertIsNone(compare.compare(p,{'minimize':'price','offer_scope':{'market':'PL'}})['pick'])
        with self.assertRaises(ValueError): compare.compare(p,{'minimize':'price','offer_scope':{'invented':'x'}})
        p['task']['restrictions']['currency']='USD'
        for o in p['observations']: o['currency']='USD'
        self.assertIsNone(compare.compare(p,{'minimize':'price','budget_uah':15000})['pick'])
        html=compare.render_comparison(p,{'minimize':'price'})
        config=json.loads(html.split('<script id="display-config" type="application/json">')[1].split('</script>')[0])
        self.assertEqual(config['fields'][0]['unit'],'USD')

    def test_interactive_and_static_share_conversions_and_conflicts(self):
        old=dict(id='kg',product_id='A',field='mass',status='verified',value=1.85,unit='kg')
        other=dict(old,id='g',value=1850,unit='g')
        packet=dict(version=1,products=[dict(id='A',name='A',variant='EU')],observations=[old,other])
        for amount in (1850,1851):
            other['value']=amount
            page=view.render_view(packet,'Mass',dict(fields=[dict(key='mass',unit='g')]))
            config=json.loads(page.split('id="display-config" type="application/json">')[1].split('</script>')[0])
            fallback=page.split('id="fallback"')[1].split('<script')[0]
            if amount==1850:
                self.assertEqual(fallback.count('1850 g [підтверджено]'),1)
                self.assertIn('1850 g [підтверджено]',view.render_view(packet,'Mass'))
                self.assertEqual(config['display_cells'],[['A','mass','resolved','kg','g',1850]])
            else:
                self.assertIn('Суперечливі дані',fallback)
                self.assertNotIn('підтверджено',fallback)
                self.assertEqual(config['display_cells'],[['A','mass','conflicting']])
            self.assertEqual(json.loads(page.split('id="packet" type="application/json">')[1].split('</script>')[0]),packet)

    def test_malformed_authority_does_not_match_an_observation_by_character(self):
        p=self.tents
        fail=dict(id='f',product_id='C',field='fit',status='verified',value=False,
                  source_id='fixture',date='2026-12-12',identity='confirmed',rule='fit')
        p['observations'].append(fail)
        criterion=dict(id='cut',kind='criterion',buyer_words='Must fit',product_ids=['C'],
                       fields=['fit'],rule='fit',status='active',predecessor=None,observation_ids=['f'])
        for changes,message in [({'observation_ids':'fail'},'observation_ids'),
                                ({'observation_ids':[None]},'observation_ids'),
                                ({'buyer_words':'  '},'buyer wording'),
                                ({'rule':None},'nonblank rule')]:
            p['decisions']=[dict(criterion,**changes)]
            if 'rule' in changes:fail.pop('rule')
            with self.assertRaisesRegex(ValueError,message):discovery.reconcile_search(p,[])
            with self.assertRaisesRegex(ValueError,message):compare.compare(p,{'minimize':'mass_g'})

    def test_specs_retraction_with_explicit_exact_flag(self):
        old=dict(id='old',field='mass',product_id='A',variant='2P',value=2600,unit='g',status='verified')
        check=dict(maximum=2700,unit='g')
        for flag in (True,False):
            update=dict(old,id='new',corrects='old',status='unchecked',related_version=flag)
            result=specs.resolve_field([old,update],check)
            self.assertIs(result['meets'],True if flag else None)
            self.assertEqual(result['observations'],[old,update])

    def test_pack_terms_case_and_spacing(self):
        for terms in ('Pack of 2', '2 Units', 'PACK   OF 2'):
            for kind,quantity in [('offer',1),('offer',2),(None,None),(None,1),(None,2)]:
                with self.subTest(terms=terms,kind=kind,quantity=quantity):
                    packet=copy.deepcopy(self.offers)
                    row=dict(packet['observations'][0],terms=terms)
                    if not kind:row.pop('kind')
                    if quantity is not None:row['quantity']=quantity
                    else:row.pop('quantity',None)
                    packet['observations']=[row]
                    packet['task']['restrictions'].update(terms=terms,quantity=quantity or 1)
                    expected='A' if quantity==2 else None
                    if kind:
                        self.assertEqual(prices.select_prices(packet)['A']['amount'],11000 if expected else None)
                    self.assertEqual(compare.compare(packet,{'minimize':'price'})['pick'],expected)

    def test_optional_exact_metadata_does_not_prevent_withdrawal(self):
        first=self.offers['observations'][0]
        self.offers['observations']=[first,dict(first,id='withdrawn',status='unchecked',corrects=first['id'],related_version=False)]
        self.assertIsNone(prices.select_prices(self.offers)['A']['amount'])
        self.assertIsNone(compare.compare(self.offers,{'minimize':'price'})['pick'])
        p=self.tents
        fail=dict(id='fail',product_id='C',field='fit',status='verified',value=False,
                  source_id='fixture',date='2026-12-12',identity='confirmed',rule='fit')
        p['observations'].append(fail)
        p['decisions']=[dict(id='cut',kind='criterion',buyer_words='Must fit',product_ids=['C'],
            fields=['fit'],rule='fit',status='active',predecessor=None,observation_ids=['fail'])]
        self.assertTrue(compare.compare(p,{'minimize':'mass_g'})['exclusions'])
        self.assertTrue(discovery.reconcile_search(p,[])['exclusions'])
        p['observations'].append(dict(fail,id='retract',status='unchecked',variant='2P',corrects='fail'))
        self.assertFalse(compare.compare(p,{'minimize':'mass_g'})['exclusions'])
        self.assertFalse(discovery.reconcile_search(p,[])['exclusions'])

    def test_fallback_labels_exclusions_and_rejects_boolean_measurements(self):
        p=dict(version=1,products=[dict(id='unique-1',name='A',variant='EU'),dict(id='unique-2',name='B',variant='EU')],
               observations=[dict(id='bad',product_id='unique-1',field='mass',unit='g',status='verified',value=False)])
        page=view.render_view(p,'Mass',dict(exclusions=[dict(id='unique-1',decision_id='R<&')],
                comparison_pending={'unique-2':['origin']}))
        fallback=page.split('id="fallback"')[1].split('<script')[0]
        self.assertIn('unique-1',fallback)
        self.assertIn('unique-2',fallback)
        self.assertIn('Виключено рішенням R&lt;&amp;',fallback)
        self.assertIn('Походження кандидата потребує перевірки',fallback)
        self.assertNotIn('False g',fallback)
        config=json.loads(page.split('id="display-config" type="application/json">')[1].split('</script>')[0])
        self.assertEqual(config['display_cells'][0][2],'unknown')

    def test_same_context_correction_retains_history(self):
        old=dict(id='old',product_id='A',field='mass',status='verified',value=1,unit='g')
        new=dict(old,id='new',corrects='old',value=2000)
        result=specs.resolve_field([old,new],{'unit':'g','maximum':1900})
        self.assertFalse(result['meets'])
        self.assertEqual(result['evidence'],['new'])
        self.assertEqual(result['observations'],[old,new])
        packet=dict(version=1,products=[dict(id='A',name='A',variant='2P')],observations=[old,new])
        html=view.render_view(packet,'Correction')
        fallback=html.split('id="fallback"')[1].split('<script')[0]
        self.assertNotIn('1 g [',fallback)
        self.assertIn('2000 g [',fallback)
        embedded=json.loads(html.split('<script id="packet" type="application/json">')[1].split('</script>')[0])
        self.assertEqual(embedded,packet)

    def test_origin_recovery_does_not_invent_measurement_conditions(self):
        p=self.tents
        p['task']['restrictions']['origin_source_ids']=['fixture']
        for product in p['products']:
            product['origin_source_ids']=['fixture']
        finding=dict(version=1, sources=[dict(p['sources'][0],id='updated',corrects='fixture')],
                     products=[dict(id='X',name='New candidate',variant='2P',origin_source_ids=['updated'])],
                     observations=[dict(id='new-mass',product_id='X',field='mass_g',value=990,unit='g',
                                        status='verified',date='2026-12-12',source_id='updated')])
        def result():
            packet=discovery.reconcile_search(p,[finding])['packet']
            return compare.compare(packet,{'minimize':'mass_g'})
        pending=result()
        self.assertFalse(pending['exclusions'])
        self.assertIn('incomparable_mass_g',pending['rows'][-1]['comparison_pending'])
        self.assertIsNone(pending['pick'])
        finding['observations'][0]['conditions']='comparable fixture'
        self.assertEqual(result()['pick'],'X')

    def test_loaded_view_uses_one_filter_for_fallback_and_browser(self):
        requirement={'load_required':True,'load':5,'load_unit':'kg'}
        packet=dict(version=1,products=[dict(id='P',name='Example',variant='EU')],
                    observations=[dict(id='curb',product_id='P',field='mass',value=2,unit='kg',status='verified'),
                                  dict(id='loaded',product_id='P',field='mass',value=7,unit='kg',status='verified',
                                       load=5,load_unit='kg',corrects='curb')])
        html=view.render_view(packet,'Total',{'fields':[{'key':'mass','requirement':requirement}]})
        fallback=html.split('id="fallback"')[1].split('<script')[0]
        config=json.loads(html.split('<script id="display-config" type="application/json">')[1].split('</script>')[0])
        self.assertEqual(config['inactive_observation_ids'],['curb'])
        self.assertIn('7 kg [',fallback)
        self.assertNotIn('2 kg [',fallback)
        self.assertEqual(json.loads(html.split('id="packet" type="application/json">')[1].split('</script>')[0]),packet)

    def test_saved_offer_scope_in_table_and_comparison(self):
        packet = self.offers
        packet['task']['offer_scope'] = {'market': 'UA', 'currency': 'UAH', 'condition': 'new'}
        scenario = {'minimize': 'price'}
        source = copy.deepcopy(packet)
        result = compare.compare(packet, scenario)
        self.assertEqual(result['pick'], 'A')
        self.assertEqual(result['rows'][0]['values']['price'], 11000)
        self.assertEqual(result['rows'][0]['observation_ids']['price'], ['o1'])
        self.assertIn('B', result['unplotted'])
        for page in (view.render_view(packet, 'Offers'), compare.render_comparison(packet, scenario)):
            fallback = page.split('id="fallback"')[1].split('<script')[0]
            self.assertIn('11000 UAH', fallback)
            self.assertNotIn('11600 UAH', fallback)
            self.assertIn('Ціна за запитом', fallback)
            self.assertEqual(json.loads(page.split('id="packet" type="application/json">')[1].split('</script>')[0]), source)
        narrow = compare.compare(packet, dict(scenario, offer_scope={'offer_id': 'a2'}))
        self.assertEqual(narrow['rows'][0]['values']['price'], 11600)
        with self.assertRaisesRegex(ValueError, 'conflicts with task.offer_scope'):
            compare.compare(packet, dict(scenario, offer_scope={'market': 'PL'}))
        self.assertEqual(source, packet)
        packet['task']['offer_scope'] = {}
        self.assertIsNone(compare.compare(packet, scenario)['pick'])

    def test_repeat_after_removal_stays_visible_without_eligibility_or_inherited_cut(self):
        packet = self.tents
        original = packet['products'][5]
        original['brand'] = 'North'
        action = dict(id='remove', kind='buyer_removal', status='active', buyer_words='Remove F',
                      rule='remove', product_ids=['F'], fields=[], predecessor=None)
        cut = compare.apply_choice(packet, action)
        repeat = dict(original, id='X')
        fact = next(o for o in packet['observations'] if o['id']=='F-mass_g')
        finding = dict(version=1, products=[repeat], observations=[dict(fact, product_id='X', id='X-weight')])
        found = discovery.reconcile_search(cut, [finding])
        self.assertEqual(found['new_candidates'], [])
        state = found['packet']
        for order in (state['products'], list(reversed(state['products']))):
            result = compare.compare(dict(state, products=order), {'minimize': 'mass_g'})
            self.assertEqual(result['pick'], 'E')
            self.assertEqual([e['id'] for e in result['exclusions']], ['F'])
            row = next(r for r in result['rows'] if r['id']=='X')
            self.assertEqual(row['possible_duplicate_of'], 'F')
            self.assertIn('possible_duplicate', row['comparison_pending'])
            self.assertEqual(row['observation_ids']['mass_g'], ['X-weight'])
            self.assertIn('X', result['unplotted'])
        restored = compare.apply_choice(state, dict(action, id='undo', buyer_words='Restore F',
                                                   status='revoked', predecessor='remove'))
        self.assertEqual(compare.compare(restored, {'minimize': 'mass_g'})['pick'], 'F')
        finding['products'][0]['brand'] = 'South'
        distinct = discovery.reconcile_search(cut, [finding])
        self.assertEqual(distinct['duplicates'], [])
        self.assertEqual(compare.compare(distinct['packet'], {'minimize': 'mass_g'})['pick'], 'X')

    def test_origin_expansion_affects_discovery_and_ranking_until_revoked(self):
        p = self.tents
        old = p['sources'][0]
        old['discovery'] = dict(relevant=True, in_scope=True, pages=['old'], inspected_pages=['old'])
        p['sources'].append(dict(old, id='extra', location='supplied:extra',
                                 discovery=dict(old['discovery'], pages=['new'], inspected_pages=['new'])))
        p['task']['restrictions']['origin_source_ids'] = ['fixture']
        for product in p['products']:
            product['origin_source_ids'] = ['extra' if product['id']=='F' else 'fixture']
        cut = dict(id='remove', kind='buyer_removal', status='active', buyer_words='Remove C',
                   rule='remove', product_ids=['C'], fields=[], predecessor=None)
        p['decisions'] = [cut]
        grant = dict(id='expand', kind='scope', status='active', buyer_words='Also use extra',
                     rule={'add_origin_source_ids':['extra']}, fields=['origin_source_ids'],
                     product_ids=[], predecessor=None)
        undo = dict(grant, id='undo', status='revoked', predecessor='expand', buyer_words='Undo extra')
        current = p
        for decision, expected, count, new in [(None,'E',1,[]), (grant,'F',2,['F']), (undo,'E',1,[])]:
            r = discovery.reconcile_search(current, [dict(version=1, decisions=[decision])] if decision else [])
            current = r['packet']
            self.assertEqual(r['coverage']['known_pages'], count)
            self.assertEqual([item['id'] for item in r['new_candidates']], new)
            chosen = compare.compare(current, {'minimize':'mass_g'})
            self.assertEqual(chosen['pick'], expected)
            self.assertNotIn('C', chosen['ranking'])
            for field in ('products', 'sources', 'observations', 'task'):
                self.assertEqual(current[field], p[field])
        self.assertEqual(current['decisions'], [cut, grant, undo])
