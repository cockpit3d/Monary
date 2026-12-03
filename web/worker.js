/* Explicit, foreground-only RandomX worker. No implicit network connections. */
importScripts('randomx.js');
let m,k,x,y,mode,job,socket,sid,nonce=0,stopped=false,hashes=0,accepted=0,rejected=0,pending=new Set(),requestId=1,seed='',benchStart=0,last=0;
const enc=new TextEncoder();
const hex=a=>Array.from(a,b=>b.toString(16).padStart(2,'0')).join('');
function bytes(h){if(typeof h!=='string'||h.length%2||!/^[a-f0-9]+$/i.test(h))throw Error('Hexadecimal invalide');return Uint8Array.from(h.match(/../g),v=>parseInt(v,16));}
function status(text){postMessage({type:'status',text});}
function fail(e){stopped=true;if(socket)socket.close();postMessage({type:'error',text:String(e.message||e)});}
function init(key){if(key.length>128)throw Error('Cle trop longue');m.HEAPU8.set(key,k);if(m._rx_init(k,key.length))throw Error('Memoire RandomX indisponible');}
function hash(data){if(data.length>512)throw Error('Blob trop long');m.HEAPU8.set(data,x);if(m._rx_hash(x,data.length,y))throw Error('Calcul RandomX impossible');return m.HEAPU8.slice(y,y+32);}
function nonceOffset(a){let p=0;for(let i=0;i<3;i++){let done=false;for(let j=0;j<10;j++){if(p>=a.length)throw Error('Blob incomplet');if(!(a[p++]&128)){done=true;break;}}if(!done)throw Error('Varint invalide');}p+=32;if(p+4>a.length)throw Error('Nonce invalide');return p;}
function le(a){let x=0n;for(let i=a.length-1;i>=0;i--)x=(x<<8n)|BigInt(a[i]);return x;}
function setJob(j){
 if(j.algo&&j.algo!=='rx/0')throw Error('Variante RandomX non supportee');
 const blob=bytes(j.blob),key=bytes(j.seed_hash),t=bytes(j.target);let target=le(t);
 if(key.length!==32||!target||![4,8].includes(t.length))throw Error('Job Stratum invalide');
 if(t.length===4)target=0xffffffffffffffffn/(0xffffffffn/target);
 if(seed!==j.seed_hash){status('Initialisation du cache RandomX (256 Mio)');init(key);seed=j.seed_hash;}
 job={id:j.job_id,blob,offset:nonceOffset(blob),target};nonce=crypto.getRandomValues(new Uint32Array(1))[0];status('Travail Stratum recu');
}
function send(method,params,id){socket.send(JSON.stringify({jsonrpc:'2.0',id,method,params})+'\n');}
function tick(){
 if(stopped)return;
 try{
  if(mode==='bench'){
   hash(enc.encode('Monary benchmark '+nonce++));hashes++;
  }else if(job&&socket?.readyState===WebSocket.OPEN){
   new DataView(job.blob.buffer).setUint32(job.offset,nonce,true);
   const out=hash(job.blob);
   hashes++;
   if(le(out.subarray(24))<=job.target){
    const id=++requestId;
    if(pending.size<64){pending.add(id);send('submit',{id:sid,job_id:job.id,nonce:hex(job.blob.subarray(job.offset,job.offset+4)),result:hex(out)},id);}
   }
   nonce=(nonce+1)>>>0;
  }
  const now=performance.now();
  if(now-last>=1000){postMessage({type:'stats',hashes,accepted,rejected,seconds:(now-benchStart)/1000});last=now;}
  if(mode==='bench'&&now-benchStart>=30000){stopped=true;postMessage({type:'done',hashes,accepted,rejected,seconds:(now-benchStart)/1000});return;}
  setTimeout(tick,mode==='live'&&!job?200:25);
 }catch(e){fail(e);}
}
onmessage=async e=>{
 if(m||stopped)return;
 try{
  mode=e.data.mode;
  status('Chargement WebAssembly et autoverification');
  m=await createRandomX();
  k=m._malloc(128);x=m._malloc(512);y=m._malloc(32);
  if(!k||!x||!y)throw Error('Allocation impossible');
  init(enc.encode('test key 000'));
  if(hex(hash(enc.encode('This is a test')))!=='639183aae1bf4c9a35884cb46b09cad9175f04efd7684e7262a0ac1c2f0b4e3f')throw Error('Autoverification RandomX echouee');
  if(mode==='bench'){status('Benchmark local valide : 30 secondes');benchStart=last=performance.now();tick();return;}
  if(mode!=='live'||new URL(e.data.endpoint).protocol!=='wss:')throw Error('Endpoint WSS explicite requis');
  socket=new WebSocket(e.data.endpoint);
  const connectTimeout=setTimeout(()=>fail(Error('Aucun job Stratum valide')),30000);
  socket.onopen=()=>send('login',{login:e.data.login,pass:'x',agent:'Monary-Web/0.1',algo:['rx/0']},1);
  socket.onmessage=event=>{
   try{
    if(typeof event.data!=='string')throw Error('Reponse WebSocket texte requise');
    for(const line of event.data.split('\n').filter(v=>v.trim())){
     const msg=JSON.parse(line);
     if(msg.id===1){
      if(msg.error||!msg.result?.job||!msg.result.id)throw Error('Connexion Stratum refusee');
      sid=msg.result.id;setJob(msg.result.job);clearTimeout(connectTimeout);
      if(!benchStart){benchStart=last=performance.now();tick();}
     }else if(msg.method==='job'&&sid)setJob(msg.params);
     else if(pending.delete(msg.id)){if(msg.error||msg.result?.status!=='OK')rejected++;else accepted++;}
    }
   }catch(e){fail(e);}
  };
  socket.onclose=()=>{clearTimeout(connectTimeout);if(!stopped)fail(Error('WebSocket ferme'));};
  socket.onerror=()=>fail(Error('Connexion WSS impossible'));
 }catch(e){fail(e);}
};
