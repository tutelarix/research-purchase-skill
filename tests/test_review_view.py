import copy
import json
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'tools'))
from view import render_view
from package import build


def packet():
    return dict(version=1, products=[dict(id='A', name='Model', variant='EU')],
                sources=[dict(id='s', date='2026-12-12', location='https://example.org/review', text='Owner evidence')],
                observations=[dict(id='r', product_id='A', field='review', subject='A', identity='confirmed',
                                   scope='exact-version', status='verified', source_id='s', date='2026-12-12',
                                   population_id='owners', pair_confirmed=True, independence='confirmed',
                                   value=dict(rating=4.5, count=10, scale=dict(minimum=0, maximum=5, rule='proportional'),
                                              polarity='negative', finding='Motor failed'))])


def config(document):
    return json.loads(document.split('<script id="display-config" type="application/json">')[1].split('</script>')[0])


def fallback(document):
    return document.split('id="fallback"')[1].split('<script')[0]


class ReviewViewTests(unittest.TestCase):
    def test_automatic_projection_and_integrity(self):
        p = packet(); before = copy.deepcopy(p)
        document = render_view(p, 'Reviews'); c = config(document)
        self.assertEqual(p, before)
        self.assertEqual([f['review_projection'] for f in c['fields']], ['rating', 'adjusted'])
        summary = dict(c['review_summary'])['A']
        self.assertEqual((summary['rating'], summary['count'], summary['adjusted']), (9, 10, 9))
        self.assertEqual(summary['negative'], ['r'])
        self.assertIn('9.00/10 (10)', fallback(document))
        self.assertIn('Motor failed', fallback(document))
        self.assertIn('Owner evidence', fallback(document))
        self.assertNotIn("{'rating':", fallback(document))
        self.assertNotIn('[object Object]', fallback(document))

    def test_scope_priority_collision_and_untrusted_controls(self):
        p = packet()
        document = render_view(p, 'X', dict(fields=[dict(key='review_rating', label='Other'),
                             dict(key='review', critical=True, priority=1)], review_summary=[['A', dict(rating=100)]]))
        c = config(document)
        self.assertEqual(c['fields'][1]['key'], 'review_rating_')
        self.assertTrue(c['fields'][1]['critical'])
        self.assertEqual(c['fields'][1]['priority'], 1)
        self.assertEqual(dict(c['review_summary'])['A']['rating'], 9)
        c = config(render_view(p, 'X', dict(fields=[dict(key='mass', review_projection='rating')], review_summary=[['A', {}]])))
        self.assertNotIn('review_summary', c)
        self.assertIsNone(c['fields'][0]['review_projection'])

    def test_missing_provenance_and_explicit_selection_remain_unknown(self):
        for change in ('source', 'identity', 'selection', 'conditions'):
            p = packet(); display = dict(fields=['review'])
            if change == 'source': p['sources'][0]['text'] = ''
            if change == 'identity': p['products'][0]['variant'] = 'unknown'
            if change == 'selection': display['selected_observation_ids'] = {'A': {'review': []}}
            if change == 'conditions': display['fields'] = [dict(key='review', requirement=dict(conditions='cold'))]
            c = config(render_view(p, 'X', display))
            self.assertIsNone(dict(c['review_summary'])['A']['rating'], change)

    def test_portable_view_dependencies(self):
        with tempfile.TemporaryDirectory() as destination:
            for name in ('research-purchase', 'purchase-specs', 'purchase-compare'):
                path = build(name, destination) / 'scripts/reviews.py'
                self.assertTrue(path.is_file())
                self.assertFalse(path.is_symlink())
                self.assertEqual(path.read_bytes(), (ROOT / 'skills/purchase-reviews/scripts/reviews.py').read_bytes())
