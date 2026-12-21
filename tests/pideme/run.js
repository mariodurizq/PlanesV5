const {chromium,devices}=require('/opt/node22/lib/node_modules/playwright');const fs=require('fs');
const out=process.argv[2]||'r.json', only=process.argv[3]?new RegExp(process.argv[3],'i'):null, file=process.argv[4]||'q.txt', hora=process.argv[5]||'2026-12-21T17:00:00+01:00';
const Q=fs.readFileSync(file,'utf8').split('\n').filter(l=>l.trim()&&l[0]!='#').map(l=>{const [q,r]=l.split(' || ');const e={};(r||'').split(';').forEach(x=>{const i=x.indexOf('=');if(i>0)e[x.slice(0,i).trim()]=x.slice(i+1).trim();});return {q:q.trim(),e};}).filter(x=>!only||only.test(x.q));
(async()=>{
 const b=await chromium.launch({executablePath:'/usr/bin/google-chrome'});const res=new Array(Q.length);let k=0;
 const worker=async()=>{const c=await b.newContext({...devices['iPhone 13'],locale:'es-ES',timezoneId:'Europe/Madrid',serviceWorkers:'block'});
  await c.route(u=>!u.href.startsWith('http://127.0.0.1:8099'),r=>r.fulfill({status:504,body:''}));
  const p=await c.newPage();const errs=[];p.on('pageerror',e=>errs.push(e.message));
  await p.clock.setFixedTime(new Date(hora));
  await p.goto('http://127.0.0.1:8099/',{waitUntil:'load'});await p.waitForTimeout(2500);
  while(k<Q.length){const i=k++;errs.length=0;
   const r=await p.evaluate(async q=>{
    document.getElementById('pideText').value=q; pdRun._items=[]; pdRun._sections=null; pdRun._mapStops=null; pdLast=null;
    if(/cerca de mi|por aqui/.test(pdNorm(q))) userCoords={lat:40.4262,lon:-3.7045}; else userCoords=null;
    document.getElementById('pideResults').innerHTML='';
    const t0=performance.now(); try{ await Promise.race([pdRun(false),new Promise((_,j)=>setTimeout(()=>j(new Error('45s')),45000))]); }catch(e){return {fallo:String(e)}}
    const P=pdLast||{};const el=document.getElementById('pideResults');
    const it=(pdRun._items||[]).filter(Boolean).map(d=>({n:d.n,cm:d.cm,cd:d.cd,z:d.z||'',src:d.src,osm:!!(d.osm||d.fromMap),lat:d.lat,lon:d.lon,p:d.p,e:d.e,s:d._start,f:d._end,paseo:!!d._paseo,hay:pdNorm([d.n,d.cd,d.info,d.osmCuisine,d.no,d.cm,(d.types||[]).join(' '),d._places?JSON.stringify(d._places).slice(0,3000):''].join(' ')),pr:pdPrice(d),km:P.place&&d.lat?haversine(P.place.lat,P.place.lon,d.lat,d.lon):null}));
    return {ms:Math.round(performance.now()-t0),w:(P.wants||[]).map(w=>w.id),pl:P.place?P.place.n:'',plr:P.place&&P.place.r,wpl:(P.wants||[]).map(w=>w._place&&w._place.n),zl:P.zoneLabels,city:P.city||'',mode:P.modeHint,qty:P.qty,eur:P.maxEuro,t:P.time,meal:P.meal,g:P.group,kids:P.kids,dog:P.dog,ind:P.indoor,near:P.near,day:P.dayLabel,ex:P.excl,price:P.price,mw:P.maxWalk,subs:(P.subs||[]).map(s=>s.label),ev:el.querySelectorAll('.pdEvents .agenda-item').length,evn:!!el.querySelector('.pdEvents')||/agenda municipal/.test(el.innerText),evt:[...el.querySelectorAll('.agenda-item h4')].map(x=>x.innerText),notes:[...el.querySelectorAll('.pideNote,.aiHint')].map(x=>x.innerText).join(' ¦ ').slice(0,900),it};
   },Q[i].q);
   r.errs=errs.slice();res[i]={...Q[i],r};
  } await c.close();};
 await Promise.all([worker(),worker()]);await b.close();
 fs.writeFileSync(out,JSON.stringify(res));
})();
