import unittest
from unittest.mock import patch
from storage import personal_stock, combine


class CacheTests(unittest.TestCase):
    def test_cache_ownership_filters_and_duplicates(self):
        stack = dict(itemId=12, itemType=0, quantity=7)
        cache = dict(entityId='1', playerOwnerEntityId='8', ownerEntityId='9',
                     inventoryName="Example's Personal Cache (II)",
                     pockets=[dict(contents=stack), dict(contents=stack, locked=True)])
        doc = dict(inventories=[cache, dict(cache, entityId='2', playerOwnerEntityId='7'),
                                dict(cache, entityId='3', inventoryName='Settlement Stash')])
        with patch('storage.api', side_effect=[doc, []]):
            sources, failed = personal_stock('8')
        self.assertFalse(failed)
        data = ({}, [], dict(buildings=[]))
        sources['Cache'].append(doc)
        self.assertEqual(combine(data, sources, '8')[2]['item:12'], {'Cache': 7})
        del sources['Cache']
        self.assertFalse(combine(data, sources, '8')[2])
