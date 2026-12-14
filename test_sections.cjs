const assert = require('node:assert/strict');
const {splitSections, saveSection, projectRange, restoreStyle} = require('./static/section-model.js');

// Reset at the second project, then turn its first five slides into Motivation.
const native = [{name:'IRP',slides:Array.from({length:13},(_,i)=>i+1)},
                {name:'Research Summary',slides:Array.from({length:20},(_,i)=>i+14)}];
const resets = [14];
let sections = saveSection(native,[14,15,16,17,18],'Motivation',null,resets);
sections = saveSection(sections,[1,2,3,4,5],'Motivation',null,resets);
assert.deepEqual(sections.filter(s=>s.name==='Motivation').map(s=>s.slides),[[1,2,3,4,5],[14,15,16,17,18]]);
assert.deepEqual(projectRange(resets,13,33),{index:0,start:1,end:13});
assert.deepEqual(projectRange(resets,14,33),{index:1,start:14,end:33});
assert.equal(projectRange(resets,sections.find(s=>s.name==='Research Summary').slides[0],33).index,1);
assert.deepEqual(resets,[14]);

// A selection spanning the boundary creates independent, editable sections.
sections = saveSection(native,[12,13,14,15],'Overview',null,resets);
assert.deepEqual(sections.filter(s=>s.name==='Overview').map(s=>s.slides),[[12,13],[14,15]]);
const firstOverview = sections.findIndex(s=>s.name==='Overview');
sections = saveSection(sections,[12,13],'Project one summary',firstOverview,resets);
assert.deepEqual(sections.filter(s=>s.name==='Overview').map(s=>s.slides),[[14,15]]);
assert.equal(new Set(sections.flatMap(s=>s.slides)).size,33);

// Creating a reset inside an existing section splits it without mutating input.
const before=JSON.stringify(native);
assert.deepEqual(splitSections([{name:'One',slides:[1,13,14,33]}],[14]),[
  {name:'One',slides:[1,13]},{name:'One',slides:[14,33]}]);
assert.equal(JSON.stringify(native),before);
console.log('Section reassignment, repeated names, boundary splits, and project ranges passed.');

const defaults={height:41.8572,bottom:0,solid:false,logo:true,slideNumbers:true};
assert.deepEqual(restoreStyle({version:2,style:{height:48,bottom:8,solid:true}},defaults),defaults);
assert.equal(restoreStyle({version:2,style:{height:60,bottom:4}},defaults).height,60);
assert.equal(restoreStyle({version:3,style:{height:48,bottom:8,solid:true}},defaults).height,48);
console.log('Legacy default migration and custom appearance preservation passed.');
