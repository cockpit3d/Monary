import argparse,getpass,ipaddress,re,fcntl,hashlib,json,os,signal,socket,subprocess,sys,tarfile,time,urllib.request
from pathlib import Path
from hardware import hardware
from proxy_transport import connect, probe_stratum
ROOT=Path(__file__).resolve().parent.parent
os.chdir(ROOT)
p=argparse.ArgumentParser(description='Monero-HDC portable : minage local, P2Pool Mini')
p.add_argument('--remote-stratum',help='P2Pool distant autorise, IPv4:port')
p.add_argument('--via-http-proxy',action='store_true',help='HTTP CONNECT standard via HTTP_PROXY/http_proxy, sans contournement')
p.add_argument('--relay-tls-pin',help='Empreinte SHA256 du certificat TLS du relais autorise')
p.add_argument('--check-stratum',action='store_true',help='Verifier uniquement la connexion Stratum, sans minage')
p.add_argument('--wallet',help='Adresse publique Monero principale')
p.add_argument('--self-test',action='store_true',help='Test hors ligne, aucun minage')
p.add_argument('--tune',action='store_true',help='Tester aussi les reglages avec --self-test')
p.add_argument('--threads',type=int,help='Limiter manuellement le nombre de threads')
p.add_argument('--port',type=int,help='Port Stratum local (defaut 3333)')
p.add_argument('--node',help='Nom du noeud Monero distant')
p.add_argument('--rpc-port',type=int)
p.add_argument('--zmq-port',type=int)
args=p.parse_args()
if (args.via_http_proxy or args.check_stratum or args.relay_tls_pin) and not args.remote_stratum:p.error('--remote-stratum requis')
run=ROOT/'run';run.mkdir(exist_ok=True)
lock=open(run/'launch.lock','w')
try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
except BlockingIOError:sys.exit('Un lanceur de ce dossier est deja actif.')
conf=ROOT/'config.local.json'
cfg=json.loads((conf if conf.exists() else ROOT/'config.example.json').read_text())
wallet=args.wallet or os.environ.get('MONERO_WALLET') or cfg.get('wallet')
if not args.self_test and not args.check_stratum:
 if not wallet:wallet=input('Adresse publique Monero principale : ').strip()
 if not wallet or len(wallet)!=95 or not wallet.startswith('4') or any(x not in '123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz' for x in wallet):sys.exit('Adresse principale Monero invalide (95 caracteres, commence par 4).')
cfg['wallet']=wallet or ''
if args.threads is not None:
 if args.threads<1:sys.exit('Nombre de threads invalide')
 cfg['engine']['threads']=args.threads
pool=cfg['pool']
if args.port is not None:
 if not 1024<=args.port<=65535:sys.exit('Port invalide')
 pool['stratum']='127.0.0.1:'+str(args.port)
if args.node:pool['host']=args.node
if args.rpc_port:pool['rpc_port']=args.rpc_port
if args.zmq_port:pool['zmq_port']=args.zmq_port
cfg.pop('status',None)
if not args.check_stratum:
 conf.write_text(json.dumps(cfg,indent=2)+'\n');conf.chmod(0o600)
hw=hardware()
if not hw['cpus'] and not args.check_stratum:sys.exit('RAM insuffisante : environ 3 Gio libres sont necessaires au moteur CPU, plus P2Pool.')
print('Materiel :',hw['isa'],'|',hw['physical'],'coeurs physiques |',hw['logical'],'threads visibles | L3',round(hw['l3']/1048576),'Mio',flush=True)
if args.self_test:
 sys.exit(subprocess.call([sys.executable,'-u','src/miner.py','--self-test']+(['--tune'] if args.tune else [])))
if args.remote_stratum:
 relay_token=None
 if args.relay_tls_pin:
  if not re.fullmatch(r'[0-9a-fA-F]{64}',args.relay_tls_pin):sys.exit('Empreinte TLS invalide')
  relay_token=os.environ.get('MONARY_RELAY_TOKEN') or getpass.getpass('Token prive du relais Neuron : ')
  if not re.fullmatch(r'[0-9a-fA-F]{64}',relay_token):sys.exit('Token relais invalide')
 target=args.remote_stratum
 if ':' not in target:target+=':3333'
 try:
  remote_host,remote_port=target.rsplit(':',1)
  ip=ipaddress.IPv4Address(remote_host)
  if (not args.via_http_proxy and ip != ipaddress.IPv4Address('127.0.0.1') and ip not in ipaddress.IPv4Network('100.64.0.0/10')) or not 1<=int(remote_port)<=65535:raise ValueError()
 except ValueError:sys.exit('IPv4 et port valides requis; connexion directe limitee au localhost (SSH autorise) ou a Tailscale.')
 try:
  probe_stratum(remote_host,int(remote_port),args.via_http_proxy,args.relay_tls_pin,relay_token)
 except OSError as e:sys.exit('P2Pool distant inaccessible : '+str(e))
 print('Stratum verifie : job recu, aucune part soumise.',flush=True)
 if args.check_stratum:sys.exit(0)
 env=os.environ.copy();env['MONARY_REMOTE_STRATUM']=target
 env['MONARY_VIA_HTTP_PROXY']='1' if args.via_http_proxy else '0'
 env['MONARY_RELAY_PIN']=args.relay_tls_pin or ''
 if relay_token:env['MONARY_RELAY_TOKEN']=relay_token
 print('Mode distant : '+target+' ; aucun P2Pool local, aucun RPC/ZMQ local.',flush=True)
 with open(run/'miner.log','a',buffering=1) as log:
  child=subprocess.Popen([sys.executable,'-u',str(ROOT/'src/miner.py')],env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,bufsize=1)
  (run/'launcher.pid').write_text(str(os.getpid()))
  def remote_stop(*_):
   if child.poll() is None:child.terminate()
  signal.signal(signal.SIGTERM,remote_stop);signal.signal(signal.SIGINT,remote_stop)
  try:
   for line in child.stdout:print(line,end='',flush=True);log.write(line)
   sys.exit(child.wait())
  finally:
   if child.poll() is None:
    child.terminate()
    try:child.wait(timeout=20)
    except subprocess.TimeoutExpired:child.kill();child.wait()
   (run/'launcher.pid').unlink(missing_ok=True)
port=int(pool['stratum'].rsplit(':',1)[1])
for testport in [port,37888]:
 with socket.socket() as s:
  try:s.bind(('127.0.0.1',testport))
  except OSError:sys.exit('Port local '+str(testport)+' occupe. Arreter le service existant avant de lancer un second P2Pool.')
if hw['available']<4*1024**3:sys.exit('Moins de 4 Gio de RAM disponibles : minage + P2Pool refuses.')
# Download a pinned official binary, verify the release digest before extracting.
binpath=ROOT/'bin'/'p2pool';binpath.parent.mkdir(exist_ok=True)
ver='v4.18.1'
asset='p2pool-'+ver+'-linux-x64.tar.gz'
digest='eeab5aca0edf4756cb295c5fda5b2d5344208aecbbdcb2ffd8471dfe14e6c2c5'
archive=binpath.parent/asset
if not archive.exists() or hashlib.sha256(archive.read_bytes()).hexdigest()!=digest:
 print('Telechargement de P2Pool officiel',ver,flush=True)
 with urllib.request.urlopen('https://github.com/SChernykh/p2pool/releases/download/'+ver+'/'+asset,timeout=60) as r:
  data=r.read(100*1024*1024)
 if hashlib.sha256(data).hexdigest()!=digest:sys.exit('SHA256 P2Pool incorrect')
 archive.write_bytes(data)
with tarfile.open(archive,'r:gz') as f:
 m=f.getmember('p2pool-'+ver+'-linux-x64/p2pool')
 if not m.isfile():sys.exit('Archive invalide')
 data=f.extractfile(m).read()
if not binpath.exists() or binpath.read_bytes()!=data:
 tmp=binpath.with_suffix('.tmp');tmp.write_bytes(data);tmp.chmod(0o755);tmp.replace(binpath)
url='http://'+pool['host']+':'+str(pool['rpc_port'])+'/get_info'
try:
 with urllib.request.urlopen(url,timeout=10) as r:info=json.load(r)
 if info.get('status')!='OK' or info.get('nettype')!='mainnet' or not info.get('synchronized'):sys.exit('Noeud distant non synchronise ou hors mainnet')
 with socket.create_connection((pool['host'],pool['zmq_port']),timeout=8):pass
except OSError as e:sys.exit('Noeud distant indisponible : '+str(e))
print('Noeud distant OK, hauteur',info.get('height'),'; pas de blockchain locale.',flush=True)
children=[]
stopping=False
def stop(*_):
 global stopping
 stopping=True
signal.signal(signal.SIGINT,stop);signal.signal(signal.SIGTERM,stop)
(run/'launcher.pid').write_text(str(os.getpid()))
def spawn(cmd,log):
 with open(run/log,'a',buffering=1) as f:
  child=subprocess.Popen(cmd,cwd=run,stdout=f,stderr=subprocess.STDOUT,start_new_session=True)
 children.append(child);return child
try:
 poolproc=spawn([str(binpath),'--host',pool['host'],'--rpc-port',str(pool['rpc_port']),'--zmq-port',str(pool['zmq_port']),'--wallet',wallet,'--mini','--stratum','127.0.0.1:'+str(port),'--p2p','127.0.0.1:37888','--no-upnp','--light-mode'],'p2pool.log')
 print('P2Pool Mini lance. Ctrl+C pour arreter. Journal : run/p2pool.log',flush=True)
 deadline=time.monotonic()+180
 while not stopping:
  if poolproc.poll() is not None:raise RuntimeError('P2Pool a quitte, voir run/p2pool.log')
  try:
   with socket.create_connection(('127.0.0.1',port),timeout=1):break
  except OSError:
   if time.monotonic()>deadline:raise RuntimeError('Stratum local indisponible')
   time.sleep(1)
 if not stopping:
  miner=spawn([sys.executable,'-u',str(ROOT/'src/miner.py')],'miner.log')
  print('Mineur lance. Journal : run/miner.log',flush=True)
  with open(run/'miner.log') as f:
   f.seek(0,2)
   while not stopping:
    line=f.readline()
    if line:print(line,end='',flush=True)
    else:
     if any(c.poll() is not None for c in children):raise RuntimeError('Un processus a quitte, voir run/')
     time.sleep(.2)
except Exception as e:
 print('Erreur :',e,file=sys.stderr);sys.exitcode=1
finally:
 for c in reversed(children):
  if c.poll() is None:c.terminate()
 for c in reversed(children):
  try:c.wait(timeout=20)
  except subprocess.TimeoutExpired:c.kill();c.wait()
 (run/'launcher.pid').unlink(missing_ok=True)
 print('Mineur et P2Pool arretes.',flush=True)
sys.exit(getattr(sys,'exitcode',0))
