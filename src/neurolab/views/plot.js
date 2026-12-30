// Drawing on a canvas, shared by the report and the documentation. It needs D.duration to be there.
const $=(t,a={},...k)=>{const e=document.createElement(t);for(const[n,v]of Object.entries(a))n==='class'?e.className=v:n.startsWith('on')?e.addEventListener(n.slice(2),v):e.setAttribute(n,v);e.append(...k.filter(x=>x!=null));return e};
const num=(v,d=3)=>v==null?'–':typeof v!=='number'?String(v):Number.isInteger(v)&&Math.abs(v)<1e6?v.toLocaleString('en-GB'):Math.abs(v)>=1000?Math.round(v).toLocaleString('en-GB'):String(+v.toPrecision(d));
const css=n=>{const p=document.createElement('i');p.style.color=`var(--${n})`;document.body.append(p);const c=getComputedStyle(p).color;p.remove();return c};
let C={};const colours=()=>{C=Object.fromEntries(['ink','soft','rule','card','a','b','c','d'].map(n=>[n,css(n)]))};colours();
const SERIES=['a','b','c','d'];
const nice=(lo,hi,n)=>{const r=(hi-lo)/n,m=10**Math.floor(Math.log10(r)),s=[1,2,2.5,5,10].find(x=>x*m>=r)*m,o=[];for(let v=Math.ceil(lo/s-1e-9)*s;v<=hi+s*1e-6;v+=s)o.push(+v.toPrecision(12));return o};
const plots=[];if(document.fonts)document.fonts.ready.then(()=>plots.forEach(p=>p.draw()));
// Every time plot shares one window, so zooming one zooms all.
const view={lo:0,hi:D.duration};
const setView=(lo,hi)=>{const w=Math.max(hi-lo,D.duration/5000);lo=Math.max(0,Math.min(lo,D.duration-w));view.lo=lo;view.hi=Math.min(D.duration,lo+w);plots.forEach(p=>p.time&&p.draw())};
function plot(host,height,draw,{time=false,pad=[8,10,28,58],tip=null}={}){
  const cv=$('canvas',{role:'img'}),tp=$('div',{class:'tip'}),box=$('div',{class:'plot'},cv,tp);host.append(box);
  const p={time,draw(){const w=box.clientWidth,h=typeof height==='function'?height(w):height,r=devicePixelRatio||1;if(!w)return;cv.width=w*r;cv.height=h*r;cv.style.height=h+'px';const g=cv.getContext('2d');g.scale(r,r);g.clearRect(0,0,w,h);g.font='13px "Plex Sans",system-ui,sans-serif';p.g=g;p.box={x:pad[3],y:pad[0],w:w-pad[1]-pad[3],h:h-pad[0]-pad[2]};draw(g,p.box,p)}};
  plots.push(p);new ResizeObserver(()=>p.draw()).observe(box);
  const at=e=>{const b=cv.getBoundingClientRect();return[(e.clientX-b.left-p.box.x)/p.box.w,(e.clientY-b.top-p.box.y)/p.box.h,e.clientX-b.left,e.clientY-b.top]};
  let drag=null;
  cv.addEventListener('pointermove',e=>{const[u,v,x,y]=at(e);
    if(drag){const s=view.hi-view.lo;setView(drag.lo-(u-drag.u)*s,drag.lo-(u-drag.u)*s+s);return}
    const html=tip&&u>=0&&u<=1?tip(u,v):null;p.draw();
    if(!html){tp.style.opacity=0;return}
    tp.replaceChildren(...html.map(t=>$('div',{},t)));tp.style.opacity=1;const w=tp.offsetWidth;tp.style.left=Math.max(0,Math.min(x+14,box.clientWidth-w))+'px';tp.style.top=Math.max(0,y-44)+'px';
    if(time){p.g.strokeStyle=C.soft;p.g.lineWidth=1;p.g.beginPath();p.g.moveTo(x+.5,p.box.y);p.g.lineTo(x+.5,p.box.y+p.box.h);p.g.stroke()}});
  cv.addEventListener('pointerleave',()=>{tp.style.opacity=0;drag=null;p.draw()});
  if(time){cv.style.cursor='grab';
    cv.addEventListener('pointerdown',e=>{if(e.pointerType==='touch')return;const[u]=at(e);drag={u,lo:view.lo};cv.setPointerCapture(e.pointerId)});
    cv.addEventListener('pointerup',()=>{drag=null});
    cv.addEventListener('wheel',e=>{if(!e.ctrlKey&&!e.shiftKey)return;e.preventDefault();const[u]=at(e),s=view.hi-view.lo,k=Math.exp((e.deltaY||e.deltaX)*.002),c=view.lo+u*s;setView(c-u*s*k,c+(1-u)*s*k)},{passive:false});
    cv.addEventListener('dblclick',()=>setView(0,D.duration))}
  return p}
const legend=items=>$('div',{class:'legend'},...items.map(([n,c])=>{const i=$('i');i.style.background=c[0]==='#'?c:`var(--${c})`;return $('span',{},i,n)}));
