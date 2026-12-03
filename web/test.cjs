const create=require('./randomx.js');
(async()=>{
 const m=await create(), k=m._malloc(32), x=m._malloc(128), y=m._malloc(32);
 const key=Buffer.from('test key 000');m.HEAPU8.set(key,k);
 if(m._rx_init(k,key.length))throw Error('cache init failed');
 let start=performance.now();
 for(const [text,expected] of [
 ['This is a test','639183aae1bf4c9a35884cb46b09cad9175f04efd7684e7262a0ac1c2f0b4e3f'],
 ['Lorem ipsum dolor sit amet','300a0adb47603dedb42228ccb2b211104f4da45af709cd7547cd049e9489c969'],
 ['sed do eiusmod tempor incididunt ut labore et dolore magna aliqua','c36d4ed4191e617309867ed66a443be4075014e2b061bcdaf9ce7b721d2b77a8']
 ]){
 const data=Buffer.from(text);m.HEAPU8.set(data,x);
 if(m._rx_hash(x,data.length,y))throw Error('hash failed');
 const hash=Buffer.from(m.HEAPU8.slice(y,y+32)).toString('hex');
 if(hash!==expected)throw Error('wrong hash '+hash);
 console.log('PASS',text,hash);
 }
 console.log('Rate: '+(3000/(performance.now()-start)).toFixed(2)+' H/s, light mode, Node WASM');
 m._rx_free();
})().catch(e=>{console.error(e);process.exit(1)});
