"""Compact local cache of public recipe and gathering requirements."""
from planner import api, stacks, key, calculate, label_for
from pathlib import Path
from graphlib import CycleError
from time import time, sleep
from urllib.error import HTTPError
import json
import re
from collections import Counter


def lookup(name):
    d=api('leaderboard/skills', search=name, pageSize=100)
    for p in d['players']:
        if p['username'].casefold()==name.casefold():
            return dict(pid=str(p['entityId']),name=p['username'],levels=p['skills'],names=d['skillNames'])
    raise ValueError('No exact match. Check the player name.')


def describe(k):
    kind,ident=k.split(':')
    d=api(('cargo/' if kind=='cargo' else 'items/')+ident)
    entry=d.get(kind) or {}
    options=[]
    for r in d.get('craftingRecipes') or []:
        if r['name'].lower().startswith(('unpack','unbundle','open ')):continue
        inputs=stacks(r)
        if not inputs or any(key(x)==k for x in inputs):continue
        direct=sum(int(x['quantity']) for x in r.get('craftedItemStacks',[]) if key(x)==k)
        # Item-list outputs report the expected quantity for the requested target.
        # It already includes the probability, even when a batch can drop several.
        target=str(r.get('targetId'))==ident
        qty=float(r.get('outputQuantity') or 0) if target else 0
        chance=float(r.get('chance') or 0)
        if not qty and direct and chance==1:qty=direct
        if not qty or qty<=0:continue
        req=[[str(x['skill_id']),int(x['level']),(x.get('skill') or {}).get('name','Skill')] for x in r.get('levelRequirements') or []]
        tools=', '.join(f"{x.get('name','Tool')} T{x['level']}" for x in r.get('toolRequirements') or [])
        labels={str(x['id']):x['name'] for x in r.get('consumedItems') or []}
        options.append(dict(inputs=inputs,output=qty,station=r.get('buildingName') or 'Hand craft',
            names=labels,req=req,tools=tools,variable=not direct or chance!=1 or not qty.is_integer(),
            chance=chance,method=r['name'],trophy='trophy' in r['name'].lower()))
    title=entry.get('name','')
    def priority(option):
        method=option['method']
        regular=True
        if title.endswith('Fish Oil'):
            regular=method.endswith(' Products') and not option['trophy']
        elif title.endswith('Study Journal'):
            regular=method=='Craft '+title and not any(v.endswith('Study Scroll') for v in option['names'].values())
        return not regular,option['trophy'],option['variable'],len(option['inputs']),-option['output']
    options.sort(key=priority)
    craft=options[0] if options else None
    if craft:
        craft['alternatives']=[f"{label_for(o['names'],o['inputs'][0])} ({o['output']:g} per batch)"
            for o in options[1:] if not o['trophy'] and len(o['inputs'])==1]
        if title.endswith('Fish Oil'):
            craft['substitutes']=[o for o in options[1:] if not priority(o)[0] and len(o['inputs'])==1]
    sources=[]
    for s in d.get('gatheringSources') or []:
        skill=s.get('skill') or {}
        tool=s.get('tool') or {}
        req=[]
        if skill.get('id') and skill.get('level') is not None:
            req=[[str(skill['id']),int(skill['level']),skill['name']]]
        sources.append(dict(req=req,site=s['name'],tool=f"{tool['name']} T{tool['level']}" if tool else '',
             chance=float(s.get('chancePerEffort') or 0)))
    description=entry.get('description') or ''
    vendor='Rumbagh' if 'Rumbagh' in description and ('Sold by' in description or 'Purchased from' in description) else ''
    return dict(craft=craft,gather=sorted(sources,key=lambda x:-x['chance']),stamp=time(),
                version=3,tier=entry.get('tier'),name=entry.get('name'),description=description,vendor=vendor)


def eligible(req,profile):
    return bool(req) and all(int(profile['levels'].get(i,-1))>=level for i,level,_ in req)


def yield_route(r,reference):
    # The supplied reference uses the modal successful stack times its drop rate.
    # Keep the API's full weighted expectation for players who prefer that estimate.
    if reference and r.get('variable') and len(r['inputs'])==1:
        fish=key(r['inputs'][0])
        rate={'cargo:6002':1.5,'cargo:6003':1.1}.get(fish)
        if rate and 'Products' in r.get('method',''):
            return dict(r,output=rate,reference=True)
    return r


def explore(data,goals,manual,root,fetch=True,notify=lambda s:None,reference=True):
    folder=root/'recipes'
    folder.mkdir(exist_ok=True,parents=True)
    routes={k:yield_route(v,reference) for k,v in manual.items()}
    info={}
    pending=[]
    calls=0
    for depth in range(40):
        need,stock,names,*_=calculate(*data,goals,routes)
        pending=[k for k in need if k!='supplies' and stock[k]<need[k] and k not in info]
        if not pending:break
        changed=False
        for k in pending:
            file=folder/(k.replace('cargo:','cargo-').replace('item:','')+'.json')
            details=None
            if file.exists():
                try:details=json.loads(file.read_text())
                except ValueError:pass
            legacy=details and not details.get('version') and not details['gather'] and not details['craft']
            revised=details and details.get('version')!=3 and names[k].endswith(('Fish Oil','Study Journal','Pebbles'))
            if fetch and (not details or revised or legacy or time()-details['stamp']>86400) and calls<55:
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
            if k in routes or not details['craft'] or (details['gather'] and not names[k].endswith(('Pebbles',' Brick',"Potter's Mix"))):continue
            routes[k]=yield_route(details['craft'],reference)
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

    def tier_of(k):
        d=info.get(k,{})
        tier=int(d.get('tier') or 0)
        if tier>0:return tier
        first=names[k].split(' ')[0]
        mapped={'Basic':1,'Rough':1,'Simple':2,'Sturdy':3,'Infused':3,'Fine':4,'Exquisite':5}
        if first in mapped:return mapped[first]
        req,src=requirements(k)
        tool=(src or {}).get('tool','') or routes.get(k,{}).get('tools','')
        match=re.search(r'T(\d+)',tool)
        return int(match[1]) if match else 0

    def order(k):
        req,_=requirements(k)
        tier=tier_of(k)
        return stage(k),k in jobs,tier,names[k].casefold(),k

    keys=sorted(pending,key=order)
    numbers={k:i for i,k in enumerate(keys,1)}
    uses={}
    for parent,deps in parents.items():
        for dep in deps:
            uses.setdefault(dep,[]).append(parent)
    estimated=set()
    for k in reversed(keys):
        if k in jobs and (routes[k].get('variable') or k in estimated):
            estimated.update(parents[k])
    rows=[]
    early=[]
    remaining=stock.copy()
    for k in keys:
        req,source=requirements(k)
        mine=eligible(req,profile)
        skill=' + '.join(x[2] for x in req) or '—'
        if tier_of(k):skill+=f'  T{tier_of(k)}'
        levels=', '.join(f"{profile['levels'].get(i,'?')} / {lv}" for i,lv,_ in req) or '—'
        amount=need[k]-stock[k]
        if k in jobs:
            r=routes[k]
            count,station=jobs[k]
            for runs,alt in jobs.extra.get(k,[]):
                fish=alt['inputs'][0]
                title=label_for(alt['names'],fish)
                desc=f"Stored {title} × {runs:,} · Expected {runs*alt['output']:,.2f} × {names[k]} · {alt['station']}"
                early.append((1,eligible(alt['req'],profile),[names[k]+' ← '+title,f'{runs:,}',skill,levels,'Craft'],desc))
                remaining[key(fish)]-=runs*int(fish['quantity'])
            if not count:continue
            costs=Counter()
            for x in r['inputs']:costs[key(x)]+=int(x['quantity'])
            ready=min([count]+[max(0,remaining[x])//n for x,n in costs.items() if n])
            for x,n in costs.items():remaining[x]-=ready*n
            if 0<ready<count:
                inputs=', '.join(f'{ready*n:,} × {names[x]}' for x,n in costs.items())
                desc=f"Start now · {ready:,} of {count:,} batches at {station} · {inputs}"
                if r.get('variable'):desc+=f" · Expected output {ready*r['output']:,.2f}"
                label=names[k]+(' ← '+names[next(iter(costs))] if len(costs)==1 else '')
                early.append((1,mine,[label,f'{ready:,}',skill,levels,'Partial'],desc))
                count-=ready
            deps=sorted(numbers[x] for x in parents[k])
            wait='After '+', '.join('#'+str(i) for i in deps) if deps else 'Inputs in stock'
            items=', '.join(f"{int(x['quantity'])*count:,} × {names[key(x)]}" for x in r['inputs'])
            detail='  ·  '.join(filter(None,[wait,f'{count:,} batches at {station}',r.get('tools'),items]))
            if r.get('variable'):
                rate=('Plan' if r.get('reference') else 'Average')+f" {r['output']:g} per batch"
                if 0<r.get('chance',0)<1:rate+=f" · {r['chance']:.2%} chance"
                detail=f"{rate} · Est. {count:,} batches · {items} · {station} · {r.get('tools','')} · {wait}"
                if r.get('alternatives'):detail+=' / Other inputs: '+', '.join(r['alternatives'])
            action='Craft'
            amount=count
        elif source:
            action='Gather'
            detail='  ·  '.join(filter(None,[source['site'],source.get('tool'),
                f"{source['chance']:.2%} per effort" if source.get('chance') else 'Yield varies']))
            others=[x['site'] for x in info[k]['gather'] if x['site']!=source['site']]
            if others:detail+=' / Other sources: '+', '.join(others[:6])
            if info[k].get('description'):detail+=' / '+info[k]['description']
        elif info.get(k,{}).get('vendor'):
            action='Buy'
            detail='Buy from '+info[k]['vendor']+'. '+info[k]['description']
        elif k=='supplies':
            action='Supply'
            detail='Replenish the claim reserve before starting research.'
        elif k not in info:
            action='Scan'
            detail='Recipe not checked. Run Scan ingredients to resolve this step.'
        else:
            action='Source'
            detail='No supported production route. Obtain from storage, trade or another player.'
        if k in estimated:detail='Estimated quantity · '+detail
        if k in uses:
            outputs=sorted(uses[k],key=numbers.get)
            detail+='   /   Used for '+', '.join(f'#{numbers[x]} {names[x]}' for x in outputs)
        if req and not mine:
            detail='Team needed · '+detail
        elif not req and action in ('Craft','Gather'):
            detail='Verify skill requirements · '+detail
        label=info.get(k,{}).get('name') or names[k]
        if k in jobs and len(r['inputs'])==1:
            label+=' ← '+names[key(r['inputs'][0])]
        quantity=('~' if k in estimated or (k in jobs and r.get('variable')) else '')+f'{amount:,}'
        rows.append((stages[k],mine,[f"#{numbers[k]}  {label}",quantity,skill,levels,action],detail))
    # Keep step references valid when the stocked share is shown in wave one.
    rows.extend(early)
    rows.sort(key=lambda x:(x[0],x[2][-1] in ('Craft','Partial')))
    ids={}
    for i,(_,_,fields,_) in enumerate(rows,1):
        match=re.match(r'#(\d+)  ',fields[0])
        if match:
            ids[int(match[1])]=i
            fields[0]=fields[0][match.end():]
        fields[0]=f'#{i}  '+fields[0]
    def replace_ref(match):
        number=int(match[1])
        return '#'+str(ids[number]) if number in ids else 'stocked batch'
    rows=[(s,m,f,re.sub(r'#(\d+)',replace_ref,d)) for s,m,f,d in rows]
    last=max(stages.values(),default=0)
    for name in research:
        last+=1
        t=next(x for x in data[1] if x['name']==name and not x['isResearched'])
        cost=', '.join(f"{s['quantity']:,} × {names[key(s)]}" for s in t['input'])
        detail=f"Research {name} at the claim. {int(t['suppliesCost']):,} supplies. "+cost
        rows.append((last,False,[f'#{len(rows)+1}  {name}','1','Claim','—','Research'],detail))
    for goal in goals:
        if 'tid' in goal or goal.get('shopping'):continue
        detail='Build after research. '+', '.join(f"{int(s['quantity'])*goal['qty']:,} × {names[key(s)]}" for s in goal['inputs'])
        rows.append((last+1,False,[f"#{len(rows)+1}  {goal['name']}",str(goal['qty']),'Claim','—','Build'],detail))
    return rows


def tasks(data,goals,manual,profile,root,reference=True):
    routes,info=explore(data,goals,manual,root,False,reference=reference)
    return ordered_tasks(data,goals,routes,info,profile)
