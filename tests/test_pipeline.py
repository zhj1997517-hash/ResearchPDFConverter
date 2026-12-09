import json, threading
from pathlib import Path
from reportlab.pdfgen import canvas
from rpc.engine import Runner, Options, make_prompt
from rpc.api import Profile, APIError
from rpc.learning import Learning
from rpc.source import read_source
from rpc.ir import page_map

class Fake:
    def __init__(self,conflict=False,fail_role=None):self.calls=[];self.conflict=conflict;self.fail_role=fail_role;self.lock=threading.Lock()
    def call(self,p,pdf,filename,prompt,schema):
        data=json.loads(prompt.split('\nSOURCE_PACKET_JSON\n',1)[1]);role=data['role']; targets=data['targets'];
        with self.lock:self.calls.append((role,tuple(targets),data))
        if self.fail_role==role:raise APIError('fixture failure')
        pages=[]
        for s in data['source_pages']:
            if s['page'] not in targets:continue
            refs=[a['id'] for a in s['anchors']];parts=[{'refs':refs,'literal':None,'region':''}]
            if self.conflict and role=='B' and s['page']==1:parts[0]['refs']=list(reversed(refs))
            blocks=[{'kind':'text','label':'','level':0,'parts':parts,'rows':0,'cols':0,'cells':[],'figure_status':'none','from_previous':False,'to_next':False}]
            pages.append({'page':s['page'],'blocks':blocks,'issues':[]})
        out={'pages':pages}
        if role=='C':out['evidence']=[{'page':p['page'],'location':'full page','decision':'A','reason':'native order matches original page'} for p in pages]
        return out,{'input_tokens':123,'output_tokens':34,'output_tokens_details':{'reasoning_tokens':7}},'fake',0.01

def fixture(path):
    c=canvas.Canvas(str(path));c.drawString(35,780,'Patients 12');c.drawString(35,750,'Mean 3.4');c.showPage();c.drawString(35,780,'Second page');c.showPage();c.save();return path

def configs():return {r:Profile('https://api.openai.com/v1','fake-secret-'+r,'fake','high',4096) for r in ('A','B','C')}

def test_pipeline_independent_and_resume(tmp_path):
    path=fixture(tmp_path/'paper.pdf');f=Fake(conflict=True);o=tmp_path/'out';l=Learning(tmp_path/'learn');opts=Options(mode='page',workers=1,token_limit=0)
    r=Runner(configs(),opts,o,l,transport=f);result=r.run([path]);assert result[0]['status']=='processed';assert [x[0] for x in f.calls].count('C')==1;assert all('candidates' not in x[2] for x in f.calls if x[0] in ('A','B')); assert 'paper.pdf' in (o/'CORPUS.md').read_text(); assert 'PDF 第 2 页' in (o/'CORPUS.md').read_text(); assert path.exists()
    f2=Fake();Runner(configs(),opts,o,l,transport=f2).run([path]);assert not f2.calls
    for p in o.rglob('*.json'):
        assert 'fake-secret-' not in p.read_text()

def test_partial_not_in_corpus(tmp_path):
    path=fixture(tmp_path/'paper.pdf');o=tmp_path/'out';l=Learning(tmp_path/'learn');r=Runner(configs(),Options(workers=1),o,l,transport=Fake(fail_role='B'));res=r.run([path]);assert res[0]['status']=='incomplete';assert 'paper.pdf' not in (o/'CORPUS.md').read_text();assert 'paper.pdf' in (o/'INDEX.md').read_text()

def test_equal_no_c(tmp_path):
    path=fixture(tmp_path/'paper.pdf');o=tmp_path/'out';f=Fake();r=Runner(configs(),Options(workers=1),o,Learning(tmp_path/'learn'),transport=f);res=r.run([path]);assert res[0]['status']=='processed';assert {x[0] for x in f.calls}=={'A','B'}

def test_duplicate_source_aliases(tmp_path):
    path=fixture(tmp_path/'paper.pdf');copy=tmp_path/'renamed.pdf';copy.write_bytes(path.read_bytes());o=tmp_path/'out';f=Fake();res=Runner(configs(),Options(workers=1),o,Learning(tmp_path/'learn'),transport=f).run([path,copy]);assert len(res)==1; assert len(f.calls)==2;txt=(o/'CORPUS.md').read_text();assert 'paper.pdf' in txt and 'renamed.pdf' in txt
