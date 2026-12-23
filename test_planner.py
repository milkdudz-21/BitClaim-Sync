import unittest
from graphlib import CycleError
from planner import calculate


def item(i,n):
    return dict(item_id=i,item_type='item',quantity=n)


class PlanningTests(unittest.TestCase):
    def test_shared_stock(self):
        inv={'buildings':[dict(buildingName='Depot',inventory=[
            dict(contents=item(1,3)),dict(contents=item(2,8),locked=True)])]}
        goals=[dict(inputs=[item(1,5),item(2,1)],qty=2,names={},tech=[])]
        recipes={'item:1':dict(inputs=[item(2,4)],output=2,names={},station='Bench')}
        need,stock,_,_,jobs,_=calculate({'supplies':0},[],inv,goals,recipes)
        self.assertEqual(jobs['item:1'][0],4)
        self.assertEqual(need['item:2'],18)
        self.assertEqual(stock['item:2'],0)

    def test_shared_research(self):
        techs=[dict(id=str(i),name=str(i),isResearched=False,requirements=[1] if i>1 else [],
                    cannotBeResearched=False,input=[],items=[],suppliesCost='50') for i in (1,2,3)]
        need,*_=calculate({'supplies':500},techs,{'buildings':[]},[dict(tid='2'),dict(tid='3')],{})
        self.assertEqual(need['supplies'],150)

    def test_cycle(self):
        with self.assertRaises(CycleError):
            calculate({'supplies':0},[],{'buildings':[]},[],
                      {'item:1':dict(inputs=[item(1,1)])})

class PlayerTests(unittest.TestCase):
    def test_skill_limits(self):
        from focus import eligible
        p={'levels':{'7':37,'2':62}}
        self.assertTrue(eligible([('2',53,'Forestry')],p))
        self.assertFalse(eligible([('2',53,'Forestry'),('7',50,'Scholar')],p))
        self.assertFalse(eligible([('22',1,'Unknown')],p))

    def test_storage_overlap(self):
        from storage import combine
        crate=dict(entityId='4',buildingName='Chest',inventory=[dict(contents=item(1,7))])
        bag=dict(entityId='5',ownerEntityId='6',inventoryName='Inventory',
                 pockets=[dict(contents=dict(itemId=1,itemType=0,quantity=2))])
        stash=dict(bag,entityId='7',inventoryName='Settlement Stash')
        sources={'Bags':[dict(inventories=[bag,stash])],'House':[dict(inventories=[crate])]}
        merged,_,counts=combine(({'supplies':0},[],dict(buildings=[crate])),sources,'6')
        self.assertEqual(counts['item:1'],{'Bags':2,'House':7})
        self.assertEqual(calculate(*merged,[],{})[1]['item:1'],9)

class OrderTests(unittest.TestCase):
    def test_chain_and_team(self):
        from focus import ordered_tasks
        data=({'supplies':100},[dict(id='1',name='Upgrade',isResearched=False,
              requirements=[],cannotBeResearched=False,input=[item(3,2)],items=[dict(itemId=3,name='Book')],
              suppliesCost='10')],{'buildings':[]})
        routes={'item:3':dict(inputs=[item(2,2)],names={'2':'Paper'},station='Desk',output=1,
                              req=[('7',50,'Scholar')]),
                'item:2':dict(inputs=[item(1,3)],names={'1':'Logs'},station='Mill',output=1,
                              req=[('3',1,'Carpentry')])}
        info={'item:1':dict(gather=[dict(req=[('2',2,'Forestry')],site='Tree')])}
        player=dict(levels={'7':37,'2':62,'3':55})
        plan=ordered_tasks(data,[dict(tid='1')],routes,info,player)
        self.assertEqual([x[0] for x in plan],[1,2,3,4])
        self.assertEqual([x[1] for x in plan],[True,True,False,False])
        self.assertEqual([x[2][1] for x in plan],['12','4','2','1'])
        self.assertIn('After #2',plan[2][3])
        self.assertIn('#2 Paper',plan[0][3])
        self.assertEqual(plan[-1][2][-1],'Research')
        data[2]['buildings'].append(dict(buildingName='Depot',inventory=[dict(contents=item(2,4))]))
        plan=ordered_tasks(data,[dict(tid='1')],routes,info,player)
        self.assertEqual([x[2][-1] for x in plan],['Craft','Research'])
