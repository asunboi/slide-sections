"""Local slide object model. All changes address existing slide numbers and shape IDs."""
import base64
import copy
import hashlib
import io
import posixpath
import re
import zipfile
from html import escape

from deck import (A,P,R,REL,EMU,Deck,descendants,first,managed_groups,shape_xml,
                  text_of,xml,export_deck,demo_deck)
from builds import children,child,element,insert,fragment,click_map,append_visibility,visibility,main_sequence
from plots import C,number,color,string,paint,extract_chart,apply_chart,new_chart

CT='http://schemas.openxmlformats.org/package/2006/content-types'
TAGS=('sp','pic','cxnSp','grpSp','graphicFrame')
EDIT_KEYS={'x','y','w','h','text','font','size','bold','ink','fill','align','crop','image','chart',
           'add','name','table','kind','start','end','source','hidden','line'}
MIME={'png':'image/png','jpg':'image/jpeg','jpeg':'image/jpeg','gif':'image/gif','webp':'image/webp'}


def meta(n):
    return child(next(iter(children(n)),None),'cNvPr')


def shapes(doc):
    skip=managed_groups(doc)
    def walk(tree,parent):
        for n in children(tree):
            if n.localName not in TAGS or n in skip:continue
            m=meta(n)
            if not m or not m.getAttribute('id').isdigit():continue
            sid=int(m.getAttribute('id'))
            yield sid,n,parent
            if n.localName=='grpSp':yield from walk(n,sid)
    return walk(first(doc,P,'spTree'),None)


def transform(n):
    return child(child(n,'spPr') or child(n,'grpSpPr') or n,'xfrm')


def inherited(deck,path,n):
    ph=first(n,P,'ph')
    if not ph:return None
    for kind in ('slideLayout','slideMaster'):
        path=next((r['target'] for r in deck.relationships(path) if r['type']==kind),None)
        if not path or path not in deck.zip.namelist():break
        for s in descendants(deck.part(path),P,'sp'):
            q=first(s,P,'ph')
            if not q:continue
            match=(ph.getAttribute('idx') or '0')==(q.getAttribute('idx') or '0')
            if kind=='slideMaster':match=(ph.getAttribute('type') or 'body')==(q.getAttribute('type') or 'body')
            if match:
                if transform(s):return transform(s)
                ph=q
                break


def box(tr,group=False):
    off=child(tr,'chOff' if group else 'off')
    ext=child(tr,'chExt' if group else 'ext')
    if not off or not ext:return None
    return dict(x=int(off.getAttribute('x'))/EMU,y=int(off.getAttribute('y'))/EMU,
                w=int(ext.getAttribute('cx'))/EMU,h=int(ext.getAttribute('cy'))/EMU)


def target(deck,path,node,kind):
    tag=first(node,C,'chart') if kind=='chart' else first(node,A,'blip')
    if tag:
        rid=tag.getAttributeNS(R,'id' if kind=='chart' else 'embed')
        return next((r['target'] for r in deck.relationships(path) if r['id']==rid and r['type']==kind
                     and r['target'] in deck.zip.namelist()),None)


def image_for(deck,n,sid):
    path=deck.paths[n-1]
    node=next((s for i,s,_ in shapes(deck.part(path)) if i==sid and s.localName=='pic'),None)
    source=target(deck,path,node,'image') if node else None
    mime=MIME.get(source.split('.')[-1].lower()) if source else None
    if mime:return deck.zip.read(source),mime
    return None,None


def rgb(prop):
    c=child(child(prop,'solidFill'),'srgbClr')
    if c and re.fullmatch('[0-9a-fA-F]{6}',c.getAttribute('val')):return '#'+c.getAttribute('val')


def contents(body):
    return '\n'.join(''.join('\n' if r.localName=='br' else ''.join(text_of(t) for t in descendants(r,A,'t'))
                             for r in children(p)) for p in children(body,'p'))


def inspect_slide(deck,n):
    if type(n)!=int or not 1<=n<=len(deck.paths):raise ValueError('Choose a slide in this presentation.')
    path=deck.paths[n-1]
    doc=deck.part(path)
    steps,_,warnings=click_map(doc)
    objects=[]
    for sid,s,parent in shapes(doc):
        tr=transform(s) or inherited(deck,path,s)
        ph=first(s,P,'ph') if s.localName=='sp' else None
        role=ph.getAttribute('type') if ph else ''
        title=role in ('ctrTitle','title') or meta(s).getAttribute('name').lower().startswith('title')
        loc=box(tr)
        prop=child(s,'spPr')
        body=child(s,'txBody')
        text=contents(body)
        kind={'pic':'image','grpSp':'group','cxnSp':'line','graphicFrame':'frame'}.get(s.localName,'text' if text else 'shape')
        obj=dict(id=sid,name=meta(s).getAttribute('name') or f'Object {sid}',type=kind,parent=parent,
                 hidden=meta(s).getAttribute('hidden') in ('true','1'),title=title,role=role,
                 **(loc or dict(x=24,y=24 if title else 95,w=deck.width-48,h=60)))
        if not loc:obj['estimated']=True
        if tr:obj['rotation']=float(tr.getAttribute('rot') or 0)/60000
        if kind=='group':obj['inner']=box(tr,True) or loc
        if kind=='image':
            source=target(deck,path,s,'image')
            obj['imageType']=source.split('.')[-1].lower() if source else ''
            crop=child(child(s,'blipFill'),'srcRect')
            obj['crop']={k:int(crop.getAttribute(k) or 0)/1000 if crop else 0 for k in 'ltrb'}
        if kind=='frame':
            cpath=target(deck,path,s,'chart')
            if cpath:
                obj['type']='chart'
                try:obj['plot']=extract_chart(deck,cpath)
                except (ValueError,AttributeError,KeyError,IndexError):warnings.append('A chart can only be moved or resized.')
            elif first(s,A,'tbl'):obj['type']='table'
        if prop:
            obj['fill']=rgb(prop)
            obj['line']=rgb(child(prop,'ln'))
            geom=child(prop,'prstGeom')
            if geom:obj['geometry']=geom.getAttribute('prst')
        if body:
            rp=first(body,A,'rPr')
            pp=first(body,A,'pPr')
            latin=child(rp,'latin')
            obj.update(text=text,font=latin.getAttribute('typeface') if latin else 'Arial',
                       size=int(rp.getAttribute('sz'))/100 if rp and rp.getAttribute('sz').isdigit() else 32 if title else 18,
                       bold=rp.getAttribute('b') in ('1','true') if rp else title,ink=rgb(rp) or '#14181C',
                       align=pp.getAttribute('algn') if pp and pp.hasAttribute('algn') else 'ctr' if title else 'l',
                       readOnlyText=bool(first(body,A,'fld')))
        objects.append(obj)
    return dict(number=n,slideId=deck.slide_ids[n-1],objects=objects,steps=steps,warnings=warnings,
                canExtend=bool(main_sequence(doc)) or not first(doc,P,'timing'),
                background=rgb(first(doc,P,'bgPr')) or '#ffffff',
                nextId=1+max([int(m.getAttribute('id')) for m in descendants(doc,P,'cNvPr') if m.getAttribute('id').isdigit()]+[1]))


def set_text(body,value):
    """Keep unchanged runs, paragraph styles and hyperlinks. New paragraphs inherit the last style."""
    if first(body,A,'fld'):raise ValueError('PowerPoint fields cannot be replaced with plain text.')
    if contents(body)==value:return
    doc=body.ownerDocument
    paragraphs=children(body,'p')
    lines=string(value).split('\n')
    for i,line in enumerate(lines):
        if i<len(paragraphs):p=paragraphs[i]
        else:
            p=body.appendChild(element(doc,A,'a:p'))
            if paragraphs and child(paragraphs[-1],'pPr'):p.appendChild(child(paragraphs[-1],'pPr').cloneNode(True))
        runs=children(p,'r')
        if not runs:
            r=insert(p,element(doc,A,'a:r'),('endParaRPr',))
            if paragraphs:
                ref=first(paragraphs[-1],A,'rPr')
                if ref:r.appendChild(ref.cloneNode(True))
            runs=[r]
        for br in children(p,'br'):p.removeChild(br)
        # Preserve formatting at both ends for a change inside a mixed-format paragraph.
        original=''.join(text_of(t) for t in descendants(p,A,'t'))
        prefix=0
        while prefix<min(len(original),len(line)) and original[prefix]==line[prefix]:prefix+=1
        tail=0
        while tail<min(len(original),len(line))-prefix and original[-1-tail]==line[-1-tail]:tail+=1
        offset=0
        for j,r in enumerate(runs):
            t=child(r,'t') or r.appendChild(element(doc,A,'a:t'))
            old=text_of(t)
            end=offset+len(old)
            part=old[:max(0,prefix-offset)]
            if offset<=prefix<end or (prefix==len(original) and j==len(runs)-1):
                part+=line[prefix:len(line)-tail]
            if end>len(original)-tail:part+=old[max(0,len(original)-tail-offset):]
            offset=end
            while t.firstChild:t.removeChild(t.firstChild)
            t.appendChild(doc.createTextNode(part))
    for p in paragraphs[len(lines):]:body.removeChild(p)


def edit_text(doc,s,a):
    body=child(s,'txBody')
    if not body:raise ValueError('Choose a text object to change type.')
    if 'text' in a:set_text(body,string(a['text']))
    for p in children(body,'p'):
        if 'align' in a:
            if a['align'] not in ('l','ctr','r'):raise ValueError('Choose left, center or right alignment.')
            pp=child(p,'pPr') or insert(p,element(doc,A,'a:pPr'),('r','br','endParaRPr','fld'))
            pp.setAttribute('algn',a['align'])
        if not set(a)&{'font','size','bold','ink'}:continue
        for r in children(p,'r'):
            rp=child(r,'rPr') or insert(r,element(doc,A,'a:rPr'),('t',))
            if 'font' in a:
                latin=child(rp,'latin') or insert(rp,element(doc,A,'a:latin'),('ea','cs','sym','hlinkClick','hlinkMouseOver','rtl','extLst'))
                latin.setAttribute('typeface',string(a['font'],100))
            if 'size' in a:rp.setAttribute('sz',str(round(number(a['size'],1,400)*100)))
            if 'bold' in a:rp.setAttribute('b','1' if a['bold'] else '0')
            if 'ink' in a:paint(rp,a['ink'],('effectLst','effectDag','highlight','uLn','uLnTx','uFill','uFillTx','latin','ea','cs','sym','hlinkClick','hlinkMouseOver','rtl','extLst'))


def move(deck,path,doc,s,a):
    tr=transform(s)
    if not tr:
        old=inherited(deck,path,s)
        tr=doc.importNode(old,True) if old else element(doc,A,'a:xfrm')
        prop=child(s,'spPr') or child(s,'grpSpPr')
        if not prop:raise ValueError('This object has no editable frame.')
        prop.insertBefore(tr,prop.firstChild)
    for tag,fields in [('off',{'x':'x','y':'y'}),('ext',{'w':'cx','h':'cy'})]:
        block=child(tr,tag)
        if not block:
            block=insert(tr,element(doc,A,'a:'+tag),('ext','chOff','chExt'))
        for key,attr in fields.items():
            if key in a:block.setAttribute(attr,str(round(number(a[key],-20000 if tag=='off' else 0,20000)*EMU)))
            if not block.hasAttribute(attr):raise ValueError('Specify the full position and size for this object.')


def package_part(deck,changed,path,data,mime):
    changed[path]=data
    ct='[Content_Types].xml'
    types=xml(changed.get(ct) or deck.zip.read(ct))
    types.documentElement.appendChild(element(types,CT,'Override',PartName='/'+path,ContentType=mime))
    changed[ct]=types.toxml(encoding='UTF-8')


def relationship(deck,changed,path,target_path,kind):
    rel=posixpath.join(posixpath.dirname(path),'_rels',posixpath.basename(path)+'.rels')
    rels=xml(changed.get(rel) or (deck.zip.read(rel) if rel in deck.zip.namelist() else f'<Relationships xmlns="{REL}"/>'))
    taken={n.getAttribute('Id') for n in descendants(rels,REL,'Relationship')}
    index=1
    while 'rId'+str(index) in taken:index+=1
    rid='rId'+str(index)
    rels.documentElement.appendChild(element(rels,REL,'Relationship',Id=rid,Type=R+'/'+kind,Target=posixpath.relpath(target_path,posixpath.dirname(path))))
    changed[rel]=rels.toxml(encoding='UTF-8')
    return rid


def place_image(deck,path,changed,s,uri):
    m=re.fullmatch(r'data:image/(png|jpeg);base64,([A-Za-z0-9+/=]+)',uri)
    if not m or len(uri)>32*1024**2:raise ValueError('Use a PNG or JPEG under 24 MB.')
    raw=base64.b64decode(m[2],validate=True)
    if not raw.startswith(b'\x89PNG\r\n\x1a\n' if m[1]=='png' else b'\xff\xd8\xff'):
        raise ValueError('Invalid picture.')
    media='ppt/media/figure-'+hashlib.sha256(raw).hexdigest()[:24]+'.'+m[1]
    if media not in changed and media not in deck.zip.namelist():
        package_part(deck,changed,media,raw,MIME[m[1]])
    rid=relationship(deck,changed,path,media,'image')
    blip=first(s,A,'blip')
    if not blip:raise ValueError('Choose a picture to replace.')
    if blip.hasAttributeNS(R,'link'):blip.removeAttributeNS(R,'link')
    if child(blip,'extLst'):blip.removeChild(child(blip,'extLst'))
    blip.setAttributeNS(R,'r:embed',rid)


def create(deck,path,doc,sid,a,changed):
    tag=a['add']
    name=escape(string(a.get('name',tag.title()),150),quote=True)
    if tag in ('text','rect','ellipse'):
        return fragment(doc,shape_xml(sid,a.get('name',tag.title()),0,0,100,30,
                kind='ellipse' if tag=='ellipse' else 'rect',text='' if tag=='text' else None,line='#14181C'))
    nv=f'<p:cNvPr id="{sid}" name="{name}"/>'
    tr='<a:off x="0" y="0"/><a:ext cx="1270000" cy="1270000"/>'
    if tag=='image' and a.get('image'):
        return fragment(doc,f'<p:pic><p:nvPicPr>{nv}<p:cNvPicPr/><p:nvPr/></p:nvPicPr><p:blipFill><a:blip/><a:stretch><a:fillRect/></a:stretch></p:blipFill><p:spPr><a:xfrm>{tr}</a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr></p:pic>')
    if tag=='chart':
        chart,book=new_chart(a['table'],a['kind'])
        k=1
        while True:
            cp=f'ppt/charts/figure{k}.xml'
            bp=f'ppt/embeddings/figure{k}.xlsx'
            if all(p not in changed and p not in deck.zip.namelist() for p in (cp,bp,f'ppt/charts/_rels/figure{k}.xml.rels')):break
            k+=1
        package_part(deck,changed,cp,chart,'application/vnd.openxmlformats-officedocument.drawingml.chart+xml')
        package_part(deck,changed,bp,book,'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        relationship(deck,changed,cp,bp,'package')
        rid=relationship(deck,changed,path,cp,'chart')
        if a.get('chart'):
            class Parts:
                zip=type('Store',(),{'read':lambda _,p:changed[p]})()
                def part(self,p):return xml(changed[p])
                def relationships(self,p):return [dict(id='rId1',type='package',target=bp)]
            edits={}
            apply_chart(Parts(),cp,a['chart'],edits)
            changed.update(edits)
        return fragment(doc,f'<p:graphicFrame><p:nvGraphicFramePr>{nv}<p:cNvGraphicFramePr/><p:nvPr/></p:nvGraphicFramePr><p:xfrm>{tr}</p:xfrm><a:graphic><a:graphicData uri="{C}"><c:chart xmlns:c="{C}" r:id="{rid}"/></a:graphicData></a:graphic></p:graphicFrame>')
    raise ValueError('Choose an image, text box, shape, or native chart.')


def modify_slide(deck,n,patches,changed):
    path=deck.paths[n-1]
    doc=xml(deck.zip.read(path))
    for prefix,ns in [('a',A),('p',P),('r',R)]:doc.documentElement.setAttribute('xmlns:'+prefix,ns)
    tree=first(doc,P,'spTree')
    nodes={str(sid):s for sid,s,_ in shapes(doc)}
    used={m.getAttribute('id') for m in descendants(doc,P,'cNvPr')}
    original=click_map(doc)[0]
    animated={e['id'] for step in original for e in step}
    events=[]
    if not isinstance(patches,dict) or len(patches)>5000:raise ValueError('Invalid slide edit list.')
    for key,a in patches.items():
        if not re.fullmatch('[1-9][0-9]{0,8}',key) or not isinstance(a,dict) or set(a)-EDIT_KEYS:
            raise ValueError('Unknown object or editing command.')
        sid=int(key)
        if any(type(a[k])!=bool for k in ('bold','hidden') if k in a):
            raise ValueError('Visibility and bold settings must be boolean.')
        if 'source' in a:string(a['source'],500000)
        if 'name' in a:string(a['name'],150)
        if 'add' in a:
            if not {'x','y','w','h'} <= set(a):
                raise ValueError('New objects need x, y, w and h in points.')
            if key in used:raise ValueError('This object ID is already in use.')
            s=create(deck,path,doc,sid,a,changed)
            insert(tree,s,('extLst',))
        else:
            s=nodes.get(key)
            if not s:raise ValueError(f'Object {sid} was not found on slide {n}.')
        if set(a)&set('xywh'):move(deck,path,doc,s,a)
        if set(a)&{'font','size','bold','text','ink','align'}:edit_text(doc,s,a)
        if 'fill' in a or 'line' in a:
            prop=child(s,'spPr')
            if not prop:raise ValueError('This frame cannot be recolored.')
            if 'fill' in a:paint(prop,a['fill'])
            if 'line' in a:
                line=child(prop,'ln') or insert(prop,element(doc,A,'a:ln'),('effectLst','effectDag','scene3d','sp3d','extLst'))
                paint(line,a['line'],('prstDash','custDash','round','bevel','miter','headEnd','tailEnd','extLst'))
        if 'image' in a or 'crop' in a:
            if s.localName!='pic':raise ValueError('Choose an image for picture edits.')
            if 'image' in a:place_image(deck,path,changed,s,a['image'])
            if 'crop' in a:
                crops={k:number(a['crop'].get(k,0),-500,99) for k in 'ltrb'}
                if crops['l']+crops['r']>=100 or crops['t']+crops['b']>=100:raise ValueError('Keep part of the picture visible.')
                prop=child(s,'blipFill')
                rect=child(prop,'srcRect') or insert(prop,element(doc,A,'a:srcRect'),('tile','stretch'))
                for k,v in crops.items():rect.setAttribute(k,str(round(v*1000)))
        if 'hidden' in a:meta(s).setAttribute('hidden','1' if a['hidden'] else '0')
        if 'chart' in a and 'add' not in a:
            part=target(deck,path,s,'chart')
            if not part:raise ValueError('Choose a native chart for this edit.')
            apply_chart(deck,part,a['chart'],changed)
        start,end=a.get('start',0),a.get('end',0)
        if any(type(i)!=int or not 0<=i<=10000 for i in (start,end)) or end and end<=start:
            raise ValueError('An exit must follow the entrance.')
        if (start or end) and sid in animated:
            raise ValueError('This object already has effects. Its native timing is preserved.')
        if start:events.append((start,sid,True))
        if end:events.append((end,sid,False))
    append_visibility(doc,events)
    changed[path]=doc.toxml(encoding='UTF-8')


def repack(deck,changed):
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        z.comment=deck.zip.comment
        for item in deck.zip.infolist():
            name=item.filename
            z.writestr(copy.copy(item),changed[name] if name in changed else deck.zip.read(name))
        for path,raw in changed.items():
            if path not in deck.zip.namelist():z.writestr(path,raw)
    return out.getvalue()


def apply_workspace(deck,workspace):
    if workspace is None:return deck
    if not isinstance(workspace,dict) or not isinstance(workspace.get('slides'),dict):
        raise ValueError('Use a slide editing project JSON file.')
    if workspace.get('fingerprint')!=hashlib.sha256(deck.data).hexdigest():
        raise ValueError('Open the original PowerPoint used for this project. The file has changed.')
    changed={}
    for key,patches in workspace['slides'].items():
        if not key.isdigit() or not 1<=int(key)<=len(deck.paths):raise ValueError('This slide is missing.')
        modify_slide(deck,int(key),patches,changed)
    return Deck(repack(deck,changed),deck.filename) if changed else deck


def export_project(deck,project):
    deck=apply_workspace(deck,project.get('workspace'))
    if project.get('footers',True) is False:return deck.data
    return export_deck(deck,project,allow_empty=bool(project.get('workspace',{}).get('slides')))


def proof_copy(deck,project,n,step):
    """Limit only a temporary render to one slide and a specific build."""
    if type(n)!=int or not 1<=n<=len(deck.paths):raise ValueError('Choose a slide.')
    edited=Deck(export_project(deck,project))
    path=edited.paths[n-1]
    d=edited.part(path)
    steps,_,_=click_map(d)
    if step is not None:
        if type(step)!=int or not 0<=step<len(steps):raise ValueError('Choose an existing click.')
        state=visibility(steps,step)
        for sid,s,_ in list(shapes(d)):
            if not state.get(sid,True):s.parentNode.removeChild(s)
    for node in descendants(d,P,'timing'):node.parentNode.removeChild(node)
    # A one-page PDF would otherwise resolve all automatic slide numbers to 1.
    for field in descendants(d,A,'fld'):
        if field.getAttribute('type').lower()=='slidenum':
            run=element(d,A,'a:r')
            if child(field,'rPr'):run.appendChild(child(field,'rPr').cloneNode(True))
            run.appendChild(element(d,A,'a:t')).appendChild(d.createTextNode(str(edited.first_slide_number+n-1)))
            field.parentNode.replaceChild(run,field)
    d.documentElement.setAttribute('show','1')
    pres=edited.presentation
    ids=child(pres.documentElement,'sldIdLst')
    for i,node in enumerate(children(ids,'sldId'),1):
        if n!=i:ids.removeChild(node)
    pres.documentElement.setAttribute('firstSlideNum',str(edited.first_slide_number+n-1))
    return repack(edited,{path:d.toxml(encoding='UTF-8'),'ppt/presentation.xml':pres.toxml(encoding='UTF-8')})


def example():
    deck=Deck(demo_deck())
    patches={str(i):{'hidden':True} for i in range(6,10)}
    patches.update({'2':dict(text='The two groups peak at different times',size=31,bold=True,align='ctr',y=32),
                    '3':dict(text='Response (%) over six hours',align='ctr',y=91,size=18),
                    '10':dict(add='text',name='Group A heading',text='Group A',bold=True,align='ctr',size=21,x=60,y=153,w=385,h=32),
                    '11':dict(add='text',name='Group B heading',text='Group B',bold=True,align='ctr',size=21,x=525,y=153,w=385,h=32,start=1),
                    '14':dict(add='text',name='Peak annotation',text='Group B peaks two hours later',size=19,align='ctr',bold=True,ink='#1D654D',x=200,y=451,w=560,h=32,start=2)})
    for i,vals in enumerate([[10,30,79,61,38,25,15],[8,11,18,36,82,57,39]]):
        table=[['Time',('Group B' if i else 'Group A')]]+[[str(k)+' h',v] for k,v in enumerate(vals)]
        patches[str(12+i)]=dict(add='chart',kind='line',name=table[0][1],x=525 if i else 60,y=214 if i else 189,
                               w=385,h=208 if i else 233,table=table,start=i,chart={'max':100,'min':0,'fontSize':14,'colors':{'0':'#C3612E' if i else '#236F98'}})
    changed={}
    modify_slide(deck,3,patches,changed)
    sample=xml(changed[deck.paths[2]])
    for sid,s,_ in list(shapes(sample)):
        if sid in range(6,10):s.parentNode.removeChild(s)
    changed[deck.paths[2]]=sample.toxml(encoding='UTF-8')
    theme='ppt/theme/theme1.xml'
    package_part(deck,changed,theme,sample_theme(),'application/vnd.openxmlformats-officedocument.theme+xml')
    relationship(deck,changed,'ppt/slideMasters/slideMaster1.xml',theme,'theme')
    relationship(deck,changed,'ppt/presentation.xml',theme,'theme')
    return repack(deck,changed)


def sample_theme():
    """Minimal DrawingML theme for the built-in demonstration deck."""
    palette={'dk1':'14181C','lt1':'FFFFFF','dk2':'19382D','lt2':'F0F4F0',
             'accent1':'236F98','accent2':'C3612E','accent3':'34856B','accent4':'7657A2',
             'accent5':'A7445E','accent6':'6D777F','hlink':'0D658F','folHlink':'724F95'}
    colors=''.join(f'<a:{key}><a:srgbClr val="{val}"/></a:{key}>' for key,val in palette.items())
    font='<a:latin typeface="Arial"/><a:ea typeface=""/><a:cs typeface=""/>'
    fill='<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
    lines=''.join(f'<a:ln w="{w}">{fill}<a:prstDash val="solid"/></a:ln>' for w in [12700,25400,38100])
    effects='<a:effectStyle><a:effectLst/></a:effectStyle>'*3
    return f'''<a:theme xmlns:a="{A}" name="Slide Sections"><a:themeElements>
    <a:clrScheme name="Figures">{colors}</a:clrScheme>
    <a:fontScheme name="Arial"><a:majorFont>{font}</a:majorFont><a:minorFont>{font}</a:minorFont></a:fontScheme>
    <a:fmtScheme name="Slide Sections"><a:fillStyleLst>{fill*3}</a:fillStyleLst>
    <a:lnStyleLst>{lines}</a:lnStyleLst><a:effectStyleLst>{effects}</a:effectStyleLst>
    <a:bgFillStyleLst>{fill*3}</a:bgFillStyleLst></a:fmtScheme></a:themeElements></a:theme>'''.encode()
