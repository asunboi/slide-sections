"""Template geometry, inherited branding, and additive-export regression checks."""
import unittest
from pathlib import Path
from deck import (A, P, R, REL, EMU, Deck, DEFAULT_STYLE, LOGO_PATH, demo_deck,
                  descendants, first, xml, managed_groups, shape_xml, shape_box,
                  template_geometry, layout, export_deck, validate_config, preview_svg)
from test_deck import patch_zip


def branded_fixture():
    source = Deck(demo_deck())
    geometry = template_geometry(960, 540)
    b = geometry['logo']
    logo = f'<p:pic><p:nvPicPr><p:cNvPr id="70" name="Template mark"/><p:cNvPicPr/><p:nvPr/></p:nvPicPr><p:blipFill><a:blip r:embed="rId2"/></p:blipFill><p:spPr><a:xfrm><a:off x="{round(b["x"]*EMU)}" y="{round(b["y"]*EMU)}"/><a:ext cx="{round(b["w"]*EMU)}" cy="{round(b["h"]*EMU)}"/></a:xfrm></p:spPr></p:pic>'
    b = geometry['number']
    number = shape_xml(71, 'Number placeholder', b['x'], b['y'], b['w'], b['h'], text='1', line='#111111', size=12)
    number = number.replace('<p:nvPr/>','<p:nvPr><p:ph type="sldNum" idx="12"/></p:nvPr>')
    line = geometry['rule']
    rule = shape_xml(72,'Footer rule',line['x'],line['y'],line['w'],.5,fill='#EEEEEE')
    lp = 'ppt/slideLayouts/slideLayout1.xml'
    layout_xml = source.zip.read(lp).decode().replace('</p:spTree>',logo+number+rule+'</p:spTree>').replace('<p:sldLayout ',f'<p:sldLayout xmlns:r="{R}" ',1)
    relpath = 'ppt/slideLayouts/_rels/slideLayout1.xml.rels'
    rels = source.zip.read(relpath).decode().replace('</Relationships>',f'<Relationship Id="rId2" Type="{R}/image" Target="../media/template.png"/></Relationships>')
    slide_number = f'<p:sp><p:nvSpPr><p:cNvPr id="99" name="Slide number"/><p:cNvSpPr/><p:nvPr><p:ph type="sldNum" idx="12"/></p:nvPr></p:nvSpPr><p:spPr/><p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:fld id="{{77F727F4-DBDB-4F1C-B491-313593AFC98F}}" type="slidenum"><a:t>1</a:t></a:fld></a:p></p:txBody></p:sp>'
    changes = {lp:layout_xml,relpath:rels,'ppt/media/template.png':LOGO_PATH.read_bytes()}
    for path in source.paths:
        changes[path] = source.zip.read(path).decode().replace('</p:spTree>',slide_number+'</p:spTree>')
    return Deck(patch_zip(source.data,changes))


class TemplateTests(unittest.TestCase):
    def test_reference_measurements_and_inherited_number(self):
        deck=branded_fixture()
        self.assertAlmostEqual(deck.defaults['height'],41.8572,places=4)
        self.assertEqual(deck.defaults['bottom'],0)
        self.assertFalse(deck.defaults['solid'])
        assets=deck.footer_assets[0]
        self.assertAlmostEqual(assets['number']['x'],11235266/EMU)
        self.assertEqual(assets['logo']['w'],37)
        cfg=validate_config(dict(sections=[dict(name='Research Summary',slides=[1])],style=deck.defaults),15,960,540)
        boxes=layout(cfg,960,540,1,assets)
        self.assertGreater(boxes['groups'][0]['x'],assets['logo']['x']+assets['logo']['w'])
        self.assertLess(boxes['right'],assets['number']['x'])
        self.assertGreater(boxes['groups'][0]['labelY'],assets['rule']['y'])
        self.assertLess(boxes['groups'][0]['dotY']+cfg['style']['dotSize'],540)

    def test_template_logo_number_and_line_are_not_duplicated(self):
        deck=branded_fixture()
        result=Deck(export_deck(deck,dict(sections=[dict(name='Research Summary',slides=[1])],style=deck.defaults)))
        self.assertEqual(deck.zip.namelist(),result.zip.namelist())
        for name in deck.zip.namelist():
            if name!=deck.paths[0]:self.assertEqual(deck.zip.read(name),result.zip.read(name),name)
        doc=xml(result.zip.read(result.paths[0]));group=managed_groups(doc)[0]
        self.assertEqual(descendants(group,P,'pic'),[])
        self.assertEqual(descendants(group,A,'fld'),[])
        self.assertFalse(any(n.getAttribute('name')=='Footer top rule' for n in descendants(group,P,'cNvPr')))
        group.parentNode.removeChild(group)
        self.assertEqual(xml(deck.zip.read(deck.paths[0])).documentElement.toxml(),doc.documentElement.toxml())

    def test_missing_branding_added_to_all_slides_with_one_shared_asset(self):
        deck=Deck(demo_deck())
        result=Deck(export_deck(deck,dict(resetAt=[8],sections=[dict(name='Motivation',slides=[1,2,3])],style=DEFAULT_STYLE)))
        for number,path in enumerate(result.paths,1):
            group=managed_groups(xml(result.zip.read(path)))[0]
            self.assertEqual(len(descendants(group,P,'pic')),1)
            field=first(group,A,'fld')
            self.assertEqual(field.getAttribute('type'),'slidenum')
            self.assertEqual(first(field,A,'t').firstChild.data,str(number))
            if number>3:
                self.assertFalse(any(n.getAttribute('name').startswith('Section:') for n in descendants(group,P,'cNvPr')))
        self.assertEqual(len([n for n in result.zip.namelist() if n.startswith('ppt/media/slide-sections-logo-')]),1)
        self.assertIn(b'Extension="png"',result.zip.read('[Content_Types].xml'))
        again=Deck(export_deck(result,result.saved))
        self.assertEqual(result.zip.namelist(),again.zip.namelist())
        for path in result.paths:
            self.assertEqual(len(managed_groups(xml(again.zip.read(path)))),1)
            rp=path.replace('slides/','slides/_rels/')+'.rels'
            self.assertEqual(result.zip.read(rp),again.zip.read(rp))

    def test_numbering_offset_and_branding_without_navigation(self):
        deck=Deck(demo_deck())
        pres=xml(deck.zip.read('ppt/presentation.xml'));pres.documentElement.setAttribute('firstSlideNum','10')
        deck=Deck(patch_zip(deck.data,{'ppt/presentation.xml':pres.toxml()}))
        result=Deck(export_deck(deck,dict(sections=[])))
        self.assertEqual(first(first(managed_groups(xml(result.zip.read(result.paths[0])))[0],A,'fld'),A,'t').firstChild.data,'10')
        self.assertEqual(first(first(managed_groups(xml(result.zip.read(result.paths[14])))[0],A,'fld'),A,'t').firstChild.data,'24')

    def test_background_and_previews_respect_original_branding(self):
        deck=branded_fixture();assets=deck.footer_assets[0]
        cfg=validate_config(dict(sections=[dict(name='Motivation',slides=[1])],style={**deck.defaults,'solid':True}),15,960,540)
        result=Deck(export_deck(deck,cfg))
        group=managed_groups(xml(result.zip.read(result.paths[0])))[0]
        background=next(s for s in descendants(group,P,'sp') if first(s,P,'cNvPr').getAttribute('name')=='Footer background')
        box=shape_box(background)
        self.assertGreater(box['x'],assets['logo']['x']+assets['logo']['w'])
        self.assertLess(box['x']+box['w'],assets['number']['x'])
        self.assertGreater(box['y'],assets['rule']['y'])
        overlay=preview_svg(cfg,960,540,1,assets=assets)
        strip=preview_svg(cfg,960,540,1,crop=True,assets=assets)
        self.assertNotIn('<image',overlay)
        self.assertIn('<image',strip)
        self.assertEqual(strip.count('<circle'),1)

    def test_removing_app_branding_keeps_original_content(self):
        original=Deck(demo_deck())
        branded=Deck(export_deck(original,dict(sections=[])))
        cleaned=Deck(export_deck(branded,dict(sections=[],style={'logo':False,'slideNumbers':False}),allow_empty=True))
        for path in original.paths:
            self.assertEqual(managed_groups(xml(cleaned.zip.read(path))),[])
            self.assertEqual(xml(original.zip.read(path)).documentElement.toxml(),xml(cleaned.zip.read(path)).documentElement.toxml())

if __name__=='__main__':unittest.main(verbosity=2)
