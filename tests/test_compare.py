import importlib.util, json, sys, unittest, copy
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
sys.path.insert(0,str(ROOT/'skills/purchase-prices/scripts'))
s=importlib.util.spec_from_file_location('comparison',ROOT/'skills/purchase-compare/scripts/compare.py')
m=importlib.util.module_from_spec(s); s.loader.exec_module(m)
class CompareTests(unittest.TestCase):
 def setUp(self): self.p=json.loads((ROOT/'skills/purchase-compare/examples/tents.json').read_text())
 def test_table_choice_preserves_roster_and_requires_the_previewed_identities(self):
  p=self.p
  p['task']['market']='UA'
  ids=['B','G']
  scope=dict(project_id=p['task']['view']['project_id'],
             products=[[v['id'],v['name'],v['variant'],None,None,'UA'] for v in p['products'] if v['id'] in ids])
  d=dict(id='first',kind='selection',buyer_words='Keep B and G in focus',fields=[],product_ids=ids,
         rule='table-selection',status='active',predecessor=None,table_scope=scope)
  q=m.apply_choice(p,d)
  self.assertEqual(q['products'],p['products'])
  self.assertEqual(q['observations'],p['observations'])
  self.assertEqual(m.compare(q,dict(minimize='mass_g'))['exclusions'],[])
  with self.assertRaisesRegex(ValueError,'identity changed'):
   m.apply_choice(p,dict(d,product_ids=['G','B']))
  cut=dict(d,id='second',kind='buyer_removal',rule='table-removal',buyer_words='Remove B and G')
  q=m.apply_choice(q,cut)
  self.assertEqual({x['id'] for x in m.compare(q,dict(minimize='mass_g'))['exclusions']},set(ids))
  undo=dict(cut,id='undo',status='revoked',predecessor='second',buyer_words='Restore those models')
  q=m.apply_choice(q,undo)
  self.assertEqual(q['decisions'],[d,cut,undo])
  self.assertEqual(m.compare(q,dict(minimize='mass_g'))['exclusions'],[])
 def weighted_fixture(self):
  p=copy.deepcopy(self.p)
  p['products']=p['products'][:3]
  p['observations']=[o for o in p['observations'] if o['product_id'] in ('A','B','C')]
  for o in p['observations']:
   o['value']={'A':{'price':10000,'mass_g':1800},'B':{'price':10000,'mass_g':2200},'C':{'price':100000,'mass_g':5800}}[o['product_id']][o['field']]
  for pid,rating in [('A',8),('B',10),('C',8)]:
   base=next(o for o in p['observations'] if o['product_id']==pid and o['field']=='mass_g')
   p['observations'].append(dict(base,id=pid+'-rating',field='rating',unit='points',value=rating))
  q=dict(weights={'mass_g':.6,'rating':.4},directions={'mass_g':'min','rating':'max'},scoring_approved=True,budget_uah=11000)
  return p,q
 def test_weighted_hard_budget_bounds_and_boundary(self):
  p,q=self.weighted_fixture();original=copy.deepcopy(p)
  baseline=copy.deepcopy(p);baseline['products']=baseline['products'][:2]
  baseline['observations']=[o for o in baseline['observations'] if o['product_id']!='C']
  expected=m.compare(baseline,q);result=m.compare(p,q)
  for key in ('pick','ranking','ties','near_tie_gap','sensitivity'):
   self.assertEqual(result[key],expected[key])
  self.assertEqual(result['pick'],'A');self.assertAlmostEqual(result['near_tie_gap'],.2)
  self.assertNotIn('score',result['rows'][2]);self.assertEqual(len(result['rows']),3)
  self.assertEqual(p,original)
  q['budget_uah']=100000
  self.assertIn('C',m.compare(p,q)['ranking']);self.assertEqual(m.compare(p,q)['pick'],'B')
  q['budget_uah']=None
  self.assertEqual(m.compare(p,q)['ranking'],m.compare(p,dict(q,budget_uah=100000))['ranking'])
  with self.assertRaises(ValueError):m.compare(p,dict(q,scoring_approved=False))
 def test_weighted_budget_context_and_unknown_safeguards(self):
  p,q=self.weighted_fixture()
  for o in p['observations']:
   if o['product_id']=='C' and o['field']=='mass_g':o['conditions']='unrelated wet test'
  self.assertEqual(m.compare(p,q)['pick'],'A')
  self.assertIsNone(m.compare(p,dict(q,budget_uah=100000))['pick'])
  p['observations']=[o for o in p['observations'] if not (o['product_id']=='C' and o['field']=='price')]
  r=m.compare(p,q)
  self.assertEqual(r['pick'],'A');self.assertIn('C',r['unplotted'])
  self.assertIsNone(r['rows'][2]['values']['price'])
  self.assertEqual(r['rows'][2]['values']['mass_g'],5800)
  p,q=self.weighted_fixture()
  p['observations']=[o for o in p['observations'] if not (o['product_id']=='B' and o['field']=='rating')]
  for o in p['observations']:
   if o['product_id']=='B' and o['field']=='mass_g':o.update(load=5,load_unit='kg')
  r=m.compare(p,q)
  self.assertEqual(r['pick'],'A');self.assertIn('B',r['unplotted'])
 def test_weighted_budget_missing_and_zero_eligible(self):
  p,q=self.weighted_fixture()
  for limit in (0,9999):
   r=m.compare(p,dict(q,budget_uah=limit))
   self.assertIsNone(r['pick']);self.assertEqual(r['ranking'],[])
   self.assertEqual(r['ties'],[]);self.assertIsNone(r['near_tie_gap'])
   self.assertTrue(all(not x['picks'] for x in r['sensitivity']))
   self.assertTrue(all('score' not in row for row in r['rows']))
  p['observations']=[o for o in p['observations'] if not (o['product_id']=='A' and o['field']=='rating')]
  r=m.compare(p,q)
  self.assertEqual(r['pick'],'B');self.assertIn('A',r['unplotted'])
  self.assertAlmostEqual(r['rows'][1]['score'],.5)
 def test_threshold_and_unknown(self):
  old=copy.deepcopy(self.p); r=m.compare(self.p,{'budget_uah':11000,'minimize':'mass_g'})
  self.assertEqual(r['pick'],'C'); self.assertEqual(r['unplotted'],['G'])
  self.assertEqual(r['next'],{'id':'E','extra_uah':3000,'saved_g':150})
  self.assertEqual(m.compare(self.p,{'budget_uah':13500,'minimize':'mass_g'})['pick'],'C')
  self.assertEqual(m.compare(self.p,{'budget_uah':14000,'minimize':'mass_g'})['pick'],'E'); self.assertEqual(old,self.p)
 def test_decision_rounds(self):
  d=dict(id='remove',kind='buyer_removal',buyer_words='Remove C',product_ids=['C'],fields=[],rule='remove',status='active',predecessor=None)
  p=m.apply_choice(self.p,d); self.assertEqual(m.compare(p,{'budget_uah':11000,'minimize':'mass_g'})['pick'],'B')
  p=m.apply_choice(p,dict(d,id='restore',status='revoked',predecessor='remove'))
  self.assertEqual(m.compare(p,{'budget_uah':11000,'minimize':'mass_g'})['pick'],'C')
  self.assertEqual(len(p['decisions']),2)
 def test_missing_scoring_and_evidence(self):
  self.assertIsNone(m.compare(self.p,{'budget_uah':1,'minimize':'mass_g'})['pick'])
  r=m.compare(self.p,{'weights':{'mass_g':1},'directions':{'mass_g':'min'},'scoring_approved':True})
  self.assertEqual(r['pick'],'F'); self.assertIn('G',r['unplotted'])
  with self.assertRaises(ValueError):m.compare(self.p,{'weights':{'mass_g':1}})
  self.p['observations'].append(dict(self.p['observations'][1],id='conflict',value=100))
  self.assertIn('A',m.compare(self.p,{'minimize':'mass_g'})['unplotted'])
 def test_html_portable(self):
  h=m.render_comparison(self.p,{'budget_uah':11000,'minimize':'mass_g'})
  self.assertIn('type="range"',h); self.assertIn('script id="packet"',h); self.assertIn('localStorage',h)
 def test_evidence_and_withdrawal(self):
  obs=dict(id='fail',product_id='C',field='fit',status='verified',value=False,source_id='fixture',date='2026-12-12',identity='confirmed',rule='fit')
  self.p['observations'].append(obs)
  d=dict(id='criterion',kind='criterion',buyer_words='Must fit',product_ids=['C'],fields=['fit'],rule='fit',status='active',predecessor=None,observation_ids=['fail'])
  p=m.apply_choice(self.p,d);self.assertEqual(m.compare(p,{'minimize':'mass_g','budget_uah':11000})['pick'],'B')
  p=m.apply_choice(p,dict(d,id='withdrawn',status='revoked',predecessor='criterion'))
  self.assertEqual(m.compare(p,{'minimize':'mass_g','budget_uah':11000})['pick'],'C')
  self.p['observations'][-1]['identity']='unconfirmed'
  self.assertEqual(m.compare(m.apply_choice(self.p,d),{'minimize':'mass_g','budget_uah':11000})['pick'],'C')
 def test_handoff_offers_no_budget_and_near_tie(self):
  offers=json.loads((ROOT/'tests/fixtures/offers.json').read_text())
  r=m.compare(offers,{'minimize':'price','offer_scope':{'market':'UA','currency':'UAH','condition':'new'}})
  self.assertIsNotNone(r['pick'])
  self.p['observations']=[o for o in self.p['observations'] if o['field']!='price']
  self.assertEqual(m.compare(self.p,{'minimize':'mass_g'})['pick'],'F')
  r=m.compare(self.p,{'weights':{'mass_g':1},'directions':{'mass_g':'min'},'scoring_approved':True})
  self.assertGreaterEqual(r['near_tie_gap'],0)
 def test_pending_origin_retains_measurements(self):
  self.p['task']['restrictions']['origin_source_ids']=['fixture']
  for product in self.p['products']:
   if product['id']!='F':product['origin_source_ids']=['fixture']
  r=m.compare(self.p,{'budget_uah':16000,'minimize':'mass_g'})
  row=next(row for row in r['rows'] if row['id']=='F')
  self.assertIsNotNone(row['values']['price']);self.assertIsNotNone(row['values']['mass_g'])
  self.assertEqual(row['comparison_pending'],['origin']);self.assertFalse(row['excluded'])
  self.assertNotIn('F',r['ranking']);self.assertNotEqual(r['pick'],'F');self.assertNotEqual((r['next'] or {}).get('id'),'F')
 def test_usd_offer_keeps_price_but_blocks_uah_budget(self):
  p=json.loads((ROOT/'tests/fixtures/offers.json').read_text())
  p['task']['restrictions']['currency']='USD'
  p['sources']=p['sources'][:1];p['products']=p['products'][:1];p['observations']=p['observations'][:1]
  p['observations'][0].update(currency='USD',value=350)
  p['sources'][0]['text']='Example A, price 350 USD, new, 123 g'
  p['observations'].append(dict(id='a-mass',product_id='A',field='mass_g',unit='g',value=123,status='verified',source_id='s1',date='2026-12-12'))
  r=m.compare(p,{'budget_uah':500,'minimize':'mass_g'})
  self.assertIsNone(r['pick']);self.assertEqual(r['rows'][0]['values'],{'price':350,'mass_g':123})
  self.assertEqual(r['rows'][0]['comparison_pending'],['budget_currency'])
  self.assertEqual(r['rows'][0]['units']['price'],'USD')
  self.assertEqual(m.compare(p,{'minimize':'price'})['pick'],'A')
 def test_original_and_exact_budget(self):
  self.p['observations'][0]['value']=8000.25
  r=m.compare(self.p,{'minimize':'mass_g','budget_uah':8000.25});self.assertEqual(r['pick'],'A')
  self.assertIsNone(m.compare(self.p,{'minimize':'mass_g','budget_uah':0})['pick'])
  h=m.render_comparison(self.p,{'budget_uah':0,'minimize':'mass_g'})
  self.assertEqual(h.count('id="packet"'),1);self.assertNotIn('original-download',h)
  self.assertIn('selected_observation_ids',h)
 def test_multiple_offers_require_scope_and_exact_snapshot(self):
  p=json.loads((ROOT/'tests/fixtures/offers.json').read_text())
  self.assertIsNone(m.compare(p,{'minimize':'price'})['pick'])
  p['observations']=[o for o in p['observations'] if o['id']!='o2']
  p['observations'].append(dict(p['observations'][0],id='old',current=False,value=9000))
  r=m.compare(p,{'minimize':'price'})
  self.assertEqual(r['pick'],'A');self.assertEqual(r['rows'][0]['observation_ids']['price'],['o1'])
  self.assertIsNone(m.compare(p,{'minimize':'price','requirements':{'price':{'unit':'USD'}}})['pick'])
 def test_corroborated_offer_stays_eligible(self):
  p=json.loads((ROOT/'tests/fixtures/offers.json').read_text())
  first=p['observations'][0]
  p['observations']=[first,dict(first,id='again',source_id='s2')]
  r=m.compare(p,{'minimize':'price'})
  self.assertEqual(r['pick'],'A')
  self.assertEqual(r['rows'][0]['observation_ids']['price'],['o1','again'])
  p['observations'][1]['value']+=1
  self.assertEqual(m.compare(p,{'minimize':'price'})['rows'][0]['conflicts'],['price'])
 def test_comparison_distinguishes_conflict_from_missing(self):
  self.p['observations'].append(dict(self.p['observations'][1],id='contradiction',value=100))
  page=m.render_comparison(self.p,{'minimize':'mass_g'})
  config=json.loads(page.split('id="display-config" type="application/json">')[1].split('</script>')[0])
  self.assertEqual(config['conflicting_fields'],{'A':['mass_g']})
  self.assertEqual(config['selected_observation_ids']['A']['mass_g'],[])
  fallback=page.split('id="fallback"')[1].split('<script')[0]
  self.assertEqual(fallback.count('Суперечливі дані'),1)
  self.assertIn('Немає даних',fallback)
  self.assertEqual(json.loads(page.split('id="packet" type="application/json">')[1].split('</script>')[0]),self.p)
 def test_missing_origin_record_is_pending(self):
  self.p['task']['restrictions']['origin_source_ids']=['missing']
  for p in self.p['products']:p['origin_source_ids']=['missing']
  r=m.compare(self.p,{'minimize':'mass_g'})
  self.assertIsNone(r['pick']);self.assertTrue(all('origin' in row['comparison_pending'] for row in r['rows']))
  self.assertFalse(r['exclusions']);self.assertIsNotNone(r['rows'][0]['values']['mass_g'])
 def test_ordinary_units_conditions_and_display(self):
  for o in self.p['observations']:
   if o['field']=='price':o['unit']='USD'
  r=m.compare(self.p,{'minimize':'mass_g','budget_uah':16000,'requirements':{'price':{'unit':'USD'}}})
  self.assertIsNone(r['pick']);self.assertEqual(r['rows'][0]['units']['price'],'USD')
  for o in self.p['observations']:
   if o['field']=='mass_g':o['field']='height';o['unit']='cm' if o['product_id']=='F' else 'mm'
  self.assertIsNone(m.compare(self.p,{'minimize':'height'})['pick'])
  h=m.render_comparison(self.p,{'minimize':'height'})
  import re
  config=json.loads(re.search(r'<script id="display-config" type="application/json">(.*?)</script>',h).group(1))
  self.assertEqual([f['key'] for f in config['fields']],['height'])
 def test_unit_handoff_retains_evidence_and_html(self):
  self.p['products']=self.p['products'][:2]
  self.p['observations']=[o for o in self.p['observations'] if o['product_id'] in ('A','B') and o['field']=='mass_g']
  a,b=self.p['observations'];a.update(value=1.5,unit='kg');b.update(value=1800,unit='g')
  original=copy.deepcopy(self.p)
  r=m.compare(self.p,{'minimize':'mass_g'})
  self.assertEqual(r['pick'],'A');self.assertEqual(r['rows'][0]['values']['mass_g'],1500)
  self.assertEqual(r['rows'][0]['units']['mass_g'],'g')
  self.assertEqual(r['rows'][0]['observation_ids']['mass_g'],[a['id']])
  h=m.render_comparison(self.p,{'minimize':'mass_g'})
  config=json.loads(h.split('id="display-config" type="application/json">')[1].split('</script>')[0])
  self.assertIn(['A','mass_g','resolved',a['id'],'g',1500],config['display_cells'])
  self.assertIn('1500 g',h.split('id="fallback"')[1].split('<script')[0])
  self.assertEqual(self.p,original)
  self.p['observations'].append(dict(a,id='corroboration',unit='g',value=1500))
  r=m.compare(self.p,{'minimize':'mass_g'})
  self.assertEqual(r['rows'][0]['observation_ids']['mass_g'],[a['id'],'corroboration'])
  self.p['observations'][-1]['value']=1600
  self.assertEqual(m.compare(self.p,{'minimize':'mass_g'})['rows'][0]['conflicts'],['mass_g'])
 def test_explicit_unit_targets_and_conditions(self):
  for o in self.p['observations']:
   if o['field']=='mass_g':o.update(field='height',unit='cm',value=150,conditions='dry')
  q={'minimize':'height','requirements':{'height':{'unit':'mm','conditions':'dry'}}}
  r=m.compare(self.p,q)
  self.assertEqual(r['rows'][0]['values']['height'],1500)
  self.assertEqual(r['rows'][0]['units']['height'],'mm')
  q['requirements']['height']['unit']='kg'
  self.assertIsNone(m.compare(self.p,q)['pick'])
  q['requirements']['height']['unit']='mm'
  self.p['observations'].append(dict(self.p['observations'][1],id='wet-conflict',conditions='wet',status='conflicting'))
  self.assertIsNotNone(m.compare(self.p,q)['pick'])
  self.p['observations'][-1]['conditions']='dry'
  self.assertEqual(m.compare(self.p,q)['rows'][0]['conflicts'],['height'])
 def test_persisted_state_projection(self):
  from exchange import merge
  state=merge({},dict(self.p,transfer_id='stored',base_revision=0))
  self.assertEqual(m.compare(state,{'minimize':'mass_g'})['pick'],'F')
  m.render_comparison(state,{'minimize':'mass_g'})
 def test_price_requirements_before_minimum(self):
  p=json.loads((ROOT/'tests/fixtures/offers.json').read_text())
  p['observations'][0]['conditions']='pickup';p['observations'][1]['conditions']='delivered'
  r=m.compare(p,{'minimize':'price','requirements':{'price':{'conditions':'delivered'}}})
  self.assertEqual(r['pick'],'A');self.assertEqual(r['rows'][0]['values']['price'],11600)
 def test_requirement_filters_unrelated_conflict_and_load(self):
  for o in self.p['observations']:
   if o['field']=='mass_g':o.update(conditions='dry',load=5,load_unit='kg')
  other=dict(self.p['observations'][1],id='wet',status='conflicting',conditions='wet')
  self.p['observations'].append(other)
  scenario={'minimize':'mass_g','requirements':{'mass_g':{'conditions':'dry','load_required':True}}}
  self.assertIsNone(m.compare(self.p,scenario)['pick'])
  scenario['requirements']['mass_g'].update(load=5,load_unit='kg')
  self.assertEqual(m.compare(self.p,scenario)['pick'],'F')
  scenario['requirements']['mass_g']['load']=6
  self.assertIsNone(m.compare(self.p,scenario)['pick'])
 def test_measurement_loads_incomparable_and_loose_identity_cut(self):
  for o in self.p['observations']:
   if o['field']=='mass_g':o.update(load=5 if o['product_id']=='F' else 6,load_unit='kg')
  self.assertIsNone(m.compare(self.p,{'minimize':'mass_g'})['pick'])
  for flags in ({'identity_confirmed':False},{'exact_variant':False},{'related_version':True}):
   p=copy.deepcopy(self.p)
   p['observations'].append(dict(id='fail',product_id='A',field='fit',status='verified',value=False,source_id='fixture',date='2026-12-12',identity='confirmed',rule='fit',**flags))
   d=dict(id='criterion',kind='criterion',buyer_words='Must fit',product_ids=['A'],fields=['fit'],rule='fit',status='active',predecessor=None,observation_ids=['fail'])
   self.assertFalse(m.compare(m.apply_choice(p,d),{'minimize':'mass_g'})['exclusions'])
 def test_other_context_correction_does_not_allow_cut(self):
  p=self.p
  fail=dict(id='fail',product_id='A',field='fit',status='verified',value=False,source_id='fixture',date='2026-12-12',identity='confirmed',rule='fit',variant=p['products'][0]['variant'])
  passed=dict(fail,id='pass',value=True)
  other=dict(passed,id='other',corrects='pass',variant='different')
  p['observations'] += [fail,passed,other]
  d=dict(id='criterion',kind='criterion',buyer_words='Must fit',product_ids=['A'],fields=['fit'],rule='fit',status='active',predecessor=None,observation_ids=['fail'])
  self.assertFalse(m.compare(m.apply_choice(p,d),{'minimize':'mass_g'})['exclusions'])
 def test_scenario_evidence_takes_priority_over_saved_display_filters(self):
  self.p['task']['view']['fields'][0]['requirement']={'conditions':'dry','load_required':True}
  q={'minimize':'mass_g','requirements':{'mass_g':{'conditions':'comparable fixture'}}}
  page=m.render_comparison(self.p,q)
  fallback=page.split('id="fallback"')[1].split('<script')[0]
  config=json.loads(page.split('id="display-config" type="application/json">')[1].split('</script>')[0])
  self.assertIn('1600 g',fallback)
  self.assertNotIn('F-mass_g',config['inactive_observation_ids'])
  self.assertNotIn('requirement',config['fields'][0])
  self.assertEqual(json.loads(page.split('id="packet" type="application/json">')[1].split('</script>')[0]),self.p)
 def test_ordinary_prices_respect_package_quantity_and_currency(self):
  for row in self.p['observations']:
   if row['field']=='price':
    row['currency']=row.pop('unit')
    if row['product_id']=='A': row.update(quantity=2)
  r=m.compare(self.p,{'minimize':'price','offer_scope':{'unit':'UAH'}})
  self.assertEqual(r['pick'],'G')
  self.assertNotIn('A',r['ranking'])
  self.p['task']['restrictions']['quantity']=2
  self.assertEqual(m.compare(self.p,{'minimize':'price'})['pick'],'A')

 def test_ordinary_price_market_and_restrictions(self):
  q={'minimize':'mass_g','budget_uah':11000}
  for o in self.p['observations']:
   if o['field']=='price':o['market']='PL' if o['product_id']=='C' else 'UA'
  self.assertIsNone(m.compare(self.p,q)['pick'])
  self.p['task']['market']='UA'
  result=m.compare(self.p,q)
  self.assertEqual(result['pick'],'B')
  self.assertIn('C',result['unplotted'])
  for key,restriction in [('sellers',['restricted seller']),('allowed_sites',['restricted.example']),('availability',['in-stock']),('date','2026-01-01')]:
   qpacket=copy.deepcopy(self.p)
   qpacket['task']['restrictions'][key]=restriction
   self.assertIsNone(m.compare(qpacket,q)['pick'])
 def test_null_budget_is_unbounded(self):
  q={'minimize':'mass_g','budget_uah':None}
  self.assertEqual(m.compare(self.p,q)['pick'],'F')
  page=m.render_comparison(self.p,q)
  self.assertNotIn('"budget_uah"',page.split('id="comparison-data" type="application/json">')[1].split('</script>')[0])
 def test_required_load_is_finite_numeric_and_zero_is_known(self):
  scenario={'minimize':'mass_g','requirements':{'mass_g':{'load_required':True,'load':0}}}
  for row in self.p['observations']:
   if row['field']=='mass_g':row['load']=0
  self.assertEqual(m.compare(self.p,scenario)['pick'],'F')
  for invalid in (False,True,None,'0',float('inf'),float('nan')):
   with self.subTest(request=invalid):
    q=copy.deepcopy(scenario);q['requirements']['mass_g']['load']=invalid
    self.assertIsNone(m.compare(self.p,q)['pick'])
   with self.subTest(observation=invalid):
    p=copy.deepcopy(self.p)
    for row in p['observations']:
     if row['field']=='mass_g':row['load']=invalid
    if isinstance(invalid,float):
     with self.assertRaises(ValueError):m.compare(p,scenario)
    else:self.assertIsNone(m.compare(p,scenario)['pick'])
  p=json.loads((ROOT/'tests/fixtures/offers.json').read_text())
  p['observations'][0]['load']=False;p['observations'][1]['load']=0
  r=m.compare(p,{'minimize':'price','requirements':{'price':{'load_required':True,'load':0}}})
  self.assertEqual(r['rows'][0]['values']['price'],11600)
  self.assertEqual(r['rows'][0]['observation_ids']['price'],['o2'])
 def test_plain_quote_conflicts_before_scope_and_availability(self):
  p=copy.deepcopy(self.p)
  p['products']=p['products'][:1]
  p['observations']=[o for o in p['observations'] if o['product_id']=='A']
  first=next(o for o in p['observations'] if o['field']=='price')
  first.update(value=100,seller='shop',offer_id='quote',quantity=1,load=1,availability='in-stock')
  rival=dict(first,id='rival',value=200,quantity=1.0,load=1.0,availability='out-of-stock')
  rival['variant']=p['products'][0]['variant']
  first.pop('variant',None)
  p['observations'].append(rival)
  q={'minimize':'price','offer_scope':{'unit':'UAH'}}
  for restricted in (False,True):
   if restricted:p['task']['restrictions']['availability']=['in-stock']
   r=m.compare(p,q)
   self.assertIsNone(r['pick']);self.assertEqual(r['rows'][0]['observation_ids']['price'],[])
  p['observations'].append(dict(first,id='other-seller',seller='other',offer_id='other',value=150))
  r=m.compare(p,q)
  self.assertEqual(r['pick'],'A');self.assertEqual(r['rows'][0]['values']['price'],150)
  self.assertEqual(r['rows'][0]['observation_ids']['price'],['other-seller'])
  p['observations'][-1].update(seller='shop',offer_id='quote',date='2026-12-13')
  self.assertEqual(m.compare(p,q)['rows'][0]['observation_ids']['price'],['other-seller'])
 def test_custom_price_field_routes_real_offers_through_selector(self):
  p=json.loads((ROOT/'tests/fixtures/offers.json').read_text())
  for row in p['observations']:row['field']='delivered_price'
  p['observations'].append(dict(p['observations'][0],id='unrelated',field='price',value=1))
  q={'minimize':'delivered_price','price_field':'delivered_price','offer_scope':{'unit':'UAH'}}
  original=copy.deepcopy(p)
  for invalid in ({'current':False},{'current':None},{'identity':'unconfirmed'},{'source_id':'missing'}):
   with self.subTest(invalid=invalid):
    packet=copy.deepcopy(p);packet['observations'][0].update(invalid)
    if invalid.get('source_id')=='missing':
     with self.assertRaises(ValueError):m.compare(packet,q)
     continue
    r=m.compare(packet,q)
    self.assertEqual(r['rows'][0]['values']['delivered_price'],11600)
    self.assertEqual(r['rows'][0]['observation_ids']['delivered_price'],['o2'])
  self.assertEqual(p,original)
 def test_single_unit_quantity_normalization_for_offers_and_plain_prices(self):
  p=json.loads((ROOT/'tests/fixtures/offers.json').read_text())
  p['observations']=[p['observations'][0],dict(p['observations'][0],id='b-price',product_id='B',variant='B',offer_id='b1',value=12000,quantity=1)]
  p['observations'][0]['quantity']=None
  for plain in (False,True):
   if plain:
    for row in p['observations']:row.pop('kind')
   r=m.compare(p,{'minimize':'price'})
   self.assertEqual(r['pick'],'A');self.assertEqual(r['ranking'],['A','B'])
   self.assertEqual(r['rows'][0]['observation_ids']['price'],['o1'])
 def test_plain_pack_terms_cannot_be_single_unit_price(self):
  original=json.loads((ROOT/'tests/fixtures/offers.json').read_text())
  for quantity in ('implicit',1):
   with self.subTest(quantity=quantity):
    p=copy.deepcopy(original)
    p['observations']=[p['observations'][0]]
    row=p['observations'][0];row.pop('kind');row.update(terms='pack of 2',value=1)
    if quantity!='implicit':row['quantity']=quantity
    p['task']['restrictions']['quantity']=1
    self.assertIsNone(m.compare(p,{'minimize':'price'})['pick'])
    row['quantity']=2;p['task']['restrictions'].update(quantity=2,terms='pack of 2')
    result=m.compare(p,{'minimize':'price'})
    self.assertEqual(result['pick'],'A')
    self.assertEqual(result['rows'][0]['observation_ids']['price'],['o1'])
    self.assertEqual(result['rows'][0]['values']['price'],1)
    p['task']['restrictions']['terms']='different terms'
    self.assertIsNone(m.compare(p,{'minimize':'price'})['pick'])
if __name__=='__main__':unittest.main()
