"""Bitjita data adapter and shared-stock planner."""
import json
from fractions import Fraction
from math import ceil
from collections import Counter, defaultdict
from graphlib import TopologicalSorter
from urllib.parse import urlencode, urlsplit, parse_qs
import re
from urllib.request import Request, urlopen


def api(path, **query):
    url = 'https://bitjita.com/api/' + path
    if query:
        url += '?' + urlencode(query)
    request = Request(url, headers={'User-Agent': 'BitClaimSync/0.4 (github.com/milkdudz-21/BitClaim-Sync)'})
    with urlopen(request, timeout=25) as response:
        return json.load(response)


def sync(cid):
    root = 'claims/' + cid
    return (api(root)['claim'], api(root+'/research')['technologies'],
            api(root+'/inventories'))


def key(stack):
    return str(stack.get('item_type','item'))+':'+str(stack['item_id'])


def label_for(labels,stack):
    # Bitjita's combined item table shifts cargo IDs by UINT32_MAX.
    raw=int(stack['item_id'])
    if stack.get('item_type')=='cargo':
        return labels.get('cargo:'+str(raw)) or labels.get(str(raw+4294967295)) or labels.get(str(raw)) or 'Unidentified cargo'
    return labels.get(str(raw),'Unidentified material')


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


class Jobs(dict):
    """Primary processing batches and optional runs using stocked substitutes."""
    def __init__(self):
        super().__init__()
        self.extra=defaultdict(list)


def calculate(claim, techs, inv, goals, recipes):
    stock, need, names, jobs = Counter(), Counter(), {}, Jobs()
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
            names[k] = label_for(labels,x)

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
            missing=Fraction(missing)
            for alt in r.get('substitutes',[]):
                if missing<=0:break
                fish=alt['inputs'][0]
                item=key(fish)
                available=max(0,stock[item]-need[item])//int(fish['quantity'])
                rate=Fraction(str(alt['output']))
                runs=min(available,ceil(missing/rate))
                if runs:
                    add(alt['inputs'],alt['names'],runs)
                    jobs.extra[k].append((runs,alt))
                    missing-=runs*rate
            count=max(0,ceil(missing/Fraction(str(r['output']))))
            jobs[k]=(count,r['station'])
            add(r['inputs'],r['names'],count)
    return {k:v for k,v in need.items() if v}, stock, names, locations, jobs, steps


def linked_plan(url):
    parts=urlsplit(url)
    query=parse_qs(parts.fragment)
    claim=query.get('claimIds',[''])[0]
    shopping=query.get('shopping',[''])[0]
    if parts.hostname!='bitcraftsync.app' or not re.fullmatch('[0-9]+',claim):
        raise ValueError('Use a single-claim BitCraft Sync link.')
    needs=Counter()
    for pair in shopping.split(','):
        match=re.fullmatch(r'([ic])[.]([0-9]+):([1-9][0-9]*)',pair)
        if not match:raise ValueError('Expected a shopping list with item or cargo quantities.')
        kind='item' if match[1]=='i' else 'cargo'
        needs[kind+':'+match[2]]+=int(match[3])
    return claim,needs


def link_goals(techs,needs):
    for t in techs:
        if not t['isResearched'] and not t['cannotBeResearched']:
            amounts=Counter()
            for x in t['input']:amounts[key(x)]+=int(x['quantity'])
            if amounts==needs:return [dict(tid=str(t['id']),name=t['name'])]
    goals=[]
    for k,n in needs.items():
        kind,i=k.split(':')
        name=api(('items/' if kind=='item' else 'cargo/')+i)[kind]['name']
        goals.append(dict(name=name,qty=n,shopping=True,tech=[],names={i:name},
                          inputs=[dict(item_id=int(i),item_type=kind,quantity=1)]))
    return goals
