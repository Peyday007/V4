"""Replay G2-92 with the two pinned repository SELECT statements in SQLite."""
import hashlib, json, pathlib, subprocess, sys, tempfile
root=pathlib.Path(__file__).resolve().parent
projection=pathlib.Path(sys.argv[1]).resolve()
repos=pathlib.Path(sys.argv[2]).resolve()

def query(name, sha, method, first):
    body=(repos/(name+'.ts')).read_bytes()
    assert hashlib.sha1(b'blob %d\0'%len(body)+body).hexdigest()==sha
    source=body.decode().split('export async function '+method+'(',1)[1]
    start=source.index(first)
    return source[start:source.index(chr(96),start)]
claims=query('research','220bf684558645aa5d081aa2efe1dd90fe04cb2b','citableClaims','SELECT c.* FROM research_claims')
missions=query('russellMissions','8717ab795ab39cdb549a5749f2eb44481b1c665b','missionsForCandidates','SELECT * FROM russell_missions')
source=(root/'replay.mjs').read_text()
def sub(old,new):
    global source
    assert source.count(old)==1,old
    source=source.replace(old,new)
sub('function scenario() {',"""import {DatabaseSync} from 'node:sqlite';
const claimSql="""+json.dumps(claims)+""";
const missionSql="""+chr(96)+missions+chr(96)+""".toString();
function scenario() {""")
# Parameterise the repo's candidate list only where the original function does.
sub('const missionSql=', 'const missionSql=(slice)=>')
sub('  const deps = {',"""
  const database = new DatabaseSync(':memory:');
  database.exec('CREATE TABLE research_claims(id TEXT,fragment_id TEXT,orchestration_id TEXT,accepted INTEGER,created_at INTEGER); CREATE TABLE research_fragments(id TEXT,status TEXT,fragment_index INTEGER); CREATE TABLE russell_missions(id TEXT,candidate_id TEXT,attempt INTEGER,created_at INTEGER,payload TEXT)');
  const citableViaSql = async id => {
    database.exec('DELETE FROM research_claims; DELETE FROM research_fragments');
    for (const f of fragments.values()) database.prepare('INSERT INTO research_fragments VALUES (?,?,1)').run(f.id,f.status??'ACCEPTED');
    for (const c of claims.values()) database.prepare('INSERT INTO research_claims VALUES (?,?,?,?,1)').run(c.id,c.fragmentId,c.orchestrationId,Number(c.accepted));
    return database.prepare(claimSql).all(id).map(r=>claims.get(r.id));
  };
  const missionsViaSql = async ids => {
    const slice=[...new Set(ids)];
    if(!slice.length) return new Map();
    database.exec('DELETE FROM russell_missions');
    for(const [id,list] of missions) list.forEach((m,i)=>database.prepare('INSERT INTO russell_missions VALUES (?,?,?,?,?)').run(m.id,id,i+1,i+1,JSON.stringify(m)));
    const out=new Map();
    for (const row of database.prepare(missionSql(slice)).all(...slice)) {
      if (!out.has(row.candidate_id)) out.set(row.candidate_id,[]);
      out.get(row.candidate_id).push(JSON.parse(row.payload));
    }
    return out;
  };
  const deps = {""")
sub('missionsForCandidates: async () => missions,','missionsForCandidates: missionsViaSql,')
sub('citableClaims: async id => [...claims.values()].filter(c => c.orchestrationId === id),','citableClaims: citableViaSql,')
sub('return { add, write, witness, claims, missions,','return { add, write, witness, claims, fragments, missions,')
source+="""
for (const [status, accepted, veto] of [['BLOCKED',true,true],['REJECTED',true,false],['CANCELLED',true,false],['ACCEPTED',false,false]]) {
  test('SQL controls prior '+status+' accepted='+accepted,async()=>{
    const s=await chain(500);
    s.fragments.get('fragment-A1').status=status;
    s.claims.get('A1').accepted=accepted;
    s.missions.get('A1').push({id:'redo',candidateId:'A1',state:'RUNNING',orchestrationId:'new'});
    assert.equal(await s.write('A2'),veto?'OUTRANKED':true);
    assert.equal(s.card().claimId,veto?'C':'A2');
  });
}
"""
with tempfile.TemporaryDirectory() as work:
    script=pathlib.Path(work)/'sql-replay.mjs'
    script.write_text(source)
    sys.exit(subprocess.run(['node','--no-warnings',str(script),str(projection)]).returncode)
