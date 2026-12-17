"""Round trips through the slide editor and its native chart / animation output."""
import base64
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

from builds import click_map, visibility, child
from deck import Deck, DEFAULT_STYLE, LOGO_PATH, P, A, first, descendants, text_of, xml, managed_groups, demo_deck
from plots import X, patch_workbook
from studio import example, inspect_slide, apply_workspace, export_project, proof_copy, image_for, repack


class StudioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source=example()

    def setUp(self):
        self.d=Deck(self.source)
        self.changes={}
        self.workspace=dict(fingerprint=self.d.info()['fingerprint'],slides={'3':self.changes})
        self.project=dict(workspace=self.workspace,footers=False)

    def result(self):
        return Deck(export_project(self.d,self.project))

    def objects(self,d,n=3):
        return {o['id']:o for o in inspect_slide(d,n)['objects']}

    def test_no_edit_is_identical(self):
        self.assertEqual(export_project(self.d,{'footers':False}),self.source)

    def test_edited_slide_retains_original_timing_and_untouched_parts(self):
        self.changes['2']=dict(text='A < B & "test"',bold=False,ink='#AB0988',x=99)
        result=self.result()
        title=self.objects(result)[2]
        self.assertEqual((title['text'],title['ink'],title['x'],title['bold']),('A < B & "test"','#AB0988',99,False))
        for path in self.d.zip.namelist():
            if path!=self.d.paths[2]:
                self.assertEqual(self.d.zip.read(path),result.zip.read(path),path)
        for d in [self.d,result]:
            self.assertEqual(len(d.paths),15)
        original,after=[first(d.part(d.paths[2]),P,'timing').toxml() for d in (self.d,result)]
        self.assertEqual(original,after)

    def test_separate_build_states(self):
        for i,shown in enumerate([{12},{12,13},{12,13,14}]):
            proof=Deck(proof_copy(self.d,self.project,3,i))
            self.assertEqual(len(proof.slides),1)
            self.assertEqual(set(self.objects(proof,1))&{12,13,14},shown)
            self.assertFalse(first(proof.part(proof.paths[0]),P,'timing'))
        self.assertEqual(len(inspect_slide(self.d,3)['steps']),3)

    def test_add_one_click_annotation(self):
        self.changes['15']=dict(add='text',text='Only click one',start=1,end=2,x=2,y=4,w=200,h=30)
        self.project.update(footers=True,sections=[dict(name='Motivation',slides=[1,2,3,4,5])],style=DEFAULT_STYLE)
        result=self.result()
        steps=inspect_slide(result,3)['steps']
        self.assertEqual([visibility(steps,i)[15] for i in range(3)],[False,True,False])
        self.assertEqual(len(result.paths),15)
        self.assertEqual(self.objects(result)[15]['text'],'Only click one')
        doc=result.part(result.paths[2])
        ids=[n.getAttribute('id') for n in descendants(doc,P,'cTn')]
        self.assertEqual(len(ids),len(set(ids)))
        self.assertEqual(len(managed_groups(doc)),1)
        self.assertTrue(first(doc,A,'grpSpLocks'))

    def test_new_sequence_and_exit(self):
        self.workspace['slides']={'1':{'2':dict(start=1,end=2)}}
        result=self.result()
        steps=inspect_slide(result,1)['steps']
        self.assertEqual([visibility(steps,i)[2] for i in range(3)],[False,True,False])

    def test_existing_effects_are_protected(self):
        self.changes['13']=dict(start=2)
        with self.assertRaisesRegex(ValueError,'effects'):self.result()
        self.changes.clear()
        self.changes['2']=dict(start=5)
        with self.assertRaisesRegex(ValueError,'consecutive'):self.result()

    def test_chart_values_in_workbook_and_cache(self):
        self.changes['12']=dict(chart=dict(values=[[4,10,25,81,20,10,7]],colors={'0':'#FF3355'},
                                            min=-5,max=120,fontSize=17,labels=True),h=241)
        result=self.result()
        a=self.objects(result)[12]
        self.assertEqual(a['h'],241)
        p=a['plot']
        self.assertEqual([p['min'],p['max'],p['fontSize'],p['labels']],[-5,120,17,True])
        self.assertEqual(p['series'][0]['values'][3],81)
        self.assertEqual(p['series'][0]['color'],'#FF3355')
        with zipfile.ZipFile(io.BytesIO(result.zip.read('ppt/embeddings/figure1.xlsx'))) as z:
            sheet=xml(z.read('xl/worksheets/sheet1.xml'))
            self.assertEqual([text_of(t) for t in descendants(sheet,X,'v')][3],'81')
        self.assertEqual(result.zip.read('ppt/embeddings/figure2.xlsx'),self.d.zip.read('ppt/embeddings/figure2.xlsx'))
        self.changes['12']['chart']['max']=-8
        with self.assertRaisesRegex(ValueError,'maximum'):self.result()

    def test_protect_formula_cells(self):
        book=io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(self.d.zip.read('ppt/embeddings/figure1.xlsx'))) as src,zipfile.ZipFile(book,'w') as out:
            for name in src.namelist():
                raw=src.read(name)
                if name.endswith('sheet1.xml'):raw=raw.replace(b'<v>10</v>',b'<f>2*5</f><v>10</v>')
                out.writestr(name,raw)
        with self.assertRaisesRegex(ValueError,'formula'):
            patch_workbook(book.getvalue(),[('Data!$B$2:$B$8',list(range(7)))])

    def test_insert_replace_crop_and_keep_source_private(self):
        raw=LOGO_PATH.read_bytes()
        data='data:image/png;base64,'+base64.b64encode(raw).decode()
        self.changes['15']=dict(add='image',image=data,source='private code',x=10,y=13,w=33,h=20,crop={'l':6})
        result=self.result()
        self.assertEqual(image_for(result,3,15),(raw,'image/png'))
        self.assertNotIn(b'private code',result.zip.read(result.paths[2]))
        self.assertEqual(self.objects(result)[15]['crop']['l'],6)
        updated=apply_workspace(result,dict(fingerprint=result.info()['fingerprint'],slides={'3':{'15':dict(image=data,crop={'r':20})}}))
        self.assertEqual(self.objects(updated)[15]['crop']['r'],20)
        self.changes['15']['crop']={'r':50,'l':60}
        with self.assertRaisesRegex(ValueError,'visible'):self.result()

    def test_insert_new_column_chart(self):
        self.changes['15']=dict(add='chart',kind='bar',table=[['Name','Yield'],['A',5],['B',7]],x=12,y=21,w=280,h=240)
        p=self.objects(self.result())[15]['plot']
        self.assertEqual(p['categories'],['A','B'])
        self.assertEqual(p['kind'],'bar')
        self.assertEqual(p['series'][0]['values'],[5,7])

    def test_reject_stale_or_unknown_commands(self):
        self.changes['400']=dict(text='Changed')
        with self.assertRaisesRegex(ValueError,'not found'):self.result()
        self.workspace['fingerprint']='different'
        with self.assertRaisesRegex(ValueError,'original'):self.result()

    def test_cli_roundtrip(self):
        app=Path(__file__).with_name('app.py')
        with tempfile.TemporaryDirectory() as temp:
            src=Path(temp)/'source.pptx'
            dest=Path(temp)/'out.pptx'
            src.write_bytes(self.source)
            cmd=[sys.executable,'-B',str(app),'--input',str(src)]
            inspected=json.loads(subprocess.check_output(cmd+['--inspect','3']))
            self.assertEqual(inspected['fingerprint'],self.workspace['fingerprint'])
            self.changes['2']=dict(text='Changed via CLI')
            setup=src.with_suffix('.json')
            setup.write_text(json.dumps(self.project))
            subprocess.run(cmd+['--project',str(setup),'--output',str(dest)],check=True,capture_output=True)
            self.assertEqual(self.objects(Deck(dest.read_bytes()))[2]['text'],'Changed via CLI')
            self.assertEqual(src.read_bytes(),self.source)


if __name__=='__main__':
    unittest.main()
