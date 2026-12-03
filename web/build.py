"""Build exact interpreted RandomX for browser, with Berkeley SoftFloat rounding."""
from pathlib import Path
import os, re, subprocess, shutil, concurrent.futures
root=Path(__file__).resolve().parent.parent
work=root/'web'/'build'
work.mkdir(exist_ok=True)
sf=Path(os.environ['SOFTFLOAT_DIR']).resolve()
expected='afdc157e71f0d97508301ac0965defead49c679b'
if subprocess.check_output(['git','-C',str(sf),'rev-parse','HEAD'],text=True).strip()!=expected:raise SystemExit('Incorrect SoftFloat revision')
src=work/'randomx'
shutil.copytree(root/'vendor'/'RandomX'/'src',src,dirs_exist_ok=True)
p=src/'intrin_portable.h'
s=p.read_text()
a=s.index('#else //portable fallback')
tail=s[a:]
tail=tail.replace('#include <cmath>','#include <cmath>\nextern "C" {\n#include "softfloat.h"\n}',1)
for op,name in [('+','add'),('-','sub'),('*','mul'),('/','div')]:
 for index,lane in enumerate(['lo','hi']):
  needle=f'x.{lane} = a.{lane} {op} b.{lane};'
  assert tail.count(needle)==1
  tail=tail.replace(needle,f'x.i.u64[{index}] = f64_{name}(float64_t{{a.i.u64[{index}]}},float64_t{{b.i.u64[{index}]}}).v;')
for index,lane in enumerate(['lo','hi']):
 needle=f'x.{lane} = rx_sqrt(a.{lane});'
 assert tail.count(needle)==1
 tail=tail.replace(needle,f'x.i.u64[{index}] = f64_sqrt(float64_t{{a.i.u64[{index}]}}).v;')
p.write_text(s[:a]+tail)
p=src/'instructions_portable.cpp'
s=p.read_text();a=s.index('#ifdef RANDOMX_DEFAULT_FENV');b=s.index('#endif',a)
s=s[:a]+'''#ifdef RANDOMX_DEFAULT_FENV
void rx_reset_float_state(){softfloat_roundingMode=softfloat_round_near_even;}
void rx_set_rounding_mode(uint32_t mode){
 const uint_fast8_t modes[]={softfloat_round_near_even,softfloat_round_min,softfloat_round_max,softfloat_round_minMag};
 softfloat_roundingMode=modes[mode&3];
}
uint32_t rx_get_rounding_mode(){
 switch(softfloat_roundingMode){
 case softfloat_round_min:return RoundDown;
 case softfloat_round_max:return RoundUp;
 case softfloat_round_minMag:return RoundToZero;
 default:return RoundToNearest;
 }
}
'''+s[b:]
p.write_text(s)
sf_src=sf/'source'
platform=work/'platform.h'
platform.write_text('#define LITTLEENDIAN 1\n#define INLINE static inline\n#define SOFTFLOAT_BUILTIN_CLZ 1\n#define SOFTFLOAT_INTRINSIC_INT128 1\n#include "opts-GCC.h"\n')
files=['f64_add','f64_sub','f64_mul','f64_div','f64_sqrt','s_addMagsF64','s_subMagsF64','s_roundPackToF64','s_normRoundPackToF64','s_normSubnormalF64Sig','s_approxRecip32_1','s_approxRecip_1Ks','s_approxRecipSqrt32_1','s_approxRecipSqrt_1Ks','softfloat_state']
sources=[sf_src/(f+'.c') for f in files]+[sf_src/'8086-SSE'/f for f in ['s_propagateNaNF64UI.c','softfloat_raiseFlags.c']]
cm=(root/'vendor'/'RandomX'/'CMakeLists.txt').read_text()
names=re.search(r'set\(randomx_sources\s*(.*?)\)',cm,re.S).group(1).split()
sources += [src/Path(f).relative_to('src') for f in names]
flags=['-O3','-DHAVE_POSIX_MEMALIGN','-DSOFTFLOAT_FAST_INT64','-DINLINE_LEVEL=5','-DSOFTFLOAT_FAST_DIV32TO16','-DSOFTFLOAT_FAST_DIV64TO32','-I'+str(work),'-I'+str(src),'-I'+str(sf_src/'include'),'-I'+str(sf_src/'8086-SSE')]
def compile_one(p):
 o=work/(p.name+'.o')
 subprocess.run(['em++' if p.suffix=='.cpp' else 'emcc',*flags,'-c',str(p),'-o',str(o)],check=True)
 return str(o)
with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:objs=list(pool.map(compile_one,sources))
subprocess.run(['em++',*flags,str(root/'web'/'engine.cpp'),*objs,'--no-entry','-sMODULARIZE=1','-sEXPORT_NAME=createRandomX','-sENVIRONMENT=web,worker,node','-sALLOW_MEMORY_GROWTH=1','-sINITIAL_MEMORY=301989888','-sMAXIMUM_MEMORY=1073741824','-sEXPORTED_FUNCTIONS=["_rx_init","_rx_hash","_rx_free","_malloc","_free"]','-sEXPORTED_RUNTIME_METHODS=["HEAPU8"]','-o',str(root/'web'/'randomx.js')],check=True)
print('WASM_BUILD_OK')
