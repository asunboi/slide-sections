'use strict';
const $ = id => document.getElementById(id);
const esc = value => String(value).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const clone = value => JSON.parse(JSON.stringify(value));
const styleKeys = ['font','fontSize','dotSize','dotGap','labelDotGap','sectionGap','height','bottom','margin','active','inactive','background','solid','rule','logo','slideNumbers','lockFooter'];
const numberKeys = new Set(['fontSize','dotSize','dotGap','labelDotGap','sectionGap','height','bottom','margin']);
let deck = null, sections = [], resetAt = [], style = {}, selected = new Set(), current = 1, anchor = null, editing = null;
let history = [], previewSVG = '', previewTimer, previewVersion = 0, renderTimer, toastTimer, busy = false;

function toast(message, error = false) {
  clearTimeout(toastTimer); $('toast').textContent = message; $('toast').classList.toggle('error', error);
  $('toast').hidden = false; toastTimer = setTimeout(() => $('toast').hidden = true, error ? 7500 : 4000);
}
function setBusy(value, message) {
  busy = value; $('busy').hidden = !value; if (message) $('busyText').textContent = message;
}
async function post(path, body, raw = false, extraHeaders = {}) {
  const response = await fetch(path, {method:'POST',headers:{'X-Slide-Sections':'1','Content-Type':raw ? 'application/octet-stream' : 'application/json',...extraHeaders},body:raw ? body : JSON.stringify(body)});
  if (!response.ok) { const problem = await response.json().catch(() => ({})); throw new Error(problem.error || 'Could not complete this step. Please try again.'); }
  return response;
}
function config() { return {version:3, sections:clone(sections), resetAt:[...resetAt], style:clone(style)}; }
function project() { return {...config(),footers:$('writeFooters').checked,workspace:Studio.workspace(),filename:deck.filename,slideCount:deck.slides.length}; }
function remember() {
  if (!deck) return;
  try { localStorage.setItem('slide-sections:' + deck.fingerprint, JSON.stringify(project())); } catch (_) { Studio.storageWarning(); }
}
let redoStack=[];
function checkpoint(){history.push(project());if(history.length>40)history.shift();redoStack=[];undoButtons();}
function undoButtons(){$('undo').disabled=$('editUndo').disabled=!history.length;$('editRedo').disabled=!redoStack.length;}
function travel(from,to){
  if(!from.length)return;
  to.push(project());const prior=from.pop();
  sections=prior.sections;resetAt=prior.resetAt||[];style=prior.style;$('writeFooters').checked=prior.footers!==false;
  Studio.restore(prior.workspace);resetForm();syncStyleInputs();updateAll();undoButtons();
}
function canExport(){return !$('writeFooters').checked || sections.length || style.logo || style.slideNumbers || Studio.hasChanges();}
function sortedSections() { sections.sort((a,b) => a.slides[0] - b.slides[0]); }
function assignment(number) { return sections.find(s => s.slides.includes(number)); }
function projectLabel(slide) {
  const project=SectionModel.projectRange(resetAt,slide,deck.slides.length);
  const native=deck.nativeSections.find(section=>Math.min(...section.slides)===project.start);
  return `Project ${project.index+1}${native ? ' · '+native.name : ''}`;
}
function renderProjects() {
  $('resetSlide').max=deck.slides.length;
  $('useNativeResets').hidden=deck.nativeSections.length<2;
  $('resetList').innerHTML=resetAt.length ? resetAt.map(start=>`<div class="reset-item"><span>New footer at slide <strong>${start}</strong></span><button class="text-button" data-remove-reset="${start}" aria-label="Remove footer reset at slide ${start}">Remove</button></div>`).join('') : '<p class="hint">Currently one footer across the deck.</p>';
}
function addReset(start) {
  if(!Number.isInteger(start)||start<2||start>deck.slides.length){toast(`Choose a reset slide between 2 and ${deck.slides.length}.`,true);return;}
  if(resetAt.includes(start)){toast(`The footer already resets at slide ${start}.`);return;}
  checkpoint();resetAt.push(start);resetAt.sort((a,b)=>a-b);resetForm();current=start;$('previewSlide').value=current;$('resetSlide').value='';updateAll();toast(`A new independent footer starts at slide ${start}.`);
}
function ranges(numbers) {
  const values = [...numbers].sort((a,b) => a-b); const result = [];
  for (let i=0;i<values.length;i++) { const start = values[i]; let end=start; while (values[i+1] === end+1) end=values[++i]; result.push(start === end ? `${start}` : `${start}–${end}`); }
  return result.join(', ');
}
function parseRange(value) {
  const answer = new Set();
  for (const part of value.replace(/[–—]/g,'-').split(',')) {
    const match = part.trim().match(/^(\d+)(?:\s*-\s*(\d+))?$/);
    if (!match) throw new Error('Use slide numbers or ranges, like 1–5, 8, 10–12.');
    const start=Number(match[1]), end=Number(match[2] || match[1]);
    if (start < 1 || end > deck.slides.length || end < start) throw new Error(`Choose slides between 1 and ${deck.slides.length}, with each range in ascending order.`);
    for (let n=start;n<=end;n++) answer.add(n);
  }
  return answer;
}
function syncStyleInputs() { for (const key of styleKeys) { if (typeof style[key] === 'boolean') $(key).checked=style[key]; else $(key).value=style[key]; } }
function resetForm() { editing=null; $('sectionName').value=''; $('formLabel').textContent='New section'; $('addSection').innerHTML='Create section <span aria-hidden="true">+</span>'; $('cancelEdit').hidden=true; }
function selectionUI() {
  $('selectedCount').textContent=selected.size ? `${selected.size} selected` : '';
  $('addSection').disabled=!selected.size || !$('sectionName').value.trim();
  let note=selected.size ? `${selected.size} ${selected.size === 1 ? 'slide' : 'slides'} · ${ranges(selected)}` : 'Select slides to add a section.';
  const moved=[...selected].filter(n => sections.some((s,i) => i!==editing && s.slides.includes(n))).length;
  if (moved) note += ` · ${moved} will move from existing sections`;
  $('selectionSummary').textContent=note;
  for (const card of $('slideGrid').querySelectorAll('.slide-select')) card.setAttribute('aria-pressed',selected.has(Number(card.dataset.slide)) ? 'true':'false');
}
function renderSections() {
  $('sectionCount').textContent=sections.length;
  let lastProject=-1;
  $('sectionList').innerHTML=sections.map((section,index) => {
    const project=SectionModel.projectRange(resetAt,section.slides[0],deck.slides.length);
    const heading=resetAt.length&&project.index!==lastProject ? `<div class="project-divider"><strong>${esc(projectLabel(section.slides[0]))}</strong><span>Slides ${project.start}–${project.end}</span></div>` : '';
    lastProject=project.index;
    const reset=section.slides[0]>1&&!resetAt.includes(section.slides[0]) ? `<button type="button" class="text-button" data-reset="${section.slides[0]}" aria-label="Reset footer at slide ${section.slides[0]}">Reset footer here</button>` : '';
    return `${heading}<div class="section-item ${index===editing?'editing':''}"><div class="section-item-top"><strong>${esc(section.name)}</strong><span class="count">${section.slides.length}</span></div><small>Slides ${esc(ranges(section.slides))}</small><div class="dots" aria-label="${section.slides.length} dots">${section.slides.map(n=>`<i${n===current?' class="filled"':''}></i>`).join('')}</div><div class="section-item-actions"><button type="button" class="text-button" data-edit="${index}" aria-label="Edit ${esc(section.name)} on slides ${esc(ranges(section.slides))}">Edit slides / name</button><button type="button" class="text-button" data-remove="${index}" aria-label="Remove ${esc(section.name)} on slides ${esc(ranges(section.slides))}">Remove</button>${reset}</div></div>`;
  }).join('');
  const included=new Set(sections.flatMap(s=>s.slides)).size;
  $('deckStat').textContent=`${deck.slides.length} slides · ${included} with navigation`;
  $('export').disabled=!canExport();
}
function slideOutline(slide) { return `<div class="outline"><strong>${esc(slide.title)}</strong><p>${esc(slide.excerpt || 'No additional slide text')}</p></div>`; }
function slidePicture(slide, full=false) {
  return deck.renderStatus==='ready' ? `<img class="slide-image" src="/api/deck/${deck.id}/thumb/${slide.number}" alt="Slide ${slide.number}: ${esc(slide.title)}" ${full?'':'loading="lazy"'}>` : slideOutline(slide);
}
function renderGrid() {
  const query=$('search').value.toLocaleLowerCase();
  const visible=deck.slides.filter(s => `${s.number} ${s.title} ${s.excerpt}`.toLocaleLowerCase().includes(query));
  $('slideGrid').innerHTML=visible.map(slide => {
    const section=assignment(slide.number);
    return `<article class="slide-card"><button class="slide-select" data-slide="${slide.number}" aria-label="Select slide ${slide.number}: ${esc(slide.title)}" aria-pressed="${selected.has(slide.number)}">${slidePicture(slide)}<span class="selection-check" aria-hidden="true">✓</span>${slide.hidden?'<span class="hidden-tag">HIDDEN</span>':''}</button><div class="slide-caption"><span class="slide-number">${String(slide.number).padStart(2,'0')}</span><span class="assignment ${section?'assigned':''}">${esc(section?.name || 'No navigation')}</span><button class="peek" data-preview="${slide.number}" aria-label="Preview slide ${slide.number}">Preview ↗</button></div></article>`;
  }).join('');
  $('noResults').hidden=visible.length>0;
}
function updateAll() { sections=SectionModel.splitSections(sections,resetAt);renderProjects();renderSections(); renderGrid(); selectionUI(); queuePreview(); remember(); }
function queuePreview() {
  clearTimeout(previewTimer); previewVersion++;
  previewTimer=setTimeout(() => refreshPreview(previewVersion),100);
}
function showSpacingPreview() {
  const group = $('footerPreview').querySelector('g[data-preview-box]');
  const preview = $('spacingPreview');
  preview.replaceChildren();
  preview.hidden = !group;
  if (!group) return;
  const svg = document.createElementNS('http://www.w3.org/2000/svg','svg');
  svg.setAttribute('viewBox',group.dataset.previewBox);
  svg.setAttribute('role','img');
  svg.setAttribute('aria-label','Current section spacing');
  svg.append(group.cloneNode(true));
  preview.style.backgroundColor = style.solid ? style.background : '#fff';
  preview.append(svg);
}
async function refreshPreview(version) {
  if (!deck) return;
  $('previous').disabled=current<=1; $('next').disabled=current>=deck.slides.length;
  $('dialogPrevious').disabled=current<=1; $('dialogNext').disabled=current>=deck.slides.length;
  const sec=assignment(current);
  const project=resetAt.length ? `${projectLabel(current)} · ` : '';
  $('previewDescription').textContent=project+(sec ? `${sec.name} · ${sec.slides.indexOf(current)+1} of ${sec.slides.length}` : 'Logo / slide number only');
  try {
    const result=await (await post('/api/preview',{id:deck.id,config:config(),current})).json();
    if (version!==previewVersion) return;
    previewSVG=result.svg; $('footerPreview').innerHTML=result.footer;
    showSpacingPreview();
    Studio.footer(previewSVG);$('appearanceError').hidden=true;
    $('fitError').hidden=true; $('export').disabled=!canExport();
    if ($('previewDialog').open) renderFullSlide();
  } catch(error) {
    if(version!==previewVersion)return;
    previewSVG=''; $('footerPreview').innerHTML='<span>Adjust the footer settings to continue.</span>';
    $('spacingPreview').hidden=true;
    $('appearanceError').textContent=error.message; $('appearanceError').hidden=false;
    $('fitError').textContent=error.message; $('fitError').hidden=false; $('export').disabled=$('writeFooters').checked;Studio.footer('',error.message);
    if ($('previewDialog').open) renderFullSlide();
  }
}
function setCurrent(number) {
  if (!deck) return; current=Math.max(1,Math.min(deck.slides.length,number));
  $('previewSlide').value=current; previewSVG=''; renderSections(); queuePreview();
  if ($('previewDialog').open) renderFullSlide();
}
function renderFullSlide() {
  const slide=deck.slides[current-1]; $('dialogTitle').textContent=`Slide ${current} · ${slide.title}`;
  $('fullSlide').innerHTML=slidePicture(slide,true) + ($('writeFooters').checked?previewSVG:'');
}
function fullPreview() { renderFullSlide(); $('previewDialog').showModal(); }
async function pollRender(id) {
  clearTimeout(renderTimer);
  if (!deck || deck.id!==id) return;
  try {
    const status=await (await fetch(`/api/deck/${id}/status`)).json();
    if(!deck || deck.id!==id)return;
    const changed=deck.renderStatus!==status.renderStatus;
    Object.assign(deck,status); $('renderStatus').textContent=status.renderMessage;
    if(changed){Studio.film();renderGrid();if($('previewDialog').open)renderFullSlide();}
    if(['queued','rendering'].includes(status.renderStatus)) renderTimer=setTimeout(()=>pollRender(id),1800);
  } catch (_) { $('renderStatus').textContent='Slide outlines are available. Reopen the deck to retry thumbnails.'; }
}
async function loadDeck(file, demo=false) {
  if(busy)return;
  if(!demo && !file)return;
  if(!demo && !file.name.toLowerCase().endsWith('.pptx'))return toast('Choose a PowerPoint .pptx file.',true);
  if(!demo && file.size>150*1024*1024)return toast('Choose a presentation smaller than 150 MB.',true);
  setBusy(true,'Opening presentation…');
  try {
    const response=demo ? await post('/api/demo',{}) : await post('/api/upload',file,true,{'X-Filename':encodeURIComponent(file.name)});
    deck=await response.json(); sections=[];resetAt=[];style=clone(deck.defaults);selected=new Set();current=1;anchor=null;editing=null;history=[];previewSVG='';
    let setup=deck.saved;
    try { const local=JSON.parse(localStorage.getItem('slide-sections:'+deck.fingerprint));if(local?.sections)setup=local; } catch (_) {}
    if(setup?.sections){sections=clone(setup.sections);resetAt=[...new Set(setup.resetAt||[])].sort((a,b)=>a-b);style=SectionModel.restoreStyle(setup,deck.defaults);}
    else if(deck.nativeSections.length){sections=clone(deck.nativeSections);toast('Imported the sections already in your PowerPoint.');}
    $('landing').hidden=true;$('editor').hidden=false;$('export').hidden=false;
    $('filename').textContent=deck.filename;
    $('filename').title=deck.filename;
    $('slideTotal').textContent=`/ ${deck.slides.length}`;$('previewSlide').max=deck.slides.length;
    $('rangeInput').value='';$('search').value='';$('resetSlide').value='';$('undo').disabled=true;
    document.documentElement.style.setProperty('--aspect',`${deck.width}/${deck.height}`);
    resetForm();syncStyleInputs();
    $('templateHint').textContent=`${deck.templateDetected ? 'Matched to this deck’s footer line' : 'Based on your Scripps template'} · ${deck.defaults.height.toFixed(1)} pt high. Navigation leaves room for the logo and slide number.`;
    if(demo){
      current=3;
      if(!sections.length)sections=[{name:'Motivation',slides:[1,2,3,4,5]}];
    }
    $('previewSlide').value=current;redoStack=[];undoButtons();$('writeFooters').checked=setup?.footers!==false;Studio.open(setup?.workspace,demo);updateAll();pollRender(deck.id);window.scrollTo({top:0,behavior:'instant'});
    if(deck.saved)toast('Restored the section setup from this presentation.');
  }catch(error){toast(error.message,true);}finally{setBusy(false);$('file').value='';}
}
function download(blob,name) {
  const url=URL.createObjectURL(blob),link=document.createElement('a');link.href=url;link.download=name;document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),60000);
}
$('open').onclick=$('choose').onclick=()=>$('file').click();
$('file').onchange=()=>loadDeck($('file').files[0]);
$('demo').onclick=()=>loadDeck(null,true);
for(const type of ['dragenter','dragover'])$('dropzone').addEventListener(type,event=>{event.preventDefault();$('dropzone').classList.add('dragover');});
for(const type of ['dragleave','drop'])$('dropzone').addEventListener(type,event=>{event.preventDefault();$('dropzone').classList.remove('dragover');});
$('dropzone').addEventListener('drop',event=>loadDeck(event.dataTransfer.files[0]));
// Prevent accidental navigation if a deck is dropped outside the upload target.
document.addEventListener('dragover',event=>event.preventDefault());
document.addEventListener('drop',event=>{event.preventDefault();if(!$('dropzone').contains(event.target))loadDeck(event.dataTransfer.files[0]);});
$('sectionName').oninput=selectionUI;
$('sectionForm').onsubmit=event=>{
  event.preventDefault();const name=$('sectionName').value.trim();if(!name||!selected.size)return;
  checkpoint();const keep=[...selected].sort((a,b)=>a-b);
  sections=SectionModel.saveSection(sections,keep,name,editing,resetAt);
  const projectCount=new Set(keep.map(n=>SectionModel.projectIndex(resetAt,n))).size;
  sortedSections();selected.clear();resetForm();updateAll();toast(projectCount>1 ? `${name} saved separately in ${projectCount} projects.` : `${name} saved with ${keep.length} ${keep.length===1?'dot':'dots'}.`);
};
$('sectionList').onclick=event=>{
  const edit=event.target.closest('[data-edit]'),remove=event.target.closest('[data-remove]'),reset=event.target.closest('[data-reset]');
  if(reset){addReset(Number(reset.dataset.reset));return;}
  if(edit){editing=Number(edit.dataset.edit);const section=sections[editing];selected=new Set(section.slides);$('sectionName').value=section.name;$('formLabel').textContent='Edit section';$('addSection').textContent='Save section';$('cancelEdit').hidden=false;setCurrent(section.slides[0]);renderSections();selectionUI();$('sectionName').focus();}
  if(remove){checkpoint();sections.splice(Number(remove.dataset.remove),1);resetForm();updateAll();toast('Section removed. Its slides keep their logo and slide number.');}
};
$('cancelEdit').onclick=()=>{resetForm();selected.clear();renderSections();selectionUI();};
$('resetForm').onsubmit=event=>{event.preventDefault();addReset(Number($('resetSlide').value));};
$('resetList').onclick=event=>{const button=event.target.closest('[data-remove-reset]');if(!button)return;checkpoint();resetAt=resetAt.filter(start=>start!==Number(button.dataset.removeReset));resetForm();updateAll();toast('Reset removed. These projects now share a footer.');};
$('useNativeResets').onclick=()=>{
  const starts=deck.nativeSections.map(section=>Math.min(...section.slides)).filter(start=>start>1);
  const added=starts.filter(start=>!resetAt.includes(start));if(!added.length){toast('PowerPoint section breaks already have footer resets.');return;}
  checkpoint();resetAt=[...new Set([...resetAt,...starts])].sort((a,b)=>a-b);resetForm();updateAll();toast(`Added ${added.length} ${added.length===1?'footer reset':'footer resets'} at PowerPoint section breaks.`);
};
$('slideGrid').onclick=event=>{
  const card=event.target.closest('[data-slide]'),peek=event.target.closest('[data-preview]');
  if(peek){setCurrent(Number(peek.dataset.preview));fullPreview();return;}
  if(!card)return;const number=Number(card.dataset.slide);
  if(event.shiftKey&&anchor!==null){for(let i=Math.min(anchor,number);i<=Math.max(anchor,number);i++)selected.add(i);}
  else {selected.has(number)?selected.delete(number):selected.add(number);anchor=number;}
  setCurrent(number);selectionUI();
};
$('selectRange').onclick=()=>{try{selected=parseRange($('rangeInput').value);anchor=Math.min(...selected);setCurrent(anchor);selectionUI();}catch(error){toast(error.message,true);}};
$('rangeInput').onkeydown=event=>{if(event.key==='Enter'){event.preventDefault();$('selectRange').click();}};
$('selectAll').onclick=()=>{selected=new Set(deck.slides.map(s=>s.number));selectionUI();};
$('clearSelection').onclick=()=>{selected.clear();anchor=null;selectionUI();};
$('search').oninput=renderGrid;
$('previous').onclick=$('dialogPrevious').onclick=()=>setCurrent(current-1);
$('next').onclick=$('dialogNext').onclick=()=>setCurrent(current+1);
$('previewSlide').onchange=()=>{const n=Number($('previewSlide').value);setCurrent(Number.isFinite(n)?Math.round(n):1);};
$('previewSlide').oninput=()=>{const n=Number($('previewSlide').value);if(Number.isInteger(n)&&n>=1&&n<=deck.slides.length)setCurrent(n);};
$('fullPreview').onclick=fullPreview;$('closePreview').onclick=()=>$('previewDialog').close();
$('previewDialog').addEventListener('click',event=>{if(event.target===$('previewDialog'))$('previewDialog').close();});
for (const key of styleKeys) {
  const field = $(key);
  let hasSnapshot = false;
  function applyValue() {
    const value = field.type === 'checkbox' ? field.checked : numberKeys.has(key) ? Number(field.value) : field.value;
    if (value === style[key]) return;
    if (!hasSnapshot) checkpoint();
    hasSnapshot = true;
    style[key] = value;
    queuePreview();
    remember();
  }
  // Preview typing and steppers immediately, with one undo step per edit.
  if (key === 'labelDotGap') field.addEventListener('input', () => {
    if (field.value !== '') applyValue();
  });
  field.addEventListener('change', () => {
    if (key === 'labelDotGap' && field.value === '') field.value = style[key];
    applyValue();
    hasSnapshot = false;
  });
  field.addEventListener('blur', () => { hasSnapshot = false; });
}
$('resetStyle').onclick=()=>{checkpoint();style=clone(deck.defaults);syncStyleInputs();queuePreview();remember();};
$('undo').onclick=$('editUndo').onclick=()=>travel(history,redoStack);
$('editRedo').onclick=()=>travel(redoStack,history);
$('export').onclick=async()=>{
  if(!deck||busy)return;
  if(document.activeElement?.matches('#inspector input,#inspector textarea'))document.activeElement.blur();
  setBusy(true,'Creating your PowerPoint…');
  try{const response=await post('/api/export',{id:deck.id,config:project()});download(await response.blob(),deck.filename.replace(/\.pptx$/i,'')+'-edited.pptx');if(!window.slideSectionsNative)toast('Exported a new PowerPoint copy.');}catch(error){toast(error.message,true);}finally{setBusy(false);}
};
$('saveProject').onclick=()=>{download(new Blob([JSON.stringify({version:3,filename:deck.filename,slideCount:deck.slides.length,...config()},null,2)],{type:'application/json'}),deck.filename.replace(/\.pptx$/i,'')+'-sections.json');if(!window.slideSectionsNative)toast('Section setup saved.');};
$('loadProject').onclick=()=>$('projectFile').click();
$('projectFile').onchange=async()=>{
  const file=$('projectFile').files[0];if(!file)return;
  try{
    if(file.size>150*1024*1024)throw new Error('Choose a project smaller than 150 MB.');
    const setup=JSON.parse(await file.text());
    if(setup.slideCount && setup.slideCount!==deck.slides.length)throw new Error(`This setup is for ${setup.slideCount} slides; your deck has ${deck.slides.length}.`);
    if(setup.workspace)await post('/api/validate-edits',{id:deck.id,workspace:setup.workspace});
    const candidate={sections:setup.sections||[],resetAt:setup.resetAt||[],style:SectionModel.restoreStyle(setup,deck.defaults)};
    const checked=await (await post('/api/preview',{id:deck.id,config:candidate,current})).json();
    checkpoint();if(setup.workspace){$('writeFooters').checked=setup.footers!==false;Studio.restore(setup.workspace)}sections=clone(checked.config.sections);resetAt=checked.config.resetAt;style=checked.config.style;sortedSections();resetForm();syncStyleInputs();updateAll();toast(setup.workspace?'Editing project loaded.':'Section setup loaded.');
  }catch(error){toast(error.message,true);}finally{$('projectFile').value='';}
};
document.addEventListener('keydown',event=>{
  if(!deck||/INPUT|TEXTAREA|SELECT/.test(event.target.tagName)||$('studioDialog').open)return;
  if((event.metaKey||event.ctrlKey)&&event.key==='z'){event.preventDefault();$(event.shiftKey?'editRedo':'undo').click();}
  if($('previewDialog').open && event.key==='ArrowRight')setCurrent(current+1);
  if($('previewDialog').open && event.key==='ArrowLeft')setCurrent(current-1);
});
