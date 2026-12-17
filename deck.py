"""PPTX inspection and additive, editable navigation footers. Standard library only."""
import io
import base64
import hashlib
import copy
from bisect import bisect_right
import json
import math
import posixpath
import re
import unicodedata
import zipfile
from pathlib import Path
from html import escape
from xml.dom import minidom

P = 'http://schemas.openxmlformats.org/presentationml/2006/main'
A = 'http://schemas.openxmlformats.org/drawingml/2006/main'
R = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
REL = 'http://schemas.openxmlformats.org/package/2006/relationships'
MARKER = 'SlideSections.footer.v1'
EMU = 12700
DEFAULT_STYLE = dict(font='Arial', fontSize=14, dotSize=5, dotGap=3, labelDotGap=6, sectionGap=18,
                     height=(6858000 - 6326414) / EMU, bottom=0, margin=24, active='#111111',
                     inactive='#DDDDDD', background='#FFFFFF', solid=False, rule=True,
                     logo=True, slideNumbers=True, lockFooter=True)
LOGO_PATH = Path(__file__).resolve().parent / 'static' / 'template-logo.png'


def template_geometry(width, height):
    """Measured from Alexander's example layout, in PowerPoint points."""
    scale = min(width / 960, height / 540)
    def box(x, y, w, h, right=False):
        return dict(x=width - (960 - x / EMU) * scale if right else x / EMU * scale,
                    y=height - (540 - y / EMU) * scale, w=w / EMU * scale, h=h / EMU * scale)
    rule = box(160867, 6326414, 11887200, 0)
    rule['w'] = width - (960 - 11887200 / EMU) * scale
    return dict(logo=box(107858, 6392808, 469900, 406400),
                number=box(11235266, 6471316, 496355, 249385, right=True), rule=rule)


def shape_box(shape):
    transform = first(shape, A, 'xfrm')
    if transform is None:
        return None
    off, ext = first(transform, A, 'off'), first(transform, A, 'ext')
    if off is None or ext is None:
        return None
    try:
        return dict(x=int(off.getAttribute('x')) / EMU, y=int(off.getAttribute('y')) / EMU,
                    w=int(ext.getAttribute('cx')) / EMU, h=int(ext.getAttribute('cy')) / EMU)
    except ValueError:
        return None


def direct_shapes(doc):
    tree = first(doc, P, 'spTree')
    return [n for n in tree.childNodes if n.nodeType == n.ELEMENT_NODE and n.localName in ('sp', 'pic', 'cxnSp')] if tree else []


def xml(data):
    if isinstance(data, str):
        data = data.encode('utf-8')
    if b'<!DOCTYPE' in data.upper() or b'<!ENTITY' in data.upper():
        raise ValueError('XML document types and entities are not supported.')
    return minidom.parseString(data)


def descendants(node, namespace, name):
    return list(node.getElementsByTagNameNS(namespace, name))


def first(node, namespace, name):
    found = descendants(node, namespace, name)
    return found[0] if found else None


def text_of(node):
    return ''.join(n.data for n in node.childNodes if n.nodeType == n.TEXT_NODE)


def managed_groups(doc):
    tree = first(doc, P, 'spTree')
    if not tree:
        return []
    return [n for n in tree.childNodes if n.nodeType == n.ELEMENT_NODE
            and n.namespaceURI == P and n.localName == 'grpSp'
            and first(n, P, 'cNvPr') is not None
            and first(n, P, 'cNvPr').getAttribute('name') == MARKER]


class Deck:
    def __init__(self, data, filename='presentation.pptx'):
        self.data = data
        self.filename = filename
        try:
            self.zip = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile:
            raise ValueError('Choose an unencrypted PowerPoint .pptx file.')
        infos = self.zip.infolist()
        if len(infos) > 20000 or sum(i.file_size for i in infos) > 800 * 1024 * 1024:
            raise ValueError('This presentation is too large (800 MB expanded limit).')
        if len({i.filename for i in infos}) != len(infos):
            raise ValueError('The presentation contains duplicate package parts.')
        if 'ppt/presentation.xml' not in self.zip.namelist():
            raise ValueError('This file is not a PowerPoint .pptx presentation.')
        self.presentation = xml(self.zip.read('ppt/presentation.xml'))
        if self.presentation.documentElement.namespaceURI != P:
            raise ValueError('Save this deck as a standard PowerPoint Presentation (.pptx), then try again.')
        size = first(self.presentation, P, 'sldSz')
        self.width = int(size.getAttribute('cx')) / EMU
        self.height = int(size.getAttribute('cy')) / EMU
        if not (72 <= self.width <= 5000 and 72 <= self.height <= 5000):
            raise ValueError('Unsupported slide dimensions.')
        rels = xml(self.zip.read('ppt/_rels/presentation.xml.rels'))
        targets = {r.getAttribute('Id'): posixpath.normpath(posixpath.join('ppt', r.getAttribute('Target'))).lstrip('/')
                   for r in descendants(rels, REL, 'Relationship')
                   if r.getAttribute('TargetMode') != 'External'}
        self.paths, self.slides, self.saved, self.slide_ids = [], [], None, []
        slide_list = first(self.presentation, P, 'sldIdLst')
        ids = descendants(slide_list, P, 'sldId') if slide_list else []
        if not ids:
            raise ValueError('The presentation has no slides.')
        if len(ids) > 1000:
            raise ValueError('This version supports up to 1,000 slides.')
        slide_numbers = {}
        for index, slide_id in enumerate(ids, 1):
            path = targets.get(slide_id.getAttributeNS(R, 'id'))
            if not path or path not in self.zip.namelist():
                raise ValueError('The presentation has a missing slide relationship.')
            self.paths.append(path)
            self.slide_ids.append(slide_id.getAttribute('id'))
            slide_numbers[slide_id.getAttribute('id')] = index
            doc = xml(self.zip.read(path))
            for group in managed_groups(doc):
                if self.saved is None:
                    try:
                        self.saved = json.loads(first(group, P, 'cNvPr').getAttribute('descr'))
                    except (ValueError, TypeError):
                        pass
                group.parentNode.removeChild(group)
            texts, title = [], ''
            for shape in descendants(doc, P, 'sp'):
                lines = [''.join(text_of(t) for t in descendants(p, A, 't'))
                         for p in descendants(shape, A, 'p')]
                content = ' '.join(t for t in lines if t).strip()
                if not content:
                    continue
                ph = first(shape, P, 'ph')
                if ph is not None and ph.getAttribute('type') in ('title', 'ctrTitle'):
                    title = content
                texts.append(content)
            title = title or (texts[0] if texts else f'Slide {index}')
            self.slides.append(dict(number=index, title=title[:350],
                                    excerpt=' · '.join(t for t in texts if t != title)[:500],
                                    hidden=doc.documentElement.getAttribute('show') == '0'))
        if isinstance(self.saved, dict) and self.saved.get('slideIds'):
            old_ids = self.saved['slideIds']
            # Keep project starts anchored to surviving slide IDs. If the first
            # slide of a project was deleted, use its next surviving slide.
            old_resets = sorted(set(self.saved.get('resetAt', [])))
            remapped_resets = []
            for index, start in enumerate(old_resets):
                end = old_resets[index + 1] if index + 1 < len(old_resets) else len(old_ids) + 1
                surviving = [slide_numbers[sid] for sid in old_ids[start - 1:end - 1] if sid in slide_numbers]
                if surviving and surviving[0] > 1:
                    remapped_resets.append(surviving[0])
            self.saved['resetAt'] = sorted(set(remapped_resets))
            for section in self.saved.get('sections', []):
                section['slides'] = sorted(slide_numbers[old_ids[n-1]] for n in section['slides']
                                           if 1 <= n <= len(old_ids) and old_ids[n-1] in slide_numbers)
            self.saved['sections'] = sorted((s for s in self.saved.get('sections', []) if s['slides']), key=lambda s: s['slides'][0])
            self.saved.pop('slideIds', None)
        self.native_sections = []
        for section in descendants(self.presentation, 'http://schemas.microsoft.com/office/powerpoint/2010/main', 'section'):
            numbers = [slide_numbers[n.getAttribute('id')] for n in
                       descendants(section, 'http://schemas.microsoft.com/office/powerpoint/2010/main', 'sldId')
                       if n.getAttribute('id') in slide_numbers]
            if numbers:
                self.native_sections.append(dict(name=section.getAttribute('name') or 'Section', slides=numbers))
        self._part_cache, self._rel_cache = {}, {}
        self.first_slide_number = int(self.presentation.documentElement.getAttribute('firstSlideNum') or 1)
        self.footer_assets = [self.inspect_footer(path, n) for n, path in enumerate(self.paths, 1)]
        self.defaults = DEFAULT_STYLE.copy()
        rules = [round(self.height - assets['rule']['y'], 4) for assets in self.footer_assets if assets['rule']]
        if rules:
            self.defaults['height'] = max(set(rules), key=rules.count)
        else:
            self.defaults['height'] = max(39, DEFAULT_STYLE['height'] * self.height / 540)

    def part(self, path):
        if path not in self._part_cache:
            self._part_cache[path] = xml(self.zip.read(path))
        return self._part_cache[path]

    def relationships(self, path):
        if path not in self._rel_cache:
            relpath = posixpath.join(posixpath.dirname(path), '_rels', posixpath.basename(path) + '.rels')
            rels = []
            if relpath in self.zip.namelist():
                for rel in descendants(xml(self.zip.read(relpath)), REL, 'Relationship'):
                    if rel.getAttribute('TargetMode') != 'External':
                        target = posixpath.normpath(posixpath.join(posixpath.dirname(path), rel.getAttribute('Target'))).lstrip('/')
                        rels.append(dict(id=rel.getAttribute('Id'), type=rel.getAttribute('Type').split('/')[-1], target=target))
            self._rel_cache[path] = rels
        return self._rel_cache[path]

    def inspect_footer(self, path, number):
        slide = self.part(path)
        layers = [(path, slide)]
        layout_rel = next((r for r in self.relationships(path) if r['type'] == 'slideLayout'), None)
        if layout_rel and layout_rel['target'] in self.zip.namelist():
            lp = layout_rel['target']
            layers.append((lp, self.part(lp)))
            master_rel = next((r for r in self.relationships(lp) if r['type'] == 'slideMaster'), None)
            if master_rel and master_rel['target'] in self.zip.namelist():
                layers.append((master_rel['target'], self.part(master_rel['target'])))
        assets = dict(logo=None, number=None, rule=None, displayNumber=number + self.first_slide_number - 1)
        for level, (part_path, doc) in enumerate(layers):
            # Master/layout graphics may be explicitly hidden by the slide/layout.
            graphics_visible = not (level and slide.documentElement.getAttribute('showMasterSp') == '0')
            if level == 2 and layers[1][1].documentElement.getAttribute('showMasterSp') == '0':
                graphics_visible = False
            for shape in direct_shapes(doc):
                box = shape_box(shape)
                ph = first(shape, P, 'ph')
                field = next((f for f in descendants(shape, A, 'fld') if f.getAttribute('type') == 'slidenum'), None)
                is_number = (ph is not None and ph.getAttribute('type') == 'sldNum') or field is not None
                # A number placeholder in a layout alone is not a visible slide number.
                if level == 0 and is_number and assets['number'] is None:
                    if box is None:
                        for _, parent in layers[1:]:
                            for candidate in direct_shapes(parent):
                                cph = first(candidate, P, 'ph')
                                if cph is not None and cph.getAttribute('type') == 'sldNum' and (ph is None or cph.getAttribute('idx') == ph.getAttribute('idx')):
                                    box = shape_box(candidate)
                                    if box: break
                            if box: break
                    assets['number'] = box or template_geometry(self.width, self.height)['number']
                if box is None or not graphics_visible or ph is not None:
                    continue
                low = box['y'] >= self.height * .8
                if not low:
                    continue
                if assets['number'] is None and level == 0 and shape.localName == 'sp' and box['x'] > self.width * .8:
                    text = ''.join(text_of(t) for t in descendants(shape, A, 't')).strip()
                    if text.isdigit() and box['w'] < self.width * .15 and box['h'] < self.height * .1:
                        assets['number'] = box
                        assets['displayNumber'] = text
                if assets['rule'] is None and box['w'] > self.width * .6 and box['h'] <= 2:
                    assets['rule'] = box
                if assets['logo'] is None and shape.localName == 'pic' and box['x'] < self.width * .25 and box['w'] < self.width * .3 and box['h'] < self.height * .15:
                    assets['logo'] = dict(box)
                    blip = first(shape, A, 'blip')
                    rel = next((r for r in self.relationships(part_path) if blip is not None and r['id'] == blip.getAttributeNS(R, 'embed')), None)
                    if rel and rel['target'].lower().endswith(('.png', '.jpg', '.jpeg')):
                        data = self.zip.read(rel['target'])
                        if len(data) < 2 * 1024 * 1024:
                            kind = 'png' if rel['target'].lower().endswith('.png') else 'jpeg'
                            assets['logo']['image'] = f'data:image/{kind};base64,' + base64.b64encode(data).decode()
        return assets

    def info(self):
        return dict(filename=self.filename, width=self.width, height=self.height, fingerprint=hashlib.sha256(self.data).hexdigest(),
                    slides=self.slides, saved=self.saved, nativeSections=self.native_sections,
                    defaults=self.defaults, templateDetected=any(a['rule'] for a in self.footer_assets))


def validate_config(config, count, width, height):
    if not isinstance(config, dict) or not isinstance(config.get('sections'), list):
        raise ValueError('A project must contain a sections list.')
    resets = config.get('resetAt', [])
    if not isinstance(resets, list) or any(type(n) is not int or not 2 <= n <= count for n in resets):
        raise ValueError(f'Footer resets must be slide numbers between 2 and {count}.')
    resets = sorted(set(resets))
    sections, seen = [], set()
    for section in config['sections']:
        if not isinstance(section, dict):
            raise ValueError('Invalid section.')
        name = section.get('name', '')
        if not isinstance(name, str) or not name.strip() or len(name) > 100:
            raise ValueError('Give each section a name of 1–100 characters.')
        if any(ord(c) < 32 for c in name):
            raise ValueError('Section names must be on one line.')
        slides = section.get('slides')
        if not isinstance(slides, list) or not slides:
            raise ValueError(f'“{name}” needs at least one slide.')
        if any(type(n) is not int or not 1 <= n <= count for n in slides):
            raise ValueError(f'“{name}” contains a slide outside this deck.')
        if len(slides) != len(set(slides)) or seen.intersection(slides):
            raise ValueError('A slide can belong to only one section.')
        seen.update(slides)
        sections.append(dict(name=name.strip(), slides=sorted(slides)))
    sections = split_sections(sections, resets)
    style = DEFAULT_STYLE.copy()
    if not isinstance(config.get('style', {}), dict):
        raise ValueError('Invalid footer style.')
    style.update({k: v for k, v in config.get('style', {}).items() if k in style})
    bounds = dict(fontSize=(6, 36), dotSize=(2, 12), dotGap=(1, 15), labelDotGap=(0, 144), sectionGap=(0, 144),
                  height=(24, min(160, height / 2)), bottom=(0, height / 3), margin=(0, width / 3))
    for key, (lo, hi) in bounds.items():
        value = style[key]
        if type(value) not in (int, float) or not math.isfinite(value) or not lo <= value <= hi:
            label = 'Label-to-dot gap' if key == 'labelDotGap' else key
            raise ValueError(f'{label} must be between {lo:g} and {hi:g} points.')
    for key in ('active', 'inactive', 'background'):
        if not isinstance(style[key], str) or not re.fullmatch(r'#[0-9a-fA-F]{6}', style[key]):
            raise ValueError(f'Invalid {key} color.')
    if not isinstance(style['font'], str) or not style['font'].strip() or len(style['font']) > 80:
        raise ValueError('Choose a font name of 1–80 characters.')
    for key in ('solid', 'rule', 'logo', 'slideNumbers', 'lockFooter'):
        if type(style[key]) is not bool:
            raise ValueError(f'{key} must be true or false.')
    return dict(version=3, sections=sections, style=style, resetAt=resets)


def split_sections(sections, resets):
    """A section crossing a project start becomes separately editable sections."""
    result = []
    for section in sections:
        pieces = {}
        for slide in sorted(section['slides']):
            pieces.setdefault(bisect_right(resets, slide), []).append(slide)
        result.extend(dict(name=section['name'], slides=slides) for slides in pieces.values())
    return sorted(result, key=lambda section: section['slides'][0])


def project_sections(config, current):
    resets = config.get('resetAt', [])
    project = bisect_right(resets, current)
    return [section for section in config['sections']
            if bisect_right(resets, section['slides'][0]) == project]


def text_width(text, size):
    """Conservative estimate; final fit is visible in both the preview and PowerPoint."""
    total = 0
    for c in text:
        if unicodedata.east_asian_width(c) in ('W', 'F'):
            total += 1.05
        elif c in 'ilI.,:;!|\' ':
            total += .29
        elif c in 'mwMW@%':
            total += .9
        elif c.isupper():
            total += .7
        else:
            total += .56
    return total * size + size * .25


def layout(config, width, height, current=1, assets=None):
    sections, s = project_sections(config, current), config['style']
    if not any(current in section['slides'] for section in sections):
        sections = []
    assets = assets or {}
    geometry = template_geometry(width, height)
    y = height - s['bottom'] - s['height']
    if y < 0:
        raise ValueError('The footer is outside the slide. Reduce its height or bottom inset.')
    label_y = y + 8
    label_height = s['fontSize'] * 1.3
    dot_y = label_y + label_height + s['labelDotGap']
    # Keep the dot stroke clear of the bottom edge.
    required_height = 8 + label_height + s['labelDotGap'] + s['dotSize'] + 1
    if sections and required_height > s['height'] + 1e-8:
        minimum = math.ceil(required_height * 10) / 10
        raise ValueError(f'The dots need a footer at least {minimum:g} pt high. Reduce the label-to-dot gap or size, or increase footer height.')
    logo = assets.get('logo') or (geometry['logo'] if s.get('logo') else None)
    number = assets.get('number') or (geometry['number'] if s.get('slideNumbers') else None)
    left = max(s['margin'], logo['x'] + logo['w'] + 12) if logo else s['margin']
    right = min(width - s['margin'], number['x'] - 12) if number else width - s['margin']
    available = right - left
    widths = [max(text_width(sec['name'], s['fontSize']),
                  len(sec['slides']) * (s['dotSize'] + s['dotGap']) - s['dotGap']) for sec in sections]
    gap = s.get('sectionGap', 18)
    required = sum(widths) + max(0, len(widths) - 1) * gap
    if required > available:
        raise ValueError('The footer is too wide. Shorten section names, reduce label/dot size, or split long sections.')
    x, groups = left, []
    for sec, w in zip(sections, widths):
        groups.append(dict(name=sec['name'], slides=sec['slides'], x=x, width=w,
                           labelY=label_y, labelHeight=label_height, dotY=dot_y))
        x += w + gap
    return dict(y=y, height=s['height'], groups=groups, left=left, right=right, logo=logo, number=number)


def validate_layouts(config, width, height, footer_assets=None):
    starts = sorted({n for section in config['sections'] for n in section['slides']}) if footer_assets else [section['slides'][0] for section in config['sections']]
    for start in starts:
        project = bisect_right(config.get('resetAt', []), start) + 1
        try:
            layout(config, width, height, current=start, assets=footer_assets[start-1] if footer_assets else None)
        except ValueError as exc:
            if config.get('resetAt'):
                raise ValueError(f'Project {project}: {exc}') from exc
            raise


def preview_svg(config, width, height, current, crop=False, assets=None):
    assets = assets or {}
    s, boxes = config['style'], layout(config, width, height, current, assets)
    assigned = any(current in sec['slides'] for sec in config['sections'])
    crop_y = min([boxes['y']] + [b['y'] for b in [boxes['logo'], boxes['number']] if b])
    view = f'0 {crop_y} {width} {height - crop_y}' if crop else f'0 0 {width} {height}'
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{view}" role="img" aria-label="Footer preview for slide {current}">']
    if assigned:
        if s['solid']:
            parts.append(f'<rect x="{boxes["left"]}" y="{boxes["y"] + 1}" width="{max(0, boxes["right"] - boxes["left"])}" height="{s["height"] - 1}" fill="{s["background"]}"/>')
        if s['rule'] and (crop or not assets.get('rule')):
            line = assets.get('rule') or dict(x=s['margin'], y=boxes['y'], w=width - 2 * s['margin'])
            parts.append(f'<path d="M {line["x"]} {line["y"]} h {line["w"]}" stroke="#E6E6E6" stroke-width="0.5"/>')
        for g in boxes['groups']:
            active = current in g['slides']
            color = s['active'] if active else s['inactive']
            if crop and active:
                # Reuse the exact rendered section beside the spacing controls.
                parts.append(f'<g data-preview-box="{g["x"] - 2} {boxes["y"]} {g["width"] + 4} {s["height"]}">')
            parts.append(f'<text x="{g["x"]}" y="{g["labelY"] + s["fontSize"] * .92}" font-family="{escape(s["font"], quote=True)}" font-size="{s["fontSize"]}" fill="{color}">{escape(g["name"])}</text>')
            for i, slide in enumerate(g['slides']):
                x = g['x'] + i * (s['dotSize'] + s['dotGap']) + s['dotSize'] / 2
                cy = g['dotY'] + s['dotSize'] / 2
                fill = color if slide == current else 'none'
                parts.append(f'<circle cx="{x}" cy="{cy}" r="{s["dotSize"] / 2}" fill="{fill}" stroke="{color}" stroke-width="0.65"/>')
            if crop and active:
                parts.append('</g>')
    if boxes['logo'] and (crop or not assets.get('logo')):
        b = boxes['logo']
        source = b.get('image') or 'data:image/png;base64,' + base64.b64encode(LOGO_PATH.read_bytes()).decode()
        parts.append(f'<image x="{b["x"]}" y="{b["y"]}" width="{b["w"]}" height="{b["h"]}" href="{source}"/>')
    if boxes['number'] and (crop or not assets.get('number')):
        b = boxes['number']
        label = assets.get('displayNumber', current)
        parts.append(f'<text x="{b["x"] + b["w"] - 7.2}" y="{b["y"] + 3.6 + 12 * .92}" text-anchor="end" font-family="Arial" font-size="12" fill="#111111">{escape(str(label))}</text>')
    parts.append('</svg>')
    return ''.join(parts)


def shape_xml(sid, name, x, y, w, h, kind='rect', fill=None, line=None, text=None, font='Arial', size=14):
    esc = lambda value: escape(str(value), quote=True)
    transform = f'<a:xfrm><a:off x="{round(x * EMU)}" y="{round(y * EMU)}"/><a:ext cx="{round(w * EMU)}" cy="{round(h * EMU)}"/></a:xfrm>'
    fill_xml = f'<a:solidFill><a:srgbClr val="{fill.lstrip("#")}"/></a:solidFill>' if fill else '<a:noFill/>'
    line_xml = f'<a:ln w="8255"><a:solidFill><a:srgbClr val="{line.lstrip("#")}"/></a:solidFill></a:ln>' if line else '<a:ln><a:noFill/></a:ln>'
    text_xml = ''
    if text is not None:
        text_xml = (f'<p:txBody><a:bodyPr wrap="none" lIns="0" tIns="0" rIns="0" bIns="0" anchor="t"><a:noAutofit/></a:bodyPr><a:lstStyle/>'
                    f'<a:p><a:pPr algn="l"><a:lnSpc><a:spcPct val="100000"/></a:lnSpc><a:spcBef><a:spcPts val="0"/></a:spcBef><a:spcAft><a:spcPts val="0"/></a:spcAft></a:pPr>'
                    f'<a:r><a:rPr lang="en-US" sz="{round(size * 100)}" b="0"><a:solidFill><a:srgbClr val="{line.lstrip("#")}"/></a:solidFill>'
                    f'<a:latin typeface="{esc(font)}"/><a:ea typeface="{esc(font)}"/><a:cs typeface="{esc(font)}"/></a:rPr><a:t>{esc(text)}</a:t></a:r><a:endParaRPr sz="{round(size * 100)}"/></a:p></p:txBody>')
        line_xml = '<a:ln><a:noFill/></a:ln>'
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="{sid}" name="{esc(name)}"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr>'
            f'<p:spPr>{transform}<a:prstGeom prst="{kind}"><a:avLst/></a:prstGeom>{fill_xml}{line_xml}</p:spPr>{text_xml}</p:sp>')


def footer_xml(config, width, height, current, start_id, assets=None, logo_rid=None):
    assets = assets or {}
    s, boxes = config['style'], layout(config, width, height, current, assets)
    assigned = any(current in section['slides'] for section in config['sections'])
    meta = escape(json.dumps(config, ensure_ascii=False, separators=(',', ':')), quote=True)
    # One native group lock lets the entire generated footer be unlocked together.
    locks = ('<a:grpSpLocks noGrp="1" noUngrp="1" noSelect="1" noRot="1" noMove="1" noResize="1"/>'
             if s['lockFooter'] else '')
    group = [f'<p:grpSp xmlns:p="{P}" xmlns:a="{A}" xmlns:r="{R}"><p:nvGrpSpPr><p:cNvPr id="{start_id}" name="{MARKER}" descr="{meta}"/><p:cNvGrpSpPr>{locks}</p:cNvGrpSpPr><p:nvPr/></p:nvGrpSpPr>',
             f'<p:grpSpPr><a:xfrm><a:off x="0" y="{round(boxes["y"] * EMU)}"/><a:ext cx="{round(width * EMU)}" cy="{round(s["height"] * EMU)}"/><a:chOff x="0" y="{round(boxes["y"] * EMU)}"/><a:chExt cx="{round(width * EMU)}" cy="{round(s["height"] * EMU)}"/></a:xfrm></p:grpSpPr>']
    sid = start_id
    def add(*args, **kwargs):
        nonlocal sid
        sid += 1
        group.append(shape_xml(sid, *args, **kwargs))
    if assigned and s['solid']:
        add('Footer background', boxes['left'], boxes['y'] + 1, max(0, boxes['right'] - boxes['left']), s['height'] - 1, fill=s['background'])
    if assigned and s['rule'] and not assets.get('rule'):
        add('Footer top rule', s['margin'], boxes['y'], width - 2 * s['margin'], .5, fill='#E6E6E6')
    for g in boxes['groups'] if assigned else []:
        color = s['active'] if current in g['slides'] else s['inactive']
        add(f'Section: {g["name"]}', g['x'], g['labelY'], g['width'], g['labelHeight'],
            text=g['name'], line=color, font=s['font'], size=s['fontSize'])
        for i, slide in enumerate(g['slides']):
            add(f'Slide {slide}' + (' (current)' if slide == current else ''),
                g['x'] + i * (s['dotSize'] + s['dotGap']), g['dotY'], s['dotSize'], s['dotSize'],
                kind='ellipse', fill=color if slide == current else None, line=color)
    if logo_rid:
        sid += 1
        b = boxes['logo']
        group.append(f'<p:pic><p:nvPicPr><p:cNvPr id="{sid}" name="Template logo"/><p:cNvPicPr><a:picLocks noChangeAspect="1"/></p:cNvPicPr><p:nvPr/></p:nvPicPr><p:blipFill><a:blip r:embed="{logo_rid}"/><a:stretch><a:fillRect/></a:stretch></p:blipFill><p:spPr><a:xfrm><a:off x="{round(b["x"] * EMU)}" y="{round(b["y"] * EMU)}"/><a:ext cx="{round(b["w"] * EMU)}" cy="{round(b["h"] * EMU)}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr></p:pic>')
    if s['slideNumbers'] and not assets.get('number'):
        sid += 1
        b = boxes['number']
        number = assets.get('displayNumber', current)
        shape = shape_xml(sid, 'Slide number', b['x'], b['y'], b['w'], b['h'], text=str(number), line='#111111', size=12)
        shape = shape.replace('lIns="0" tIns="0" rIns="0" bIns="0"', 'lIns="91440" tIns="45720" rIns="91440" bIns="45720"')
        shape = shape.replace('algn="l"', 'algn="r"')
        shape = shape.replace('<a:r>', '<a:fld id="{E61698DB-D1B5-43D4-8BE4-000000000001}" type="slidenum">').replace('</a:r>', '</a:fld>')
        group.append(shape)
    group.append('</p:grpSp>')
    return ''.join(group)


def export_deck(deck, config, allow_empty=False):
    config = validate_config(config, len(deck.slides), deck.width, deck.height)
    if not config['sections'] and not allow_empty and not (config['style']['logo'] or config['style']['slideNumbers']):
        raise ValueError('Create a section or enable the logo / slide numbers before exporting.')
    validate_layouts(config, deck.width, deck.height, deck.footer_assets)
    config['slideIds'] = deck.slide_ids
    included = {n for sec in config['sections'] for n in sec['slides']}
    changed = {}
    for number, path in enumerate(deck.paths, 1):
        doc = xml(deck.zip.read(path))
        groups = managed_groups(doc)
        assets = deck.footer_assets[number-1]
        add_logo = config['style']['logo'] and not assets['logo']
        add_number = config['style']['slideNumbers'] and not assets['number']
        if not groups and number not in included and not add_logo and not add_number:
            continue
        for group in groups:
            group.parentNode.removeChild(group)
        if number in included or add_logo or add_number:
            tree = first(doc, P, 'spTree')
            if tree is None:
                raise ValueError(f'Slide {number} has no shape tree.')
            existing = [int(n.getAttribute('id')) for n in descendants(doc, P, 'cNvPr') if n.getAttribute('id').isdigit()]
            logo_rid = ensure_logo_relationship(deck, path, changed) if add_logo else None
            fragment = xml(footer_xml(config, deck.width, deck.height, number, max(existing, default=0) + 1, assets, logo_rid))
            group = doc.importNode(fragment.documentElement, True)
            ext = next((n for n in tree.childNodes if n.nodeType == n.ELEMENT_NODE and n.namespaceURI == P and n.localName == 'extLst'), None)
            tree.insertBefore(group, ext) if ext is not None else tree.appendChild(group)
        changed[path] = doc.toxml(encoding='UTF-8')
    output = io.BytesIO()
    with zipfile.ZipFile(output, 'w') as z:
        z.comment = deck.zip.comment
        for item in deck.zip.infolist():
            z.writestr(copy.copy(item), changed.get(item.filename, deck.zip.read(item.filename)))
        for name, data in changed.items():
            if name not in deck.zip.namelist():z.writestr(name, data)
    return output.getvalue()


def ensure_logo_relationship(deck, path, changed):
    data = LOGO_PATH.read_bytes()
    media_path = 'ppt/media/slide-sections-logo-' + hashlib.sha256(data).hexdigest()[:12] + '.png'
    if media_path not in deck.zip.namelist():
        changed[media_path] = data
        ct = 'http://schemas.openxmlformats.org/package/2006/content-types'
        types = xml(changed.get('[Content_Types].xml') or deck.zip.read('[Content_Types].xml'))
        if not any(n.getAttribute('Extension') == 'png' for n in descendants(types, ct, 'Default')):
            node = types.createElementNS(ct, 'Default')
            node.setAttribute('Extension', 'png'); node.setAttribute('ContentType', 'image/png')
            types.documentElement.appendChild(node)
            changed['[Content_Types].xml'] = types.toxml(encoding='UTF-8')
    relpath = posixpath.join(posixpath.dirname(path), '_rels', posixpath.basename(path) + '.rels')
    rels = xml(deck.zip.read(relpath)) if relpath in deck.zip.namelist() else xml(f'<Relationships xmlns="{REL}"/>')
    target = posixpath.relpath(media_path, posixpath.dirname(path))
    existing = descendants(rels, REL, 'Relationship')
    match = next((r for r in existing if r.getAttribute('Target') == target and r.getAttribute('Type') == R + '/image'), None)
    if match:
        return match.getAttribute('Id')
    used = {r.getAttribute('Id') for r in existing}
    index = 1
    while f'rId{index}' in used:index += 1
    rid = f'rId{index}'
    rel = rels.createElementNS(REL, 'Relationship')
    for key, value in dict(Id=rid, Type=R + '/image', Target=target).items():rel.setAttribute(key, value)
    rels.documentElement.appendChild(rel)
    changed[relpath] = rels.toxml(encoding='UTF-8')
    return rid


def demo_deck():
    """Small, self-contained test fixture. No third-party authoring dependency."""
    titles = ['A question worth asking', 'Where the story begins', 'The missing piece',
              'A different perspective', 'What we set out to learn', 'Measuring what matters',
              'From cells to context', 'A closer comparison', 'The first result',
              'Looking across scales', 'A consistent pattern', 'Putting it together',
              'Connecting the evidence', 'What this changes', 'The next question']
    subs = ['A sample deck to try your section footer. Select slides 1–5 and name them Motivation.'] + ['Example content • your original slide content stays in place.'] * 14
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, 'w', zipfile.ZIP_DEFLATED) as z:
        types = '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/><Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"/><Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"/>'
        types += ''.join(f'<Override PartName="/ppt/slides/slide{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>' for i in range(1, 16)) + '</Types>'
        z.writestr('[Content_Types].xml', types)
        def rels(items):
            return f'<Relationships xmlns="{REL}">' + ''.join(f'<Relationship Id="rId{i}" Type="{R}/{kind}" Target="{target}"/>' for i, kind, target in items) + '</Relationships>'
        z.writestr('_rels/.rels', rels([(1, 'officeDocument', 'ppt/presentation.xml')]))
        ids = ''.join(f'<p:sldId id="{255+i}" r:id="rId{i}"/>' for i in range(1, 16))
        z.writestr('ppt/presentation.xml', f'<p:presentation xmlns:p="{P}" xmlns:a="{A}" xmlns:r="{R}"><p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId16"/></p:sldMasterIdLst><p:sldIdLst>{ids}</p:sldIdLst><p:sldSz cx="12192000" cy="6858000"/><p:notesSz cx="6858000" cy="9144000"/></p:presentation>')
        z.writestr('ppt/_rels/presentation.xml.rels', rels([(i, 'slide', f'slides/slide{i}.xml') for i in range(1,16)] + [(16, 'slideMaster', 'slideMasters/slideMaster1.xml')]))
        tree = '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
        z.writestr('ppt/slideMasters/slideMaster1.xml', f'<p:sldMaster xmlns:p="{P}" xmlns:a="{A}" xmlns:r="{R}"><p:cSld><p:spTree>{tree}</p:spTree></p:cSld><p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/><p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst><p:txStyles/></p:sldMaster>')
        z.writestr('ppt/slideMasters/_rels/slideMaster1.xml.rels', rels([(1,'slideLayout','../slideLayouts/slideLayout1.xml')]))
        z.writestr('ppt/slideLayouts/slideLayout1.xml', f'<p:sldLayout xmlns:p="{P}" xmlns:a="{A}" type="blank" preserve="1"><p:cSld name="Blank"><p:spTree>{tree}</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>')
        z.writestr('ppt/slideLayouts/_rels/slideLayout1.xml.rels', rels([(1,'slideMaster','../slideMasters/slideMaster1.xml')]))
        for i, title in enumerate(titles, 1):
            shapes = shape_xml(2,'Title',55,70,850,55,text=title,line='#202A28',size=32)
            shapes += shape_xml(3,'Body',55,140,850,40,text=subs[i-1],line='#64716D',size=15)
            shapes += shape_xml(5,'Top accent',0,0,960,5,fill='#286452')
            for j in range(4):
                shapes += shape_xml(6+j,f'Sample bar {j+1}',55+j*165,250,110,70+(i*17+j*33)%110,fill=['#D6E6DF','#ABC9BB','#6D9D85','#286452'][j])
            z.writestr(f'ppt/slides/slide{i}.xml', f'<p:sld xmlns:p="{P}" xmlns:a="{A}" xmlns:r="{R}"><p:cSld><p:bg><p:bgPr><a:solidFill><a:srgbClr val="FFFFFF"/></a:solidFill><a:effectLst/></p:bgPr></p:bg><p:spTree>{tree}{shapes}</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>')
            z.writestr(f'ppt/slides/_rels/slide{i}.xml.rels', rels([(1,'slideLayout','../slideLayouts/slideLayout1.xml')]))
    return stream.getvalue()
