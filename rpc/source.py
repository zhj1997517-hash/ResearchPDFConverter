"""Read-only native text and page subsets. PDFium is not thread-safe."""
from __future__ import annotations
import hashlib, io, re, threading
from pathlib import Path
import pypdfium2 as pdfium
LOCK=threading.RLock()
MAX_BYTES=49_000_000

def file_hash(path):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
    return h.hexdigest()

def _union(boxes):
    return [round(v,1) for v in (min(b[0] for b in boxes),min(b[1] for b in boxes),max(b[2] for b in boxes),max(b[3] for b in boxes))] if boxes else []

def _anchors(tp,n):
    raw=tp.get_text_range(errors='replace'); count=tp.count_chars(); out=[]
    # Exact text returned by PDFium remains archived separately. Coordinates can be
    # unavailable for surrogate pairs, inserted whitespace, malformed encodings.
    aligned=len(raw)==count
    for line in re.finditer(r'[^\r\n]+',raw):
        s=line.group(); start=line.start(); chunks=[]; current=[]; last=None
        for m in re.finditer(r'\S+',s):
            box=[]
            if aligned:
                try:
                    boxes=[tp.get_charbox(start+i) for i in range(m.start(),m.end())];box=_union(boxes)
                except Exception: box=[]
            if current and box and last:
                height=max(1,box[3]-box[1],last[3]-last[1]); gap=box[0]-last[2]
                if gap>max(12,1.6*height) or gap < -height or abs(box[1]-last[1])>height:
                    chunks.append(current);current=[]
            current.append((m.start(),m.end(),box));last=box
        if current:chunks.append(current)
        for chunk in chunks:
            lo,hi=chunk[0][0],chunk[-1][1]; text=s[lo:hi]
            out.append({'id':f'p{n:04d}.a{len(out)+1:04d}','text':text,'box':_union([x[2] for x in chunk if x[2]]),'start':start+lo,'end':start+hi})
    return raw,out,aligned

def read_source(path):
    path=Path(path);h=file_hash(path)
    with LOCK:
        d=pdfium.PdfDocument(str(path))
        try:
            pages=[]
            for i in range(len(d)):
                p=d[i]; t=p.get_textpage()
                try:
                    raw, anchors,aligned=_anchors(t,i+1)
                    try: label=d.get_page_label(i)
                    except Exception: label=None
                    pages.append({'page':i+1,'printed_label':label,'size':list(p.get_size()),'raw_text':raw,'anchors':anchors,'risk':('scan_or_blank' if not anchors else ('text_layer_suspect' if not aligned or '\ufffd' in raw or '\x00' in raw else 'visual_check_required'))})
                finally:t.close();p.close()
            if not pages:raise ValueError('PDF has no pages')
        finally:d.close()
    return {'sha256':h,'filename':path.name,'path':str(path.resolve()),'bytes':path.stat().st_size,'pages':pages}

def groups(doc,mode='auto',target=4,max_chars=42000):
    nums=[p['page'] for p in doc['pages']]
    if mode=='whole':return [nums]
    if mode=='page':return [[n] for n in nums]
    if mode!='auto':raise ValueError('Unknown page mode')
    result=[];cur=[];chars=0
    for p in doc['pages']:
        n=len(p['raw_text'])+len(p['anchors'])*35
        if cur and (len(cur)>=target or chars+n>max_chars):result.append(cur);cur=[];chars=0
        cur.append(p['page']);chars+=n
    if cur:result.append(cur)
    return result

def with_neighbors(target,total):
    return list(range(max(1,target[0]-1),min(total,target[-1]+1)+1))

def slice_pdf(path,pages):
    with LOCK:
        src=pdfium.PdfDocument(str(path)); dest=pdfium.PdfDocument.new()
        try:
            dest.import_pages(src,[p-1 for p in pages]);buf=io.BytesIO();dest.save(buf);data=buf.getvalue()
        finally:dest.close();src.close()
    if len(data)>=MAX_BYTES:raise ValueError('PDF subset exceeds 49 MB; use smaller groups or reduce file size without losing evidence')
    return data
