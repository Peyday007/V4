import test from 'node:test';
import assert from 'node:assert/strict';
import {spawn,spawnSync} from 'node:child_process';
import {once} from 'node:events';
import {setTimeout as delay} from 'node:timers/promises';
import {mkdtempSync,rmSync,writeFileSync,existsSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {fileURLToPath} from 'node:url';
const src=fileURLToPath(new URL('./exact-guard.mjs',import.meta.url));
async function poll(fn,ms=1500){const end=performance.now()+ms;while(!fn()&&performance.now()<end)await delay(5);assert.equal(!!fn(),true);}
test('caller killed before grant: inherited descriptor remains exclusive until disposable foreground exits',{timeout:10000},async()=>{
  const dir=mkdtempSync(join(tmpdir(),'g4-137-caller-loss-')), lock=join(dir,'launch.lock'), marker=join(dir,'child-ready'), release=join(dir,'release');
  const childScript=`const fs=require('node:fs');fs.writeFileSync(process.argv[1],'ready'); const t=setInterval(()=>{if(fs.existsSync(process.argv[2]))process.exit(0)},10); setTimeout(()=>process.exit(2),6500);`;
  const parentScript=`
    import {spawn,spawnSync} from 'node:child_process';
    import {constants,openSync} from 'node:fs';
    import {guardStartup} from ${JSON.stringify(new URL('./exact-guard.mjs',import.meta.url).href)};
    const [lock,marker,release,script]=process.argv.slice(1);
    const fd=openSync(lock,constants.O_RDONLY|constants.O_CREAT|constants.O_NOFOLLOW|constants.O_NONBLOCK,0o600);
    if(spawnSync('flock',['-n','3'],{stdio:['ignore','ignore','ignore',fd],timeout:5000}).status!==0)process.exit(3);
    const ch=spawn(process.execPath,['-e',script,marker,release],{stdio:['ignore','pipe','ignore',fd]});
    const g=guardStartup(ch,120000,5000);
    process.stdout.write(String(ch.pid)+'\\n');
    await g.exit;
  `;
  const parent=spawn(process.execPath,['--input-type=module','-e',parentScript,lock,marker,release,childScript],{stdio:['ignore','pipe','pipe']});
  const ended=once(parent,'exit'); let received='';
  parent.stdout.on('data',b=>{received+=b});
  const contend=()=>spawnSync('flock',['-n',lock,'true'],{timeout:1000}).status;
  try{
    await poll(()=>received.includes('\n')&&existsSync(marker));
    assert.match(received,/^\d+\n$/); assert.equal(contend(),1);
    assert.equal(parent.kill('SIGKILL'),true);
    const [code,signal]=await ended;
    assert.equal(code,null);assert.equal(signal,'SIGKILL');
    assert.equal(contend(),1,'descriptor must remain held after parent exits');
    writeFileSync(release,'go');
    await poll(()=>contend()===0);
    console.log(JSON.stringify({case:'caller-loss',parentSignal:signal,whileParentAlive:1,afterParentDeath:1,afterChildRelease:0}));
  }finally{
    if(!existsSync(release))writeFileSync(release,'go');
    if(parent.exitCode===null&&parent.signalCode===null){parent.kill('SIGKILL');await ended;}
    // The disposable child observes release and exits, or its own bounded timer ends it.
    const until=performance.now()+7000;
    while(contend()!==0&&performance.now()<until)await delay(25);
    rmSync(dir,{recursive:true,force:true});
  }
});
