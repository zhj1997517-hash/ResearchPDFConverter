"""Strict intermediate representation: reference native anchors, not regenerated prose."""
from __future__ import annotations
from collections import Counter
import html, json, re
from jsonschema import Draft202012Validator

def obj(**props):return {'type':'object','properties':props,'required':list(props),'additionalProperties':False}
def arr(s):return {'type':'array','items':s}
S={'type':'string'}; I={'type':'integer'}; B={'type':'boolean'}
def en(*values):return {'type':'string','enum':list(values)}
PART=obj(refs=arr(S),literal={'type':['string','null']},region=S)
CELL=obj(row=I,col=I,rowspan=I,colspan=I,header=B,parts=arr(PART))
BLOCK=obj(kind=en('text','heading','caption','footnote','table','formula','figure','layout','reference'),label=S,level=I,parts=arr(PART),rows=I,cols=I,cells=arr(CELL),figure_status=en('none','complete','partial','deferred'),from_previous=B,to_next=B)
ISSUE=obj(location=S,description=S,severity=en('minor','material'))
PAGE=obj(page=I,blocks=arr(BLOCK),issues=arr(ISSUE))
ROOT=obj(pages=arr(PAGE))

def schema():return ROOT

def all_parts(page):
    for b in page['blocks']:
        yield from b['parts']
        for c in b['cells']:yield from c['parts']

def validate_page(page,source):
    issues=[]
    def add(code,msg):issues.append({'code':code,'detail':msg})
    try:
        errs=list(Draft202012Validator(PAGE).iter_errors(page))
        if errs:return [{'code':'schema','detail':'/'.join(map(str,e.path))+': invalid field or type'} for e in errs[:20]]
        if page['page']!=source['page']:add('page_number','Wrong physical page')
        allowed={a['id'] for a in source['anchors']};seen=Counter()
        for p in all_parts(page):
            seen.update(p['refs'])
            if p['literal'] is not None and not p['region'].strip():add('visual_location','Visual text/replacement lacks location')
            if p['literal'] is not None and not p['literal'].strip():add('empty_visual','Empty visual replacement is not allowed')
            if not p['refs'] and p['literal'] is None:add('empty_part','Part lacks source or literal')
        for r in sorted(allowed-set(seen)):add('missing_anchor',r)
        for r in sorted(set(seen)-allowed):add('unknown_anchor',r)
        for r,c in seen.items():
            if c>1:add('duplicate_anchor',r)
        for b in page['blocks']:
            if b['kind']=='table':
                rows,cols=b['rows'],b['cols']; covered=set()
                if not(1<=rows<=500 and 1<=cols<=100 and rows*cols<=10000):add('table_grid','Invalid dimensions');continue
                for c in b['cells']:
                    if not (1<=c['row']<=rows and 1<=c['col']<=cols and 1<=c['rowspan']<=rows-c['row']+1 and 1<=c['colspan']<=cols-c['col']+1):add('table_grid','Cell outside grid');continue
                    coords={(r,k) for r in range(c['row'],c['row']+c['rowspan']) for k in range(c['col'],c['col']+c['colspan'])}
                    if covered & coords:add('table_grid','Overlapping cells')
                    covered |=coords
                if len(covered)!=rows*cols:add('table_grid','Unaccounted cells, including explicit empty cells')
            elif b['cells'] or b['rows'] or b['cols']:add('table_grid','Non-table has grid fields')
            if b['kind']=='figure' and b['figure_status']=='none':add('figure_status','Figure must be complete, partial, or deferred')
            if b['kind']!='figure' and b['figure_status']!='none':add('figure_status','Non-figure with figure state')
            if b['kind'] not in ('figure','table') and not b['parts']:add('empty_block','Content block lacks evidence')
        if not page['blocks'] and source['anchors']:add('missing_content','No blocks')
        if not page['blocks'] and not source['anchors'] and source.get('risk')=='scan_or_blank' and not any(i['severity']=='material' or (i['location'].strip().lower()=='whole page' and i['description'].strip().lower()=='visually blank') for i in page['issues']):add('blank_unverified','Empty page requires explicit visual blank-page confirmation or unresolved note')
    except (KeyError,TypeError,ValueError):add('schema','Invalid page data')
    return issues

def page_map(result,targets):
    if not isinstance(result,dict) or list(result)!=['pages'] or not isinstance(result['pages'],list):raise ValueError('Malformed root')
    ids=[x.get('page') for x in result['pages'] if isinstance(x,dict)]
    if len(ids)!=len(result['pages']) or sorted(ids)!=sorted(targets):raise ValueError('Missing, duplicate or unexpected page')
    return {p['page']:p for p in result['pages']}

def part_text(parts,source):
    anchors={a['id']:a['text'] for a in source['anchors']}
    return ' '.join(p['literal'] if p['literal'] is not None else ' '.join(anchors.get(r,'[UNRESOLVED SOURCE '+r+']') for r in p['refs']) for p in parts)

def norm(s):return re.sub(r'\s+',' ',s).strip()

def canonical(page,src,minor=False):
    def fmt(s):
        s=norm(s)
        return s.translate(str.maketrans({"“":'"',"”":'"',"‘":"'","’":"'"})) if minor else s
    def pval(parts,prose=False):
        # Ignore arbitrary part segmentation but preserve source order and literal content.
        f=fmt if prose else norm
        return [f(part_text(parts,src)),[r for p in parts for r in p['refs']],[(f(p['literal']),tuple(p['refs'])) for p in parts if p['literal'] is not None]]
    out=[]
    for b in page['blocks']:
        cells=sorted(b['cells'],key=lambda x:(x['row'],x['col']))
        out.append([b['kind'],norm(b['label']),b['level'],pval(b['parts'],b['kind'] in ('text','heading','caption','reference','layout','footnote')),b['rows'],b['cols'],[[c['row'],c['col'],c['rowspan'],c['colspan'],c['header'],pval(c['parts'])] for c in cells],b['figure_status'],b['from_previous'],b['to_next']])
    return out

def changes_numeric_source(page,src):
    native={a['id']:a['text'] for a in src['anchors']}
    def numbers(s):return re.findall(r'[+−–-]?\d+(?:[.,]\d+)*(?:%|‰)?|[<>=≤≥±×]',s)
    for p in all_parts(page):
        if p['refs'] and p['literal'] is not None:
            original=' '.join(native.get(r,'') for r in p['refs'])
            if numbers(original)!=numbers(p['literal']):return True
    return False

def difference(a,b,src):
    va,vb=validate_page(a,src),validate_page(b,src)
    if va or vb:return {'level':2,'reason':'validation','a_errors':va,'b_errors':vb}
    if any(x['severity']=='material' for p in (a,b) for x in p['issues']):return {'level':2,'reason':'material_uncertainty','a_errors':[],'b_errors':[]}
    if changes_numeric_source(a,src) or changes_numeric_source(b,src):return {'level':2,'reason':'native_numeric_evidence_conflict','a_errors':[],'b_errors':[]}
    ca,cb=canonical(a,src),canonical(b,src)
    if ca==cb:return {'level':0,'reason':'equivalent','a_errors':[],'b_errors':[]}
    if canonical(a,src,minor=True)==canonical(b,src,minor=True):return {'level':1,'reason':'typographic_quotes_only','a_errors':[],'b_errors':[]}
    # Never normalize numeric punctuation or symbols in equations or tables.
    return {'level':2,'reason':'content_or_structure_difference','a_errors':[],'b_errors':[]}

def md(s):
    # Prevent source text from becoming executable HTML/links. Preserve visible literal text.
    return html.escape(s,quote=False).replace('\\','\\\\').replace('`','\\`')

def render_page(page,source,paper_id,filename,unresolved=None):
    n=source['page']; prefix=f'<!-- PDF physical page: {n} -->\n\n**PDF 第 {n} 页**\n\n';out=[prefix]
    if unresolved:out.append(f'> [转写待核查：{paper_id}，{md(filename)}，PDF 第 {n} 页。{md(unresolved)}。本页候选内容未完成确认。]\n')
    for b in page['blocks']:
        text=part_text(b['parts'],source)
        if b['from_previous'] or b['to_next']:out.append(f'<!-- continuation: {"from previous" if b["from_previous"] else ""} {"to next" if b["to_next"] else ""} -->')
        if b['kind']=='table':
            if text:out.append(md(text))
            if b['label']:out.append(f'<!-- table identifier: {md(b["label"])} -->')
            out.append('<table>'); cells=sorted(b['cells'],key=lambda x:(x['row'],x['col']))
            for r in range(1,b['rows']+1):
                out.append('<tr>')
                for c in cells:
                    if c['row']!=r:continue
                    tag='th' if c['header'] else 'td'; value=html.escape(part_text(c['parts'],source));out.append(f'<{tag} rowspan="{c["rowspan"]}" colspan="{c["colspan"]}">{value}</{tag}>')
                out.append('</tr>')
            out.append('</table>')
        elif b['kind']=='heading':out.append('#'*max(2,min(6,b['level']+1))+' '+md(text))
        elif b['kind']=='formula':out.append('$$\n'+text.replace('$$','\\$\\$')+'\n$$')
        elif b['kind']=='figure':
            if text:out.append(md(text))
            if b['figure_status']!='complete':out.append(f'> [原图需回查：{paper_id}，{md(filename)}，PDF 第 {n} 页，{md(b["label"] or "未编号图像")}。图像未完整转写。]')
        else:out.append(md(text))
    for i in page['issues']:
        if i['severity']=='material':out.append(f'> [转写待核查：{paper_id}，PDF 第 {n} 页，{md(i["location"])}：{md(i["description"])}]')
    return '\n\n'.join(out).strip()+'\n'
