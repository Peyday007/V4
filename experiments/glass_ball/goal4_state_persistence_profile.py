import json, os, sys, time, unittest, collections
from pathlib import Path
sys.path.insert(0,str(Path.cwd()))
class Timing(unittest.TextTestResult):
 def __init__(self,*a,**k):super().__init__(*a,**k);self.timings=[]
 def startTest(self,t):self.begin=time.perf_counter();super().startTest(t)
 def stopTest(self,t):self.timings.append((t.id(),time.perf_counter()-self.begin));super().stopTest(t)
suite=unittest.defaultTestLoader.discover('.',pattern='test*.py');start=time.perf_counter();r=unittest.TextTestRunner(verbosity=0,resultclass=Timing).run(suite);groups=collections.defaultdict(float)
for i,t in r.timings:groups[i.rsplit('.',2)[0]]+=t
out=dict(total_s=time.perf_counter()-start,tests=r.testsRun,ok=r.wasSuccessful(),skips=len(r.skipped),timings=sorted(r.timings,key=lambda x:-x[1]),modules=sorted(groups.items(),key=lambda x:-x[1]))
Path(sys.argv[1]).write_text(json.dumps(out,indent=2));sys.exit(not r.wasSuccessful())
