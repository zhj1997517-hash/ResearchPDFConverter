import io, json, pathlib, tempfile
import pytest
from reportlab.pdfgen import canvas
from rpc.source import read_source, groups, slice_pdf
from rpc.ir import validate_page, render_page, difference, schema
from rpc.api import Profile, Budget, make_payload, parse_response, APIError
from rpc.learning import Learning

@pytest.fixture
def pdf(tmp_path):
    p=tmp_path/'original paper.pdf'
    c=canvas.Canvas(str(p)); c.drawString(30,780,'Outcome');c.drawString(200,780,'Intervention');c.drawString(350,780,'Control');c.drawString(30,750,'PAS');c.drawString(200,750,'2.1');c.drawString(350,750,'3.4');c.showPage();c.drawString(30,780,'Follow-up: 10 days.');c.showPage();c.save();return p

def test_source(pdf):
    before=pdf.read_bytes(); doc=read_source(pdf); assert len(doc['pages'])==2
    assert any('2.1' in x['text'] for x in doc['pages'][0]['anchors']); assert pdf.read_bytes()==before
    assert groups(doc,'whole')==[[1,2]];assert groups(doc,'page')==[[1],[2]]
    assert slice_pdf(pdf,[2])[:4]==b'%PDF'

def part(refs=None,literal=None,region=''):
    return {'refs':refs or [],'literal':literal,'region':region}

def block(kind='text',parts=None,**kw):
    d={'kind':kind,'label':'','level':0,'parts':parts or [],'rows':0,'cols':0,'cells':[],'figure_status':'none','from_previous':False,'to_next':False};d.update(kw);return d

def page(blocks,issues=None):return {'page':1,'blocks':blocks,'issues':issues or []}

def src():return {'page':1,'anchors':[{'id':'p0001.a0001','text':'PAS','box':[0,0,10,10]},{'id':'p0001.a0002','text':'2.1','box':[20,0,30,10]},{'id':'p0001.a0003','text':'3.4','box':[40,0,50,10]}]}

def simple():return page([block(parts=[part([x['id'] for x in src()['anchors']])])])

def test_missing_duplicate():
    p=simple();p['blocks'][0]['parts'][0]['refs'].pop(); assert any(x['code']=='missing_anchor' for x in validate_page(p,src()))
    p=simple();p['blocks'][0]['parts'][0]['refs'].append('p0001.a0002');assert any(x['code']=='duplicate_anchor' for x in validate_page(p,src()))

def test_table_swap():
    def cell(i,j,ref):return {'row':i,'col':j,'rowspan':1,'colspan':1,'header':False,'parts':[part([ref])]}
    a=page([block('table',rows=1,cols=3,cells=[cell(1,j+1,x['id']) for j,x in enumerate(src()['anchors'])])]); assert not validate_page(a,src()); b=json.loads(json.dumps(a));b['blocks'][0]['cells'][1]['parts'],b['blocks'][0]['cells'][2]['parts']=b['blocks'][0]['cells'][2]['parts'],b['blocks'][0]['cells'][1]['parts'];assert difference(a,b,src())['level']==2;assert '2.1' in render_page(a,src(),'P001','original.pdf')

def test_significant_punctuation():
    a=page([block(parts=[part([], '-2.1','upper left'),part([x['id'] for x in src()['anchors']])])]);b=json.loads(json.dumps(a));b['blocks'][0]['parts'][0]['literal']='2.1';assert difference(a,b,src())['level']==2

def test_visual_and_figure():
    a=simple();a['blocks'].append(block('figure',label='Figure 2',figure_status='deferred',parts=[])); assert '原图需回查' in render_page(a,src(),'P001','paper.pdf');a['blocks'][0]['parts'].append(part([], 'text', '')); assert any(x['code']=='visual_location' for x in validate_page(a,src()))

def test_response_and_budget():
    p=Profile('https://api.openai.com/v1','secret','gpt-6.2-astra','high',4096); b=make_payload(p,b'%PDF-1.5','paper.pdf','prompt',schema());assert b['store'] is False and b['reasoning']['effort']=='high';assert b['input'][0]['content'][0]['detail']=='high';assert 'secret' not in str(b)
    with pytest.raises(APIError):parse_response({'status':'incomplete','usage':{'input_tokens':10,'output_tokens':20}})
    budget=Budget(100);r=budget.reserve(60);assert r==60
    with pytest.raises(APIError):budget.reserve(50)
    budget.finish(r,30); assert budget.spent==30

def test_learning(tmp_path):
    l=Learning(tmp_path/'profile'); l.observe('h1',1,'missing_anchor',False); assert not l.snapshot()['rules']; l.observe('h1',1,'missing_anchor',True); assert not l.snapshot()['rules'];l.observe('h2',1,'missing_anchor',True); assert 'missing_anchor' in l.snapshot()['rules']; assert (tmp_path/'profile'/'MEMORY.md').exists()

def test_safe_typography_minor():
    a=page([block(parts=[part([x['id'] for x in src()['anchors']]),part([], '“Outcome”','bottom left')])]); b=json.loads(json.dumps(a)); b['blocks'][0]['parts'][-1]['literal']='"Outcome"'; assert difference(a,b,src())['level']==1

def test_source_number_conflict():
    a=simple();a['blocks'][0]['parts'][0]={'refs':['p0001.a0001','p0001.a0002','p0001.a0003'],'literal':'PAS 2.1 3.5','region':'table cells'}; assert difference(a,a,src())['level']==2

def test_blank_page_requires_confirmation():
    s={'page':1,'anchors':[],'risk':'scan_or_blank'};p=page([], [{'location':'whole page','description':'not sure','severity':'minor'}]);assert any(e['code']=='blank_unverified' for e in validate_page(p,s))

def test_learning_profiles_and_candidate(tmp_path):
    l=Learning(tmp_path/'profile');l.note_candidate('h1',2,'Table 2','multi-level headers may be misaligned','Astra','Astra');l.observe_layout('h1',4,60,2,1,0);assert 'multi-level headers' in (l.path/'CANDIDATES.md').read_text();assert '4' in (l.path/'OBSERVED_PROFILE.md').read_text();assert not l.snapshot()['rules']
