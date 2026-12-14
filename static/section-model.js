/* Shared section/project operations, also testable without a browser. */
(function (root) {
  'use strict';
  const projectIndex = (resets, slide) => resets.filter(start => start <= slide).length;
  function splitSections(sections, resets) {
    const result = [];
    for (const section of sections) {
      const pieces = new Map();
      for (const slide of [...section.slides].sort((a,b)=>a-b)) {
        const project = projectIndex(resets, slide);
        if (!pieces.has(project)) pieces.set(project, []);
        pieces.get(project).push(slide);
      }
      for (const slides of pieces.values()) result.push({name:section.name, slides});
    }
    return result.sort((a,b)=>a.slides[0]-b.slides[0]);
  }
  function saveSection(sections, selected, name, editing, resets) {
    const chosen = new Set(selected);
    const kept = sections.filter((_,index)=>index!==editing)
      .map(section=>({...section,slides:section.slides.filter(slide=>!chosen.has(slide))}))
      .filter(section=>section.slides.length);
    kept.push({name,slides:[...chosen]});
    return splitSections(kept,resets);
  }
  function projectRange(resets, slide, slideCount) {
    const index = projectIndex(resets, slide);
    return {index, start:index ? resets[index-1] : 1, end:resets[index] ? resets[index]-1 : slideCount};
  }
  function restoreStyle(setup, defaults) {
    const result = {...defaults,...setup?.style};
    // Upgrade the former stock geometry; keep deliberately customized settings.
    if ((setup?.version || 1) < 3 && setup?.style?.height === 48 && setup?.style?.bottom === 8) {
      result.height=defaults.height;result.bottom=defaults.bottom;result.solid=defaults.solid;
    }
    return result;
  }
  const api = {projectIndex, splitSections, saveSection, projectRange, restoreStyle};
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.SectionModel = api;
})(typeof globalThis !== 'undefined' ? globalThis : this);
