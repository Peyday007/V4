import fs from 'node:fs';
import {stripTypeScriptTypes} from 'node:module';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
const [planFile,reconFile,directionFile] = process.argv.slice(2);
const [s,r,d]=[planFile,reconFile,directionFile].map(p=>fs.readFileSync(p,'utf8'));
const fn=(source,n)=>{const m=new RegExp('^(?:export )?(?:async )?function '+n+'\\(','m').exec(source);assert(m,n);return source.slice(m.index,source.indexOf('\n}\n',m.index)+3).replace(/^export /,'');};
const decl=(source,n)=>{const m=source.match(new RegExp('^(?:export )?const '+n+' = .*$', 'm'));assert(m,n);return m[0].replace(/^export /,'');};
const code=[...['pctOf','moneyOf'].map(n=>decl(s,n)),...['MATERIAL_REACH','MATERIAL_P50'].map(n=>decl(r,n)),fn(r,'reconstructionImplausibility'),...['assumedMovesOf','defectOrder'].map(n=>fn(d,n)),...['implausibility','openingOfMember','resolveMember','membersOf','changeOpenings','changeBelongs','withoutFigures','adoptReconstruction'].map(n=>fn(s,n)),...(s.includes('function exactReconstructionRouteIds(')?[fn(s,'exactReconstructionRouteIds')]:[])].join('\n');
// Presentation-only dependency. Every membership, assumption filter, critic, financial adoption and reach check executes native logic.
const adopt=Function('movesOf',stripTypeScriptTypes(code,{mode:'transform'})+'\nreturn adoptReconstruction;')(changes=>changes.map(c=>c.label));
const start=r.lastIndexOf('reading = {',r.indexOf('memberIds: b?.members.map')),end=r.indexOf('\n      };',start)+9;
assert(start>=0&&end>start);
const emit=Function('key','state','p','w','flagsOf','const b=p.best; let reading; '+r.slice(start,end)+';return reading;');
const titles={'A':'Opening A (direct buyers)','B':'Opening B (direct buyers)','A~paid':'Opening A (direct buyers) via paid','A~partner':'Opening A (direct buyers) via partner','absent':'Opening B (direct buyers)'};
const opening=id=>({opportunity:{id,title:titles[id]}});
const measured={dimension:'PRICE',label:'price',detail:'measured price',cost:0,basis:'MEASURED'};
const channel={dimension:'ACQUISITION',label:'paid acquisition',detail:'modeled acquisition',cost:100,basis:'ESTIMATE',clone:'A~paid'};
const partner={dimension:'PARTNER',label:'partner',detail:'assumed partner',cost:0,basis:'ASSUMPTION',clone:'A~partner'};
const assumed={dimension:'TRANSACTION',label:'bundle',detail:'assumed bundle',cost:0,basis:'ASSUMPTION'};
function read(ids,changes,reach=.9,amount=1000,override={}){return {...emit('variant',{changes,committed:0},{best:{members:ids.map(id=>({opportunityId:id,title:titles[id]})),reach,settledP10:100,settledP50:amount,settledP90:2000},basis:'PROBABILITY'},64,()=>[]),...override};}
const baseline=read(['A'],[],.2,200);
const cases=[
  {name:'native exact two distinct direct members', best:read(['A','B'],[measured]),expected:{ids:['A','B'],reach:.9,source:'RECONSTRUCTED'}},
  {name:'native clone estimate otherwise attaches full channel economics to direct base',best:read(['A~paid'],[channel]),expected:{ids:null,reach:null,source:'BASELINE'}},
  {name:'native direct plus paid clone duplicate base full economics',best:read(['A','A~paid'],[measured,channel]),expected:{ids:null,reach:null,source:'BASELINE'}},
  {name:'native assumed partner removed from actual established producer membership',best:read(['A~partner','B'],[partner,measured]),established:read(['A','B'],[measured],.7,800),expected:{ids:null,reach:null,source:'BASELINE'}},
  {name:'native model reevaluates established combination after assumed moves stripped',best:read(['A','B'],[measured,assumed]),established:read(['A'],[measured],.7,800),expected:{ids:null,reach:null,source:'BASELINE'}},
  {name:'native same exact direct membership remains adoptable with separate modeled upside',best:read(['A','B'],[measured,assumed]),established:read(['B','A'],[measured],.7,800),expected:{ids:['A','B'],reach:.7,source:'RECONSTRUCTED'}},
  {name:'unknown exact id cannot fall back to known matching title',best:read(['A','absent'],[measured]),expected:{ids:null,reach:null,source:'BASELINE'}},
  {name:'duplicate model member ids cannot attach full economics',best:read(['A','A'],[measured]),expected:{ids:null,reach:null,source:'BASELINE'}},
  {name:'legacy title-only membership cannot authenticate exact route',best:read(['A'],[measured],.9,1000,{memberIds:undefined}),expected:{ids:null,reach:null,source:'BASELINE'}},
  {name:'malformed membership length cannot attach full economics',best:read(['A','B'],[measured],.9,1000,{memberIds:['A']}),expected:{ids:null,reach:null,source:'BASELINE'}},
  {name:'blank identity cannot be guessed from display title',best:read(['A'],[measured],.9,1000,{memberIds:['']}),expected:{ids:null,reach:null,source:'BASELINE'}},
  {name:'native producer direct display title collision keeps exact IDs',best:read(['A','B'],[measured],.9,1000,{members:[titles.B,titles.A]}),expected:{ids:['A','B'],reach:.9,source:'RECONSTRUCTED'}},
  {name:'best exact members cannot conceal unresolved established member',best:read(['A','B'],[measured,assumed]),established:read(['A','absent'],[measured],.7,800),expected:{ids:null,reach:null,source:'BASELINE'}},
  {name:'established no-assumptions critique cannot adopt its figures',best:read(['A','B'],[measured,assumed]),established:read(['A','B'],[measured],.7,800,{implausible:[{kind:'RETURN',detail:'controlled critic'}]}),expected:{ids:null,reach:null,source:'BASELINE'}},
];
const results=cases.map(f=>{const got=adopt({reconstruction:{best:f.best,baseline,established:f.established,flags:[]},baseline:null,openings:['A','B'].map(opening)});const actual={ids:got.candidate?.opportunityIds??null,reach:got.candidate?.reach??null,source:got.adoption.source};let pass=true;try{assert.deepEqual(actual,f.expected)}catch{pass=false}return {name:f.name,bestMemberIds:f.best.memberIds??null,heldMemberIds:f.established?.memberIds??null,actual,expected:f.expected,reason:got.adoption.reason,pass};});
const hash=x=>createHash('sha1').update('blob '+Buffer.byteLength(x)+'\0'+x).digest('hex');
const report={classification:'Controlled exact native reconstruction object producer + adoption decision source slice; no real market evidence or action',blobs:{plan:hash(s),reconstruction:hash(r),directions:hash(d)},passed:results.filter(x=>x.pass).length,total:results.length,results};console.log(JSON.stringify(report,null,2));if(report.passed!==report.total)process.exitCode=1;
