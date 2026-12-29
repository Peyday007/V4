"""Assert actual preflight collection and closeout metric expression bind
the source's counters. Empty preflight workload is a controlled wiring test."""
import ast, concurrent.futures, json, sys, tempfile
from pathlib import Path
from types import SimpleNamespace
def collect(path,source):
    nodes=[n for n in ast.parse(Path(path).read_text()).body if isinstance(n,ast.FunctionDef) and n.name=='collect']
    assert len(nodes)==1
    nodes += [n for n in ast.parse(Path(path).read_text()).body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='SCREEN_AUTHORITY' for t in n.targets)]
    env=dict(ThreadPoolExecutor=concurrent.futures.ThreadPoolExecutor)
    exec(compile(ast.Module(body=nodes,type_ignores=[]),str(path),'exec'),env)
    return env['collect']({'queries':[],'candidates':[]},source,lambda x:x)
def closeout(path,source):
    nodes=[n for n in ast.walk(ast.parse(Path(path).read_text())) if isinstance(n,ast.Expr)
           and isinstance(n.value,ast.Call) and ast.unparse(n.value.func).endswith('.write_text')
           and 'web-read-metrics.json' in ast.unparse(n)]
    assert len(nodes)==1
    with tempfile.TemporaryDirectory() as d:
        exec(compile(ast.Module(body=nodes,type_ignores=[]),str(path),'exec'),dict(out=Path(d),sources=source,json=json))
        return json.loads((Path(d)/'web-read-metrics.json').read_text())
def main():
    pre,gpu,market_receipt=sys.argv[1:]
    metric=json.loads(Path(market_receipt).read_text())['groups'][0]['metrics']
    source=SimpleNamespace(web_read_metrics=lambda:metric,errors=[])
    a=collect(pre,source);b=collect(pre,SimpleNamespace(errors=[]))
    assert a.pop('web_read_metrics')==metric
    assert b.pop('web_read_metrics') is None
    assert a==b and a['decision_evidence_ready_candidate_count'] is None
    assert closeout(gpu,source)==metric
    print(json.dumps(dict(preflight_and_gpu_closeout_exact_metric=True,legacy_without_method_is_unknown=True,other_preflight_fields_unchanged=True,decision_ready=None)))
if __name__=='__main__':main()
