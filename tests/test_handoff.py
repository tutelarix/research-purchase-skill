"""Offline handoffs through fresh packaged runtimes; no live research is claimed."""
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path

from tools.package import build


def sample(category, field, values):
    """New supplied evidence, deliberately unrelated to shipped example fixtures."""
    ids = [category + '-' + suffix for suffix in ('a', 'b', 'c')]
    products = [dict(id=pid, name=category + ' ' + str(i), variant='EU 2')
                for i, pid in enumerate(ids)]
    sources = [dict(id='sheet', location='supplied:bench-sheet',
                    text='Synthetic exact-version measurements', date='2026-10-03'),
               dict(id='seller', location='https://seller.example/item/synthetic',
                    text='Synthetic offer: 135 UAH', date='2026-10-04')]
    observations = [dict(id='measure-' + str(i), product_id=pid, field=field,
                         status='verified', value=value, unit='units',
                         source_id='sheet', date='2026-10-03', identity='confirmed')
                    for i, (pid, value) in enumerate(zip(ids[:2], values))]
    observations += [dict(id='missing', product_id=ids[2], field=field, status='unchecked'),
                     dict(id='related', product_id=ids[2], field=field, status='verified',
                          value=1, unit='units', source_id='sheet', date='2026-10-03',
                          identity='confirmed', related_version='US 1'),
                     dict(id='offer', product_id=ids[0], field='price', kind='offer',
                          offer_id='seller-eu2', seller='Synthetic seller', variant='EU 2',
                          value=135, unit='UAH', currency='UAH', market='UA', condition='new',
                          terms='single unit; no membership', availability='in-stock',
                          current=True, identity='confirmed', status='verified',
                          source_id='seller', date='2026-10-04')]
    return dict(version=1, transfer_id='initial', base_revision=0,
                task=dict(outcome='Compare supplied ' + category, market='UA',
                          restrictions=dict(currency='UAH', condition='new'),
                          effort='supplied only', authorized_exclusions=[]),
                products=products, sources=sources, observations=observations)


# Each call starts a fresh Python interpreter with only the selected release on its
# module path. JSON is the file/attachment boundary, not a shared module object.
RUNNER = """
import json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from exchange import merge, save_project
r = json.load(sys.stdin)
if r['operation'] == 'save':
    result = save_project(r['path'], r['patch'], r['revision'])
else:
    from compare import compare, render_comparison
    p = {k:v for k,v in r['state'].items() if k in
         ('version','task','products','sources','observations','attempts','decisions')}
    result = compare(p, r['scenario'])
    if r.get('output'):
        Path(r['output']).write_text(render_comparison(p, r['scenario']), encoding='utf-8')
print(json.dumps(result, ensure_ascii=False))
"""


class HandoffTests(unittest.TestCase):
    def call(self, package, **request):
        completed = subprocess.run(
            [sys.executable, '-B', '-I', '-c', RUNNER, str(package / 'scripts')],
            input=json.dumps(request), text=True, capture_output=True, check=True,
            cwd=self.directory)
        return json.loads(completed.stdout)

    def assert_roster(self, rows, expected):
        self.assertEqual(Counter(row['id'] for row in rows), Counter(expected))

    def test_packaged_handoff_and_recovery_in_two_categories(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.directory = Path(tmp)
            sender = build('purchase-prices', self.directory / 'sender')
            receiver = build('purchase-compare', self.directory / 'receiver')
            for category, field, values in [('lamp', 'power_w', (8, 12)),
                                             ('pump', 'noise_db', (30, 45))]:
                with self.subTest(category=category):
                    initial = sample(category, field, values)
                    ids = [p['id'] for p in initial['products']]
                    project = self.directory / (category + '.json')
                    table = self.directory / (category + '.html')
                    state = self.call(sender, operation='save', path=str(project),
                                      patch=initial, revision=0)
                    scenario = dict(weights={field: 1}, directions={field: 'min'},
                                    scoring_approved=True)
                    result = self.call(receiver, operation='compare', state=state,
                                       scenario=scenario, output=str(table))
                    self.assert_roster(result['rows'], ids)
                    # The independent supplied roster rejects both losses and additions.
                    for bad in (result['rows'][:-1], result['rows'] + [dict(id='extra')]):
                        with self.assertRaises(AssertionError):
                            self.assert_roster(bad, ids)
                    unknown = next(row for row in result['rows'] if row['id'] == ids[2])
                    self.assertIsNone(unknown['values'][field])
                    self.assertIsNone(unknown.get('score'))
                    self.assertEqual(result['unplotted'], [ids[2]])

                    correction = dict(initial['observations'][0], id='corrected',
                                      corrects='measure-0', value=values[0] + 1,
                                      date='2026-10-06')
                    removal = dict(id='remove', kind='buyer_removal', buyer_words='Remove this one',
                                   product_ids=[ids[1]], fields=[], rule='explicit removal',
                                   status='active', predecessor=None)
                    patch = dict(version=1, transfer_id='revision', base_revision=1,
                                 observations=[correction], decisions=[removal])
                    state = self.call(receiver, operation='save', path=str(project), patch=patch, revision=1)
                    cut = self.call(receiver, operation='compare', state=state, scenario=scenario)
                    self.assertEqual([x['id'] for x in cut['exclusions']], [ids[1]])
                    self.assert_roster(cut['rows'], ids)
                    # Replay an older, accepted transfer after the newer correction.
                    retried = self.call(sender, operation='save', path=str(project), patch=initial, revision=0)
                    self.assertEqual(retried, state)
                    restore = dict(removal, id='restore', buyer_words='Restore this one',
                                   status='revoked', predecessor='remove')
                    targeted = dict(id='targeted', product_id=ids[2], field=field,
                                    status='verified', value=values[1] + 4, unit='units',
                                    source_id='sheet', date='2026-10-07', identity='confirmed',
                                    corrects='missing')
                    followup = dict(version=1, transfer_id='followup', base_revision=2,
                                    decisions=[restore], observations=[targeted])
                    state = self.call(receiver, operation='save', path=str(project), patch=followup, revision=2)
                    final = self.call(receiver, operation='compare', state=state,
                                      scenario=scenario, output=str(table))
                    self.assert_roster(final['rows'], ids)
                    self.assertEqual(final['exclusions'], [])
                    self.assertEqual(final['unplotted'], [])
                    self.assertEqual(final['ranking'], ids)
                    self.assertEqual(final['rows'][0]['values'][field], values[0] + 1)
                    self.assertEqual(state['sources'], initial['sources'])
                    self.assertEqual(state['observations'][:len(initial['observations'])], initial['observations'])
                    self.assertEqual(state['decisions'], [removal, restore])
                    self.assertEqual(sum(o.get('offer_id') == 'seller-eu2' for o in state['observations']), 1)
                    self.assertEqual(len(state['transfers']), 3)
                    document = table.read_text(encoding='utf-8')
                    embedded = document.split('<script id="packet" type="application/json">', 1)[1].split('</script>', 1)[0]
                    self.assertEqual(json.loads(embedded)['observations'], state['observations'])
                    self.assertIn('corrected', document)
                    self.assertIn('targeted', document)
                    self.assertNotIn('<script src=', document)
                    self.assertEqual(len(list(self.directory.glob(category + '*.html'))), 1)


if __name__ == '__main__':
    unittest.main()
