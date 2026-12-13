import copy
import importlib.util
import json
from pathlib import Path
import unittest
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
SPEC = importlib.util.spec_from_file_location('prices', ROOT / 'skills/purchase-prices/scripts/prices.py')
prices = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(prices)

class PricesTest(unittest.TestCase):
    def setUp(self):
        self.packet = json.loads((ROOT / 'tests/fixtures/offers.json').read_text())

    def test_exact_minimum_and_inquiry(self):
        result = prices.select_prices(self.packet)
        self.assertEqual(set(result), {'A', 'B'})
        self.assertEqual(result['A']['amount'], 11000)
        self.assertEqual(result['A']['spread'], 600)
        self.assertEqual(result['A']['selected_offer_id'], 'a1')
        self.assertIsNone(result['B']['amount'])
        self.assertEqual(result['B']['reason'], 'price-on-request')
        self.assertTrue(result['B']['provenance'])

    def test_dispute_can_refer_to_product_variant(self):
        row=dict(self.packet['observations'][0],id='dispute',status='conflicting')
        row.pop('variant')
        self.packet['observations'].append(row)
        self.assertEqual(prices.select_prices(self.packet)['A']['amount'],11600)
        row['variant']='other'
        self.assertEqual(prices.select_prices(self.packet)['A']['amount'],11000)

    def test_superseded_unconfirmed_and_stale(self):
        for change in ({'current': False}, {'identity': 'unconfirmed'}, {'status': 'conflicting'}):
            packet = copy.deepcopy(self.packet)
            packet['observations'][0].update(change)
            self.assertEqual(prices.select_prices(packet)['A']['amount'], 11600)
        packet = copy.deepcopy(self.packet)
        correction = copy.deepcopy(packet['observations'][0])
        correction.update(id='correction', corrects='o1', status='unchecked')
        packet['observations'].append(correction)
        self.assertEqual(prices.select_prices(packet)['A']['amount'], 11600)

    def test_conflict_only_blocks_the_same_current_offer(self):
        first = self.packet['observations'][0]
        for conflict in ({'status': 'conflicting'}, {'value': 11500}):
            with self.subTest(conflict):
                other = dict(first, id='risk', **conflict)
                packet = dict(self.packet, observations=self.packet['observations'] + [other])
                result = prices.select_prices(packet)['A']
                self.assertEqual(result['amount'], 11600)
                self.assertEqual(result['selected_observation_id'], 'o2')
                self.assertTrue(any(o['reason'] == 'offer-price-conflict' for o in result['rejected']))
                other.update(date='2026-01-01', current=False)
                self.assertEqual(prices.select_prices(packet)['A']['selected_observation_id'], 'o1')

    def test_explicit_empty_allowlist_and_contradictory_currency(self):
        for key in ('sellers', 'allowed_sites', 'availability'):
            p = copy.deepcopy(self.packet)
            p['task']['restrictions'][key] = []
            self.assertIsNone(prices.select_prices(p)['A']['amount'])
        p = copy.deepcopy(self.packet)
        p['observations'][0]['unit'] = 'USD'
        self.assertEqual(prices.select_prices(p)['A']['amount'], 11600)

    def test_currency_condition_and_source_restrictions(self):
        for change in ({'currency': 'EUR'}, {'condition': 'used'}, {'source_id': 'missing'}, {'kind': 'catalogue'}):
            packet = copy.deepcopy(self.packet)
            packet['observations'][0].update(change)
            self.assertEqual(prices.select_prices(packet)['A']['amount'], 11600)
        self.packet['task']['restrictions']['allowed_sites'] = ['other.example']
        self.assertIsNone(prices.select_prices(self.packet)['A']['amount'])

    def test_defensive_inputs(self):
        for value in (None, '', '   '):
            packet = copy.deepcopy(self.packet)
            packet['observations'][0]['offer_id'] = value
            self.assertEqual(prices.select_prices(packet)['A']['amount'], 11600)
        packet = copy.deepcopy(self.packet)
        packet['sources'][0]['text'] = '  '
        self.assertEqual(prices.select_prices(packet)['A']['amount'], 11600)
        for availability in ('unknown', 'unchecked', None):
            packet = copy.deepcopy(self.packet)
            packet['observations'][0]['availability'] = availability
            self.assertFalse(prices.select_prices(packet)['A']['availability_checked'])
        for key in ('availability', 'sellers', 'allowed_sites'):
            packet = copy.deepcopy(self.packet)
            packet['task']['restrictions'][key] = 'unavailable'
            with self.assertRaises(ValueError):
                prices.select_prices(packet)

    def test_direct_offer_location_and_nonblank_variant(self):
        invalid = ('невідомо', 'supplied:sheet', 'https://shop.example',
                   'https://shop.example/', 'https://shop.example/?',
                   'https://[broken/product', 'https:///product',
                   'ftp://shop.example/product', 'https://shop.example:bad/product')
        for location in invalid:
            with self.subTest(location=location):
                packet = copy.deepcopy(self.packet)
                packet['sources'][0]['location'] = location
                outcome = prices.select_prices(packet)['A']
                self.assertEqual(outcome['amount'], 11600)
                self.assertEqual(outcome['provenance'][0]['location'], location)
        for location in ('https://shop.example/product/1', 'https://shop.example/?id=1'):
            packet = copy.deepcopy(self.packet)
            packet['sources'][0]['location'] = location
            self.assertEqual(prices.select_prices(packet)['A']['amount'], 11000)
        for variant in ('', '   '):
            packet = copy.deepcopy(self.packet)
            packet['products'][0]['variant'] = variant
            packet['observations'][0]['variant'] = variant
            self.assertIsNone(prices.select_prices(packet)['A']['amount'])

    def test_every_product_and_no_input_mutation(self):
        original = copy.deepcopy(self.packet)
        self.packet['products'].append({'id':'C', 'name':'Empty', 'variant':'C'})
        self.assertEqual(prices.select_prices(self.packet)['C']['reason'], 'no-qualifying-offer')
        self.packet['products'].pop()
        self.assertEqual(self.packet, original)

    def test_conflict_before_scope_and_requirements(self):
        first=self.packet['observations'][0]
        conflict=dict(first,id='conflict',source_id='s2',value=12000)
        self.packet['observations'].append(conflict)
        for scope,requirements in (({'source_id':'s1'},{}),({}, {'source_id':'s1'})):
            r=prices.select_prices(self.packet,scope,requirements=requirements)['A']
            self.assertIsNone(r['amount'])
            self.assertTrue(any(o['reason']=='offer-price-conflict' for o in r['rejected']))

    def test_conditions_requirements_before_minimum(self):
        self.packet['observations'][0]['conditions']='pickup'
        self.packet['observations'][1]['conditions']='delivered'
        r=prices.select_prices(self.packet,requirements={'conditions':'delivered'})['A']
        self.assertEqual(r['selected_observation_id'],'o2')
        other=dict(self.packet['observations'][0],id='other',conditions='delivered',value=13000)
        self.packet['observations'].append(other)
        self.assertEqual(prices.select_prices(self.packet,{'offer_id':'a1'},requirements={'conditions':'delivered'})['A']['amount'],13000)
        self.assertIsNone(prices.select_prices(self.packet,{'condition':'used'})['A']['amount'])

    def test_quantity_and_terms_are_comparable(self):
        self.packet['observations'][0].update(quantity=2,value=1)
        r=prices.select_prices(self.packet)['A']
        self.assertEqual(r['amount'],11600)
        self.assertEqual(r['provenance'][0]['quantity'],2)
        for quantity in (None,0,-1,True,'2'):
            p=copy.deepcopy(self.packet)
            p['observations'][0].update(quantity=quantity,terms='pack of 2')
            self.assertEqual(prices.select_prices(p)['A']['amount'],11600)
        p=copy.deepcopy(self.packet)
        p['task']['restrictions'].update(quantity=2,terms='pack of 2; no membership')
        p['observations'][0].update(quantity=2,terms='pack of 2; no membership',value=100)
        self.assertEqual(prices.select_prices(p)['A']['amount'],100)
        p['observations'][0]['terms']='single unit; no membership'
        p['task']['restrictions']['terms']='single unit; no membership'
        self.assertIsNone(prices.select_prices(p)['A']['amount'])
        p['observations'][0]['terms']='pack of 3'
        p['task']['restrictions']['terms']='pack of 3'
        self.assertIsNone(prices.select_prices(p)['A']['amount'])
        for quantity in (0,-1,True,'2'):
            p['task']['restrictions']['quantity']=quantity
            with self.assertRaises(ValueError):prices.select_prices(p)

    def test_unit_alias_and_inquiry_filter(self):
        self.assertEqual(prices.select_prices(self.packet,{'unit':'UAH'})['A']['amount'],11000)
        with self.assertRaises(ValueError):prices.select_prices(self.packet,{'unit':'UAH','currency':'USD'})
        with self.assertRaises(ValueError):prices.select_prices(self.packet,requirements={'unit':'UAH','currency':'USD'})
        for scope,requirements in (({'seller':'missing'},{}),({}, {'seller':'missing'})):
            r=prices.select_prices(self.packet,scope,requirements=requirements)['B']
            self.assertEqual(r['reason'],'no-qualifying-offer')
            self.assertEqual(len(r['provenance']),1)
        self.assertEqual(prices.select_prices(self.packet,{'unit':'UAH'})['B']['reason'],'price-on-request')
        self.assertEqual(prices.select_prices(self.packet,{'unit':'USD'})['B']['reason'],'no-qualifying-offer')

    def test_quantity_scope_cannot_widen_and_quotes_are_distinct(self):
        first=self.packet['observations'][0]
        other=dict(first,id='pack',quantity=2,value=1,terms='pack of 2')
        self.packet['observations'].append(other)
        self.assertIsNone(prices.select_prices(self.packet,{'quantity':2})['A']['amount'])
        self.assertEqual(prices.select_prices(self.packet)['A']['amount'],11000)
        conflict=dict(first,id='conflict',source_id='s2',value=12000)
        self.packet['observations'].append(conflict)
        self.assertIsNone(prices.select_prices(self.packet,{'source_id':'s1','unit':'UAH'})['A']['amount'])

    def test_conflict_before_availability_and_site_filters(self):
        first=self.packet['observations'][0]
        other=dict(first,id='different-price',value=12000,availability='out-of-stock',source_id='s2')
        self.packet['observations'].append(other)
        self.packet['task']['restrictions']['availability']=['in-stock']
        result=prices.select_prices(self.packet)['A']
        self.assertEqual(result['amount'],11600)
        self.assertTrue(any(o['reason']=='offer-price-conflict' and o['id']=='o1' for o in result['rejected']))
        self.packet['sources'][1]['location']='https://other.example/offer/2'
        self.packet['task']['restrictions']['allowed_sites']=['shop.example']
        result=prices.select_prices(self.packet,{'source_id':'s1'})['A']
        self.assertIsNone(result['amount'])
        self.assertTrue(any(o['reason']=='offer-price-conflict' for o in result['rejected']))

    def test_inquiry_availability_and_conflict_reason(self):
        self.packet['task']['restrictions']['availability']=['in-stock']
        inquiry=next(o for o in self.packet['observations'] if o['product_id']=='B')
        inquiry['availability']='out-of-stock'
        r=prices.select_prices(self.packet)['B']
        self.assertEqual(r['reason'],'no-qualifying-offer')
        self.assertTrue(any(o['reason']=='availability-requirement' for o in r['rejected']))
        inquiry['availability']='in-stock'
        self.assertEqual(prices.select_prices(self.packet)['B']['reason'],'price-on-request')
        self.packet['observations'].append(dict(inquiry,id='inquiry-conflict',status='conflicting'))
        self.assertEqual(prices.select_prices(self.packet)['B']['reason'],'no-qualifying-offer')

    def test_corrected_quantity_replaces_wrong_single_unit_price(self):
        first=self.packet['observations'][0]
        self.packet['observations'].append(dict(first,id='quantity-correction',corrects='o1',quantity=2))
        r=prices.select_prices(self.packet)['A']
        self.assertEqual(r['selected_observation_id'],'o2')
        self.assertEqual(r['amount'],11600)
        self.assertTrue(any(o['id']=='o1' and o['reason']=='superseded' for o in r['rejected']))

    def test_numeric_quote_context_normalization(self):
        first=self.packet['observations'][0]
        first.update(quantity=1,load=1)
        self.packet['observations'].append(dict(first,id='float-context',quantity=1.0,load=1.0,value=12000))
        r=prices.select_prices(self.packet,{'source_id':'s1'})['A']
        self.assertIsNone(r['amount'])
        self.assertTrue(any(o['reason']=='offer-price-conflict' for o in r['rejected']))
        self.assertEqual(prices.quote_key(first),prices.quote_key(dict(first,quantity=1.0,load=1.0)))
        self.assertNotEqual(prices.quote_key(first),prices.quote_key(dict(first,load=True)))

    def test_corroborating_quotes_are_not_alternative_proposals(self):
        first=self.packet['observations'][0]
        self.packet['observations']=[first,dict(first,id='corroboration',source_id='s2',quantity=1.0)]
        original=copy.deepcopy(self.packet)
        r=prices.select_prices(self.packet)['A']
        self.assertEqual(r['selected_observation_id'],'o1')
        self.assertEqual(r['selected_observation_ids'],['o1','corroboration'])
        self.assertEqual(r['alternatives'],[])
        self.assertIsNone(r['spread'])
        self.assertEqual([o['id'] for o in r['provenance']],['o1','corroboration'])
        self.assertEqual(self.packet,original)
        self.assertEqual(prices.select_prices(self.packet,{'source_id':'s2'})['A']['selected_observation_ids'],['corroboration'])
        self.assertEqual(prices.select_prices(self.packet)['B']['selected_observation_ids'],[])

    def test_equal_prices_for_distinct_proposals_stay_alternatives(self):
        first=self.packet['observations'][0]
        for difference in ({'offer_id':'other'},{'seller':'other'},{'date':'2026-12-13'},{'terms':'single unit; no membership','conditions':'delivered'}):
            with self.subTest(difference=difference):
                p=copy.deepcopy(self.packet)
                p['observations']=[first,dict(first,id='other',**difference),dict(first,id='same')]
                r=prices.select_prices(p)['A']
                self.assertEqual(len(r['alternatives']),1)
                self.assertEqual(r['spread'],0)
                self.assertEqual(r['selected_observation_ids'],['o1','same'])

    def test_custom_price_field_preserves_offer_checks_and_isolation(self):
        for row in self.packet['observations']:row['field']='delivered_price'
        unrelated=dict(self.packet['observations'][0],id='unrelated',field='price',value=1)
        self.packet['observations'].append(unrelated)
        self.packet['observations'][0].pop('current')
        r=prices.select_prices(self.packet,price_field='delivered_price')['A']
        self.assertEqual(r['selected_observation_id'],'o2')
        self.assertNotIn('unrelated',[o['id'] for o in r['provenance']])
        self.assertEqual(prices.select_prices(self.packet)['A']['selected_observation_id'],'unrelated')
        self.packet['observations'][1]['quantity']=None
        self.assertEqual(prices.select_prices(self.packet,price_field='delivered_price')['A']['amount'],11600)

class SavedScopeTest(unittest.TestCase):
    def setUp(self):
        self.packet = json.loads((ROOT / 'tests/fixtures/offers.json').read_text())

    def test_saved_scope_and_narrowing(self):
        self.packet['task']['offer_scope'] = {'seller': self.packet['observations'][0]['seller']}
        saved = copy.deepcopy(self.packet)
        self.assertEqual(prices.select_prices(self.packet)['A']['selected_offer_id'], 'a1')
        self.assertIsNone(prices.select_prices(self.packet, {'offer_id': 'missing'})['A']['amount'])
        with self.assertRaises(ValueError):
            prices.select_prices(self.packet, {'seller': 'another seller'})
        self.assertEqual(self.packet, saved)
        self.assertEqual(prices.effective_offer_scope({'offer_scope': {}}), {})
        self.assertEqual(prices.effective_offer_scope({'offer_scope': {'unit': 'UAH'}}, {'currency': 'UAH'}), {'currency': 'UAH'})
        with self.assertRaises(ValueError):
            prices.effective_offer_scope({'offer_scope': 'cheapest'})

    def test_view_price_selection_keeps_buyer_boundaries_and_per_product_prices(self):
        from view import render_view
        def cell(packet, pid='A', ids=None):
            config = dict(fields=['price'])
            if ids is not None:
                config['selected_observation_ids'] = {pid: {'price': ids}}
            doc = render_view(packet, 'Offers', config)
            shown = json.loads(doc.split('id="display-config" type="application/json">')[1].split('</script>')[0])
            return next(c[2:] for c in shown['display_cells'] if c[:2] == [pid, 'price'])
        p = copy.deepcopy(self.packet)
        p['task']['offer_scope'] = {'market': 'UA'}
        self.assertEqual(cell(p, ids=['o2'])[:2], ['resolved', 'o2'])
        self.assertEqual(cell(p, ids=['o4'])[0], 'unknown')
        p['task']['restrictions']['sellers'] = []
        self.assertEqual(cell(p, ids=['o1'])[0], 'unknown')
        p['task']['restrictions'].pop('sellers')
        p['observations'] = [o for o in p['observations'] if o['product_id'] == 'A']
        p['observations'].append(dict(id='known', product_id='B', unit='UAH', field='price',
            market='UA', condition='new', value=10400, date='2026-12-12', source_id='supplied', status='verified'))
        p['sources'].append(dict(id='supplied', location='supplied:buyer', text='B costs 10400 UAH', date='2026-12-12'))
        self.assertEqual(cell(p, 'B')[:2], ['resolved', 'known'])
        p['task']['offer_scope'] = {'market': 'PL'}
        self.assertEqual(cell(p, 'B')[0], 'unknown')

    def test_general_view_uses_qualified_saved_scope_without_losing_evidence(self):
        from view import render_view
        import re
        self.packet['task']['offer_scope'] = {'currency': 'UAH'}
        self.packet['observations'].append(dict(self.packet['observations'][0], id='bad', value=1, current=False))
        def config(**kwargs):
            output = render_view(self.packet, 'Offers', dict(fields=['price'], **kwargs))
            return json.loads(re.search(r'<script id="display-config" type="application/json">(.*?)</script>', output).group(1)), output
        shown, output = config()
        self.assertEqual(next(c for c in shown['display_cells'] if c[:2] == ['A', 'price'])[2:4], ['resolved', 'o1'])
        self.assertIn('"id": "bad"', output)
        shown, _ = config(selected_observation_ids={'A': {'price': ['o2']}})
        self.assertEqual(next(c for c in shown['display_cells'] if c[:2] == ['A', 'price'])[3], 'o2')
        self.packet['task']['offer_scope'] = {'offer_id': 'missing'}
        shown, _ = config()
        self.assertEqual(next(c for c in shown['display_cells'] if c[:2] == ['A', 'price'])[2:], ['unknown', 'Немає підтвердженої пропозиції'])


if __name__ == '__main__':
    unittest.main()
