import os,math
from pathlib import Path
def read(p,default=''):
 try:return Path(p).read_text().strip()
 except OSError:return default
def bytesize(s):
 try:return int(s[:-1])*{'K':1024,'M':1048576,'G':1073741824}[s[-1].upper()] if s[-1].upper() in 'KMG' else int(s)
 except (ValueError,IndexError):return 0
def hardware():
 cpus=sorted(os.sched_getaffinity(0));groups={}
 for cpu in cpus:
  p=Path('/sys/devices/system/cpu')/('cpu'+str(cpu))/'topology'
  core=(read(p/'physical_package_id','0'),read(p/'core_id',str(cpu)))
  groups.setdefault(core,[]).append(cpu)
 ordered=[v[i] for i in range(max(map(len,groups.values()))) for v in groups.values() if len(v)>i]
 flags=set()
 for line in read('/proc/cpuinfo').splitlines():
  if line.startswith('flags'):flags=set(line.split(':',1)[1].split());break
 caches={}
 for c in cpus:
  for p in (Path('/sys/devices/system/cpu')/('cpu'+str(c))/'cache').glob('index*'):
   if read(p/'level')=='3':caches[read(p/'shared_cpu_list',str(c))]=bytesize(read(p/'size'))
 available=next((int(x.split()[1])*1024 for x in read('/proc/meminfo').splitlines() if x.startswith('MemAvailable:')),0)
 # Respect cgroup v2 quotas/memory when exposed, including parent groups.
 cg=next((x.split(':',2)[2] for x in read('/proc/self/cgroup').splitlines() if x.startswith('0::')), '/')
 base=Path('/sys/fs/cgroup')
 path=base/cg.lstrip('/')
 while True:
  q=read(path/'cpu.max').split()
  if len(q)==2 and q[0]!='max':ordered=ordered[:max(1,math.ceil(int(q[0])/int(q[1])))]
  m=read(path/'memory.max');cur=read(path/'memory.current')
  if m.isdigit() and cur.isdigit():available=min(available,max(0,int(m)-int(cur)))
  if path==base or base not in path.parents:break
  path=path.parent
 maxthreads=min(len(ordered),max(0,(available-3*1024**3)//(3*1024**2)))
 return dict(cpus=ordered[:maxthreads],physical=min(len(groups),maxthreads),logical=len(cpus),l3=sum(caches.values()),available=available,isa='AVX-512' if 'avx512f' in flags else 'AVX2' if 'avx2' in flags else 'AVX' if 'avx' in flags else 'x86-64',aes='aes' in flags)
def candidates(h):
 n=len(h['cpus']);p=h['physical'];c=max(1,min(n,h['l3']//(2*1024**2))) if h['l3'] else p
 return sorted(set(max(1,min(n,x)) for x in [n,p,c,max(1,p//2)]))
if __name__=='__main__':
 import json
 print(json.dumps(hardware(),indent=2))
