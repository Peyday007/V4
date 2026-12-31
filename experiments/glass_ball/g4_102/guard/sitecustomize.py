# Local native CLI test guard: permit finite exact-source children only.
import json, os, sys
from pathlib import Path
root=Path(os.environ['G4_GUARD_SANDBOX']).resolve()
tree=Path(os.environ['G4_GUARD_TREE']).resolve()
parent=Path(os.environ['G4_GUARD_RUNNER']).resolve()
is_parent=Path(sys.argv[0]).resolve()==parent
log=root/'audit.jsonl'
def inside(p):
    return not isinstance(p,int) and Path(os.fsdecode(p)).resolve().is_relative_to(root)
def record(kind,name):
    with open(log,'a') as f:
        f.write(json.dumps([kind,name])+'\n')
def reject(name):
    record('denied',name)
    raise RuntimeError('G4 offline guard refused '+name)
def hook(event,args):
    if event.startswith('socket.') or event in {'os.system','os.exec','os.posix_spawn','os.spawn','os.fork','os.forkpty'}:
        reject(event)
    if event=='subprocess.Popen':
        executable,cmd,cwd,env=args
        if not is_parent or not isinstance(cmd,(tuple,list)) or Path(os.fsdecode(executable)).resolve()!=Path(sys.executable).resolve() or env is not None:
            reject(event)
        cmd=list(map(os.fsdecode,cmd))
        # Strict invocation shape. Every writable/read fixture argument is under fresh sandbox.
        if len(cmd)==4 and Path(cmd[1]).resolve()==tree/'baseline.py' and all(inside(x) for x in cmd[2:]):
            record('allowed','baseline.py')
        elif len(cmd)==11 and cmd[1:4]==['-m','reviewed_source_priority','--bundle'] and cmd[5]=='--request' and cmd[7]=='--summary' and cmd[9:]==['--require-workload-minutes','25'] and all(inside(cmd[i]) for i in (4,6,8)) and cwd is not None and Path(cwd).resolve()==tree:
            record('allowed','reviewed_source_priority')
        else:
            reject(event)
    if event=='open':
        p,mode,flags=args
        if not isinstance(p,int) and flags & (os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND) and not inside(p):
            reject('outside-sandbox write')
    if event in {'os.mkdir','os.remove','os.rmdir','os.chmod','os.chown','os.utime','os.symlink','os.link','os.rename'}:
        paths=args[:2] if event in {'os.rename','os.symlink','os.link'} else args[:1]
        # relative operations with a dir_fd arise in shutil.rmtree, rooted in the test-created tempdir.
        if event in {'os.rmdir','os.remove'} and len(args)>1 and args[1] is not None and args[1]!=-1:
            for p in paths:
                if not inside(Path('/proc/self/fd')/str(args[1])/os.fsdecode(p)): reject('outside-sandbox '+event)
        elif not all(inside(p) for p in paths):
            reject('outside-sandbox '+event)
sys.addaudithook(hook)
record('startup','parent' if is_parent else 'child')
