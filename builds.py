"""Map a slide's main sequence onto click views without splitting the source slide."""
from deck import P, A, R, xml, first, descendants


def children(node, name=None):
    return [n for n in node.childNodes if n.nodeType == n.ELEMENT_NODE
            and (name is None or n.localName == name)] if node is not None else []


def child(node, name):
    return next(iter(children(node, name)), None)


def element(doc, ns, tag, **attrs):
    n = doc.createElementNS(ns, tag)
    for key, val in attrs.items():
        n.setAttribute(key, str(val))
    return n


def insert(parent, node, later=()):
    after = next((n for n in children(parent) if n.localName in later), None)
    if after:
        parent.insertBefore(node, after)
    else:
        parent.appendChild(node)
    return node


def fragment(doc, body):
    root = xml(f'<root xmlns:p="{P}" xmlns:a="{A}" xmlns:r="{R}">{body}</root>')
    return doc.importNode(children(root.documentElement)[0], True)


def main_sequence(doc):
    return next((n for n in descendants(doc, P, 'cTn') if n.getAttribute('nodeType') == 'mainSeq'), None)


def click_map(doc):
    """A main sequence child is one click group, including its after/with effects."""
    main = main_sequence(doc)
    steps, groups, warnings = [[]], [None], set()
    timing = first(doc, P, 'timing')
    if timing is None:
        return steps, groups, []
    if not main or any(n.getAttribute('nodeType') == 'interactiveSeq' for n in descendants(timing, P, 'cTn')):
        warnings.add('Interactive triggers are preserved but not simulated.')
    for group in children(child(main, 'childTnLst')):
        top = child(group, 'cTn')
        effects = [e for e in descendants(group, P, 'cTn')
                   if e.hasAttribute('presetClass') or e.getAttribute('nodeType') in ('clickEffect','withEffect','afterEffect')]
        conds = children(child(top, 'stCondLst'), 'cond')
        on_click = any(n.getAttribute('delay') == 'indefinite' or n.getAttribute('evt') in ('onClick','onNext') for n in conds)
        if on_click or any(e.getAttribute('nodeType') == 'clickEffect' for e in effects) or not conds:
            groups.append(group)
            steps.append([])
        if not effects:
            effects = [group]
        for effect in effects:
            category = effect.getAttribute('presetClass')
            kind = {'entr':'show', 'exit':'hide', 'emph':'emphasis', 'path':'motion'}.get(category, 'effect')
            if not category:
                value = first(effect, P, 'strVal')
                if value:
                    kind = {'visible':'show', 'hidden':'hide'}.get(value.getAttribute('val'), kind)
            seen = set()
            for target in descendants(effect, P, 'spTgt'):
                sid = target.getAttribute('spid')
                if not sid.isdigit() or sid in seen:
                    continue
                seen.add(sid)
                action = kind
                if children(target):
                    warnings.add('Text ranges and sub-object effects are shown as a whole object.')
                    action = 'partial'
                if action in ('motion','emphasis','effect'):
                    warnings.add('Motion and emphasis play in PowerPoint. The editor shows static positions.')
                steps[-1].append({'id':int(sid), 'action':action})
    return steps, groups, sorted(warnings)


def append_visibility(doc, events):
    """Append per-object show/hide operations, preserving the existing timing tree."""
    if not events:
        return
    steps, groups, _ = click_map(doc)
    main = main_sequence(doc)
    if main is None:
        if first(doc, P, 'timing'):
            raise ValueError('Only existing main click sequences can be extended on this slide.')
        timing = fragment(doc, '''<p:timing><p:tnLst><p:par><p:cTn id="1" dur="indefinite" restart="never" nodeType="tmRoot">
          <p:childTnLst><p:seq concurrent="1" nextAc="seek"><p:cTn id="2" dur="indefinite" nodeType="mainSeq"><p:childTnLst/></p:cTn>
          <p:prevCondLst><p:cond evt="onPrev" delay="0"><p:tgtEl><p:sldTgt/></p:tgtEl></p:cond></p:prevCondLst>
          <p:nextCondLst><p:cond evt="onNext" delay="0"><p:tgtEl><p:sldTgt/></p:tgtEl></p:cond></p:nextCondLst>
          </p:seq></p:childTnLst></p:cTn></p:par></p:tnLst></p:timing>''')
        insert(doc.documentElement, timing, ('extLst',))
        main = main_sequence(doc)
    queue = child(main, 'childTnLst')
    if queue is None:
        queue = insert(main, element(doc, P, 'p:childTnLst'), ('subTnLst',))
    uid = max([int(n.getAttribute('id')) for n in descendants(doc, P, 'cTn') if n.getAttribute('id').isdigit()] + [2])
    for index, sid, visible in sorted(events, key=lambda e:e[0]):
        if index > len(groups):
            raise ValueError('Choose consecutive clicks. A new step needs an object to reveal or hide.')
        fresh = index == len(groups)
        if fresh:
            group = fragment(doc, f'<p:par><p:cTn id="{uid+1}" fill="hold"><p:stCondLst><p:cond delay="indefinite"/></p:stCondLst><p:childTnLst/></p:cTn></p:par>')
            uid += 1
            queue.appendChild(group)
            groups.append(group)
        holder = child(child(groups[index], 'cTn'), 'childTnLst')
        if holder is None:
            raise ValueError('This custom animation cannot take more effects. Use a new click.')
        category, value = ('entr','visible') if visible else ('exit','hidden')
        mode = 'clickEffect' if fresh else 'withEffect'
        holder.appendChild(fragment(doc, f'''<p:par><p:cTn id="{uid+1}" fill="hold"><p:stCondLst><p:cond delay="0"/></p:stCondLst>
          <p:childTnLst><p:par><p:cTn id="{uid+2}" presetID="1" presetClass="{category}" presetSubtype="0" fill="hold" nodeType="{mode}">
          <p:stCondLst><p:cond delay="0"/></p:stCondLst><p:childTnLst>
          <p:set><p:cBhvr><p:cTn id="{uid+3}" dur="1" fill="hold"><p:stCondLst><p:cond delay="0"/></p:stCondLst></p:cTn>
          <p:tgtEl><p:spTgt spid="{sid}"/></p:tgtEl><p:attrNameLst><p:attrName>style.visibility</p:attrName></p:attrNameLst></p:cBhvr>
          <p:to><p:strVal val="{value}"/></p:to></p:set></p:childTnLst></p:cTn></p:par></p:childTnLst></p:cTn></p:par>'''))
        uid += 3


def visibility(steps, index):
    state = {}
    for step in steps:
        for e in step:
            if e['action'] in ('show','hide'):
                state.setdefault(e['id'], e['action'] == 'hide')
    for step in steps[:index+1]:
        for e in step:
            if e['action'] in ('show','hide'):
                state[e['id']] = e['action'] == 'show'
    return state
