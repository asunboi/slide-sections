"""Nondestructive native chart editing and embedded worksheet updates."""
import copy
import io
import math
import posixpath
import re
import zipfile
from html import escape
from deck import A, R, REL, descendants, first, text_of, xml
from builds import child, children, element, insert

C='http://schemas.openxmlformats.org/drawingml/2006/chart'
X='http://schemas.openxmlformats.org/spreadsheetml/2006/main'
PALETTE=['#236F98','#D16B35','#508769','#7657A2','#A7445E','#6D777F']


def number(v,low=-1e15,high=1e15):
    if type(v) not in (int,float) or not math.isfinite(v) or not low<=v<=high:
        raise ValueError(f'Enter a number between {low:g} and {high:g}.')
    return v


def color(v):
    if not isinstance(v,str) or not re.fullmatch('#[a-fA-F0-9]{6}',v):
        raise ValueError('Choose a six-digit hex color.')
    return v[1:].upper()


def string(v,limit=50000):
    if not isinstance(v,str) or len(v)>limit or re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f]',v):
        raise ValueError(f'Enter valid text up to {limit} characters.')
    return v


def paint(node,value,later=('ln','effectLst','effectDag','scene3d','sp3d','extLst')):
    for n in children(node):
        if n.localName in ('solidFill','gradFill','noFill','pattFill','blipFill','grpFill'):
            node.removeChild(n)
    doc=node.ownerDocument
    fill=insert(node,element(doc,A,'a:solidFill'),later)
    fill.appendChild(element(doc,A,'a:srgbClr',val=color(value)))


def kinds(doc):
    return [n for n in children(first(doc,C,'plotArea')) if n.localName.endswith('Chart')]


def series_values(s):
    return child(s,'val') or child(s,'yVal')


def points(node):
    if not node:return []
    return sorted(descendants(node,C,'pt'),key=lambda n:int(n.getAttribute('idx') or '0'))


def value(node):
    v=first(node,C,'v') if node else None
    return text_of(v) if v else ''


def book_path(deck,path,doc):
    ext=first(doc,C,'externalData')
    if ext:
        return next((r['target'] for r in deck.relationships(path) if r['id']==ext.getAttributeNS(R,'id')
                     and r['type']=='package' and r['target'].lower().endswith('.xlsx')),None)


def extract_chart(deck,path):
    doc=deck.part(path)
    plots=kinds(doc)
    kind=plots[0].localName[:-5] if plots else 'unknown'
    supported=len(plots)==1 and kind in ('bar','line','area','scatter')
    data=dict(kind=kind,series=[],categories=[],supported=supported,editable=False,labels=False)
    if not plots:return data
    series=children(plots[0],'ser')
    data['labels']=any(e.getAttribute('val') in ('1','true') for e in descendants(plots[0],C,'showVal'))
    axes=descendants(doc,C,'valAx')
    if axes:
        scale=child(axes[-1],'scaling')
        for key in ('min','max'):
            n=child(scale,key)
            if n:data[key]=number(float(n.getAttribute('val')))
        tx=child(axes[-1],'txPr')
        rp=first(tx,A,'defRPr') if tx else None
        if rp and rp.hasAttribute('sz'):data['fontSize']=int(rp.getAttribute('sz'))/100
    editable=bool(series) and len(series)<=20 and supported
    for i,s in enumerate(series[:20]):
        vals=points(series_values(s))
        if not i:data['categories']=[value(p) for p in points(child(s,'cat') or child(s,'xVal'))[:2000]]
        nums=[]
        for j,p in enumerate(vals[:2000]):
            try:v=number(float(value(p)))
            except ValueError:v=None
            if v is None or p.getAttribute('idx')!=str(j):editable=False
            nums.append(v)
        if not vals or len(vals)>2000 or len(nums)!=len(data['categories']):editable=False
        if child(series_values(s),'numRef') and not book_path(deck,path,doc):editable=False
        sp=child(s,'spPr')
        rgb=first(sp,A,'srgbClr') if sp else None
        tint=('#'+rgb.getAttribute('val')) if rgb and re.fullmatch('[0-9a-fA-F]{6}',rgb.getAttribute('val')) else PALETTE[i%len(PALETTE)]
        data['series'].append(dict(name=value(child(s,'tx')) or f'Series {i+1}',values=nums,color=tint))
    data['editable']=editable
    return data


def apply_chart(deck,path,attrs,changed):
    if path in changed:raise ValueError('This chart is shared. Edit it in one place.')
    doc=xml(deck.zip.read(path))
    doc.documentElement.setAttribute('xmlns:c',C)
    doc.documentElement.setAttribute('xmlns:a',A)
    info=extract_chart(deck,path)
    if not info['supported']:raise ValueError('This chart type supports placement only.')
    plot=kinds(doc)[0]
    series=children(plot,'ser')
    if set(attrs)-{'min','max','colors','labels','values','fontSize'}:
        raise ValueError('Unknown chart property.')
    if 'min' in attrs or 'max' in attrs:
        axes=descendants(doc,C,'valAx')
        if not axes:raise ValueError('This chart has no value axis.')
        scale=child(axes[-1],'scaling')
        lo,hi=[attrs.get(k,info.get(k)) for k in ('min','max')]
        if lo is not None and hi is not None and number(lo)>=number(hi):
            raise ValueError('Axis maximum must exceed the minimum.')
        for key in ('max','min'):
            if key not in attrs:continue
            existing=child(scale,key)
            if existing:scale.removeChild(existing)
            if attrs[key] is not None:
                insert(scale,element(doc,C,'c:'+key,val=number(attrs[key])),('min','extLst') if key=='max' else ('extLst',))
    for index,tint in attrs.get('colors',{}).items():
        if not index.isdigit() or int(index)>=len(series):raise ValueError('Unknown chart series.')
        s=series[int(index)]
        sp=child(s,'spPr') or insert(s,element(doc,C,'c:spPr'),('invertIfNegative','marker','dPt','dLbls','trendline','errBars','cat','val','xVal','yVal','smooth','extLst','pictureOptions'))
        if info['kind'] in ('line','scatter'):
            line=child(sp,'ln') or insert(sp,element(doc,A,'a:ln'),('effectLst','effectDag','extLst'))
            paint(line,tint,('prstDash','custDash','round','bevel','miter','headEnd','tailEnd','extLst'))
            marker=child(s,'marker')
            if marker:
                msp=child(marker,'spPr') or insert(marker,element(doc,C,'c:spPr'),('extLst',))
                paint(msp,tint)
                if child(msp,'ln'):paint(child(msp,'ln'),tint)
        else:paint(sp,tint)
    if 'labels' in attrs and attrs['labels']!=info['labels']:
        if type(attrs['labels'])!=bool:raise ValueError('Labels must be true or false.')
        labels=child(plot,'dLbls')
        if not labels:
            labels=insert(plot,element(doc,C,'c:dLbls'),('dropLines','hiLowLines','upDownBars','marker','smooth','gapWidth','overlap','serLines','axId','extLst'))
            for key in ('showLegendKey','showCatName','showSerName','showPercent','showBubbleSize'):
                labels.appendChild(element(doc,C,'c:'+key,val=0))
        for group in [labels]+[l for s in series for l in children(s,'dLbls')]:
            flag=child(group,'showVal') or insert(group,element(doc,C,'c:showVal'),('showCatName','showSerName','showPercent','showBubbleSize','separator','showLeaderLines','leaderLines','extLst'))
            flag.setAttribute('val','1' if attrs['labels'] else '0')
            if attrs['labels'] and child(group,'delete'):group.removeChild(child(group,'delete'))
    if 'fontSize' in attrs:
        for axis in descendants(doc,C,'valAx')+descendants(doc,C,'catAx'):
            tx=child(axis,'txPr')
            if not tx:
                tx=insert(axis,element(doc,C,'c:txPr'),('crossAx','crosses','crossesAt','extLst'))
                tx.appendChild(element(doc,A,'a:bodyPr'))
                tx.appendChild(element(doc,A,'a:lstStyle'))
            p=child(tx,'p') or tx.appendChild(element(doc,A,'a:p'))
            pp=child(p,'pPr') or insert(p,element(doc,A,'a:pPr'),('r','br','fld','endParaRPr'))
            rp=child(pp,'defRPr') or insert(pp,element(doc,A,'a:defRPr'),('extLst',))
            rp.setAttribute('sz',str(round(number(attrs['fontSize'],5,100)*100)))
    if 'values' in attrs:
        if not info['editable']:raise ValueError('This chart’s source is read-only.')
        updates=[]
        if len(attrs['values'])!=len(series):raise ValueError('Keep the original number of series.')
        for s,values in zip(series,attrs['values']):
            data=series_values(s)
            pts=points(data)
            if len(values)!=len(pts):raise ValueError('Keep the original number of points.')
            for p,v in zip(pts,values):first(p,C,'v').firstChild.data=str(number(v))
            ref=first(data,C,'f')
            if ref:updates.append((text_of(ref),values))
        if updates:
            book=book_path(deck,path,doc)
            if not book:raise ValueError('The chart has an external workbook.')
            changed[book]=patch_workbook(changed.get(book) or deck.zip.read(book),updates)
    changed[path]=doc.toxml(encoding='UTF-8')


def patch_workbook(raw,updates):
    """Only direct, contiguous ranges of numeric constants are safe to write."""
    out=io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(raw)) as src,zipfile.ZipFile(out,'w') as dst:
        if sum(f.file_size for f in src.infolist())>64*1024**2:
            raise ValueError('Edit large embedded workbooks in Excel.')
        rels=xml(src.read('xl/_rels/workbook.xml.rels'))
        targets={r.getAttribute('Id'):posixpath.normpath(posixpath.join('xl',r.getAttribute('Target'))).lstrip('/')
                 for r in descendants(rels,REL,'Relationship') if r.getAttribute('TargetMode')!='External'}
        sheets={n.getAttribute('name'):targets.get(n.getAttributeNS(R,'id')) for n in descendants(xml(src.read('xl/workbook.xml')),X,'sheet')}
        edited={}
        for ref,values in updates:
            m=re.fullmatch(r"(.+)!\$?([A-Z]+)\$?(\d+):\$?([A-Z]+)\$?(\d+)",ref)
            if not m or m[2]!=m[4] or int(m[5])-int(m[3])+1!=len(values):
                raise ValueError('Only direct worksheet columns can be updated. Edit this series in Excel.')
            path=sheets.get(m[1].strip("'").replace("''","'"))
            if not path:raise ValueError('Could not resolve the embedded worksheet.')
            if path not in edited:edited[path]=xml(src.read(path))
            cells={c.getAttribute('r'):c for c in descendants(edited[path],X,'c')}
            for i,v in enumerate(values):
                cell=cells.get(m[2]+str(int(m[3])+i))
                if not cell or child(cell,'f') or cell.getAttribute('t') not in ('','n') or not child(cell,'v'):
                    raise ValueError('This range has a formula or nonnumeric cell. Edit its source in Excel.')
                child(cell,'v').firstChild.data=str(v)
        for item in src.infolist():
            dst.writestr(copy.copy(item),edited[item.filename].toxml(encoding='UTF-8') if item.filename in edited else src.read(item))
    return out.getvalue()


def new_chart(table,kind):
    """Create a native line or column chart with its own Excel data sheet."""
    if kind not in ('line','bar') or not isinstance(table,list) or not 3<=len(table)<=2001:
        raise ValueError('Include a header and 2 to 2,000 data rows.')
    cols=len(table[0])
    if not 2<=cols<=21 or any(not isinstance(row,list) or len(row)!=cols for row in table):
        raise ValueError('Include one label column and 1–20 numeric series with equal row lengths.')
    rows=[]
    for i,row in enumerate(table,1):
        cells=[]
        for j,v in enumerate(row):
            ref=chr(65+j)+str(i)
            if i==1 or j==0:cells.append(f'<c r="{ref}" t="inlineStr"><is><t>{escape(string(v,250))}</t></is></c>')
            else:cells.append(f'<c r="{ref}"><v>{number(v)}</v></c>')
        rows.append(f'<row r="{i}">{"".join(cells)}</row>')
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml','<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>')
        z.writestr('_rels/.rels',f'<Relationships xmlns="{REL}"><Relationship Id="rId1" Type="{R}/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        z.writestr('xl/workbook.xml',f'<workbook xmlns="{X}" xmlns:r="{R}"><sheets><sheet name="Data" sheetId="1" r:id="rId1"/></sheets></workbook>')
        z.writestr('xl/_rels/workbook.xml.rels',f'<Relationships xmlns="{REL}"><Relationship Id="rId1" Type="{R}/worksheet" Target="worksheets/sheet1.xml"/></Relationships>')
        z.writestr('xl/worksheets/sheet1.xml',f'<worksheet xmlns="{X}"><sheetData>{"".join(rows)}</sheetData></worksheet>')
    def ref(j,numeric):
        col='$'+chr(65+j)
        t='num' if numeric else 'str'
        pts=''.join(f'<c:pt idx="{i}"><c:v>{escape(str(row[j]))}</c:v></c:pt>' for i,row in enumerate(table[1:]))
        return f'<c:{t}Ref><c:f>Data!{col}$2:{col}$'+str(len(table))+f'</c:f><c:{t}Cache><c:ptCount val="{len(table)-1}"/>{pts}</c:{t}Cache></c:{t}Ref>'
    series=''
    for j in range(1,cols):
        fill=f'<a:solidFill><a:srgbClr val="{PALETTE[(j-1)%len(PALETTE)][1:]}"/></a:solidFill>'
        style=f'<c:spPr><a:ln w="35000">{fill}</a:ln></c:spPr><c:marker><c:symbol val="circle"/><c:size val="6"/><c:spPr>{fill}</c:spPr></c:marker>' if kind=='line' else f'<c:spPr>{fill}</c:spPr>'
        col='$'+chr(65+j)
        title=f'<c:tx><c:strRef><c:f>Data!{col}$1</c:f><c:strCache><c:ptCount val="1"/><c:pt idx="0"><c:v>{escape(table[0][j])}</c:v></c:pt></c:strCache></c:strRef></c:tx>'
        smooth='<c:smooth val="0"/>' if kind=='line' else ''
        series+=f'<c:ser><c:idx val="{j-1}"/><c:order val="{j-1}"/>{title}{style}<c:cat>{ref(0,False)}</c:cat><c:val>{ref(j,True)}</c:val>{smooth}</c:ser>'
    grouping='<c:grouping val="standard"/>' if kind=='line' else '<c:barDir val="col"/><c:grouping val="clustered"/>'
    def axis(name,id_,pos,cross):
        return f'<c:{name}><c:axId val="{id_}"/><c:scaling><c:orientation val="minMax"/></c:scaling><c:delete val="0"/><c:axPos val="{pos}"/><c:tickLblPos val="nextTo"/><c:crossAx val="{cross}"/><c:crosses val="autoZero"/></c:{name}>'
    legend='<c:legend><c:legendPos val="b"/><c:overlay val="0"/></c:legend>' if cols>2 else ''
    chart=f'''<c:chartSpace xmlns:c="{C}" xmlns:a="{A}" xmlns:r="{R}"><c:chart><c:autoTitleDeleted val="1"/><c:plotArea><c:layout/>
    <c:{kind}Chart>{grouping}<c:varyColors val="0"/>{series}<c:axId val="1"/><c:axId val="2"/></c:{kind}Chart>
    {axis('catAx',1,'b',2)}{axis('valAx',2,'l',1)}</c:plotArea>{legend}<c:plotVisOnly val="1"/></c:chart>
    <c:spPr><a:noFill/><a:ln><a:noFill/></a:ln></c:spPr><c:externalData r:id="rId1"><c:autoUpdate val="0"/></c:externalData></c:chartSpace>'''
    return chart.encode(),out.getvalue()
