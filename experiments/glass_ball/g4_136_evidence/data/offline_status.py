"""Run exact status CLI with read-only/public state and no network or subprocess."""
import pathlib,runpy,sys
root=pathlib.Path(__file__).resolve().parent
src=root/'source'
def reject(event, args):
    if event.startswith('socket.') or event in {'subprocess.Popen','os.system','os.exec','os.posix_spawn','os.spawn'}:
        raise RuntimeError(f'Forbidden IO event: {event}')
sys.addaudithook(reject)
sys.path.insert(0,str(src))
sys.argv=[str(src/'runtime.py'),'gb2','--status','--state',str(root/'stage/public-research-state.json'),'--sources-file',str(src/'research-tick.json')]
runpy.run_path(str(src/'runtime.py'),run_name='__main__')
