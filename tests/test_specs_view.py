import importlib.util
import unittest
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module); return module
class SpecsViewTests(unittest.TestCase):
    def test_mass(self):
        specs = load('specs', 'skills/purchase-specs/scripts/specs.py')
        obs = [{'id':'a','status':'verified','value':1.85,'unit':'kg','conditions':'dry'}, {'id':'b','status':'verified','value':1850,'unit':'g','conditions':'dry'}]
        r = specs.resolve_field(obs, {'unit':'g','conditions':'dry','maximum':1900})
        self.assertEqual(r['value'],1850); self.assertTrue(r['meets'])
        self.assertEqual(specs.resolve_field(obs, {'unit':'g','conditions':'curb'})['status'],'unknown')
        self.assertEqual(specs.resolve_field(obs, {'unit':'g','load_required':True})['status'],'unknown')
    def test_separation(self):
        s=load('specs2','skills/purchase-specs/scripts/specs.py')
        obs=[{'id':'a','status':'verified','value':2,'unit':'kg'}, {'id':'b','status':'unchecked'}, {'id':'c','status':'verified','value':1,'unit':'kg','related_version':True}]
        self.assertEqual(s.resolve_field(obs,{'unit':'g','maximum':2500})['meets'],True)
        obs.append({'id':'d','status':'verified','value':2,'unit':'lb'})
        self.assertEqual(s.resolve_field(obs,{'unit':'g'})['status'],'conflicting')
    def test_view(self):
        view=load('view','scripts/view.py')
        packet={'version':1,'products':[{'id':'a','name':'<script>x</script>','variant':'dry','url':'javascript:bad'},{'id':'b','name':'B','variant':'curb'},{'id':'c','name':'C','variant':'unknown'}], 'observations':[{'id':'o','product_id':'a','field':'mass','status':'verified','value':1.85,'unit':'kg'}]}
        html=view.render_view(packet,'Compare mass for these three supplied models')
        self.assertIn('1.85',html); self.assertIn('Немає даних',html); self.assertNotIn('href="javascript:',html)
        self.assertIn('application/json',html); self.assertIn('\\u003cscript',html)
    def test_conditions_and_conflict(self):
        s=load('specs3','skills/purchase-specs/scripts/specs.py')
        obs=[{'id':'a','status':'verified','value':2,'unit':'kg','conditions':'dry'}, {'id':'b','status':'verified','value':2,'unit':'kg','conditions':'curb','corrects':'a'}]
        self.assertEqual(s.resolve_field(obs,{'unit':'g'})['status'],'conflicting')
        self.assertEqual(s.resolve_field(obs,{'unit':'g','conditions':'dry'})['value'],2000)
        obs.append({'id':'c','status':'conflicting','value':3,'unit':'kg','conditions':'dry'})
        self.assertEqual(s.resolve_field(obs,{'unit':'g','conditions':'dry'})['status'],'conflicting')
        self.assertEqual(s.resolve_field(obs,{'load_required':True,'load':None})['status'],'unknown')
    def test_priority_fallback_and_source_safety(self):
        view=load('view2','scripts/view.py')
        packet={'version':1,'task':{'view':{'fields':[{'key':'price','label':'Ціна'},{'key':'mass','label':'Маса'}]}},'products':[{'id':'a','name':'A','variant':'EU','url':'https://example.org/a'}], 'observations':[{'id':'o','product_id':'a','field':'mass','status':'verified','value':1.85,'unit':'kg'},{'id':'p','product_id':'a','field':'price','status':'unchecked'},{'id':'x','product_id':'a','field':'secret','status':'verified','value':'omitted'}]}
        html=view.render_view(packet,'Comparison')
        fallback=html.split('id="fallback"')[1].split('<script')[0]
        self.assertLess(fallback.index('Ціна'),fallback.index('Маса'))
        self.assertNotIn('omitted',fallback)
        for url in ['javascript:alert(1)','file:///tmp/a','https://x@y.example','data:text/html,x','https://[broken']:
            self.assertIsNone(view.safe_url(url))
        self.assertEqual(view.safe_url('https://example.org/a'),'https://example.org/a')

    def test_identity_and_numeric_safety(self):
        s=load('specs_identity','skills/purchase-specs/scripts/specs.py')
        base={'id':'a','status':'verified','value':2,'unit':'kg'}
        for changes in ({'identity':'unconfirmed'}, {'identity_confirmed':False},
                        {'variant':'unknown'}, {'variant':''}, {'related_version':True}):
            result=s.resolve_field([dict(base,**changes)],{'unit':'kg'})
            self.assertIsNone(result['value']); self.assertEqual(result['unresolved'][0]['id'],'a')
        for value in (float('nan'),float('inf'),float('-inf'),True):
            for target in ('kg','g'):
                result=s.resolve_field([dict(base,value=value)],{'unit':target,'maximum':3})
                self.assertEqual(result['status'],'unknown'); self.assertIsNone(result['meets'])
        self.assertEqual(s.resolve_field([dict(base,value='1e9999')],{'unit':'g'})['status'],'unknown')
        for bound in (True,float('inf'),float('nan')):
            self.assertIsNone(s.resolve_field([base],{'unit':'kg','maximum':bound})['meets'])
        self.assertTrue(s.resolve_field([dict(base,value=0)],{'unit':'kg','maximum':0})['meets'])
        self.assertIs(s.resolve_field([dict(base,value=False,unit=None)],{})['value'],False)
        result=s.resolve_field([dict(base,product_id='A'),dict(base,id='b',product_id='B',value=9)],
                               {'unit':'kg','product_id':'A'})
        self.assertEqual(result['value'],2); self.assertEqual(result['evidence'],['a'])
        self.assertEqual(result['unresolved'][0]['id'],'b')

    def test_fallback_only_displays_applicable_evidence_and_currency(self):
        view=load('view_applicable','scripts/view.py')
        base=dict(id='obs',product_id='P',field='price',status='verified',value=199,currency='USD')
        def fallback(obs,req):
            packet=dict(version=1,products=[dict(id='P',name='Product',variant='EU')],observations=[obs])
            page=view.render_view(packet,'Question',{'fields':[{'key':'price','requirement':req}]})
            return page.split('id="fallback"')[1].split('<script')[0]
        self.assertIn('199 USD',fallback(base,{}))
        for req in ({'variant':'UK'},{'conditions':'another'},{'load_required':True}):
            self.assertNotIn('199 USD',fallback(base,req))
        self.assertNotIn('199 USD',fallback(dict(base,exact_variant=False),{}))

    def test_loaded_measurement_contract(self):
        s=load('specs_load','skills/purchase-specs/scripts/specs.py')
        base={'id':'loaded','status':'verified','value':210,'unit':'kg',
              'conditions':'loaded','load':80,'load_unit':'kg'}
        req={'unit':'kg','conditions':'loaded','load_required':True,
             'load':80,'load_unit':'kg','maximum':220}
        result=s.resolve_field([base],req)
        self.assertEqual(result['value'],210); self.assertTrue(result['meets'])
        for changes in ({'load':None},{'load':False},{'load':float('nan')}):
            result=s.resolve_field([base],dict(req,**changes))
            self.assertEqual(result['status'],'unknown'); self.assertIsNone(result['meets'])
        for changes in ({'load':None},{'load':70},{'load_unit':'lb'},
                        {'load_unit':None},{'conditions':'curb'},{'conditions':'dry'}):
            result=s.resolve_field([dict(base,**changes)],req)
            self.assertEqual(result['status'],'unknown'); self.assertIsNone(result['value'])
            self.assertEqual(result['unresolved'][0]['id'],'loaded')
        zero=dict(base,load=0)
        self.assertTrue(s.resolve_field([zero],dict(req,load=0))['meets'])
        self.assertEqual(s.resolve_field([dict(zero,load=False)],dict(req,load=0))['status'],'unknown')
        self.assertEqual(s.resolve_field([base,dict(base,id='same',load=80.0)],{'unit':'kg'})['status'],'resolved')
        unlike=[base,dict(base,id='other',load=70)]
        self.assertEqual(s.resolve_field(unlike,{'unit':'kg'})['status'],'conflicting')
        result=s.resolve_field(unlike,req)
        self.assertEqual(result['evidence'],['loaded']); self.assertEqual(result['value'],210)
        mixed=[{'id':'zero','status':'verified','value':0},
               {'id':'false','status':'verified','value':False}]
        self.assertEqual(s.resolve_field(mixed,{})['status'],'conflicting')
        self.assertIs(s.resolve_field(mixed[1:],{})['value'],False)

    def test_strict_quantities_and_decimal_thresholds(self):
        s=load('specs_quantities','skills/purchase-specs/scripts/specs.py')
        base={'id':'q','status':'verified','value':100,'unit':'g'}
        for target in ('g','kg'):
            for value in ('100',True):
                result=s.resolve_field([dict(base,value=value)],{'unit':target,'maximum':100})
                self.assertEqual(result['status'],'unknown')
                self.assertEqual(result['unresolved'][0]['reason'],'Invalid numeric value')
                self.assertIsNone(result['meets'])
            result=s.resolve_field([base],{'unit':target,'maximum':100})
            self.assertEqual(result['status'],'resolved'); self.assertTrue(result['meets'])
        observations=[dict(base,id='kg',value=1.85,unit='kg'),dict(base,id='g',value=1850)]
        for unit, threshold in (('g',1850),('kg',1.85)):
            result=s.resolve_field(observations,{'unit':unit,'minimum':threshold,'maximum':threshold})
            self.assertEqual(result['status'],'resolved'); self.assertTrue(result['meets'])
            for observation in observations:
                self.assertTrue(s.resolve_field([observation],{'unit':unit,'minimum':threshold,'maximum':threshold})['meets'])
        for value in ('100','quiet',False,0):
            result=s.resolve_field([{'id':'quality','status':'verified','value':value}],{})
            self.assertEqual(result['status'],'resolved'); self.assertEqual(result['value'],value)

    def test_load_unit_alone_is_a_required_context(self):
        s=load('specs_load_unit','skills/purchase-specs/scripts/specs.py')
        base={'id':'a','status':'verified','value':210,'unit':'kg','load_unit':'kg'}
        requirement={'unit':'kg','maximum':220,'load_unit':'kg'}
        self.assertTrue(s.resolve_field([base],requirement)['meets'])
        for load_unit in ('lb',None):
            result=s.resolve_field([dict(base,load_unit=load_unit)],requirement)
            self.assertEqual(result['status'],'unknown'); self.assertIsNone(result['meets'])
            self.assertEqual(result['unresolved'][0]['id'],'a')

    def test_unspecified_target_retains_and_reconciles_source_units(self):
        s=load('specs_source_units','skills/purchase-specs/scripts/specs.py')
        kg={'id':'kg','status':'verified','value':2,'unit':'kg'}
        result=s.resolve_field([kg],{})
        self.assertEqual((result['status'],result['value'],result['unit']),('resolved',2,'kg'))
        grams=dict(kg,id='g',value=2000,unit='g')
        for observations in ([kg,grams],[grams,kg]):
            result=s.resolve_field(observations,{})
            self.assertEqual((result['status'],result['value'],result['unit']),('resolved',2000,'g'))
        for changes in ({'unit':'m'}, {'unit':None}, {'unit':'lb'}, {'value':2001,'unit':'g'}):
            result=s.resolve_field([kg,dict(grams,**changes)],{})
            self.assertEqual(result['status'],'conflicting'); self.assertIsNone(result['value'])
        self.assertEqual(s.resolve_field([dict(kg,status='unchecked'),grams],{})['unit'],'g')
        self.assertEqual(s.resolve_field([dict(kg,value=1e308),grams],{})['status'],'conflicting')
        self.assertTrue(s.resolve_field([kg],{'maximum':2})['meets'])
        self.assertIsNone(s.resolve_field([dict(kg,value='2')],{'maximum':2})['meets'])
