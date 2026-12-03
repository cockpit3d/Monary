from pathlib import Path
import concurrent.futures, hashlib, os, platform, re, subprocess
root=Path(__file__).resolve().parent.parent
os.chdir(root)
if platform.machine() not in ('x86_64','AMD64'):raise SystemExit('Version actuelle : Linux x86-64 uniquement.')
src=Path('vendor/RandomX');b=Path('build');b.mkdir(exist_ok=True)
flags=['-O3','-march=native','-DHAVE_POSIX_MEMALIGN','-fPIC','-I'+str(src/'src'),'-I'+str(src/'src/blake2')]
cm=(src/'CMakeLists.txt').read_text()
files=re.search(r'set\(randomx_sources\s*(.*?)\)',cm,re.S).group(1).split()
files+=['src/jit_compiler_x86.cpp','src/jit_compiler_x86_static.S']
paths=[Path('src/jit_memory.cpp') if f.endswith('/jit_compiler_x86.cpp') else src/f for f in files]
cpu=Path('/proc/cpuinfo').read_text().split('\n\n')[0]
fingerprint=hashlib.sha256((cpu+subprocess.check_output(['g++','--version']).decode()+str(flags)).encode())
for p in paths+[Path('src/engine.cpp'),Path(__file__),Path('src/miner.py')]:fingerprint.update(p.read_bytes())
stamp=fingerprint.hexdigest()
if (b/'engine.so').exists() and (b/'stamp').exists() and (b/'stamp').read_text()==stamp:print('Moteur deja compile pour ce CPU.');raise SystemExit(0)
def compile_one(p):
 o=b/(p.name+'.o')
 subprocess.run(['g++' if p.suffix=='.cpp' else 'gcc',*flags,'-c',str(p),'-o',str(o)],check=True)
 return str(o)
with concurrent.futures.ThreadPoolExecutor(max_workers=min(4,len(os.sched_getaffinity(0)))) as pool:objs=list(pool.map(compile_one,paths))
subprocess.run(['g++','-O3','-march=native','-std=c++17','-pthread','-shared','-fPIC','-I'+str(src/'src'),'src/engine.cpp',*objs,'-o',str(b/'engine.so.tmp')],check=True)
(b/'engine.so.tmp').replace(b/'engine.so');(b/'stamp').write_text(stamp)
print('Compilation native terminee.')
