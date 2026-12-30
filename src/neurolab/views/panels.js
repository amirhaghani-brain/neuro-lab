// The panels of an analysis. This runs inside the report page and uses its plot(), card(), legend() and colours.
const inkOf=(s,k)=>{const c=s.color===undefined?k:s.color;return c==='soft'||c>3?'soft':SERIES[c]};
const rangeOf=(P,ax)=>{const log=P['log_'+ax],given=P[ax+'_range'];if(given)return log?given.map(Math.log10):given;
  let lo=Infinity,hi=-Infinity;const see=v=>{if(v==null||(log&&v<=0))return;if(log)v=Math.log10(v);if(v<lo)lo=v;if(v>hi)hi=v};
  for(const s of P.series){s[ax].forEach(see);if(ax==='y'&&s.low){s.low.forEach(see);s.high.forEach(see)}}
  for(const m of P.marks||[])see(m[ax]);if(lo>hi)return[0,1];
  if(ax==='y'&&!log){if(lo>0&&lo<.35*hi)lo=0;if(hi<0&&hi>.35*lo)hi=0}
  if(hi-lo<1e-12){if(ax==='y'&&!hi)return[0,1];const p=Math.abs(hi)*.1||1;return[lo-p,hi+p]}
  const pad=(hi-lo)*(ax==='y'?.05:P.series.some(s=>['line','area','steps'].includes(s.style))?0:.04);return[lo-(lo||log?pad:0),hi+pad]};
const ticksOf=(lo,hi,n,log)=>{if(!log)return nice(lo,hi,n).map(v=>[v,num(v,5)]);const a=Math.ceil(lo-1e-9),z=Math.floor(hi+1e-9);
  if(z-a>=2){const st=Math.max(1,Math.floor((z-a+1)/Math.max(2,n))),o=[];for(let k=a;k<=z;k+=st)o.push([k,num(10**k)]);return o}
  let at=[];for(let k=Math.floor(lo);k<=z;k++)for(const m of[1,2,5]){const v=+(m*10**k).toPrecision(6);if(Math.log10(v)>=lo-1e-9&&Math.log10(v)<=hi+1e-9)at.push(v)}
  if(at.length<3)at=nice(10**lo,10**hi,n).filter(v=>v>0);
  return at.map(v=>[Math.log10(v),num(v,4)])};
const frameOf=(g,b,X,Y,P,yt=true,xt=true)=>{g.lineWidth=1;g.strokeStyle=C.rule;g.fillStyle=C.soft;g.textBaseline='middle';
  if(yt)for(const[v,t]of ticksOf(...Y,5,P.log_y)){const y=b.y+b.h-(v-Y[0])/(Y[1]-Y[0])*b.h;if(y<b.y-1||y>b.y+b.h+1)continue;g.beginPath();g.moveTo(b.x,Math.round(y)+.5);g.lineTo(b.x+b.w,Math.round(y)+.5);g.stroke();g.textAlign='right';g.fillText(t,b.x-8,y)}
  if(xt){g.textAlign='center';for(const[v,t]of ticksOf(...X,Math.max(3,Math.min(9,b.w/90)),P.log_x)){const x=b.x+(v-X[0])/(X[1]-X[0])*b.w;if(x<b.x-1||x>b.x+b.w+1)continue;under(g,b,t,x,b.y+b.h+16)}}
  if(P.x){g.textAlign='center';g.fillText(P.x,b.x+b.w/2,b.y+b.h+36)}
  if(P.y&&yt!=='names'){g.textAlign='left';g.fillText(P.y,2,b.y-12)}};
const PAD=[26,14,46,64];
// Text that stays readable on top of a curve.
const halo=(g,t,x,y)=>{const ink=g.fillStyle;g.strokeStyle=C.card;g.lineWidth=5;g.lineJoin='round';g.strokeText(t,x,y);g.fillStyle=ink;g.fillText(t,x,y)};
// Text centred at x that does not run over the right edge of the plot.
const under=(g,b,t,x,y)=>{const w=g.measureText(t).width/2;g.textAlign='center';g.fillText(t,Math.min(x,b.x+b.w+13-w),y)};
const cutTo=(g,t,w)=>{if(g.measureText(t).width<=w)return t;while(t.length>2&&g.measureText(t+'…').width>w)t=t.slice(0,-1);return t.trim()+'…'};
// A name in at most two rows.
const rows2=(g,t,w)=>{const q=t.split(' ');let a=q.shift();while(q.length&&g.measureText(a+' '+q[0]).width<=w)a+=' '+q.shift();return q.length?[cutTo(g,a,w),cutTo(g,q.join(' '),w)]:[cutTo(g,a,w)]};

function xyPanel(s,P){const X=rangeOf(P,'x'),Y=rangeOf(P,'y'),lx=v=>v==null||(P.log_x&&v<=0)?NaN:P.log_x?Math.log10(v):v,ly=v=>v==null||(P.log_y&&v<=0)?NaN:P.log_y?Math.log10(v):v;
  const px=(b,v)=>b.x+(lx(v)-X[0])/(X[1]-X[0])*b.w,py=(b,v)=>b.y+b.h-(ly(v)-Y[0])/(Y[1]-Y[0])*b.h;
  let near=null;
  plot(s,P.square?w=>Math.min(560,w*.86):w=>Math.max(250,Math.min(360,w*.34)),(g,b)=>{if(P.square)b.w=Math.min(b.w,b.h*1.15);frameOf(g,b,X,Y,P);
    g.save();g.beginPath();g.rect(b.x-3,b.y-3,b.w+6,b.h+6);g.clip();
    if(P.field){const F=P.field,u=Math.min(b.w/23,b.h/14);g.strokeStyle=C.soft;g.globalAlpha=.5;g.lineWidth=1;F.x.forEach((v,i)=>{if(F.dx[i]==null||!F.dx[i]&&!F.dy[i])return;const x=px(b,v),y=py(b,F.y[i]);let dx=F.dx[i]*b.w,dy=-F.dy[i]*b.h;const L=Math.hypot(dx,dy)||1,R=Math.hypot(F.dx[i],F.dy[i])*u*1.35;dx*=R/L;dy*=R/L;const a=Math.atan2(dy,dx),X2=x+dx/2,Y2=y+dy/2;g.beginPath();g.moveTo(x-dx/2,y-dy/2);g.lineTo(X2,Y2);g.lineTo(X2-Math.cos(a-.5)*4,Y2-Math.sin(a-.5)*4);g.moveTo(X2,Y2);g.lineTo(X2-Math.cos(a+.5)*4,Y2-Math.sin(a+.5)*4);g.stroke()});g.globalAlpha=1}
    for(const m of P.marks||[]){g.strokeStyle=C.soft;g.setLineDash([3,4]);g.lineWidth=1;g.beginPath();if(m.x!=null){const x=px(b,m.x);g.moveTo(x,b.y);g.lineTo(x,b.y+b.h)}else{const y=py(b,m.y);g.moveTo(b.x,y);g.lineTo(b.x+b.w,y)}g.stroke();g.setLineDash([])}
    P.series.forEach((q,k)=>{const col=C[inkOf(q,k)];if(q.low){g.fillStyle=col;g.globalAlpha=.16;g.beginPath();q.x.forEach((v,i)=>g.lineTo(px(b,v),py(b,q.low[i])));for(let i=q.x.length-1;i>=0;i--)g.lineTo(px(b,q.x[i]),py(b,q.high[i]));g.fill();g.globalAlpha=1}
      if(!['dots','cross','rings'].includes(q.style)){g.strokeStyle=col;g.lineWidth=q.color==='soft'?1.2:2;g.lineJoin='round';if(q.style==='dash')g.setLineDash([6,5]);g.beginPath();let pen=false;q.x.forEach((v,i)=>{const x=px(b,v),y=py(b,q.y[i]);if(!isFinite(x)||!isFinite(y)){pen=false;return}pen?g.lineTo(x,y):g.moveTo(x,y);pen=true});
        if(q.style==='area'){g.stroke();g.lineTo(px(b,q.x.at(-1)),b.y+b.h);g.lineTo(px(b,q.x[0]),b.y+b.h);g.fillStyle=col;g.globalAlpha=.14;g.fill();g.globalAlpha=1}else g.stroke();g.setLineDash([])}
      if(q.style==='rings')q.x.forEach((v,i)=>{const x=px(b,v),y=py(b,q.y[i]);if(!isFinite(x)||!isFinite(y))return;g.beginPath();g.arc(x,y,5,0,7);g.fillStyle=C.card;g.fill();g.strokeStyle=col;g.lineWidth=2.2;g.stroke()});
      if(['dots','both','cross'].includes(q.style)){const r=q.x.length>400?2:4;q.x.forEach((v,i)=>{const x=px(b,v),y=py(b,q.y[i]);if(!isFinite(x)||!isFinite(y))return;g.beginPath();g.arc(x,y,r,0,7);g.fillStyle=col;g.fill();if(r>2){g.strokeStyle=C.card;g.lineWidth=1.5;g.stroke()}})}});
    for(const m of P.marks||[])if(m.label){g.fillStyle=C.soft;if(m.x!=null){const x=px(b,m.x),flip=x>b.x+b.w*.8;g.textAlign=flip?'right':'left';halo(g,m.label,x+(flip?-6:6),b.y+8)}else{g.textAlign='right';halo(g,m.label,b.x+b.w-4,py(b,m.y)-9)}}
    if(near){g.beginPath();g.arc(px(b,near.x),py(b,near.y),6,0,7);g.strokeStyle=C.ink;g.lineWidth=2;g.stroke()}
    g.restore()},
  {pad:PAD,tip:(u,v)=>{const x=X[0]+u*(X[1]-X[0]),y=Y[0]+(1-v)*(Y[1]-Y[0]);let best=null;
    const wide=P.series.every(q=>q.style==='line'||q.style==='dash'||q.style==='area');
    if(wide&&P.series.length&&P.series[0].x.length>1&&!P.square){const out=[];let at=null;for(const[k,q]of P.series.entries()){let j=0,d=Infinity;q.x.forEach((w,i)=>{const e=Math.abs(lx(w)-x);if(e<d&&q.y[i]!=null){d=e;j=i}});if(d<(X[1]-X[0])*.05){at=at??q.x[j];if(out.length<7)out.push(`${q.name||P.y||'value'}: ${num(q.y[j])}`)}}near=null;return out.length?[`${num(at,5)} ${P.x||''}`,...out]:null}
    P.series.forEach((q,k)=>q.x.forEach((w,i)=>{if(w==null||q.y[i]==null)return;const d=((lx(w)-x)/(X[1]-X[0]))**2+((ly(q.y[i])-y)/(Y[1]-Y[0]))**2;if(!best||d<best.d)best={d,x:w,y:q.y[i],q,i}}));
    if(!best||best.d>.004){near=null;return null}near=best;return[(best.q.labels&&best.q.labels[best.i])||best.q.name||P.title,`${P.x||'x'}: ${num(best.x,4)}`,`${P.y||'y'}: ${num(best.y,4)}`]}})}

// Small pictures side by side, ink on paper, or two colours for above and below zero.
function picturesPanel(s,P){const raw=Uint8Array.from(atob(P.data),c=>c.charCodeAt(0)),n=P.rows*P.cols,want=P.count===1?190:P.count<7?110:70,rgb=c=>c.match(/[\d.]+/g).slice(0,3).map(Number);const q=document.createElement('div');q.style.cssText=`display:grid;grid-template-columns:repeat(auto-fill,minmax(${want}px,1fr));gap:12px`;s.append(q);
  const all=[];for(let k=0;k<P.count;k++){const f=document.createElement('figure'),o=document.createElement('canvas');f.style.margin=0;o.width=P.cols;o.height=P.rows;o.style.cssText=`display:block;width:100%;max-width:${want*1.5}px;image-rendering:pixelated;border:1px solid var(--rule);border-radius:4px`;f.append(o);if(P.labels[k]!=null){const c=document.createElement('figcaption');c.textContent=P.labels[k];c.style.cssText='font-size:13px;color:var(--soft)';f.append(c)}q.append(f);all.push(o)}
  const draw=()=>all.forEach((o,k)=>{const im=new ImageData(P.cols,P.rows),up=rgb(C.b),down=rgb(C.c),ink=rgb(C.ink);for(let i=0;i<n;i++){const v=raw[k*n+i],t=P.signed?(v-128)/127:v/255,z=P.signed?t>0?up:down:ink;im.data.set([z[0],z[1],z[2],Math.min(255,Math.round(Math.abs(t)*255))],i*4)}o.getContext('2d').putImageData(im,0,0)});plots.push({draw});draw()}

// Long names read better beside a bar than under it.
function lyingBars(s,P){const n=P.labels.length,V=P.values[0],lo=Math.min(0,...V.map(v=>v??0)),hi=Math.max(0,P.line_at??0,...V.map(v=>v??0))*1.02||1,left=Math.min(240,(s.clientWidth||900)*.46,28+7*Math.max(...P.labels.map(t=>t.length)));
  plot(s,n*22+(P.line_at==null?30:52),(g,b)=>{const h=b.h/n,x=v=>b.x+(v-lo)/(hi-lo)*b.w;g.textBaseline='middle';V.forEach((v,i)=>{const y=b.y+i*h;g.textAlign='right';g.fillStyle=C.soft;g.fillText(cutTo(g,P.labels[i],left-12),b.x-10,y+h/2);if(v==null)return;g.fillStyle=C.a;g.beginPath();g.roundRect(Math.min(x(0),x(v)),y+3,Math.abs(x(v)-x(0))||1,h-6,v>=0?[0,4,4,0]:[4,0,0,4]);g.fill()});
    g.strokeStyle=C.rule;g.beginPath();g.moveTo(Math.round(x(0))+.5,b.y);g.lineTo(Math.round(x(0))+.5,b.y+b.h);g.stroke();g.fillStyle=C.soft;g.textAlign='left';if(P.y)g.fillText(P.y,Math.max(4,Math.min(b.x,b.x+b.w+60-g.measureText(P.y).width)),b.y+b.h+14);
    if(P.line_at!=null){const X=x(P.line_at),flip=X>b.x+b.w*.5;g.strokeStyle=C.ink;g.setLineDash([5,4]);g.lineWidth=1.3;g.beginPath();g.moveTo(X,b.y-6);g.lineTo(X,b.y+b.h);g.stroke();g.setLineDash([]);if(P.line_label){g.fillStyle=C.ink;g.textAlign=flip?'right':'left';g.fillText(P.line_label,X,b.y-14)}}
    g.fillStyle=C.ink;g.textAlign='left';V.forEach((v,i)=>{if(v!=null)halo(g,num(v),Math.max(x(0),x(v))+7,b.y+(i+.5)*h)})},{pad:[P.line_at==null?4:26,64,26,left],tip:(u,v)=>{const i=Math.min(n-1,Math.max(0,Math.floor(v*n)));return V[i]==null?null:[P.labels[i],`${num(V[i])} ${P.y||''}`]}})}
function barsPanel(s,P){if(P.values.length===1&&!P.errors&&P.labels.length>4&&Math.max(...P.labels.map(t=>t.length))>12)return lyingBars(s,P);
  const n=P.labels.length,V=P.values,E=P.errors,all=V.flatMap((r,k)=>r.map((v,i)=>v==null?0:v+(E?E[k][i]||0:0)));let hi=Math.max(0,...all,P.line_at||0),lo=Math.min(0,...all);hi+=(hi-lo)*.06||1;
  const at=(b,i,k)=>{const slot=b.w/n,w=slot*.78/V.length;return[b.x+i*slot+slot*.11+k*w,Math.max(1,w-2)]};const skip=Math.ceil(n/Math.max(4,Math.floor((s.clientWidth||900)/64)));
  plot(s,260,(g,b)=>{frameOf(g,b,[0,1],[lo,hi],P,true,false);const y=v=>b.y+b.h-(v-lo)/(hi-lo)*b.h;
    V.forEach((r,k)=>r.forEach((v,i)=>{if(v==null)return;const[x,w]=at(b,i,k),top=Math.min(y(v),y(0)),h=Math.abs(y(v)-y(0)),q=Math.min(4,w/3);g.fillStyle=C[k<4?SERIES[k]:'soft'];g.beginPath();g.roundRect(x,top,w,h,v>=0?[q,q,0,0]:[0,0,q,q]);g.fill();
      if(E&&E[k][i]!=null){g.strokeStyle=C.ink;g.lineWidth=1.4;g.beginPath();g.moveTo(x+w/2,y(v-E[k][i]));g.lineTo(x+w/2,y(v+E[k][i]));g.stroke()}}));
    g.fillStyle=C.soft;g.textAlign='center';P.labels.forEach((t,i)=>{if(i%skip)return;const w=b.w/n*skip-8;(P.x?rows2(g,t,w).slice(0,1):rows2(g,t,w)).forEach((u,k)=>g.fillText(u,b.x+(i+.5)*b.w/n,b.y+b.h+16+15*k))});
    if(P.line_at!=null){g.strokeStyle=C.ink;g.setLineDash([5,4]);g.lineWidth=1.3;g.beginPath();g.moveTo(b.x,y(P.line_at));g.lineTo(b.x+b.w,y(P.line_at));g.stroke();g.setLineDash([]);if(P.line_label){g.textAlign='right';g.fillStyle=C.ink;halo(g,P.line_label,b.x+b.w-2,y(P.line_at)-9)}}},
  {pad:PAD,tip:u=>{const i=Math.min(n-1,Math.max(0,Math.floor(u*n)));return[P.labels[i]+(P.x?` ${P.x}`:''),...V.map((r,k)=>`${P.names[k]?P.names[k]+': ':''}${num(r[i])}${E&&E[k][i]!=null?' ± '+num(E[k][i],2):''}${P.y?' '+P.y:''}`)]}})}

// A head from above: smooth colours, an outline with nose and ears, and a dot for each electrode.
function headPanel(s,P,shade){const G=P.grid,R=P.rows,K=P.cols,[lo,hi]=P.limits,span=P.xs.at(-1);let near=null;
  const at=(b,x,y)=>{const m=Math.min(b.w-90,b.h)/2;return[b.x+b.w/2-30+x/span*m,b.y+b.h/2-y/span*m,m/span]};
  plot(s,w=>Math.min(500,Math.max(300,w*.5)),(g,b)=>{const im=g.createImageData(K,R);for(let r=0;r<R;r++)for(let c=0;c<K;c++){const v=G[(R-1-r)*K+c],o=(r*K+c)*4;if(v==null)continue;const q=shade(v);im.data[o]=q[0];im.data[o+1]=q[1];im.data[o+2]=q[2];im.data[o+3]=255}
    const o=document.createElement('canvas');o.width=K;o.height=R;o.getContext('2d').putImageData(im,0,0);const[cx,cy,u]=at(b,0,0),m=u*span*(K/(K-1));
    g.strokeStyle=C.soft;g.lineWidth=2;for(const q of[-1,1]){g.beginPath();g.ellipse(cx+q*u*1.045,cy,u*.055,u*.17,0,0,7);g.stroke()}g.beginPath();g.moveTo(cx-u*.12,cy-u*.985);g.lineTo(cx,cy-u*1.11);g.lineTo(cx+u*.12,cy-u*.985);g.stroke();
    g.save();g.beginPath();g.arc(cx,cy,u,0,7);g.clip();g.imageSmoothingEnabled=true;g.imageSmoothingQuality='high';g.drawImage(o,cx-m,cy-m,2*m,2*m);g.restore();
    g.beginPath();g.arc(cx,cy,u,0,7);g.strokeStyle=C.soft;g.lineWidth=2.2;g.stroke();
    P.head.forEach(([n,x,y],i)=>{const[X,Y]=at(b,x,y);g.beginPath();g.arc(X,Y,i===near?5:2.6,0,7);g.fillStyle=C.ink;g.fill();g.strokeStyle=C.card;g.lineWidth=1;g.stroke()});
    if(near!=null){const[n,x,y]=P.head[near],[X,Y]=at(b,x,y);g.fillStyle=C.ink;g.textAlign='center';g.font='600 13px Inter,"Segoe UI",system-ui,sans-serif';g.fillText(n,X,Y-13);g.font='12px Inter,"Segoe UI",system-ui,sans-serif'}
    const kx=Math.min(b.x+b.w-60,cx+u*1.3),gr=60,kh=b.h*.6,ky=b.y+b.h*.2;for(let i=0;i<gr;i++){const q=shade(lo+(hi-lo)*i/(gr-1));g.fillStyle=`rgb(${q.map(Math.round)})`;g.fillRect(kx,ky+kh-(i+1)*kh/gr,12,kh/gr+1)}
    g.fillStyle=C.soft;g.textAlign='left';g.textBaseline='middle';g.fillText(num(hi),kx+18,ky+6);g.fillText(num(lo),kx+18,ky+kh-4);if(P.z)g.fillText(P.z,kx,ky-14);headPanel.box=b},
  {pad:[8,8,8,8],tip:(u,v)=>{const b=headPanel.box;if(!b)return null;let best=null;P.head.forEach(([n,x,y,z],i)=>{const[X,Y]=at(b,x,y),d=Math.hypot(X-(b.x+u*b.w),Y-(b.y+v*b.h));if(!best||d<best.d)best={d,i,n,z}});if(!best||best.d>34){near=null;return null}near=best.i;return[best.n,`${num(best.z)} ${P.z||''}`]}})}

function heatPanel(s,P){const G=P.grid,R=P.rows,K=P.cols,[lo,hi]=P.limits,xe=[P.xs[0],P.xs.at(-1)],ye=[P.ys[0],P.ys.at(-1)],hx=(xe[1]-xe[0])/Math.max(1,K-1)/2||.5,hy=(ye[1]-ye[0])/Math.max(1,R-1)/2||.5;
  const rgb=c=>c.match(/[\d.]+/g).slice(0,3).map(Number),mix=(f,q,t)=>f.map((v,i)=>v+(q[i]-v)*t);
  const kinds=P.classes,hex=c=>[1,3,5].map(i=>parseInt(c.slice(i,i+2),16));const shade=v=>{if(kinds)return hex((kinds[Math.round(v)]||kinds[0])[1]);const t=Math.max(0,Math.min(1,(v-lo)/(hi-lo||1)));if(P.diverging)return t<.5?mix(rgb(C.card),rgb(C.b),1-t*2):mix(rgb(C.card),rgb(C.a),t*2-1);const dark=rgb(C.card)[0]<128;const S=dark?[[16,26,46],[14,120,130],[200,250,240]]:[[240,247,249],[45,170,165],[6,52,66]];return t<.5?mix(S[0],S[1],t*2):mix(S[1],S[2],t*2-1)};
  if(P.head)return headPanel(s,P,shade);
  const names=P.y_names,left=names?Math.min(200,(s.clientWidth||900)*.32,16+7*Math.max(...names.map(n=>n.length))):64;
  plot(s,w=>names?Math.max(220,Math.min(900,R*(R>50?9:16)+72)):Math.max(300,Math.min(460,w*.42)),(g,b)=>{const im=g.createImageData(K,R);for(let r=0;r<R;r++)for(let c=0;c<K;c++){const v=G[(R-1-r)*K+c],o=(r*K+c)*4;if(v==null){im.data[o+3]=0;continue}const q=shade(v);im.data[o]=q[0];im.data[o+1]=q[1];im.data[o+2]=q[2];im.data[o+3]=255}
    const o=document.createElement('canvas');o.width=K;o.height=R;o.getContext('2d').putImageData(im,0,0);g.imageSmoothingEnabled=false;g.drawImage(o,b.x,b.y,b.w,b.h);
    frameOfHeat(g,b,P,[xe[0]-hx,xe[1]+hx],[ye[0]-hy,ye[1]+hy],names);
    if(kinds)return;const kx=b.x+b.w+16,gr=60;for(let i=0;i<gr;i++){const q=shade(lo+(hi-lo)*i/(gr-1));g.fillStyle=`rgb(${q.map(Math.round)})`;g.fillRect(kx,b.y+b.h-(i+1)*b.h/gr,12,b.h/gr+1)}
    g.fillStyle=C.soft;g.textAlign='left';g.fillText(num(hi),kx+18,b.y+6);g.fillText(num(lo),kx+18,b.y+b.h-4);if(P.z){g.save();g.translate(kx+26,b.y+b.h/2);g.rotate(-Math.PI/2);g.textAlign='center';g.fillText(P.z,0,0);g.restore()}},
  {pad:[26,kinds?14:78,46,left],tip:(u,v)=>{if(v<0||v>1)return null;const c=Math.min(K-1,Math.max(0,Math.floor(u*K))),r=Math.min(R-1,Math.max(0,Math.floor((1-v)*R))),z=G[r*K+c];return[names?names[r]:`${P.y||'y'}: ${num(P.ys[r],4)}`,P.x_names?P.x_names[c]:`${P.x||'x'}: ${num(P.xs[c],4)}`,z==null?'no value':kinds?kinds[Math.round(z)][0]:`${num(z)} ${P.z||''}`]}})}
const frameOfHeat=(g,b,P,X,Y,names)=>{g.fillStyle=C.soft;g.textBaseline='middle';if(names){g.textAlign='right';const st=Math.ceil(13/(b.h/P.rows));names.forEach((n,i)=>{if(i%st===0)g.fillText(cutTo(g,n,b.x-10),b.x-8,b.y+b.h-(i+.5)*b.h/P.rows)})}else for(const[v,t]of ticksOf(...Y,5)){g.textAlign='right';g.fillText(t,b.x-8,b.y+b.h-(v-Y[0])/(Y[1]-Y[0])*b.h)}
  g.textAlign='center';if(P.x_names){const wide=Math.max(...P.x_names.map(n=>g.measureText(n).width))+14,st=Math.ceil(wide/(b.w/P.cols));P.x_names.forEach((n,i)=>{if(i%st===0&&(i<P.cols-st/2||st===1))g.fillText(n,b.x+(i+.5)*b.w/P.cols,b.y+b.h+16)})}else for(const[v,t]of ticksOf(...X,Math.max(3,Math.min(9,b.w/90))))g.fillText(t,b.x+(v-X[0])/(X[1]-X[0])*b.w,b.y+b.h+16);
  if(P.x)g.fillText(P.x,b.x+b.w/2,b.y+b.h+36);if(P.y){g.textAlign='left';g.fillText(P.y,2,b.y-12)}};

function rasterPanel(s,P){const T=P.trains,n=T.length,[lo,hi]=P.span,named=P.names.length&&n<=24;
  plot(s,Math.min(460,Math.max(110,n*(n<40?18:4)))+72,(g,b)=>{const h=b.h/n;frameOf(g,b,[lo,hi],[0,1],{x:P.x},false);T.forEach((t,k)=>{const c=P.colors?P.colors[k]:0;g.fillStyle=C[c>3?'soft':SERIES[c]];for(const v of t)g.fillRect(b.x+(v-lo)/(hi-lo||1)*b.w-.8,b.y+k*h+h*.1,1.6,Math.max(1,h*.8))});
    if(named){g.fillStyle=C.soft;g.textAlign='right';P.names.forEach((t,k)=>g.fillText(t.length>13?t.slice(0,12)+'…':t,b.x-8,b.y+(k+.5)*h))}},
  {pad:[10,14,46,named?110:64],tip:(u,v)=>{const k=Math.min(n-1,Math.max(0,Math.floor(v*n))),x=lo+u*(hi-lo);let q=null;for(const t of T[k])if(q===null||Math.abs(t-x)<Math.abs(q-x))q=t;return[P.names[k]||`row ${k+1}`,q===null?'no spikes':`spike at ${num(q,5)}`]}})}

function tablePanel(s,P){const cell=v=>$('td',typeof v==='number'?{class:'n'}:{},v==null?'–':num(v));s.append($('div',P.rows.length>30?{class:'scroll tall',tabindex:0}:{class:'scroll'},$('table',P.columns.length>5?{class:'wide'}:{},$('tr',{},...P.columns.map(c=>$('th',{},c))),...P.rows.map(r=>$('tr',{},...r.map(cell))))))}

// Who talks to whom: circles for groups, arrows that excite and arrows that hold back.
function graphPanel(s,P){const n=P.nodes.length,top=Math.max(...P.edges.map(e=>e.size||1),1e-9);const where=(b,i)=>{const cx=b.x+b.w/2,cy=b.y+b.h/2,r=n===2?Math.min(b.w*.2,130):Math.min(b.w*.36,b.h*.36);if(n===1)return[cx,cy];const a=-Math.PI/2-Math.PI/n*(n%2?0:1)+i*2*Math.PI/n;return[cx+Math.cos(a)*r*(n===2?1.25:1.35),cy+Math.sin(a)*r]};
  plot(s,n>6?430:n>2?340:180,(g,b)=>{const R=n>6?26:34;g.textBaseline='middle';
    for(const e of P.edges){const[x1,y1]=where(b,e.from),[x2,y2]=where(b,e.to),col=C[e.touches?'soft':e.inhibits?'c':'a'];g.strokeStyle=g.fillStyle=col;g.lineWidth=1+3*Math.sqrt((e.size||1)/top);g.globalAlpha=.85;g.beginPath();let ax,ay,an;
      if(e.from===e.to){const cx=b.x+b.w/2,cy=b.y+b.h/2,alone=P.edges.filter(q=>q.from===e.from&&q.to===e.from).length===1,d=n===1?-Math.PI/2+(alone?0:e.touches?2.2:e.inhibits?.55:-.55):Math.atan2(y1-cy,x1-cx)+(e.touches?1.3:e.inhibits?.35:-.35),lx=x1+Math.cos(d)*(R+13),ly=y1+Math.sin(d)*(R+13);g.arc(lx,ly,17,d+Math.PI*.78,d+Math.PI*3.2);g.stroke();an=d+Math.PI*.95;ax=x1+Math.cos(d+.42)*(R+3);ay=y1+Math.sin(d+.42)*(R+3)}
      else{const dx=x2-x1,dy=y2-y1,L=Math.hypot(dx,dy),out=e.touches?0:34,mx=(x1+x2)/2-dy/L*out,my=(y1+y2)/2+dx/L*out;const a1=Math.atan2(my-y1,mx-x1),a2=Math.atan2(my-y2,mx-x2);const sx=x1+Math.cos(a1)*(R+4),sy=y1+Math.sin(a1)*(R+4);ax=x2+Math.cos(a2)*(R+7);ay=y2+Math.sin(a2)*(R+7);g.moveTo(sx,sy);g.quadraticCurveTo(mx,my,ax,ay);g.stroke();an=a2+Math.PI}
      g.beginPath();if(e.touches){}else if(e.inhibits)g.arc(ax,ay,5,0,7);else{g.moveTo(ax+Math.cos(an)*6,ay+Math.sin(an)*6);g.lineTo(ax+Math.cos(an+2.4)*8,ay+Math.sin(an+2.4)*8);g.lineTo(ax+Math.cos(an-2.4)*8,ay+Math.sin(an-2.4)*8)}g.fill();g.globalAlpha=1}
    P.nodes.forEach((q,i)=>{const[x,y]=where(b,i),col=C[i<4&&!q.input?SERIES[i]:'soft'];g.beginPath();g.arc(x,y,R,0,7);g.fillStyle=C.card;g.fill();g.lineWidth=2.5;g.strokeStyle=col;g.stroke();g.fillStyle=C.ink;g.textAlign='center';const t=q.name.length>9?q.name.slice(0,8)+'…':q.name;g.font='600 13px Inter,"Segoe UI",system-ui,sans-serif';g.fillText(t,x,y-(q.sub?7:0));g.font='12px Inter,"Segoe UI",system-ui,sans-serif';g.fillStyle=C.soft;if(q.sub)g.fillText(q.sub,x,y+9)})},
  {pad:[16,10,16,10]});if(P.rows)tablePanel(s,{columns:P.columns,rows:P.rows})}

const KINDS={graph:graphPanel,xy:xyPanel,bars:barsPanel,heat:heatPanel,raster:rasterPanel,table:tablePanel,pictures:picturesPanel};
for(const P of D.panels||[]){const names=P.type==='xy'?P.series.map((q,k)=>[q.name,inkOf(q,k)]).filter(q=>q[0]):P.type==='bars'?P.names.map((q,k)=>[q,k<4?SERIES[k]:'soft']):P.classes||[];
  const s=card(P.title,P.note,names.length>1?legend(names):null);KINDS[P.type](s,P);
  if(P.type==='xy'&&P.series.reduce((t,q)=>t+q.x.length,0)<=400||P.type==='bars'){const d=$('details',{},$('summary',{},'The numbers'));d.addEventListener('toggle',()=>{if(d.children.length>1)return;const T=P.type==='bars'?{columns:[P.x||'',...(P.names.length?P.names:[P.y||'value'])],rows:P.labels.map((l,i)=>[l,...P.values.map(r=>r[i])])}:{columns:['',P.x||'x',P.y||'y'],rows:P.series.flatMap(q=>q.x.map((x,i)=>[(q.labels&&q.labels[i])||q.name,x,q.y[i]]))};tablePanel(d,T)},{});s.append(d)}}
