"""Read-only and network-free replay; import path selects exact before/after."""
import json, sys, hashlib
import investigation as inv
import research_preflight as pre
import qualification
import copy
ledger_bytes=open(sys.argv[1],'rb').read()
x=json.loads(ledger_bytes)
b=x['investigations']
def digest(v):
    return hashlib.sha256(json.dumps(v,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
captured={}
def ask(op,prompt,payload,limit):
    assert op=='choose'
    for label in ('candidates','settled'):
        rows=payload[label]
        captured[label]=[r['name'] for r in rows]
        captured[label+'_without_startup_sha256']=digest([{k:v for k,v in r.items() if k!='startup'} for r in rows])
        captured[label+'_startup']={r['name']:r.get('startup') for r in rows if 'startup' in r}
    return {'chosen':[]}
chosen=inv.choose(copy.deepcopy(x),ask,12)
cpu=pre.prepare_plan(copy.deepcopy(x))
q=qualification.review_packets(x)
inspect=['freight_brokerage','junk_removal_coordination','septic_tank_pumping_service']
case={}
for name in inspect:
    d=b['dossiers'][name][-1]
    f={r['id']:r for old in b['dossiers'][name] for r in old.get('findings',[])}
    case[name]={'raw_startup':d['model'].get('startup'),'original_dossier_sha256':digest(d),
                'startup_replayed':inv.startup_of(d['model'],list(f.values()),d.get('result') or {}),
                'summary':inv.summary(name,b['candidates'][name],b['dossiers'][name])['startup']}
out={'ledger_sha256':hashlib.sha256(ledger_bytes).hexdigest(),'source_sha256':hashlib.sha256(open(inv.__file__,'rb').read()).hexdigest(),
     'cases':case,'chooser':captured,'deterministic_chosen':chosen,
     'preflight_candidates':[r['name'] for r in cpu['candidates']],'preflight_query_count':len(cpu['queries']),
     'preflight_sha256':digest(cpu),'review_packet_count':len(q)}
print(json.dumps(out,sort_keys=True,ensure_ascii=False))
