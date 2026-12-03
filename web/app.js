const $=id=>document.getElementById(id);
let workers=[],results=[],done=0,active=false;
const start=$('start'),stop=$('stop'),state=$('state');
function controls(){start.disabled=active||!$('consent').checked;stop.disabled=!active;for(const id of ['mode','threads','endpoint','login','consent'])$(id).disabled=active;}
function render(){
 let h=0,r=0,a=0,b=0;
 for(const x of results){if(!x)continue;h+=x.hashes;r+=x.seconds>0?x.hashes/x.seconds:0;a+=x.accepted;b+=x.rejected;}
 $('rate').textContent=r.toFixed(2)+' H/s';$('count').textContent=h.toLocaleString('fr-FR');$('accepted').textContent=a;$('reject').textContent='Parts rejetées : '+b;
}
function halt(reason){for(const w of workers)w.terminate();workers=[];active=false;controls();if(reason)state.textContent=reason;}
$('consent').onchange=controls;
$('mode').onchange=()=>{$('liveFields').hidden=$('mode').value!=='live';};
stop.onclick=()=>halt('Arrêt manuel. Aucun worker actif.');
document.addEventListener('visibilitychange',()=>{if(document.hidden&&active)halt('Onglet masqué : calcul arrêté.');});
window.addEventListener('pagehide',()=>halt());
start.onclick=()=>{
 if(active||!$('consent').checked||document.hidden)return;
 const mode=$('mode').value,endpoint=$('endpoint').value.trim(),login=$('login').value.trim(),n=Number($('threads').value);
 if(mode==='live'){try{if(new URL(endpoint).protocol!=='wss:'||!login)throw Error();}catch(e){state.textContent='Indique un endpoint WSS autorisé et un identifiant de pool.';return;}}
 active=true;done=0;results=Array(n);render();controls();state.textContent='Initialisation des workers…';
 try{
  for(let i=0;i<n;i++){
   const w=new Worker('worker.js');workers.push(w);
   w.onerror=e=>halt('Erreur worker : '+e.message);
   w.onmessage=e=>{
    if(!active)return;
    const d=e.data;
    if(d.type==='error'){halt('Erreur : '+d.text);return;}
    if(d.type==='status'){state.textContent='Worker '+(i+1)+' : '+d.text;return;}
    if(d.type==='stats'||d.type==='done'){results[i]=d;render();}
    if(d.type==='done'&&++done===n)halt('Benchmark terminé. Aucun minage ni récompense.');
   };
   w.postMessage({mode,endpoint,login});
  }
 }catch(e){halt('Impossible de démarrer : '+e.message);}
};
controls();
