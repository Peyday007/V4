/** Compare complete consumer math with reader fixed between source slices. */
import {readFileSync} from 'node:fs';
const [a,b]=process.argv.slice(2).map(f=>JSON.parse(readFileSync(f)));
if(a.figuresBlob!==b.figuresBlob||a.towardBlob!==b.towardBlob)throw Error('nonconstant reader or target');
const noScreenMisfit=r=>{const {screen,...rest}=r;const {misfit,...screenMath}=screen;return {...rest,screen:screenMath}};
const rows=a.rows.map((x,i)=>{
 const y=b.rows[i];if(x.name!==y.name)throw Error('cases');
 const semantic=JSON.stringify(noScreenMisfit(x))===JSON.stringify(noScreenMisfit(y));
 const wording=y.screen.misfit===null?x.screen.misfit===null:/modeled cash timing/.test(y.screen.misfit)&&/timely usable cash is not established/.test(y.screen.misfit)&&!/no sooner than/.test(y.screen.misfit);
 return {name:x.name,semantic,wording,before:x.screen.misfit,after:y.screen.misfit,screenValueBefore:x.screen.value,screenValueAfter:y.screen.value,pass:semantic&&wording};
});
console.log(JSON.stringify({classification:'controlled exact projected screen wording only; constant reader and target arithmetic',beforeScenario:a.scenarioBlob,afterScenario:b.scenarioBlob,figuresBlob:a.figuresBlob,towardBlob:a.towardBlob,pass:rows.filter(x=>x.pass).length,total:rows.length,changedMisfit:rows.filter(x=>x.before!==x.after).length,rows},null,2));
if(rows.some(x=>!x.pass))process.exitCode=1;
