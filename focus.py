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
    for depth in range(40):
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

def ordered_tasks(data,goals,routes,info,profile):
    """Give each shortage a stage after all of its outstanding inputs."""
    need,stock,names,_,jobs,research=calculate(*data,goals,routes)
    pending={k for k,n in need.items() if n>stock[k]}
    stages={}
    parents={}
    def stage(k):
        if k not in stages:
            inputs=routes[k]['inputs'] if k in jobs else []
            deps={key(s) for s in inputs if key(s) in pending}
            parents[k]=deps
            stages[k]=1+max((stage(x) for x in deps),default=0)
            if k in jobs:stages[k]=max(2,stages[k])
        return stages[k]

    def requirements(k):
        d=info.get(k,{})
        if k in jobs:
            r=routes[k]
            return r.get('req') or (d.get('craft') or {}).get('req',[]),None
        sources=d.get('gather',[])
        if sources:
            source=next((x for x in sources if eligible(x['req'],profile)),sources[0])
            return source['req'],source
        return [],None

    def order(k):
        req,_=requirements(k)
        return stage(k),not eligible(req,profile),names[k].casefold(),k

    keys=sorted(pending,key=order)
    numbers={k:i for i,k in enumerate(keys,1)}
    uses={}
    for parent,deps in parents.items():
        for dep in deps:
            uses.setdefault(dep,[]).append(parent)
    rows=[]
    for k in keys:
        req,source=requirements(k)
        mine=eligible(req,profile)
        skill=' + '.join(x[2] for x in req) or '—'
        levels=', '.join(f"{profile['levels'].get(i,'?')} / {lv}" for i,lv,_ in req) or '—'
        amount=need[k]-stock[k]
        if k in jobs:
            r=routes[k]
            count,station=jobs[k]
            deps=sorted(numbers[x] for x in parents[k])
            wait='After '+', '.join('#'+str(i) for i in deps) if deps else 'Inputs in stock'
            items=', '.join(f"{int(x['quantity'])*count:,} × {names[key(x)]}" for x in r['inputs'])
            detail='  ·  '.join(filter(None,[wait,f'{count:,} batches at {station}',r.get('tools'),items]))
            action='Craft'
        elif source:
            action='Gather'
            detail='  ·  '.join(filter(None,[source['site'],source.get('tool'),
                f"{source['chance']:.2%} per effort" if source.get('chance') else 'Yield varies']))
        elif k=='supplies':
            action='Supply'
            detail='Replenish the claim reserve before starting research.'
        elif k not in info and k.startswith('item:'):
            action='Scan'
            detail='Recipe not checked. Run Scan ingredients to resolve this step.'
        else:
            action='Source'
            detail='No supported production route. Obtain from storage, trade or another player.'
        if k in uses:
            outputs=sorted(uses[k],key=numbers.get)
            detail+='   /   Used for '+', '.join(f'#{numbers[x]} {names[x]}' for x in outputs)
        if req and not mine:
            detail='Team needed · '+detail
        elif not req and action in ('Craft','Gather'):
            detail='Verify skill requirements · '+detail
        rows.append((stages[k],mine,[f"#{numbers[k]}  {names[k]}",f'{amount:,}',skill,levels,action],detail))
    last=max(stages.values(),default=0)
    for name in research:
        last+=1
        t=next(x for x in data[1] if x['name']==name and not x['isResearched'])
        cost=', '.join(f"{s['quantity']:,} × {names[key(s)]}" for s in t['input'])
        detail=f"Research {name} at the claim. {int(t['suppliesCost']):,} supplies. "+cost
        rows.append((last,False,[f'#{len(rows)+1}  {name}','1','Claim','—','Research'],detail))
    for goal in goals:
        if 'tid' in goal:continue
        detail='Build after research. '+', '.join(f"{int(s['quantity'])*goal['qty']:,} × {names[key(s)]}" for s in goal['inputs'])
        rows.append((last+1,False,[f"#{len(rows)+1}  {goal['name']}",str(goal['qty']),'Claim','—','Build'],detail))
    return rows


def tasks(data,goals,manual,profile,root):
    routes,info=explore(data,goals,manual,root,False)
    return ordered_tasks(data,goals,routes,info,profile)
