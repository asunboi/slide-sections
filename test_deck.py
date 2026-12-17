"""Regression checks for preservation, slide ordering, and footer semantics."""
import io
import copy
import unittest
import zipfile
from deck import (A, P, MARKER, Deck, DEFAULT_STYLE as TEMPLATE_STYLE, demo_deck, descendants, shape_box,
                  export_deck, first, managed_groups, preview_svg, validate_config, validate_layouts, layout, xml)


# Older navigation-only checks also cover opting out of added branding.
DEFAULT_STYLE = {**TEMPLATE_STYLE, 'logo':False, 'slideNumbers':False}

def patch_zip(data, changes):
    source, result = zipfile.ZipFile(io.BytesIO(data)), io.BytesIO()
    with zipfile.ZipFile(result, 'w') as dest:
        for item in source.infolist():
            dest.writestr(copy.copy(item), changes.get(item.filename, source.read(item.filename)))
        for name, payload in changes.items():
            if name not in source.namelist():
                dest.writestr(name, payload)
    return result.getvalue()


class FooterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = demo_deck()
        cls.config = dict(sections=[dict(name='Motivation', slides=[1,2,3,4,5]),
                                   dict(name='Results & interpretation', slides=[7,8,9])],
                          style=DEFAULT_STYLE)

    def test_original_package_parts_and_content_survive(self):
        deck = Deck(self.source)
        exported = Deck(export_deck(deck, self.config))
        touched = {deck.paths[n-1] for n in [1,2,3,4,5,7,8,9]}
        self.assertEqual(deck.zip.namelist(), exported.zip.namelist())
        for name in deck.zip.namelist():
            if name not in touched:
                self.assertEqual(deck.zip.read(name), exported.zip.read(name), name)
            else:
                edited = xml(exported.zip.read(name))
                for group in managed_groups(edited):
                    group.parentNode.removeChild(group)
                self.assertEqual(xml(deck.zip.read(name)).documentElement.toxml(), edited.documentElement.toxml())

    def test_dot_count_and_exactly_one_active_dot(self):
        result = Deck(export_deck(Deck(self.source), self.config))
        for n, path in enumerate(result.paths, 1):
            doc = xml(result.zip.read(path))
            groups = managed_groups(doc)
            if n not in [1,2,3,4,5,7,8,9]:
                self.assertEqual(groups, [])
                continue
            self.assertEqual(len(groups), 1)
            circles = [s for s in descendants(groups[0], P, 'sp') if first(s, A, 'prstGeom').getAttribute('prst') == 'ellipse']
            self.assertEqual(len(circles), 8)
            filled = [s for s in circles if any(c.nodeType==c.ELEMENT_NODE and c.localName=='solidFill' for c in first(s,P,'spPr').childNodes)]
            self.assertEqual(len(filled), 1)
            self.assertEqual(first(filled[0],P,'cNvPr').getAttribute('name'), f'Slide {n} (current)')
            ids = [node.getAttribute('id') for node in descendants(doc,P,'cNvPr')]
            self.assertEqual(len(ids),len(set(ids)))

    def test_reexport_replaces_and_removes_old_footers(self):
        first_export = Deck(export_deck(Deck(self.source), self.config))
        config = dict(sections=[dict(name='Revised', slides=[3,4])],style=DEFAULT_STYLE)
        second = Deck(export_deck(first_export, config))
        self.assertEqual(second.saved['sections'],config['sections'])
        for n,path in enumerate(second.paths,1):
            self.assertEqual(len(managed_groups(xml(second.zip.read(path)))),1 if n in [3,4] else 0)

    def test_multiple_exports_do_not_mutate_open_source(self):
        original=Deck(self.source)
        export_deck(original,self.config)
        export_deck(original,dict(sections=[dict(name='New',slides=[3])],style=DEFAULT_STYLE))
        for item in original.zip.infolist():
            self.assertEqual(original.zip.read(item.filename),Deck(self.source).zip.read(item.filename))

    def test_slide_order_comes_from_presentation_relationships(self):
        source = Deck(self.source)
        presentation = xml(source.zip.read('ppt/presentation.xml'))
        slide_list = first(presentation,P,'sldIdLst')
        slide_list.insertBefore(slide_list.lastChild,slide_list.firstChild)
        deck=Deck(patch_zip(self.source,{'ppt/presentation.xml':presentation.toxml(encoding='utf-8')}))
        self.assertEqual(deck.slides[0]['title'],'The next question')
        self.assertEqual(deck.paths[0],'ppt/slides/slide15.xml')

    def test_saved_setup_tracks_slide_ids_after_reorder(self):
        exported=Deck(export_deck(Deck(self.source),self.config))
        presentation=xml(exported.zip.read('ppt/presentation.xml'))
        slide_list=first(presentation,P,'sldIdLst')
        slide_list.insertBefore(slide_list.lastChild,slide_list.firstChild)
        reordered=Deck(patch_zip(exported.data,{'ppt/presentation.xml':presentation.toxml(encoding='utf-8')}))
        self.assertEqual(reordered.saved['sections'][0]['slides'],[2,3,4,5,6])

    def test_arbitrary_ranges_and_section_order(self):
        cfg=validate_config(dict(sections=[dict(name='Later',slides=[9,7]),dict(name='Start',slides=[3,1])]),15,960,540)
        self.assertEqual([s['name'] for s in cfg['sections']],['Start','Later'])
        self.assertEqual(cfg['sections'][0]['slides'],[1,3])
        self.assertIn('circle',preview_svg(cfg,960,540,3))
        self.assertNotIn('circle',preview_svg(cfg,960,540,2))

    def test_invalid_assignments_and_styles_fail(self):
        for sections in [[dict(name='A',slides=[0])],[dict(name='A',slides=[16])],
                         [dict(name='A',slides=[1,1])],[dict(name='A',slides=[1]),dict(name='B',slides=[1])],
                         [dict(name='',slides=[1])]]:
            with self.assertRaises(ValueError):validate_config(dict(sections=sections),15,960,540)
        for style in [dict(fontSize=float('nan')),dict(dotSize=-1),dict(active='url(x)'),dict(solid='yes')]:
            with self.assertRaises(ValueError):validate_config(dict(sections=[],style=style),15,960,540)

    def test_overflow_is_reported(self):
        cfg=validate_config(dict(sections=[dict(name='A very long section name ' * 3,slides=[1]),dict(name='Another long section name ' * 3,slides=[2])]),15,720,540)
        with self.assertRaisesRegex(ValueError,'too wide'):preview_svg(cfg,720,540,1)

    def test_xml_escaping_and_non_widescreen(self):
        cfg=dict(sections=[dict(name='A < B & "C"',slides=[1])],style=DEFAULT_STYLE)
        deck=Deck(self.source)
        presentation=xml(deck.zip.read('ppt/presentation.xml'))
        first(presentation,P,'sldSz').setAttribute('cx',str(720*12700))
        narrow=Deck(patch_zip(self.source,{'ppt/presentation.xml':presentation.toxml(encoding='utf-8')}))
        result=Deck(export_deck(narrow,cfg))
        self.assertEqual(result.width,720)
        self.assertEqual(result.saved['sections'][0]['name'],'A < B & "C"')
        xml(preview_svg(validate_config(cfg,15,720,540),720,540,1).encode())

    def test_extension_namespaces_and_relationships_are_retained(self):
        deck=Deck(self.source)
        slide=deck.zip.read(deck.paths[0]).decode().replace('<p:sld ', '<p:sld xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" xmlns:p14="http://schemas.microsoft.com/office/powerpoint/2010/main" mc:Ignorable="p14" ',1)
        slide=slide.replace('</p:sld>','<p:extLst><p:ext uri="test"><p14:creationId val="123"/></p:ext></p:extLst></p:sld>')
        original=Deck(patch_zip(self.source,{deck.paths[0]:slide.encode(),'customXml/item1.xml':b'<custom>keep me exactly</custom>'}))
        result=Deck(export_deck(original,self.config))
        doc=xml(result.zip.read(deck.paths[0]))
        self.assertEqual(doc.documentElement.getAttribute('mc:Ignorable'),'p14')
        self.assertIn('xmlns:p14',doc.toxml())
        self.assertEqual(result.zip.read('customXml/item1.xml'),b'<custom>keep me exactly</custom>')

    def test_projects_have_independent_labels_and_dot_counts(self):
        cfg=validate_config(dict(resetAt=[8],sections=[
            dict(name='Motivation',slides=[1,2,3]),dict(name='Results',slides=[4,5]),dict(name='Summary',slides=[6,7]),
            dict(name='Motivation',slides=[8,9,10]),dict(name='Scaling',slides=[11,12,13]),dict(name='Summary',slides=[14,15])]),15,960,540)
        first_preview=preview_svg(cfg,960,540,3)
        second_preview=preview_svg(cfg,960,540,9)
        self.assertIn('>Results<',first_preview)
        self.assertNotIn('>Scaling<',first_preview)
        self.assertNotIn('>Results<',second_preview)
        self.assertIn('>Scaling<',second_preview)
        self.assertEqual(first_preview.count('<circle'),7)
        self.assertEqual(second_preview.count('<circle'),8)
        result=Deck(export_deck(Deck(self.source),cfg))
        for n,path in enumerate(result.paths,1):
            group=managed_groups(xml(result.zip.read(path)))[0]
            circles=[s for s in descendants(group,P,'sp') if first(s,A,'prstGeom').getAttribute('prst')=='ellipse']
            self.assertEqual(len(circles),7 if n<8 else 8)
            filled=[s for s in circles if any(c.nodeType==c.ELEMENT_NODE and c.localName=='solidFill' for c in first(s,P,'spPr').childNodes)]
            self.assertEqual([first(s,P,'cNvPr').getAttribute('name') for s in filled],[f'Slide {n} (current)'])
        self.assertEqual(result.saved['resetAt'],[8])

    def test_sections_follow_each_other_with_fixed_spacing(self):
        cfg=validate_config(dict(sections=[dict(name='IRP',slides=list(range(1,14))),dict(name='Research Summary',slides=[14,15])],style=dict(sectionGap=22)),15,960,540)
        positions=layout(cfg,960,540)['groups']
        self.assertAlmostEqual(positions[1]['x'],positions[0]['x']+positions[0]['width']+22)
        self.assertLess(positions[1]['x'],250)
        other=validate_config(dict(sections=[dict(name='IRP',slides=list(range(1,14))),dict(name='Research Summary',slides=[14]),dict(name='End',slides=[15])],style=dict(sectionGap=22)),15,960,540)
        self.assertEqual(layout(other,960,540)['groups'][1]['x'],positions[1]['x'])

    def test_reset_splits_existing_section_without_losing_slides(self):
        cfg=validate_config(dict(resetAt=[8],sections=[dict(name='Motivation',slides=[1,3,8,10])]),15,960,540)
        self.assertEqual(cfg['sections'],[dict(name='Motivation',slides=[1,3]),dict(name='Motivation',slides=[8,10])])
        self.assertEqual(preview_svg(cfg,960,540,8).count('<circle'),2)
        self.assertNotIn('<circle',preview_svg(cfg,960,540,9))

    def test_project_widths_are_checked_independently(self):
        name='Wide project section ' * 2
        cfg=validate_config(dict(resetAt=[8],sections=[dict(name=name,slides=[1]),dict(name=name,slides=[8])]),15,720,540)
        validate_layouts(cfg,720,540)
        export_deck(Deck(self.source),cfg)
        overflowing=validate_config(dict(resetAt=[8],sections=[dict(name='Fine',slides=[1]),dict(name='Wide project section '*4,slides=[8]),dict(name='Another wide section '*4,slides=[9])]),15,960,540)
        with self.assertRaisesRegex(ValueError,'Project 2:.*too wide'):validate_layouts(overflowing,960,540)

    def test_reset_survives_reordering_and_deleted_start_slide(self):
        exported=Deck(export_deck(Deck(self.source),dict(resetAt=[8],sections=[dict(name='Motivation',slides=list(range(1,16)))])))
        presentation=xml(exported.zip.read('ppt/presentation.xml'))
        slide_list=first(presentation,P,'sldIdLst')
        slide_list.removeChild(descendants(slide_list,P,'sldId')[7])
        deleted=Deck(patch_zip(exported.data,{'ppt/presentation.xml':presentation.toxml(encoding='utf-8')}))
        self.assertEqual(deleted.saved['resetAt'],[8])
        self.assertEqual(deleted.saved['sections'][1]['slides'],list(range(8,15)))
        slide_list.insertBefore(slide_list.lastChild,slide_list.firstChild)
        reordered=Deck(patch_zip(exported.data,{'ppt/presentation.xml':presentation.toxml(encoding='utf-8')}))
        self.assertEqual(reordered.saved['resetAt'],[9])

    def test_legacy_settings_and_invalid_resets(self):
        cfg=validate_config(self.config,15,960,540)
        self.assertEqual(cfg['resetAt'],[])
        self.assertEqual(cfg['style']['sectionGap'],18)
        for invalid in [[1],[0],[16],[True],['8'],[8.5],None]:
            with self.assertRaises(ValueError):validate_config(dict(sections=[],resetAt=invalid),15,960,540)
        for invalid in [-1,145,float('nan')]:
            with self.assertRaises(ValueError):validate_config(dict(sections=[],style=dict(sectionGap=invalid)),15,960,540)

    def test_vertical_gap_moves_only_dots_in_preview_and_export(self):
        sections = [dict(name='Motivation', slides=[1,2]), dict(name='Results', slides=[3,4])]
        positions = []
        for gap in [6, 1.5, 0]:
            cfg = validate_config(dict(sections=sections, style=dict(labelDotGap=gap)), 15, 960, 540)
            preview = xml(preview_svg(cfg, 960, 540, 1, crop=True))
            result = Deck(export_deck(Deck(self.source), cfg))
            self.assertEqual(result.saved['style']['labelDotGap'], gap)
            group = managed_groups(xml(result.zip.read(result.paths[0])))[0]
            boxes = {first(s,P,'cNvPr').getAttribute('name'):shape_box(s) for s in descendants(group,P,'sp')}
            label, dot = boxes['Section: Motivation'], boxes['Slide 1 (current)']
            self.assertAlmostEqual(dot['y'] - label['y'] - label['h'], gap, places=3)
            self.assertAlmostEqual(float(preview.getElementsByTagName('circle')[0].getAttribute('cy')),
                                   dot['y'] + dot['h']/2, places=3)
            self.assertAlmostEqual(boxes['Slide 3']['y'], dot['y'])
            positions.append((label, boxes['Section: Results'], dot['x'], boxes['Slide 2']['x']))
        self.assertEqual(positions[0],positions[1])
        self.assertEqual(positions[0],positions[2])

    def test_legacy_setup_exports_one_locked_group_and_can_be_unlocked(self):
        legacy = dict(sections=[dict(name='A',slides=[1,2]),dict(name='B',slides=[3])],style=dict(solid=True))
        locked = Deck(export_deck(Deck(self.source),legacy))
        self.assertEqual(locked.saved['style']['labelDotGap'],6)
        self.assertTrue(locked.saved['style']['lockFooter'])
        for path in locked.paths:
            groups = managed_groups(xml(locked.zip.read(path)))
            self.assertEqual(len(groups),1)
            self.assertFalse(descendants(groups[0],P,'grpSp'))
            locks = descendants(groups[0],A,'grpSpLocks')
            self.assertEqual(len(locks),1)
            self.assertEqual(locks[0].parentNode.localName,'cNvGrpSpPr')
            for key in ['noMove','noResize','noRot','noUngrp','noGrp','noSelect']:
                self.assertEqual(locks[0].getAttribute(key),'1')
        names = [n.getAttribute('name') for n in descendants(managed_groups(xml(locked.zip.read(locked.paths[0])))[0],P,'cNvPr')]
        for name in ['Section: A','Section: B','Slide 1 (current)','Slide 3','Footer top rule',
                     'Footer background','Slide number','Template logo']:
            self.assertIn(name,names)
        cfg = copy.deepcopy(locked.saved)
        cfg['style'].update(lockFooter=False,labelDotGap=2)
        unlocked = Deck(export_deck(locked,cfg))
        self.assertFalse(unlocked.saved['style']['lockFooter'])
        self.assertEqual(unlocked.saved['style']['labelDotGap'],2)
        for path in unlocked.paths:
            groups = managed_groups(xml(unlocked.zip.read(path)))
            self.assertEqual(len(groups),1)
            self.assertFalse(descendants(groups[0],A,'grpSpLocks'))

    def test_invalid_and_oversized_label_gaps(self):
        for style in [dict(labelDotGap=-1),dict(labelDotGap=float('nan')),dict(labelDotGap=True),dict(lockFooter='yes')]:
            with self.assertRaises(ValueError):
                validate_config(dict(sections=[],style=style),15,960,540)
        cfg=validate_config(dict(sections=[dict(name='A',slides=[1])],style=dict(labelDotGap=12)),15,960,540)
        with self.assertRaisesRegex(ValueError,'label-to-dot gap'):
            preview_svg(cfg,960,540,1)
        with self.assertRaisesRegex(ValueError,'label-to-dot gap'):
            export_deck(Deck(self.source),cfg)
        cfg['style']['height']=48
        self.assertIn('<circle',preview_svg(cfg,960,540,1))

if __name__=='__main__':unittest.main(verbosity=2)
