'use strict';
const Studio=(()=>{
  let sheet=null,work={},cache=new Map(),request=0,step=-1,state=null,ids=[],active=false;
  let graphic='',problem='',warned=false,presets=[],pickImage=0,previewURL='',scrollNext=false;
  const round=CanvasView.decimal;
  const workspace=()=>({version:1,fingerprint:deck.fingerprint,slides:work});
  const hasChanges=()=>Object.values(work).some(s=>Object.keys(s).length);
  const patches=()=>work[current]||{};
  const selectedObjects=()=>ids.map(id=>state?.byId.get(id)).filter(Boolean);
  const lookup=name=>document.querySelector('#inspector '+name);
  const button=(act,label,attrs='')=>`<button type="button" data-act="${act}" ${attrs}>${label}</button>`;
  const block=(label,html)=>`<section class="prop"><h3>${label}</h3>${html}</section>`;
  const pick=(n,a)=>n===a?' selected':'';
  const field=(key,label,val,type='text',extra='')=>`<label>${label}<input data-prop="${key}" type="${type}" value="${esc(val??'')}" ${extra}></label>`;
  const numeric=(key,label,value,extra='')=>field(key,label,value==null?'':round(value),'number','step="any" '+extra);
  const check=(key,label,on)=>`<label class="studio-check"><input type="checkbox" data-prop="${key}" ${on?'checked':''}>${label}</label>`;
  const stepName=i=>i<0?'All layers':i===0?'Start':'Click '+i;
  function storageWarning(){
    if(!warned){toast('Local storage is full. Use Save project to keep your edits.',true);warned=true;}
  }
  function restore(snapshot){
    work=snapshot?.fingerprint===deck.fingerprint?snapshot.slides||{}:{};
    if(active)refresh();
  }
  function open(snapshot,demo){
    cache.clear();sheet=null;state=null;warned=false;active=false;graphic='';problem='';
    ids=[];step=-1;restore(snapshot);
    try{presets=JSON.parse(localStorage.getItem('studio:layouts')||'[]');if(!Array.isArray(presets))presets=[];}catch{presets=[];}
    $('modeBar').hidden=false;$('findSlide').value='';
    $('studioCount').textContent=deck.slides.length;
    mode(true,demo);
  }
  function mode(edit,demo=false){
    active=edit;
    document.body.classList.toggle('editing',active);
    $('studio').hidden=!edit;$('editor').hidden=edit;
    $('editMode').setAttribute('aria-pressed',edit);$('footerMode').setAttribute('aria-pressed',!edit);
    window.scrollTo(0,0);
    if(edit)go(current,demo?1:sheet?.number===current?step:-1,demo);
    else{request++;updateAll();}
  }
  async function go(n,target=-1,demo=false){
    n=Math.max(1,Math.min(n,deck.slides.length));
    const token=++request;
    if(current!==n||sheet?.number!==n){ids=[];graphic='';problem='';sheet=null;state=null;}
    step=target;setCurrent(n);scrollNext=true;
    if(!sheet){
      $('artboard').replaceChildren();$('inspector').innerHTML='<p class="hint">Reading objects…</p>';
      $('stepper').replaceChildren();$('objectStatus').textContent='Reading slide '+n+'…';
      film();
    }
    try{
      const result=cache.get(n)||await (await post('/api/slide',{id:deck.id,current:n})).json();
      if(token!==request||!active)return;
      sheet=result;cache.set(n,sheet);
      if(demo)ids=[12];
      if(step===-1&&target===-1&&sheet.steps.length>1&&!demo&&ids.length===0)step=0;
      refresh();
    }catch(e){if(token===request){$('objectStatus').textContent='Could not read slide';$('inspector').textContent=e.message;toast(e.message,true);}}
  }
  function film(){
    if(!deck||!active)return;
    const q=$('findSlide').value.trim().toLowerCase();
    const rail=$('filmstrip'),scroll=rail.scrollTop;
    let markup='';
    for(const s of deck.slides){
      if(q&&!(String(s.number)===q||s.title.toLowerCase().includes(q)))continue;
      const on=s.number===current;
      const thumb=deck.renderStatus==='ready'?`<img loading="lazy" alt="" src="/api/deck/${deck.id}/thumb/${s.number}">`:`<span class="miniText">${esc(s.title)}</span>`;
      markup+=`<button data-page="${s.number}" aria-label="Slide ${s.number} · ${esc(s.title)}" title="${esc(s.title)}" aria-pressed="${on}"><span>${s.number}${Object.keys(work[s.number]||{}).length?' •':''}</span><span class="film-thumb">${thumb}</span></button>`;
      if(on&&state&&state.steps.length>1){
        markup+='<div class="branch">';
        state.steps.forEach((group,i)=>{
          const names=group.map(e=>(e.action==='hide'?'− ':'')+(state.byId.get(e.id)?.name||'Effect'));
          markup+=`<button data-step="${i}" aria-pressed="${step===i}" title="${esc(names.join(', '))}">${stepName(i)}<small>${esc(names.join(' · ')||'Opening view')}</small></button>`;
        });markup+='</div>';
      }
    }
    rail.innerHTML=markup||'<p class="hint">No matching slides</p>';
    rail.scrollTop=scroll;
    if(scrollNext){
      rail.querySelector(`[data-step="${step}"],[data-page="${current}"]`)?.scrollIntoView({block:'nearest'});
      scrollNext=false;
    }
  }
  function draw(){
    if(!active||!state)return;
    const w=$('artboard').parentElement;
    $('artboard').style.width=Math.min(w.clientWidth-28,Math.max(215,w.clientHeight-28)*deck.width/deck.height)+'px';
    CanvasView.render($('artboard'),state,ids,$('writeFooters').checked?graphic:'',sheet.background);
  }
  function footer(svg,err=''){
    graphic=svg;problem=err;draw();warnings();
  }
  function warnings(){
    const w=[$('writeFooters').checked&&problem?problem+' Adjust Section footers.':'',...(sheet?.warnings||[])].filter(Boolean);
    $('studioAlert').textContent=w.join(' ');$('studioAlert').hidden=!w.length;
  }
  function refresh(keepFields=false){
    if(!active||!sheet||sheet.number!==current)return;
    state=CanvasView.model(sheet,patches(),step);step=state.step;
    ids=ids.filter(id=>state.byId.has(id));
    const bar=$('stepper');
    bar.innerHTML=`<button data-nav="-1" aria-label="Previous slide" ${current===1?'disabled':''}>←</button>
      <strong>Slide ${current}</strong><button data-nav="1" aria-label="Next slide" ${current===deck.slides.length?'disabled':''}>→</button>
      <div class="stepStrip"><button data-step="-1" aria-pressed="${step<0}">All layers</button>${state.steps.length>1?state.steps.map((_,i)=>`<button data-step="${i}" aria-pressed="${step===i}">${stepName(i)}</button>`).join(''):''}</div>`;
    bar.querySelector('[aria-pressed=true]')?.scrollIntoView({inline:'nearest',block:'nearest'});
    $('objectStatus').textContent=`${ids.length?ids.length+' selected':state.items.filter(o=>o.visible).length+' visible'} · ${state.steps.length-1} ${state.steps.length===2?'click':'clicks'}`;
    film();if(!keepFields)inspect();warnings();draw();
  }
  let fieldEdit=false;
  function change(items){
    const next={...patches()};
    for(const [key,delta] of Object.entries(items)){
      if(delta===null)delete next[key];
      else next[key]={...next[key],...delta};
    }
    const check=CanvasView.model(sheet,next,step);
    if(check.steps.some((e,i)=>i>=sheet.steps.length&&!e.length)){
      toast('Remove the last added click first, or move its objects to an earlier click.',true);return false;
    }
    checkpoint();
    work={...work,[current]:next};
    if(!Object.keys(next).length)delete work[current];
    remember();refresh(fieldEdit);
    $('export').disabled=(!$('writeFooters').checked?false:!!problem)||!canExport();
    return true;
  }
  function changeSelected(fn){
    change(Object.fromEntries(selectedObjects().map((o,i)=>[o.id,fn(o,i)])));
  }
  function setStep(i){
    step=i;
    const model=CanvasView.model(sheet,patches(),i);
    ids=ids.filter(id=>model.byId.get(id)?.visible);
    refresh();
    $('filmstrip').querySelector('[data-step][aria-pressed=true]')?.scrollIntoView({block:'nearest'});
  }
  function choose(id,extend){
    if(!extend)ids=[id];
    else ids=ids.includes(id)?ids.filter(v=>v!==id):[...ids,id];
    refresh();
  }
  function nextId(){
    return Math.max(sheet.nextId,...state.items.map(o=>o.id+1));
  }
  function add(p){
    const id=nextId();
    const a={name:'New '+p.add,x:deck.width*.28,y:deck.height*.36,w:deck.width*.44,h:deck.height*.28,...p};
    if(step>0&&sheet.canExtend)a.start=step;
    ids=[id];change({[id]:a});
    if(a.add==='text'){lookup('[data-prop=text]')?.select();}
  }
  function inspect(){
    const sidebar=$('inspector'),scroll=sidebar.scrollTop;
    const objs=selectedObjects(),o=objs[0],many=objs.length>1;
    const allCharts=objs.length&&objs.every(v=>v.plot?.supported);
    const layers=state.items.slice().reverse().map(obj=>`<button class="layer" data-layer="${obj.id}" aria-pressed="${ids.includes(obj.id)}" title="${esc(obj.name)}">
      <span>${obj.parent?'↳ ':''}${esc(obj.text?.trim().split('\n')[0]||obj.name)}</span><small>${obj.hidden?'hidden':!obj.visible?'off step':esc(obj.type)}</small></button>`).join('');
    let html=`<div class="inspector-top"><strong>${many?objs.length+' objects':o?esc(o.name):'Slide '+current}</strong>${o?button('clear','×','aria-label="Clear selection"'):''}</div>`;
    if(!o){
      html+=block('Arrange figures',`<p>Choose an object on the slide or in Layers. Shift-click to select several.</p>${button('figures','Select visible figures') }`);
    }else{
      const animated=sheet.steps.flat().filter(e=>e.id===o.id);
      if(!many){
        const count=state.steps.reduce((n,_,i)=>n+Number(visibleOn(o.id,i)),0);
        html+=`<div class="scope">${esc(o.type)} · ${count} of ${state.steps.length} views${!o.visible?' · off canvas':''}</div>`;
        if(o.text!=null&&!o.readOnlyText){
          html+=block('Text',`<textarea data-prop="text" rows="3" aria-label="Text content">${esc(o.text)}</textarea>
            <div class="duo">${field('font','Typeface',o.font||'Arial')}${numeric('size','Size · pt',o.size||18,'min="1" max="400"')}</div>
            <div class="trio">${check('bold','Bold',o.bold)}${field('ink','Color',o.ink||'#14181c','color')}<label>Align<select data-prop="align">${[['l','Left'],['ctr','Center'],['r','Right']].map(([v,s])=>`<option value="${v}"${pick(o.align,v)}>${s}</option>`).join('')}</select></label></div>`);
        }
        if(o.type==='image'){
          html+=block('Image crop · %',`<div class="duo">${[...['Left','Right','Top','Bottom']].map(k=>{const id=k[0].toLowerCase();return numeric('crop.'+id,k,o.crop?.[id]||0,'max="99"')}).join('')}</div>
            <div class="miniActions">${button('replace','Replace image')}${button('uncrop','Clear crop')}${button('credit','Add credit')}</div>`);
        }
        if(o.type==='shape'||o.type==='line')html+=block('Appearance',`<div class="duo">${o.type==='shape'?field('fill','Fill',o.fill||'#98bfad','color'):''}${field('line','Outline',o.line||'#286452','color')}</div>`);
      }
      if(allCharts){
        const p=o.plot;
        html+=block(many?'Shared chart axes':'Chart',`<div class="duo">${numeric('chart.min','Y minimum',p.min,'placeholder="Auto"')}${numeric('chart.max','Y maximum',p.max,'placeholder="Auto"')}</div>
          <div class="duo">${numeric('chart.fontSize','Axis font · pt',p.fontSize,'min="5" max="100" placeholder="Default"')}${check('chart.labels','Values',p.labels)}</div>
          ${many?button('scale','Match Y range'):`<div class="series">${p.series.map((s,i)=>field('color.'+i,esc(s.name),s.color,'color')).join('')}</div>
          ${p.editable?button('values','Edit data…'):'<p>Linked or irregular data. Edit values in the source.</p>'}`}`);
      }
      if(!many&&(o.type==='image'||o.type==='chart')){
        html+=`<details class="prop"><summary>Source notes</summary><textarea data-prop="source" rows="4" placeholder="File reference or plotting code">${esc(o.source||'')}</textarea><p>Saved in project JSON only. Code stays as text.</p></details>`;
      }
      if(many){
        html+=block('Arrange together',`<div class="miniActions">${button('match','Match frames')}${button('left','Align left')}${button('top','Align top')}${button('height','Same height')}${button('pair','Side by side')}${button('distribute','Even gaps')}</div>
          <p>The first selection sets the reference. Resizing an image frame can change its proportions.</p>`);
        if(objs.every(v=>v.text!=null&&!v.readOnlyText))html+=block('Typography',`<div class="duo">${field('font','Typeface',o.font||'Arial')}${numeric('size','Size · pt',o.size||18,'min="1" max="400"')}</div>${button('matchText','Match first text style')}`);
      }else{
        html+=block('Position & size · pt',`<div class="duo">${['x','y','w','h'].map((k,i)=>numeric(k,['Left','Top','Width','Height'][i],o[k],i>1?'min="0"':'')).join('')}</div>${o.parent?'<p>Coordinates inside this group.</p>':''}${o.estimated?'<p>Estimated placeholder position.</p>':''}`);
        if(animated.length)html+=block('PowerPoint animation',`<p>${sheet.steps.map((a,i)=>a.filter(e=>e.id===o.id).map(e=>stepName(i)+' · '+e.action).join(', ')).filter(Boolean).join(' / ')}. Edits follow the original object across clicks.</p>`);
        else if(sheet.canExtend){
          const options=(start,chosen)=>Array.from({length:state.steps.length},(_,j)=>j+1).filter(i=>i>start).map(i=>`<option value="${i}"${pick(chosen,i)}>${i===state.steps.length?'New click '+i:'Click '+i}</option>`).join('');
          html+=block('Build timing',`<div class="duo"><label>Show from<select data-prop="start"><option value="0">Start</option>${options(0,o.start)}</select></label>
            <label>Hide on<select data-prop="end"><option value="0">Never</option>${options(o.start||0,o.end)}</select></label></div>`);
        }
      }
      html+=block('My layouts',`<div class="miniActions">${button('saveLayout','Save selection…')}${button('layouts','Apply layout…')}</div>`);
      html+=`<div class="prop miniActions">${button('hide',objs.every(v=>v.hidden)?'Show object':'Hide object')}${objs.some(v=>patches()[v.id])?button('revert',objs.every(v=>v.add)?'Remove':'Revert selection'):''}${button('figures','Select figures')}</div>`;
    }
    html+=block('Layers · '+state.items.length,`<div class="layerList">${layers}</div>`);
    const old=sidebar.dataset.key;
    sidebar.dataset.key=current+'-'+ids.join('-');
    const wasOpen=sidebar.querySelector('details')?.open;
    sidebar.innerHTML=html;
    if(wasOpen&&old===sidebar.dataset.key&&sidebar.querySelector('details'))sidebar.querySelector('details').open=true;
    sidebar.scrollTop=old===sidebar.dataset.key?scroll:0;
  }
  function visibleOn(id,i){
    let visible=true,seen=false;
    for(let k=0;k<state.steps.length;k++)for(const e of state.steps[k]){
      if(e.id!==id||!['show','hide'].includes(e.action))continue;
      if(!seen)visible=e.action==='hide';
      if(k<=i)visible=e.action==='show';
      seen=true;
    }
    return visible&&!state.byId.get(id).hidden;
  }

  function editField(el){
    const key=el.dataset.prop;if(!key||!ids.length)return;
    const v=el.type==='checkbox'?el.checked:el.type==='number'?(el.value===''?null:el.valueAsNumber):el.value;
    if(!el.checkValidity()||v===null&&!['chart.min','chart.max'].includes(key)){toast('Choose a value in range.',true);inspect();return;}
    const o=selectedObjects()[0];
    if(key==='start'||key==='end'){
      const timing={start:o.start||0,end:o.end||0,[key]:Number(v)};
      if(timing.end&&timing.end<=timing.start)timing.end=0;
      if(change({[o.id]:timing}))setStep(timing.start);
      else inspect();
    }else if(key.startsWith('crop.')){
      const crop={...o.crop,[key[5]]:v};
      if((crop.l||0)+(crop.r||0)>=100||(crop.t||0)+(crop.b||0)>=100){toast('Keep part of the image visible.',true);inspect();return;}
      change({[o.id]:{crop}});
    }else if(key.startsWith('chart.')){
      const prop=key.slice(6);
      if(v!==null&&selectedObjects().some(obj=>(prop==='min'&&obj.plot.max!=null&&v>=obj.plot.max)||(prop==='max'&&obj.plot.min!=null&&v<=obj.plot.min))){
        toast('The Y maximum must exceed the minimum.',true);inspect();return;
      }
      changeSelected(obj=>({chart:{...obj.chart,[prop]:v}}));
    }else if(key.startsWith('color.')){
      change({[o.id]:{chart:{...o.chart,colors:{...o.chart?.colors,[key.slice(6)]:v}}}});
    }else{
      changeSelected(obj=>obj.estimated&&'xywh'.includes(key)?{x:obj.x,y:obj.y,w:obj.w,h:obj.h,[key]:v}:{[key]:v});
    }
  }

  function dialog(title,content,submit,label='Apply'){
    const modal=$('studioDialog');$('modalTitle').textContent=title;
    $('modalContents').innerHTML=`<form id="studioForm">${content}<div id="dialogError" role="alert"></div>${submit?`<button type="submit" class="button primary small">${label}</button>`:''}</form>`;
    $('studioForm').onsubmit=e=>{
      e.preventDefault();
      try{if(submit&&submit()!==false)modal.close();}catch(error){$('dialogError').textContent=error.message;}
    };
    if(!modal.open)modal.showModal();
  }
  function dataDialog(o){
    const p=o?.plot;
    const table=p?[['Category',...p.series.map(s=>s.name)],...p.categories.map((c,i)=>[c,...p.series.map(s=>s.values[i])])]:
      [['Time','Series A','Series B'],['0 h',5,8],['1 h',24,12],['2 h',38,29],['3 h',33,42]];
    const value=table.map(row=>row.join('\t')).join('\n');
    dialog(o?'Edit chart data':'Insert chart',`${o?'':'<label>Chart type<select id="plotKind"><option value="line">Line</option><option value="bar">Column</option></select></label>'}
      <p>${o?'Edit numeric cells only. Keep the labels, row count and headers. Direct embedded columns update in Excel too.':'Paste a table from Excel with a header row, a category column and numeric values. Use tabs or commas.'}</p>
      <textarea class="tableEdit" id="dataInput" rows="10" spellcheck="false" aria-label="Chart table">${esc(value)}</textarea>`,()=>{
      const raw=$('dataInput').value.trim(),sep=raw.includes('\t')?'\t':',';
      const rows=raw.split(/\r?\n/).map(line=>line.split(sep).map(s=>s.trim()));
      const cols=rows[0].length;
      if(rows.length<(o?2:3)||rows.length>2001||cols<2||cols>21||rows.some(row=>row.length!==cols))throw Error('Use 2–2,000 rows and up to 20 data series of equal length.');
      rows.forEach((row,i)=>row.forEach((cell,j)=>{
        if(o&&(!i||!j)&&String(table[i]?.[j])!==cell)throw Error('Keep existing column headers and category labels.');
        if(!i||!j){if(cell.length>250)throw Error('Please shorten a label.');return;}
        if(!cell||!Number.isFinite(Number(cell)))throw Error(`Check row ${i+1}, column ${j+1}. Enter a number.`);
        row[j]=Number(cell);
      }));
      if(o){
        if(rows.length!==table.length||cols!==table[0].length)throw Error('Keep the same number of rows and columns.');
        const values=p.series.map((_,j)=>rows.slice(1).map(row=>row[j+1]));
        change({[o.id]:{chart:{...o.chart,values}}});
      }else add({add:'chart',name:rows[0][1]||'New chart',table:rows,kind:$('plotKind').value,h:deck.height*.44,y:deck.height*.24});
    },o?'Update chart':'Insert chart');
  }
  function updateLayouts(arr){
    localStorage.setItem('studio:layouts',JSON.stringify(arr));presets=arr;
  }
  function layouts(save){
    const objects=selectedObjects();
    if(objects.some(obj=>obj.parent))return toast('Select top-level objects to reuse a layout.',true);
    if(save){
      dialog('Save layout',`<label>Layout name<input required id="layoutName" maxlength="60" placeholder="Side-by-side results"></label>
        <p>Stores the relative positions and sizes of ${objects.length} selected objects in selection order on this Mac.</p>
        <label class="studio-check"><input id="keepStyle" type="checkbox" checked>Include text and chart styles</label>`,()=>{
        const name=$('layoutName').value.trim();
        if(!name||presets.some(p=>p.name===name))throw Error('Choose a unique name.');
        const slots=objects.map(o=>{
          const slot={x:o.x/deck.width,y:o.y/deck.height,w:o.w/deck.width,h:o.h/deck.height};
          if($('keepStyle').checked){
            if(o.text!=null)slot.text={font:o.font,size:o.size,bold:o.bold,ink:o.ink,align:o.align};
            if(o.plot?.supported)slot.chart={fontSize:o.plot.fontSize,labels:o.plot.labels,colors:o.plot.series.map(s=>s.color)};
          }
          return slot;
        });
        updateLayouts([...presets,{name,slots}]);toast('Layout saved on this Mac.');
      },'Save layout');
    }else{
      const options=presets.map((p,i)=>`<option value="${i}" ${objects.length!==p.slots.length?'disabled':''}>${esc(p.name)} · ${p.slots.length} objects</option>`);
      if(!options.length)return toast('Save a selection as a layout first.');
      dialog('My layouts',`<label>Layout<select id="layoutChoice">${options.join('')}</select></label><label class="studio-check"><input type="checkbox" id="keepXY" ${objects.length===1?'checked':''}>Keep current positions</label><p>Select the same number of objects in the order you saved them.</p>${button('forget','Delete selected layout')}`,()=>{
        const p=presets[$('layoutChoice').value];if(!p||p.slots.length!==objects.length)throw Error('Choose a compatible layout.');
        changeSelected((obj,i)=>{
          const slot=p.slots[i],a={x:slot.x*deck.width,y:slot.y*deck.height,w:slot.w*deck.width,h:slot.h*deck.height};
          if($('keepXY').checked){delete a.x;delete a.y;}
          if(slot.text&&obj.text!=null&&!obj.readOnlyText)Object.assign(a,slot.text);
          if(slot.chart&&obj.plot?.supported){
            a.chart={...obj.chart,labels:slot.chart.labels,colors:Object.fromEntries(slot.chart.colors.slice(0,obj.plot.series.length).map((c,i)=>[i,c]))};
            if(slot.chart.fontSize)a.chart.fontSize=slot.chart.fontSize;
          }
          return a;
        });
      });
      $('modalContents').querySelector('[data-act=forget]').onclick=e=>{
        const i=$('layoutChoice').selectedIndex;if(i<0)return;
        if(e.target.dataset.confirm!==String(i)){e.target.textContent='Confirm deletion';e.target.dataset.confirm=i;return;}
        updateLayouts(presets.filter((_,index)=>index!==i));$('studioDialog').close();toast('Layout removed.');
      };
    }
  }

  async function proof(){
    const page=current,view=step,seq=++request;
    dialog(`Slide ${page} · ${stepName(view)}`,'<p class="proofLoading">Rendering the edited slide locally…</p>');
    try{
      const r=await post('/api/proof',{id:deck.id,config:project(),current:page,step:view<0?null:view});
      const blob=await r.blob();
      if(seq!==request||!$('studioDialog').open)return;
      previewURL=URL.createObjectURL(blob);
      $('modalContents').innerHTML=`<img class="proof" alt="Rendered PowerPoint slide ${page}" src="${previewURL}"><p>Rendered with LibreOffice. PowerPoint fonts and effects may differ.</p>`;
    }catch(e){if(seq===request)$('modalContents').textContent=e.message;}
  }
  function action(act){
    if(!sheet)return;
    const objects=selectedObjects(),o=objects[0];
    const text={add:'text',name:'Annotation',text:'Your text',font:'Arial',ink:'#14181C',size:20,h:39,align:'l'};
    switch(act){
      case 'clear':ids=[];refresh();break;
      case 'text':add(text);break;
      case 'rect':case 'ellipse':add({add:act,fill:'#B8D9CC',line:'#286452',w:100,h:100});break;
      case 'plot':dataDialog();break;
      case 'values':dataDialog(o);break;
      case 'picture':case 'replace':pickImage=act==='picture'?0:o.id;$('pictureFile').click();break;
      case 'credit':add({...text,name:'Figure credit',text:'Source',size:13,x:o.left,y:Math.min(deck.height-26,o.top+o.h*o.sy+4),w:o.w*o.sx,h:22});break;
      case 'uncrop':change({[o.id]:{crop:{l:0,r:0,t:0,b:0}}});break;
      case 'proof':proof();break;
      case 'figures':ids=state.items.filter(a=>a.visible&&!a.parent&&['image','chart','group'].includes(a.type)&&a.w>deck.width*.06&&a.h>deck.height*.06).map(a=>a.id);
        if(!ids.length)toast('No visible figures. Use Shift-click to select individual shapes.');refresh();break;
      case 'hide':changeSelected(()=>({hidden:!objects.every(v=>v.hidden)}));break;
      case 'revert':changeSelected(()=>null);break;
      case 'saveLayout':case 'layouts':layouts(act==='saveLayout');break;
      case 'scale':{
        const ranges=objects.map(obj=>CanvasView.bounds(obj.plot));
        const min=Math.min(...ranges.map(r=>r[0])),max=Math.max(...ranges.map(r=>r[1]));
        changeSelected(obj=>({chart:{...obj.chart,min,max}}));break;
      }
      case 'matchText':changeSelected(()=>({font:o.font||'Arial',size:o.size||18,bold:!!o.bold,ink:o.ink||'#14181c',align:o.align||'l'}));break;
      default:{
        if(objects.some(obj=>obj.parent!==o.parent))return toast('Choose objects at the same group level.',true);
        const sorted=objects.slice().sort((a,b)=>a.x-b.x);
        const last=sorted[sorted.length-1],total=objects.reduce((sum,v)=>sum+v.w,0);
        const gap=(last.x+last.w-sorted[0].x-total)/(objects.length-1);
        if(act==='pair'&&o.parent)return toast('Use top-level objects for the side-by-side layout.');
        const width=(deck.width*.9-18*(objects.length-1))/objects.length;
        if(act==='pair'&&width<=0)return toast('Select fewer objects.');
        changeSelected((obj,i)=>{
          if(act==='match')return {y:o.y,w:o.w,h:o.h};
          if(act==='left')return {x:o.x};
          if(act==='top')return {y:o.y};
          if(act==='height')return {h:o.h,w:obj.w*o.h/Math.max(obj.h,.01)};
          if(act==='pair')return {x:deck.width*.05+i*(width+18),w:width,h:obj.type==='image'?width*obj.h/Math.max(1,obj.w):o.h,y:o.y};
          if(act==='distribute')return {x:sorted[0].x+sorted.slice(0,sorted.indexOf(obj)).reduce((sum,v)=>sum+v.w+gap,0)};
          return {};
        });
      }
    }
  }
  $('pictureFile').onchange=async()=>{
    const input=$('pictureFile'),file=input.files[0];input.value='';
    if(!file)return;
    if(!['image/png','image/jpeg'].includes(file.type)||file.size>24*1024**2)return toast('Choose a PNG or JPEG under 24 MB.',true);
    const sheetBefore=sheet;
    try{
      const uri=await new Promise((ok,no)=>{const r=new FileReader();r.onload=()=>ok(r.result);r.onerror=no;r.readAsDataURL(file);});
      const img=new Image();img.src=uri;await img.decode();
      if(sheetBefore!==sheet)return;
      if(pickImage)change({[pickImage]:{image:uri}});
      else{
        const scale=Math.min(deck.width*.55/img.width,deck.height*.58/img.height);
        const w=img.width*scale,h=img.height*scale;
        add({add:'image',name:file.name.slice(0,120),image:uri,w,h,x:(deck.width-w)/2,y:(deck.height-h)/2});
      }
    }catch{toast('This image could not be opened.',true);}
  };
  $('closeStudioDialog').onclick=()=>$('studioDialog').close();
  $('studioDialog').onclose=()=>{if(previewURL)URL.revokeObjectURL(previewURL);previewURL='';};
  $('findSlide').oninput=film;
  $('findSlide').onkeydown=e=>{if(e.key==='Enter')$('filmstrip').querySelector('[data-page]')?.click();};
  $('studio').addEventListener('click',event=>{
    const b=event.target.closest('button');if(!b)return;
    const d=b.dataset;
    if(d.page)go(Number(d.page));
    else if(d.nav)go(current+Number(d.nav));
    else if(d.step&&sheet)setStep(Number(d.step));
    else if(d.layer)choose(Number(d.layer),event.shiftKey||event.metaKey);
    else if(d.act)action(d.act);
  });
  $('inspector').onchange=e=>{
    fieldEdit=e.target.matches('textarea,input:not([type=checkbox])');
    try{editField(e.target);}finally{fieldEdit=false;}
  };
  $('writeFooters').onchange=()=>{
    const value=$('writeFooters').checked;$('writeFooters').checked=!value;checkpoint();$('writeFooters').checked=value;
    remember();queuePreview();draw();
  };
  $('editMode').onclick=()=>{if(!active)mode(true);};
  $('footerMode').onclick=()=>{if(active)mode(false);};
  $('saveEdits').onclick=()=>download(new Blob([JSON.stringify(project(),null,2)],{type:'application/json'}),deck.filename.replace(/\.pptx$/i,'')+'-project.json');
  $('readEdits').onclick=()=>$('projectFile').click();


  const board=$('artboard');
  board.addEventListener('pointerdown',e=>{
    if(e.button!==0||!state)return;
    const target=e.target.closest('[data-obj]');
    if(!target){ids=[];refresh();return;}
    const id=Number(target.dataset.obj),resize=e.target.classList.contains('resize');
    if(e.shiftKey||e.metaKey){choose(id,true);return;}
    e.preventDefault();
    if(!ids.includes(id))choose(id,false);
    const original=selectedObjects().filter(o=>o.visible&&!ids.includes(o.parent));
    const unit=deck.width/board.clientWidth;
    const startX=e.clientX,startY=e.clientY;
    let moves={},moved=false;
    board.setPointerCapture(e.pointerId);
    board.onpointermove=ev=>{
      const dx=(ev.clientX-startX)*unit,dy=(ev.clientY-startY)*unit;
      if(Math.abs(dx)+Math.abs(dy)<2&&!moved)return;
      moved=true;
      for(const o of original){
        const patch=resize?{w:Math.max(2,o.w+dx/o.sx),h:Math.max(2,o.h+dy/o.sy)}
                          :{x:o.x+dx/o.sx,y:o.y+dy/o.sy};
        if(resize&&(ev.shiftKey||o.type==='image'&&!ev.altKey))patch.h=patch.w*o.h/Math.max(o.w,1);
        if(o.estimated)moves[o.id]={x:o.x,y:o.y,w:o.w,h:o.h,...patch};
        else moves[o.id]=patch;
        const el=board.querySelector(`[data-obj="${o.id}"]`);
        if(el)CanvasView.position(el,{...o,...patch,left:o.left+(resize?0:dx),top:o.top+(resize?0:dy)});
      }
    };
    board.onpointerup=board.onpointercancel=ev=>{
      board.onpointermove=board.onpointerup=board.onpointercancel=null;
      if(moved&&ev.type==='pointerup')change(moves);else draw();
    };
  });
  board.onclick=e=>{
    if(e.detail===0&&e.target.closest('[data-obj]'))choose(Number(e.target.closest('[data-obj]').dataset.obj),e.shiftKey);
  };
  document.addEventListener('keydown',e=>{
    if(!active||!state||$('studioDialog').open||/INPUT|TEXTAREA|SELECT/.test(e.target.tagName))return;
    if(e.key==='Escape'){ids=[];refresh();return;}
    const dir={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]}[e.key];
    if(!dir)return;
    e.preventDefault();
    if(ids.length&&!e.metaKey){
      const by=e.shiftKey?10:1;
      changeSelected(o=>({x:o.x+dir[0]*by,y:o.y+dir[1]*by,...(o.estimated?{w:o.w,h:o.h}:{})}));
    }else if(dir[0]&&state.steps.length>1)setStep(Math.max(-1,Math.min(step+dir[0],state.steps.length-1)));
    else go(current+(dir[0]||dir[1]));
  });
  new ResizeObserver(draw).observe(board.parentElement);
  return {open,restore,film,footer,workspace,hasChanges,storageWarning};
})();
