"""Compact local cache of public recipe and gathering requirements."""
from planner import api, stacks, key, calculate
from pathlib import Path
from graphlib import CycleError
from time import time, sleep
from urllib.error import HTTPError
import json


def lookup(name):
    d=api('leaderboard/skills', search=name, pageSize=100)
    for p in d['players']:
        if p['username'].casefold()==name.casefold():
            return dict(pid=str(p['entityId']),name=p['username'],levels=p['skills'],names=d['skillNames'])
    raise ValueError('No exact match. Check the player name.')


def describe(k):
    d=api('items/'+k.split(':')[1])
    options=[]
    for r in d.get('craftingRecipes') or []:
        if r['name'].lower().startswith(('unpack','unbundle','open ')):continue
        qty=sum(int(x['quantity']) for x in r.get('craftedItemStacks',[]) if key(x)==k)
        inputs=stacks(r)
        if not qty or not inputs or float(r.get('chance') or 0)!=1 or any(key(x)==k for x in inputs):continue
        req=[[str(x['skill_id']),int(x['level']),(x.get('skill') or {}).get('name','Skill')] for x in r.get('levelRequirements') or []]
        tools=', '.join(f"{x.get('name','Tool')} T{x['level']}" for x in r.get('toolRequirements') or [])
        options.append(dict(inputs=inputs,output=qty,station=r.get('buildingName') or 'Hand craft',
            names={str(x['id']):x['name'] for x in r.get('consumedItems') or []},req=req,tools=tools))
    sources=[]
    for s in d.get('gatheringSources') or []:
        skill=s.get('skill') or {}
        tool=s.get('tool') or {}
        if not skill.get('id') or skill.get('level') is None:continue
        sources.append(dict(req=[[str(skill['id']),int(skill['level']),skill['name']]],
             site=s['name'],tool=f"{tool['name']} T{tool['level']}" if tool else '',
             chance=float(s.get('chancePerEffort') or 0)))
    return dict(craft=min(options,key=lambda x:len(x['inputs']),default=None),
                gather=sorted(sources,key=lambda x:-x['chance']),stamp=time())


def eligible(req,profile):
    return bool(req) and all(int(profile['levels'].get(i,-1))>=level for i,level,_ in req)


def explore(data,goals,manual,root,fetch=True,notify=lambda s:None):
    folder=root/'recipes'
    folder.mkdir(exist_ok=True,parents=True)
    routes=dict(manual)
    info={}
    pending=[]
    calls=0
    for depth in range(9):
        need,stock,names,*_=calculate(*data,goals,routes)
        pending=[k for k in need if k.startswith('item:') and stock[k]<need[k] and k not in info]
        if not pending:break
        changed=False
        for k in pending:
            file=folder/(k.split(':')[1]+'.json')
            details=None
            if file.exists():
                try:details=json.loads(file.read_text())
                except ValueError:pass
            if fetch and (not details or time()-details['stamp']>86400) and calls<55:
                notify('Checking skill requirements  •  '+names[k])
                calls+=1
                try:
                    details=describe(k)
                    file.write_text(json.dumps(details))
                except HTTPError as e:
                    if e.code==429:raise
                sleep(.25)
            if not details:continue
            info[k]=details
            if k in routes or not details['craft'] or details['gather']:continue
            routes[k]=details['craft']
            try:calculate(*data,goals,routes)
            except CycleError:del routes[k]
            else:changed=True
        if not changed:break
    return routes,info

def tasks(data,goals,manual,profile,root,mode):
    routes,info=explore(data,goals,manual,root,False)
    need,stock,names,locations,jobs,steps=calculate(*data,goals,routes)
    rows=[]
    unseen=0
    for k,n in need.items():
        q=n-stock[k]
        if q<=0 or k=='supplies':continue
        d=info.get(k)
        if not d:
            unseen+=1
            continue
        valid=[s for s in d['gather'] if eligible(s['req'],profile)]
        route=routes.get(k)
        if valid and mode!='Craft':
            s=valid[0]
            req=s['req']
            details='   •   '.join(filter(None,[s['site'],s['tool'],f"{s['chance']:.2%} per effort" if s['chance'] else 'Yield varies']))
            if len(valid)>1:details+='   /   Also: '+', '.join(x['site'] for x in valid[1:5])
            action='Gather'
        elif route and mode!='Gather' and d['craft'] and eligible(d['craft']['req'],profile):
            r=d['craft']
            req=r['req']
            count=jobs[k][0]
            items=', '.join(f"{int(x['quantity'])*count:,} × {names.get(key(x),key(x))}" for x in route['inputs'])
            details=f"{count:,} batches · {r['station']} · {r['tools']}   /   {items}"
            ready=all(stock[key(x)]>=need[key(x)] for x in route['inputs'])
            action='Craft' if ready else 'Prep'
            if not ready:details='Inputs short  /  '+details
        else:continue
        skill=' + '.join(x[2] for x in req)
        levels=', '.join(f"{profile['levels'][i]} / {lv}" for i,lv,_ in req)
        rows.append(([names[k],f'{q:,}',skill,levels,action],details))
    return sorted(rows,key=lambda r:(r[0][4]!='Gather',r[0][0])),unseen

