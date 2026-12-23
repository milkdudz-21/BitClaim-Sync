"""Bitjita data adapter and shared-stock planner."""
import json
from collections import Counter, defaultdict
from graphlib import TopologicalSorter
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def api(path, **query):
    url = 'https://bitjita.com/api/' + path
    if query:
        url += '?' + urlencode(query)
    request = Request(url, headers={'User-Agent': 'BitClaimSync/0.2 (github.com/milkdudz-21/BitClaim-Sync)'})
    with urlopen(request, timeout=25) as response:
        return json.load(response)


def sync(cid):
    root = 'claims/' + cid
    return (api(root)['claim'], api(root+'/research')['technologies'],
            api(root+'/inventories'))


def key(stack):
    return str(stack.get('item_type','item'))+':'+str(stack['item_id'])


def stacks(recipe):
    return (recipe.get('consumedItemStacks') or []) + (recipe.get('consumedCargoStacks') or [])


def building(bid):
    data = api('buildings/'+str(bid))
    r = data.get('constructionRecipe')
    if not r or not stacks(r):
        raise ValueError('No material recipe listed for this building.')
    names = {str(x['id']):x['name'] for x in data['itemInfo']+data['cargoInfo']}
    return dict(name=data['building']['name'], inputs=stacks(r), names=names,
                tech=r.get('requiredClaimTechIds',[]))


def recipe(k):
    kind, iid = k.split(':')
    if kind != 'item':
        raise ValueError('Cargo and claim supplies are tracked directly.')
    for r in api('items/'+iid)['craftingRecipes']:
        qty = sum(int(x['quantity']) for x in r.get('craftedItemStacks',[]) if key(x)==k)
        if qty and stacks(r) and float(r.get('chance',1))==1 and all(key(x)!=k for x in stacks(r)):
            return dict(inputs=stacks(r), output=qty, station=r.get('buildingName') or 'Hand craft',
                        names={str(x['id']):x['name'] for x in r.get('consumedItems',[])})
    raise ValueError('No guaranteed crafting recipe found. Gather, trade or supply this item directly.')


def calculate(claim, techs, inv, goals, recipes):
    stock, need, names, jobs = Counter(), Counter(), {}, {}
    locations = defaultdict(Counter)
    for b in inv['buildings']:
        for slot in b['inventory'] or []:
            s = slot.get('contents')
            if s and not slot.get('locked'):
                k = key(s)
                stock[k] += int(s['quantity'])
                locations[k][b.get('buildingNickname') or b['buildingName']] += int(s['quantity'])
    stock['supplies'] = int(claim['supplies'])
    names['supplies'] = 'Claim supplies'
    locations['supplies']['Claim reserve'] = stock['supplies']
    tech = {str(t['id']):t for t in techs}
    seen, steps = set(), []

    def add(inputs, labels, times=1):
        for x in inputs:
            k = key(x)
            need[k] += times*int(x['quantity'])
            names[k] = labels.get(str(x['item_id']), k)

    def visit(tid):
        t = tech.get(str(tid))
        if not t or t['isResearched'] or t['id'] in seen:
            return
        seen.add(t['id'])
        for dep in t['requirements']:
            visit(dep)
        if t['cannotBeResearched']:
            return
        steps.append(t['name'])
        need['supplies'] += int(t['suppliesCost'])
        add(t['input'], {str(x['itemId']):x['name'] for x in t['items']})

    for g in goals:
        if 'tid' in g:
            visit(g['tid'])
        else:
            for tid in g['tech']:
                visit(tid)
            add(g['inputs'],g['names'],g['qty'])
    # Process parent demands before ingredients, even when goals share a component.
    graph = TopologicalSorter()
    for parent, r in recipes.items():
        for s in r['inputs']:
            graph.add(key(s), parent)
    for k in graph.static_order():
        missing = need[k]-stock[k]
        if missing>0 and k in recipes:
            r=recipes[k]
            count=(missing+r['output']-1)//r['output']
            jobs[k]=(count,r['station'])
            add(r['inputs'],r['names'],count)
    return {k:v for k,v in need.items() if v}, stock, names, locations, jobs, steps
