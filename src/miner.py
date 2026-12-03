#!/usr/bin/env python3
"""Local P2Pool Stratum client for the measured RandomX memory engine."""
import ctypes as C, ipaddress, json, os, queue, random, select, socket, struct, threading, time, signal
from pathlib import Path
from hardware import hardware,candidates
from proxy_transport import connect
BASE=Path(__file__).resolve().parent.parent
cfg=json.loads((BASE/'config.local.json').read_text())
host,port=os.environ.get('MONARY_REMOTE_STRATUM',cfg['pool']['stratum']).rsplit(':',1)
via_proxy=os.environ.get('MONARY_VIA_HTTP_PROXY')=='1'
if not via_proxy and host!='127.0.0.1' and ipaddress.IPv4Address(host) not in ipaddress.IPv4Network('100.64.0.0/10'):raise SystemExit('Stratum direct local ou Tailscale uniquement')
hw=hardware();cores=hw['cpus']
if not cores:raise SystemExit('RAM insuffisante : environ 3 Gio libres requis pour RandomX.')
requested=cfg['engine']['threads']
T=len(cores) if requested=='auto' else max(1,min(len(cores),int(requested)))
mode=1
tuned=False
lib=C.CDLL(str(BASE/'build'/'engine.so'))
def bind(name,args,result):
 f=getattr(lib,name);f.argtypes=args;f.restype=result;return f
P=C.c_void_p; I=C.c_int; Z=C.c_size_t; U=C.c_uint32
init=bind('init_engine',[P,I],I);new=bind('new_vm',[I],P);free=bind('free_vm',[P],None)
pin=bind('pin_cpu',[I],I)
set_prefetch=bind('set_prefetch',[I],None)
reference_test=bind('reference_test',[],I)
hash_one=bind('engine_hash',[P,P,Z,P,I],None)
batch=bind('hash_batch',[P,P,Z,Z,U,U,C.c_uint,P],I)
quitflag=threading.Event()
signal.signal(signal.SIGTERM,lambda *_:quitflag.set())
signal.signal(signal.SIGINT,lambda *_:quitflag.set())
def log(*a):print(time.strftime('%Y-%m-%d %H:%M:%S'),*a,flush=True)
def nonce_offset(b):
 p=0
 for _ in range(3):
  for j in range(10):
   v=b[p];p+=1
   if not v&128:break
  else:raise ValueError('bad varint')
 return p+32
def decode(job):
 b=bytes.fromhex(job['blob']);off=nonce_offset(b)
 if off+4>len(b) or len(b)>512:raise ValueError('invalid blob')
 t=bytes.fromhex(job['target']);n=int.from_bytes(t,'little')
 if not n or len(t) not in (4,8):raise ValueError('invalid target')
 if len(t)==4:n=(2**64-1)//((2**32-1)//n)
 seed=bytes.fromhex(job['seed_hash'])
 if len(seed)!=32 or job.get('algo','rx/0')!='rx/0':raise ValueError('unsupported RandomX variant')
 return (job['job_id'],b,off,n,seed,job.get('height'))
def validate(job):
 _,b,off,_,_,_=job; vm=new(0)
 if not vm:raise RuntimeError('VM allocation failed')
 a=C.create_string_buffer(32);c=C.create_string_buffer(32);out=C.create_string_buffer(8*32)
 raw=C.create_string_buffer(b);base=0x45678900
 assert batch(vm,raw,len(b),off,base,1,8,out)==0
 for i in range(8):
  x=bytearray(b);struct.pack_into('<I',x,off,base+i);x=bytes(x);buf=C.create_string_buffer(x)
  hash_one(vm,buf,len(b),a,0);hash_one(vm,buf,len(b),c,1)
  if a.raw!=c.raw or a.raw!=out.raw[i*32:(i+1)*32]:raise RuntimeError('validation mismatch')
 free(vm);set_prefetch(mode);log('Validation: 8/8 hashes natif / T0 / batch identiques')
def autotune(job):
 global T,mode,tuned
 if tuned:return
 requested_mode=cfg['engine'].get('prefetch','auto')
 modes=[0,1,2] if requested_mode=='auto' else [{'NTA':0,'T0':1,'T1':2}[requested_mode]]
 _,b,off,_,_,_=job
 raw=C.create_string_buffer(b)
 def trial(n,m,seconds=2.0):
  set_prefetch(m)
  counts=[0]*n;ready=threading.Barrier(n+1);done=threading.Event()
  failures=[]
  def run(i):
   vm=None
   try:
    pin(cores[i]);vm=new(0)
    if not vm:raise RuntimeError('VM allocation failed')
    out=C.create_string_buffer(16*32);ready.wait(timeout=15)
    nonce=i
    while not done.is_set() and not quitflag.is_set():
     if batch(vm,raw,len(b),off,nonce,n,16,out):raise RuntimeError('batch error')
     counts[i]+=16;nonce=(nonce+n*16)&0xffffffff
   except Exception as e:failures.append(str(e));ready.abort()
   finally:
    if vm:free(vm)
  ts=[threading.Thread(target=run,args=(i,)) for i in range(n)]
  for t in ts:t.start()
  try:
   ready.wait(timeout=15);a=time.monotonic();quitflag.wait(seconds)
  finally:
   done.set()
   for t in ts:t.join()
  if failures:raise RuntimeError(failures)
  return sum(counts)/max(.001,time.monotonic()-a)
 ns=candidates(hw) if requested=='auto' else [T]
 # Search thread counts, then prefetch modes for the winning count.
 scores=[]
 for n in ns:
  rate=trial(n,modes[0]);scores.append((rate,n,modes[0]));log('Auto-tune',n,'threads', ['NTA','T0','T1'][modes[0]],round(rate),'H/s')
 T=max(scores)[1]
 for m in modes[1:]:
  rate=trial(T,m);scores.append((rate,T,m));log('Auto-tune',T,'threads',['NTA','T0','T1'][m],round(rate),'H/s')
 rate,T,mode=max(scores);set_prefetch(mode);tuned=True
 log('Reglage retenu',T,'threads',['NTA','T0','T1'][mode],round(rate),'H/s (test court)')
def session():
 s=connect(host,int(port),8,via_proxy,os.environ.get('MONARY_RELAY_PIN') if via_proxy else None,os.environ.get('MONARY_RELAY_TOKEN'));s.settimeout(None)
 buf=b'';counter=0;pending={};accepted=0;rejected=0
 def send(method,params):
  nonlocal counter
  counter+=1;s.sendall((json.dumps({'id':counter,'jsonrpc':'2.0','method':method,'params':params})+'\n').encode());return counter
 def read(timeout):
  nonlocal buf
  if b'\n' not in buf:
   if not (hasattr(s,'pending') and s.pending()) and not select.select([s],[],[],timeout)[0]:return []
   r=s.recv(65536)
   if not r:raise ConnectionError('pool disconnected')
   buf+=r
  a=buf.split(b'\n');buf=a.pop();return [json.loads(x) for x in a if x.strip()]
 stop=threading.Event();work=[];jobs=[None];lock=threading.Lock();shares=queue.Queue();counts=[0]*T;seed=None;sid=None;lastid=None
 def worker(i):
  pin(cores[i]);vm=new(0)
  if not vm:log('VM failed',i);stop.set();return
  prev=None;n=0;out=C.create_string_buffer(64*32)
  try:
   while not stop.is_set() and not quitflag.is_set():
    with lock:j=jobs[0]
    if j is None:time.sleep(.03);continue
    jid,b,off,target,_,height=j
    if j is not prev:n=(random.getrandbits(32)//T*T+i)&0xffffffff;prev=j
    raw=C.create_string_buffer(b)
    if batch(vm,raw,len(b),off,n,T,64,out)!=0:raise RuntimeError('batch error')
    counts[i]+=64;data=out.raw
    for k in range(64):
     h=data[k*32:(k+1)*32]
     if int.from_bytes(h[24:32],'little')<=target:shares.put((jid,struct.pack('<I',(n+k*T)&0xffffffff).hex(),h.hex()))
    n=(n+64*T)&0xffffffff
  except Exception as e:log('worker error',repr(e));stop.set()
  finally:free(vm)
 def update(j):
  nonlocal seed,lastid,counts
  parsed=decode(j)
  if seed!=parsed[4]:
   stop.set()
   for t in work:t.join()
   work.clear();stop.clear()
   log('Initialisation dataset RandomX',parsed[4].hex()[:12],'sur',T,'coeurs')
   if init(C.create_string_buffer(parsed[4]),T):raise RuntimeError('dataset init failed')
   seed=parsed[4];validate(parsed);autotune(parsed);counts=[0]*T;set_prefetch(mode)
  with lock:jobs[0]=parsed
  lastid=parsed[0]
  if not work:
   for i in range(T):
    t=threading.Thread(target=worker,args=(i,),daemon=True);t.start();work.append(t)
  log('Job',parsed[0],'hauteur',parsed[5],'diff',round((2**64-1)/parsed[3]))
 try:
  send('login',{'login':'x','pass':'x','agent':'Neuron-RandomX-memory/1.0','algo':['rx/0']})
  last=time.monotonic();lastcount=0;keep=last;login_deadline=last+20
  while not quitflag.is_set() and not stop.is_set():
   for m in read(.2):
    if m.get('method')=='job':update(m['params'])
    elif m.get('id')==1:
     if m.get('error'):raise RuntimeError(m['error'])
     sid=m['result']['id'];log('Connexion Stratum OK',sid);update(m['result']['job'])
    elif m.get('id') in pending:
     pending.pop(m['id'])
     if m.get('error') or (m.get('result') or {}).get('status')!='OK':
      rejected+=1;log('Share rejetee',m.get('error'), 'total',rejected)
     else:accepted+=1;log('Share acceptee',accepted)
   while sid and not shares.empty():
    jid,nonce,result=shares.get_nowait()
    if jid!=lastid:continue
    i=send('submit',{'id':sid,'job_id':jid,'nonce':nonce,'result':result});pending[i]=jid
   now=time.monotonic()
   if sid is None and now>login_deadline:raise ConnectionError('Stratum login timeout')
   if now-last>=10:
    total=sum(counts);log('Hashrate',round((total-lastcount)/(now-last),1),'H/s | accepted',accepted,'rejected',rejected,'threads',T);last=now;lastcount=total
   if now-keep>60 and sid:send('keepalived',{'id':sid});keep=now
 finally:
  stop.set()
  for t in work:t.join()
  s.close()
log('CPU',hw['isa'],'AES',hw['aes'],'coeurs physiques',hw['physical'],'logiques autorises',hw['logical'],'L3 Mio',round(hw['l3']/1048576),'candidats',candidates(hw))
if '--self-test' in __import__('sys').argv:
 if reference_test():raise SystemExit('Reference RandomX upstream incorrecte')
 log('Vecteur de reference RandomX officiel OK')
 b=bytes.fromhex('1010fff6c6d806bf1a7bfa7b2d36a3f6420c52fce1e76f7a482b1f74b8aa9781932b36d8647841000000006644f8ae2864807e8705c84e3e0f8cc16dd7143ba99977a3277e0aba2dc890a940')
 seed=bytes.fromhex('18c88db8b025fd6874103c67ac33f41da38f4a6cc2116663471f4128b3de0d4a')
 j=('test',b,nonce_offset(b),1,seed,0)
 if init(C.create_string_buffer(seed),min(T,4)):raise SystemExit('Dataset initialization failed')
 validate(j)
 if '--tune' in __import__('sys').argv:autotune(j)
 log('SELF_TEST_OK (hors ligne)')
 raise SystemExit(0)
log('Moteur RandomX natif + batch; destination P2Pool',host+':'+port)
while not quitflag.is_set():
 try:session()
 except Exception as e:log('Erreur connexion',repr(e));quitflag.wait(5)
log('Arret mineur')
