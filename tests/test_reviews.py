import json
import importlib.util
import pathlib
import unittest
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'scripts'))

PATH = pathlib.Path(__file__).resolve().parents[1] / 'skills/purchase-reviews/scripts/reviews.py'
def load():
    spec = importlib.util.spec_from_file_location('reviews', PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def row(product='A', **changes):
    result = dict(id=product, product_id=product, subject=product, identity='confirmed',
                  scope='exact-version', status='verified', source_id='s'+product,
                  location='supplied:'+product, text='Rating with owner count', date='2026-12-12',
                  rating=4.5 if product=='A' else 3.5, count=10,
                  scale={'minimum':0,'maximum':5,'rule':'proportional'},
                  population_id='owners-'+product, pair_confirmed=True, independence='confirmed')
    result.update(changes)
    return result

class ReviewsTests(unittest.TestCase):
    def test_math_duplicate_and_filter(self):
        m=load(); a=row(); duplicate=row(id='mirror',location='supplied:mirror')
        result=m.summarize_reviews([a,row('B'),duplicate],['A','B'])
        self.assertEqual((result['A']['rating'],result['A']['count'],result['A']['adjusted']),(9,10,8.5))
        self.assertEqual(result['B']['adjusted'],7.5)
        self.assertEqual(len(result['A']['samples']),1)
        self.assertEqual(m.display_rows(result,['A'])[0]['adjusted_sort'],8.5)
    def test_gaps_and_single(self):
        m=load()
        for change in ({'count':True},{'pair_confirmed':False},{'scale':{}},{'scope':'related-version'},
                       {'date':'yesterday'},{'text':''},{'identity':'unknown'},{'subject':'another'},
                       {'status':'inaccessible'}):
            self.assertIsNone(m.summarize_reviews([row(**change)],['A'])['A']['rating'])
        self.assertEqual(m.summarize_reviews([row()],['A'])['A']['reason'],'single-product-no-comparative-support')
    def test_overlap_conflict_correction(self):
        m=load()
        rows=[row(),row(id='other',population_id='second',overlaps=['owners-A'])]
        self.assertEqual(m.summarize_reviews(rows,['A'])['A']['count'],10)
        self.assertIsNone(m.summarize_reviews([row(),row(id='other',rating=4)],['A'])['A']['rating'])
        self.assertIsNone(m.summarize_reviews([row(),row(id='fix',corrects='A',status='unchecked')],['A'])['A']['rating'])
        self.assertIsNone(m.summarize_reviews([row(),row(id='second',population_id='other',independence='unknown')],['A'])['A']['rating'])
    def test_qualitative_narrow_and_deep(self):
        m=load()
        complaint=row(rating=None,count=None,kind='owner',polarity='negative',severity='serious',finding='Motor failed',excerpt='Stopped after a week')
        narrow=m.summarize_reviews([complaint],['A'])['A']
        self.assertIsNone(narrow['rating']); self.assertEqual(narrow['negative'][0]['finding'],'Motor failed')
        positive=row(id='positive',rating=None,count=None,polarity='positive',finding='Quiet',excerpt='Quiet at night')
        related=row(id='related',scope='related-version',polarity='negative',finding='Old revision fault')
        video=row(id='video',status='inaccessible',polarity='negative',finding='Unseen claim')
        deep=m.summarize_reviews([complaint,positive,related,video],['A'])['A']
        self.assertEqual(len(deep['positive']),1); self.assertEqual(len(deep['negative']),1)
        self.assertEqual(len(deep['related']),1)
    def test_linear_empty_population_payload(self):
        m=load()
        def size(count):
            return len(json.dumps(m.summarize_reviews([], [f'p{i}' for i in range(count)])))
        small, large = size(100), size(500)
        self.assertLess(large, small * 5.1)
        summary=m.summarize_reviews([row(),row('B')],['A','B'])
        self.assertEqual(summary['A']['baseline'],dict(usable_products=2,mean=8,median_count=10))
        self.assertEqual(summary['A']['adjusted'],8.5)
        self.assertEqual(summary['B']['adjusted'],7.5)

    def test_packet_projection(self):
        m=load(); r=row()
        source={k:r[k] for k in ('text','date','location')}; source['id']='sA'
        obs={k:v for k,v in r.items() if k not in ('text','location')}; obs['field']='review'; obs['value']={'rating':obs.pop('rating'),'count':obs.pop('count')}
        records=m.records_from_packet({'version':1,'products':[{'id':'A','variant':'EU'}],'sources':[source],'observations':[obs]})
        self.assertEqual(m.summarize_reviews(records,['A'])['A']['rating'],9)

    def test_packet_identity_and_related_findings(self):
        m=load()
        packet=json.loads((PATH.parents[1] / 'examples/reviews.json').read_text())
        self.assertEqual(m.summarize_reviews(m.records_from_packet(packet),['A'])['A']['rating'],9)
        for product_changes in ({'variant':'unknown'}, {'variant':''}, {'variant':None},
                                {'identity_confirmed':False}, {'identity':'unconfirmed'}):
            with self.subTest(product=product_changes):
                p=json.loads(json.dumps(packet)); p['products'][0].update(product_changes)
                self.assertIsNone(m.summarize_reviews(m.records_from_packet(p),['A'])['A']['rating'])
        p=json.loads(json.dumps(packet)); p['products']=[]
        self.assertIsNone(m.summarize_reviews(m.records_from_packet(p),['A'])['A']['rating'])
        for changes in ({'related_version':True}, {'identity_confirmed':False},
                        {'identity':'unconfirmed'}, {'variant':'US'}):
            p=json.loads(json.dumps(packet)); p['observations']=p['observations'][:1]
            p['observations'][0].update(changes)
            p['observations'][0]['value'].update(polarity='positive',finding='Quiet')
            summary=m.summarize_reviews(m.records_from_packet(p),['A'])['A']
            self.assertIsNone(summary['rating']); self.assertEqual(summary['positive'],[])
            self.assertEqual(summary['related'][0]['finding'],'Quiet')
            self.assertEqual(summary['provenance'][0]['text'],p['sources'][0]['text'])

    def test_overlap_bridge_without_numeric_pair(self):
        m=load()
        first=row(id='first',population_id='pop-a',count=100)
        last=row(id='last',population_id='pop-c',count=200,rating=4)
        bridge=row(id='bridge',population_id='pop-b',overlaps=['pop-a','pop-c'],scale={})
        for changes in ({'scale':{}},{'scale':None},{'rating':None},{'count':None}):
            evidence=[first,last,dict(bridge,**changes)]
            result=m.summarize_reviews(evidence,['A'])['A']
            self.assertEqual(result['count'],200); self.assertEqual(result['rating'],8)
            self.assertEqual([x['id'] for x in result['samples']],['last'])
            self.assertEqual(len(result['provenance']),3)
            self.assertEqual(result['provenance'][2],evidence[2])
        for changes in ({'status':'unchecked'},{'related_version':True},
                        {'scope':'related-version'},{'identity_confirmed':False},
                        {'exact_variant':False},{'identity':'unconfirmed'}):
            result=m.summarize_reviews([first,last,dict(bridge,**changes)],['A'])['A']
            self.assertEqual(result['count'],300)
        correction=row(id='new',corrects='bridge',status='unchecked',scale={})
        self.assertEqual(m.summarize_reviews([first,last,bridge,correction],['A'])['A']['count'],300)
        self.assertEqual(m.summarize_reviews([first,last],['A'])['A']['count'],300)

    def test_explicit_exact_flag_blocks_direct_and_packet_records(self):
        m=load()
        direct=row(exact_variant=False,polarity='positive',finding='Quiet')
        summary=m.summarize_reviews([direct],['A'])['A']
        self.assertIsNone(summary['rating']); self.assertEqual(summary['positive'],[])
        self.assertEqual(summary['related'][0]['finding'],'Quiet')
        packet=json.loads((PATH.parents[1] / 'examples/reviews.json').read_text())
        for target in ('products','observations'):
            p=json.loads(json.dumps(packet)); p['observations']=p['observations'][:1]
            p[target][0]['exact_variant']=False
            records=m.records_from_packet(p)
            self.assertIs(records[0]['identity_confirmed'],False)
            self.assertIsNone(m.summarize_reviews(records,['A'])['A']['rating'])

    def test_related_product_and_unconfirmed_correction(self):
        m=load()
        packet=json.loads((PATH.parents[1] / 'examples/reviews.json').read_text())
        packet['observations']=packet['observations'][:1]
        packet['observations'][0]['value'].update(polarity='negative',finding='Reported fault')
        control=m.summarize_reviews(m.records_from_packet(packet),['A'])['A']
        self.assertEqual(control['rating'],9); self.assertEqual(len(control['negative']),1)
        packet['products'][0]['related_version']=True
        records=m.records_from_packet(packet)
        result=m.summarize_reviews(records,['A'])['A']
        self.assertIsNone(result['rating']); self.assertEqual(result['negative'],[])
        self.assertEqual(result['related'][0]['finding'],'Reported fault')
        self.assertEqual(result['provenance'][0]['text'],packet['sources'][0]['text'])
        for changes in ({'identity':'unconfirmed'}, {'identity_confirmed':False},
                        {'related_version':True}, {'scope':'related-version'},
                        {'variant':'other'}, {'exact_variant':False}):
            correction=row(id='correction',corrects='A',**changes)
            result=m.summarize_reviews([row(),correction],['A'])['A']
            self.assertEqual(result['rating'],9)
            self.assertNotIn({'id':'A','reason':'superseded'},result['exclusions'])
        result=m.summarize_reviews([row(),row(id='correction',corrects='A',rating=4)],['A'])['A']
        self.assertEqual(result['rating'],8)
        self.assertIn({'id':'A','reason':'superseded'},result['exclusions'])

    def test_correction_cycles_rejected_before_supersession(self):
        m=load()
        for records in ([row(corrects='A')],
                        [row(corrects='b'),row(id='b',corrects='A')],
                        [row(corrects='b'),row(id='b',corrects='c'),row(id='c',corrects='A')]):
            with self.assertRaisesRegex(ValueError,'review correction cycle'):
                m.summarize_reviews(records,['A'])
        result=m.summarize_reviews([row(),row(id='b',corrects='A'),row(id='c',corrects='b')],['A'])['A']
        self.assertEqual(result['rating'],9)
        self.assertEqual([sample['id'] for sample in result['samples']],['c'])

    def test_packet_correction_normalizes_only_established_variant_context(self):
        m=load()
        packet=json.loads((PATH.parents[1] / 'examples/reviews.json').read_text())
        original=packet['observations'][0]
        variant=packet['products'][0]['variant']
        for explicit_prior in (False,True):
            prior=dict(original)
            correction=dict(original,id='withdrawal',corrects=original['id'],status='unchecked')
            (prior if explicit_prior else correction)['variant']=variant
            p=dict(packet,observations=[prior,correction])
            snapshot=json.dumps(p,sort_keys=True)
            records=m.records_from_packet(p)
            result=m.summarize_reviews(records,['A'])['A']
            self.assertIsNone(result['rating'])
            self.assertIn({'id':'A','reason':'superseded'},result['exclusions'])
            self.assertEqual(json.dumps(p,sort_keys=True),snapshot)
            for raw, retained in zip(p['observations'],result['provenance']):
                self.assertEqual(raw.get('variant'),retained.get('variant'))
                self.assertEqual(raw['value'],retained['value'])
        direct=[row(),row(id='withdrawal',corrects='A',status='unchecked',variant=variant)]
        self.assertEqual(m.summarize_reviews(direct,['A'])['A']['rating'],9)
        for changes in ({'variant':'different'}, {'related_version':True}, {'identity':'unconfirmed'}):
            correction=dict(original,id='withdrawal',corrects='A',status='unchecked',**changes)
            result=m.summarize_reviews(m.records_from_packet(dict(packet,observations=[original,correction])),['A'])['A']
            self.assertEqual(result['rating'],9)

if __name__=='__main__': unittest.main()
