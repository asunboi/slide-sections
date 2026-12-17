'use strict';
// Layout view in PowerPoint points. Final proof uses the exported OOXML via LibreOffice.
const CanvasView=(()=>{
  const colors=['#236F98','#D16B35','#508769','#7657A2','#A7445E','#6D777F'];
  const safe=(s,fallback='transparent')=>/^#[a-f0-9]{6}$/i.test(s)?s:fallback;
  const decimal=n=>Number(n.toFixed(3));
  function merge(base,patch){
    const o={...base,...patch};
    if(o.add){
      o.type=['rect','ellipse'].includes(o.add)?'shape':o.add;
      o.geometry=o.add;
      if(o.type==='chart'){
        o.plot={kind:o.kind,supported:true,editable:true,labels:false,
          categories:o.table.slice(1).map(row=>row[0]),
          series:o.table[0].slice(1).map((name,i)=>({name,color:colors[i%colors.length],values:o.table.slice(1).map(row=>row[i+1])}))};
      }
    }
    if(o.plot&&o.chart){
      const c=o.chart;
      o.plot={...o.plot,...c,series:o.plot.series.map((s,i)=>({...s,values:c.values?.[i]??s.values,color:c.colors?.[i]??s.color}))};
    }
    return o;
  }

  function model(slide,patches,step){
    let items=slide.objects.map(o=>merge(o,patches[o.id]));
    for(const [id,a] of Object.entries(patches))if(a.add)items.push(merge({id:Number(id)},a));
    const steps=slide.steps.map(step=>step.slice());
    for(const o of items)for(const [key,action] of [['start','show'],['end','hide']]){
      const n=o[key];if(!Number.isInteger(n)||n<1||n>10000)continue;
      while(steps.length<=n)steps.push([]);
      steps[n].push({id:o.id,action});
    }
    const shown=new Map();
    for(const group of steps)for(const e of group)if(['show','hide'].includes(e.action)&&!shown.has(e.id))shown.set(e.id,e.action==='hide');
    step=Math.max(-1,Math.min(step,steps.length-1));
    if(step>=0)for(const group of steps.slice(0,step+1))for(const e of group)if(['show','hide'].includes(e.action))shown.set(e.id,e.action==='show');
    const byId=new Map(items.map(o=>[o.id,o]));
    for(const o of items){
      const parent=byId.get(o.parent);
      o.visible=!o.hidden && (step===-1||shown.get(o.id)!==false) && (!parent||parent.visible);
      o.sx=o.sy=1;o.left=o.x;o.top=o.y;
      if(parent&&parent.inner){
        o.sx=parent.sx*parent.w/(parent.inner.w||1);
        o.sy=parent.sy*parent.h/(parent.inner.h||1);
        o.left=parent.left+(o.x-parent.inner.x)*o.sx;
        o.top=parent.top+(o.y-parent.inner.y)*o.sy;
      }
    }
    return {items,steps,step,byId};
  }

  function bounds(plot){
    const vs=plot.series.flatMap(s=>s.values.filter(Number.isFinite));
    return [plot.min??Math.min(0,...vs),plot.max??Math.max(1,...vs)];
  }
  function chart(o){
    const p=o.plot;
    if(!p?.supported||!p.series.length||!p.series[0].values.length)return fallback(o);
    const series=p.series,count=series[0].values.length,bar=p.kind==='bar';
    const w=Math.max(50,o.w),h=Math.max(50,o.h),fs=p.fontSize||Math.max(8,Math.min(14,w/21));
    const x0=fs*2.75,x1=w-fs*1.2,y0=fs*1.25,y1=h-fs*(series.length>1?3.55:2);
    const [lo,high]=bounds(p),hi=high>lo?high:lo+1;
    const y=v=>y1-(v-lo)/(hi-lo)*(y1-y0);
    const labels=p.categories||[],coords=labels.map(Number),scatter=p.kind==='scatter'&&coords.length===count&&coords.every(Number.isFinite);
    const xmin=scatter?Math.min(...coords):0,xmax=scatter?Math.max(...coords):Math.max(1,count-1);
    const x=i=>x0+(x1-x0)*(bar?(i+.5)/count:scatter?(coords[i]-xmin)/(xmax-xmin||1):i/xmax);
    const label=(a,b,t,anchor='middle',color='#384944')=>`<text x="${a}" y="${b}" fill="${color}" text-anchor="${anchor}">${esc(t)}</text>`;
    let body=`<svg viewBox="0 0 ${w} ${h}" font-family="Arial" font-size="${fs}"><defs><clipPath id="plot-${o.id}"><rect x="${x0-4}" y="${y0-4}" width="${Math.max(1,x1-x0+8)}" height="${Math.max(1,y1-y0+8)}"/></clipPath></defs>`;
    for(let j=0;j<=4;j++){
      const v=lo+j*(hi-lo)/4;
      body+=label(x0-7,y(v)+fs*.3,Number(v.toPrecision(3)),'end');
      if(j)body+=`<path d="M${x0} ${y(v)}H${x1}" stroke="#e1e7e4" stroke-width="1"/>`;
    }
    body+=`<path d="M${x0} ${y0}V${y1}H${x1}" stroke="#576760" stroke-width="1.2" fill="none"/>`;
    const stride=Math.max(1,Math.ceil(count*fs*3.1/w));
    for(let j=0;j<count;j+=stride)body+=label(x(j),y1+fs*1.45,String(labels[j]??j+1).slice(0,12));
    series.forEach((s,i)=>{
      const vs=s.values,c=safe(s.color,colors[i%6]),bw=(x1-x0)/count*.72;
      body+=`<g clip-path="url(#plot-${o.id})">`;
      if(!bar&&!scatter){
        let path=vs.map((v,j)=>Number.isFinite(v)?`${j&&Number.isFinite(vs[j-1])?'L':'M'}${x(j)} ${y(v)}`:'').join(' ');
        if(p.kind==='area')path+=` L${x(count-1)} ${y1}H${x0}Z`;
        body+=`<path d="${path}" stroke="${c}" stroke-linejoin="round" stroke-width="2.7" fill="${p.kind==='area'?c:'none'}" fill-opacity=".4"/>`;
      }
      vs.forEach((v,j)=>{
        if(!Number.isFinite(v))return;
        if(bar)body+=`<rect x="${x(j)-bw/2+i*bw/series.length}" y="${Math.min(y(v),y(0))}" width="${bw/series.length}" height="${Math.abs(y(v)-y(0))}" fill="${c}"/>`;
        else if(count<200||scatter)body+=`<circle cx="${x(j)}" cy="${y(v)}" r="${count>100?1.4:3.5}" fill="${c}"/>`;
      });
      body+='</g>';
      if(p.labels)vs.forEach((v,j)=>{if(Number.isFinite(v)&&v>=lo&&v<=hi&&j%stride===0)body+=label(x(j),y(v)-7,v,'middle',c);});
      if(series.length>1&&i<4)body+=label((i+.5)*w/Math.min(4,series.length),h-3,s.name.slice(0,17),'middle',c);
    });
    return body+'</svg>';
  }

  const fallback=o=>`<span class="placeholder">${esc(o.name)} · ${esc(o.type)}</span>`;
  function content(o){
    if(o.type==='chart')return chart(o);
    if(o.type==='image'){
      if(!o.image&&!['png','jpg','jpeg','gif','webp'].includes(o.imageType))return fallback(o);
      const {l=0,t=0,r=0,b=0}=o.crop||{};
      const width=10000/Math.max(1,100-l-r),height=10000/Math.max(1,100-t-b);
      const src=o.image||`/api/image/${deck.id}/${current}/${o.id}`;
      return `<img alt="" draggable="false" src="${esc(src)}" style="width:${width}%;height:${height}%;left:${-l*width/100}%;top:${-t*height/100}%">`;
    }
    if(o.type==='table'||o.type==='frame')return fallback(o);
    if(o.type==='line')return `<svg width="100%" height="100%"><line x1="0" y1="0" x2="100%" y2="100%" stroke="${safe(o.line,'#50695f')}" stroke-width="2"/></svg>`;
    return '';
  }
  function position(el,o){
    Object.assign(el.style,{left:o.left/deck.width*100+'%',top:o.top/deck.height*100+'%',
      width:Math.max(1,o.w*o.sx)/deck.width*100+'%',height:Math.max(1,o.h*o.sy)/deck.height*100+'%',
      transform:`rotate(${Number(o.rotation)||0}deg)`});
  }
  function render(host,state,ids,footer,background){
    host.replaceChildren();host.style.backgroundColor=safe(background,'white');
    const scaling=host.clientWidth/deck.width;
    for(const o of state.items){
      if(!o.visible)continue;
      const el=document.createElement('button');
      el.dataset.obj=o.id;el.type='button';el.className='object '+o.type;
      el.setAttribute('aria-label',o.name);el.setAttribute('aria-pressed',ids.includes(o.id));
      el.title=o.name;position(el,o);
      el.style.background=safe(o.fill);
      if(o.line&&o.type!=='line')el.style.border='1px solid '+safe(o.line);
      if(o.geometry==='ellipse')el.style.borderRadius='50%';
      if(o.geometry==='roundRect')el.style.borderRadius='8px';
      if(o.text){
        const label=document.createElement('span');
        label.textContent=o.text;
        Object.assign(label.style,{fontFamily:o.font+', Arial, sans-serif',fontWeight:o.bold?'bold':'400',fontSize:Math.max(1,(o.size||18)*scaling*o.sy)+'px',textAlign:({l:'left',r:'right',ctr:'center'})[o.align]||'left',color:safe(o.ink,'#14181c')});
        el.append(label);
      }else el.innerHTML=content(o);
      if(ids.length===1&&ids[0]===o.id){
        const handle=document.createElement('i');handle.className='resize';el.append(handle);
      }
      host.append(el);
    }
    if(footer)host.insertAdjacentHTML('beforeend',footer);
  }
  return {model,render,position,bounds,decimal};
})();
