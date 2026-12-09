"""OpenAI Responses adapter; no SDK dependency, no automatic redirect or model fallback."""
from __future__ import annotations
from dataclasses import dataclass,field
import base64,json,math,time,threading
from urllib.parse import urlsplit
import httpx

class APIError(Exception):
    def __init__(self,message,*,usage=None,uncertain=False,retryable=False):super().__init__(message);self.usage=usage;self.uncertain=uncertain;self.retryable=retryable
@dataclass(frozen=True)
class Profile:
    base:str
    key:str=field(repr=False)
    model:str='gpt-6.2-astra'
    effort:str='high'
    max_output:int=32768
    input_price:float=8.0
    output_price:float=40.0
    strict:bool=True
    def checked(self):
        u=urlsplit(self.base)
        if u.scheme!='https' or not u.hostname or u.username or u.password or u.query or u.fragment:raise ValueError('Use an HTTPS API base URL without credentials, query or fragment')
        if not self.key.strip() or not self.model.strip() or not 256<=self.max_output<=128000:raise ValueError('Check key, model and output limit (256–128000)')
        if self.effort not in ('','low','medium','high','xhigh','max','none','minimal'):raise ValueError('Unsupported effort')
        if min(self.input_price,self.output_price)<0:raise ValueError('Negative pricing')
        return self
    def public(self):return {k:v for k,v in vars(self).items() if k!='key'}

def make_payload(p,pdf,filename,prompt,schema):
    p.checked();data={'model':p.model,'store':False,'input':[{'role':'user','content':[{'type':'input_file','filename':filename,'file_data':'data:application/pdf;base64,'+base64.b64encode(pdf).decode(),'detail':'high'},{'type':'input_text','text':prompt}]}],'max_output_tokens':p.max_output,'text':{'format':{'type':'json_schema','name':'research_pdf_pages','strict':True,'schema':schema} if p.strict else {'type':'json_object'}}}
    if p.effort:data['reasoning']={'effort':p.effort}
    return data

def parse_response(data):
    usage=data.get('usage'); status=data.get('status')
    if status!='completed':raise APIError('API response not completed: '+str(status),usage=usage,uncertain=usage is None)
    chunks=[]
    for o in data.get('output',[]):
        for c in o.get('content',[]):
            if c.get('type')=='refusal':raise APIError('Model refused request',usage=usage)
            if c.get('type')=='output_text':chunks.append(c.get('text',''))
    try: result=json.loads(''.join(chunks));assert isinstance(result,dict)
    except Exception:raise APIError('Response is not valid JSON',usage=usage)
    return result,usage or {},data.get('id','')

class Budget:
    def __init__(self,limit=0,spent=0):self.limit=int(limit);self.spent=int(spent);self.inflight=0;self.lock=threading.Lock();self.uncertain=False
    def reserve(self,amount):
        amount=max(1,int(amount))
        with self.lock:
            if self.uncertain:raise APIError('Unknown prior request usage; stop and inspect usage')
            if self.limit and self.spent+self.inflight+amount>self.limit:raise APIError('Estimated token budget reached; increase explicitly to resume')
            self.inflight+=amount;return amount
    def finish(self,reservation,actual=None,uncertain=False):
        with self.lock:
            self.inflight=max(0,self.inflight-reservation);self.spent+=max(0,int(actual or 0));self.uncertain|=uncertain

def usage_total(u):return int((u or {}).get('input_tokens') or 0)+int((u or {}).get('output_tokens') or 0)

def usage_record(u,p):
    u=u or {};i=int(u.get('input_tokens') or 0);o=int(u.get('output_tokens') or 0);cache=int((u.get('input_tokens_details') or {}).get('cached_tokens') or 0);reason=int((u.get('output_tokens_details') or {}).get('reasoning_tokens') or 0)
    return {'input_tokens':i,'output_tokens':o,'cached_tokens':cache,'reasoning_tokens':reason,'estimated_usd_no_cache_discount':round((i*p.input_price+o*p.output_price)/1e6,6),'usage_known':bool(u)}

class Responses:
    def __init__(self,timeout=900):self.timeout=timeout
    def _request(self,p,method,path,body=None):
        p.checked();url=p.base.rstrip('/')+path
        try:
            with httpx.Client(timeout=httpx.Timeout(self.timeout,connect=30),follow_redirects=False) as c:
                r=c.request(method,url,headers={'Authorization':'Bearer '+p.key,'Content-Type':'application/json'},json=body)
        except httpx.RequestError:raise APIError('Network error/timeout; remote processing state unknown; inspect API usage before retry',uncertain=method=='POST')
        if r.status_code==429:
            # Do not automatically retry quota exhaustion. No provider body in logs.
            try: code=r.json().get('error',{}).get('code','')
            except Exception:code=''
            raise APIError('HTTP 429: quota or rate limit',retryable=code in ('rate_limit_exceeded','rate_limit_error'))
        if r.status_code>=500:raise APIError(f'HTTP {r.status_code}: remote processing state uncertain',uncertain=method=='POST')
        if not 200<=r.status_code<300:raise APIError(f'HTTP {r.status_code}: verify key, model, endpoint and requested capabilities')
        try:return r.json()
        except Exception:raise APIError('Non-JSON server response',uncertain=method=='POST')
    def models(self,p):return sorted(x['id'] for x in self._request(p,'GET','/models').get('data',[]) if isinstance(x,dict) and isinstance(x.get('id'),str))
    def call(self,p,pdf,filename,prompt,schema):
        payload=make_payload(p,pdf,filename,prompt,schema);start=time.monotonic()
        for attempt in range(3):
            try:
                result,u,rid=parse_response(self._request(p,'POST','/responses',payload));return result,u,rid,time.monotonic()-start
            except APIError as e:
                if not e.retryable or attempt==2:raise
                time.sleep(2**attempt*3)
