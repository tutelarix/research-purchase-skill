import copy
import unittest

from scripts.exchange import read_table_choice, merge, as_packet, read_project


def current():
    return dict(version=1, task=dict(outcome='choose', restrictions={}, effort='normal',
                authorized_exclusions=[], view={'project_id': 'project'}), products=[
                dict(id='a', name='Model', variant='small', brand='Maker', sku='A'),
                dict(id='b', name='Model', variant='large')], decisions=[])


def choice():
    return dict(version=1, decisions=[dict(id='choice', kind='selection',
                buyer_words='Choose a', product_ids=['a'], fields=[], rule='table-selection',
                status='active', predecessor=None, table_scope=dict(project_id='project',
                products=[['a', 'Model', 'small', 'Maker', 'A', None]]))])


class TableChoiceTests(unittest.TestCase):
    def test_copy_portable_stored_and_identical_retry(self):
        state, handoff = current(), choice()
        before = copy.deepcopy((state, handoff))
        result = read_table_choice(state, handoff)
        self.assertEqual(result, handoff['decisions'][0])
        self.assertIsNot(result, handoff['decisions'][0])
        self.assertIsNot(result['table_scope'], handoff['decisions'][0]['table_scope'])
        self.assertEqual((state, handoff), before)
        state.update(revision=2, transfers=[], product_history=[], decisions=[result])
        self.assertEqual(read_table_choice(state, handoff), result)
        handoff['decisions'][0]['buyer_words'] = 'Changed'
        with self.assertRaisesRegex(ValueError, 'reused'):
            read_table_choice(state, handoff)

    def test_project_identity_order_unknown_and_extra_ids(self):
        changes = [dict(project_id='other'), dict(extra=True)]
        for index in range(6):
            identities = copy.deepcopy(choice()['decisions'][0]['table_scope']['products'])
            identities[0][index] = 'changed'
            changes.append(dict(products=identities))
        for change in changes:
            handoff = choice()
            handoff['decisions'][0]['table_scope'].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                read_table_choice(current(), handoff)
        for ids in ([], ['missing'], ['a', 'a'], ['a', 'b']):
            handoff = choice(); handoff['decisions'][0]['product_ids'] = ids
            with self.subTest(ids=ids), self.assertRaises(ValueError):
                read_table_choice(current(), handoff)
        handoff = choice()
        handoff['decisions'][0]['product_ids'] = ['b', 'a']
        handoff['decisions'][0]['table_scope']['products'].append(['b', 'Model', 'large', None, None, None])
        with self.assertRaises(ValueError):
            read_table_choice(current(), handoff)

    def test_null_project_optional_identity_and_removal(self):
        state = current(); del state['task']['view']
        handoff = choice(); row = handoff['decisions'][0]
        row.update(kind='buyer_removal', rule='table-removal', product_ids=['b'])
        row['table_scope'] = dict(project_id=None, products=[['b', 'Model', 'large', None, None, None]])
        self.assertEqual(read_table_choice(state, handoff), row)

    def test_revoke_and_retry_reject_stale_unrelated_predecessors(self):
        state, handoff = current(), choice()
        parent = copy.deepcopy(handoff['decisions'][0]); state['decisions'] = [parent]
        row = handoff['decisions'][0]
        row.update(id='revoke', status='revoked', predecessor='choice', buyer_words='Undo choice')
        revoked = read_table_choice(state, handoff)
        state['decisions'].append(revoked)
        self.assertEqual(read_table_choice(state, handoff), revoked)
        row['id'] = 'second-revoke'
        with self.assertRaisesRegex(ValueError, 'unsuperseded'):
            read_table_choice(state, handoff)
        state['decisions'] = [parent]
        for change in (dict(predecessor=None), dict(predecessor='missing'),
                       dict(kind='buyer_removal', rule='table-removal')):
            bad = copy.deepcopy(handoff); bad['decisions'][0].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                read_table_choice(state, bad)
        del parent['table_scope']
        with self.assertRaises(ValueError):
            read_table_choice(state, handoff)

    def test_bound_identity_updates_and_portable_reload(self):
        packet = current()
        packet['decisions'] = choice()['decisions']
        state = merge({}, dict(packet, transfer_id='start', base_revision=0))
        for field in ('brand', 'sku', 'market'):
            patch = dict(version=1, transfer_id='change-' + field, base_revision=1,
                         products=[dict(id='a', before={field: state['products'][0].get(field)},
                                        **{field: 'changed'})])
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, 'revoke first'):
                merge(state, patch)
            broken = copy.deepcopy(state)
            broken['products'][0][field] = 'changed'
            for loader in (as_packet, read_project):
                with self.subTest(loader=loader.__name__), self.assertRaisesRegex(ValueError, 'revoke first'):
                    loader(broken)
            portable = copy.deepcopy(broken)
            for key in ('revision', 'transfers', 'product_history'):
                portable.pop(key, None)
            with self.assertRaisesRegex(ValueError, 'revoke first'):
                merge({}, dict(portable, transfer_id='reload', base_revision=0))
        # Non-identity enrichment stays available while the choice is active.
        state = merge(state, dict(version=1, transfer_id='enrich', base_revision=1,
                      products=[dict(id='a', before={'note': None}, note='checked')]))
        revoke = choice()
        revoke['decisions'][0].update(id='undo', status='revoked', predecessor='choice', buyer_words='Undo')
        row = read_table_choice(state, revoke)
        state = merge(state, dict(version=1, transfer_id='undo', base_revision=2, decisions=[row]))
        state = merge(state, dict(version=1, transfer_id='sku', base_revision=3,
                      products=[dict(id='a', before={'sku': 'A'}, sku='enriched')]))
        self.assertEqual(state['products'][0]['sku'], 'enriched')
        self.assertEqual(read_project(state), state)

    def test_strict_envelope_and_decision(self):
        for change in (dict(fields=['price']), dict(id=' '), dict(buyer_words=' '),
                       dict(kind='scope'), dict(rule='table-removal'), dict(predecessor='old'),
                       dict(extra='ignored'), dict(status='other')):
            handoff = choice(); handoff['decisions'][0].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                read_table_choice(current(), handoff)
        for key in ('task', 'transfer_id', 'products', 'observations', 'sources'):
            handoff = choice(); handoff[key] = []
            with self.subTest(key=key), self.assertRaises(ValueError):
                read_table_choice(current(), handoff)
        for decisions in ([], choice()['decisions'] * 2):
            with self.assertRaises(ValueError):
                read_table_choice(current(), dict(version=1, decisions=decisions))


if __name__ == '__main__':
    unittest.main()
