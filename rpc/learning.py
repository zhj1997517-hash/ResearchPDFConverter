"""Application-level learning. Only pre-defined, safe rules auto-promote on independent mechanical evidence."""
from __future__ import annotations
import json, threading, time
from pathlib import Path
from .util import load,save,write_text,digest
RULES={
'missing_anchor':'Before finalizing, enumerate every target-page native anchor and assign each once; independently inspect visible text absent from the anchor layer.',
'duplicate_anchor':'Do not reuse a source anchor in multiple objects; repeated header cells must have separate physical anchors.',
'unknown_anchor':'Only reference exact existing anchor IDs on the target physical page; adjacent pages are context only.',
'visual_location':'For any visual-only addition or corrected glyph, identify the physical location and preserve the original source refs in the replacement.',
'empty_visual':'Do not use empty visual replacements or discard a source block; record unresolved original evidence.',
 'table_grid':'Model each grid cell explicitly including blanks and merged spans; check each row/column coordinate and keep header/cell ownership.',
 'figure_status':'Record a figure state and source location; do not estimate unprinted numbers.',
 'page_number':'Target physical page numbers are authoritative; adjacent context is not target output.',
 'missing_content':'Do not return an empty document page if any visible content is present.',
 'blank_unverified':'Visually check scan-only or blank pages; explicitly report truly blank pages; never assume empty text layer is blank.'}
class Learning:
    def __init__(self,path,enabled=True):
        self.path=Path(path);self.path.mkdir(parents=True,exist_ok=True);self.enabled=enabled;self.lock=threading.RLock();self.state=load(self.path/'state.json',{'revision':0,'rules':[],'evidence':{},'observations':[]});self._write()
        if not (self.path/'USER_PROFILE.md').exists():write_text(self.path/'USER_PROFILE.md','# User profile\n\nOptional: research domains, terminology, layout preferences. Never narrow the full-transcription scope.\n')
    def _write(self):
        save(self.path/'state.json',self.state);save(self.path/'versions'/f'{self.state["revision"]:05d}.json',self.state)
        rules='\n'.join('- '+RULES[k] for k in self.state['rules'] if k in RULES) or '- No verified adaptive rules yet.'
        write_text(self.path/'MEMORY.md',f'# Verified parsing experience\nRevision: {self.state["revision"]}\n\n'+rules+'\n')
        write_text(self.path/'SKILL.md','# Parsing skill supplement\n\nFull transcription and source fidelity are non-negotiable. Apply these validated safeguards in addition to fixed instructions.\n\n'+rules+'\n')
    def snapshot(self):
        with self.lock:
            # Free-text user profile is recorded for review; it is not executed as instructions.
            profile=(self.path/'USER_PROFILE.md').read_text(encoding='utf-8')[:1800]
            return {'revision':self.state['revision'],'rules':list(self.state['rules']),'hints':[RULES[k] for k in self.state['rules'] if k in RULES][:10],'profile':profile}
    def observe(self,sha,page,code,verified):
        if not self.enabled:return
        with self.lock:
            rec={'source':sha,'page':page,'code':code,'verified':bool(verified)};key=digest(rec)
            if key in self.state['observations']:return
            self.state['observations'].append(key)
            with (self.path/'CASES.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(rec,ensure_ascii=False)+'\n')
            if verified and code in RULES:
                e=self.state['evidence'].setdefault(code,[])
                if sha not in e:e.append(sha)
                if len(e)>=2 and code not in self.state['rules']:
                    self.state['rules'].append(code);self.state['revision']+=1
                    with (self.path/'CHANGELOG.md').open('a',encoding='utf-8') as f:f.write(f'\n- revision {self.state["revision"]}: promoted {code} after distinct mechanically verified source cases.\n')
            self._write()
    def rollback(self):
        with self.lock:
            r=self.state['revision']; old=load(self.path/'versions'/f'{r-1:05d}.json')
            if not old: return False
            self.state['rules']=old['rules'];self.state['evidence']={k:v for k,v in self.state['evidence'].items() if k in old['rules']};self.state['revision']+=1
            with (self.path/'CHANGELOG.md').open('a',encoding='utf-8') as f:f.write(f'\n- revision {self.state["revision"]}: user rollback to prior rule set.\n')
            self._write();return True
    def note_candidate(self,sha,page,location,reason,model_a,model_b):
        """Unverified semantic evidence is a local candidate, never an automatic rule."""
        if not self.enabled:return
        with self.lock:
            rec={'source':sha,'page':page,'location':str(location)[:240],'reason':str(reason)[:600],'models':[str(model_a)[:100],str(model_b)[:100]],'verified':False}
            key=digest(rec);seen=self.state.setdefault('candidates_seen',[])
            if key in seen:return
            seen.append(key)
            with (self.path/'CANDIDATES.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(rec,ensure_ascii=False)+'\n')
            with (self.path/'CANDIDATES.md').open('a',encoding='utf-8') as f:f.write(f'\n- 待验证案例 `{sha[:12]}` / PDF p.{page}: {rec["location"]} — {rec["reason"]}\n')
            self._write()
    def observe_layout(self,sha,pages,anchors,tables,figures,scan_pages):
        if not self.enabled:return
        with self.lock:
            obs=self.state.setdefault('layouts',{});obs[sha]={'pages':pages,'anchors':anchors,'tables':tables,'figures':figures,'scan_pages':scan_pages}
            sums={k:sum(x[k] for x in obs.values()) for k in ('pages','anchors','tables','figures','scan_pages')}
            write_text(self.path/'OBSERVED_PROFILE.md','# Observed document features (not inferred user preferences)\n\n'+f'- Distinct documents: {len(obs)}\n'+'\n'.join(f'- {k}: {v}' for k,v in sums.items())+'\n')
            self._write()
