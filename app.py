"""Windows-first desktop client. All AI processing is remote and BYOK."""
from __future__ import annotations
import os,sys,threading,queue,json,tempfile,subprocess,re
from pathlib import Path
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
from rpc.api import Profile,Responses,APIError,usage_record
from rpc.engine import Runner,Options,make_prompt,C_SCHEMA
from rpc.ir import schema,validate_page,page_map
from rpc.source import read_source
from rpc.learning import Learning
from rpc.util import load,save,write_text

APP='Research PDF Converter'
HOME=Path(os.environ.get('LOCALAPPDATA',str(Path.home()/'.local/share')))/'ResearchPDFConverter'
HOME.mkdir(parents=True,exist_ok=True)

def open_path(p):
    p=str(Path(p).resolve())
    if sys.platform=='win32':os.startfile(p)
    elif sys.platform=='darwin':subprocess.Popen(['open',p])
    else:subprocess.Popen(['xdg-open',p])

def test_pdf():
    """One small, synthetic, non-sensitive PDF for opt-in live compatibility check."""
    stream=b'BT /F1 12 Tf 40 740 Td (Synthetic test: 12 patients; p = 0.021.) Tj ET\n'
    objects=[b'<< /Type /Catalog /Pages 2 0 R >>',b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>',b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',b'<< /Length '+str(len(stream)).encode()+b' >>\nstream\n'+stream+b'endstream']
    data=b'%PDF-1.4\n';offset=[0]
    for i,o in enumerate(objects,1):offset.append(len(data));data+=f'{i} 0 obj\n'.encode()+o+b'\nendobj\n'
    start=len(data);data+=f'xref\n0 {len(offset)}\n0000000000 65535 f \n'.encode()+b''.join(f'{x:010d} 00000 n \n'.encode() for x in offset[1:])+f'trailer\n<< /Size {len(offset)} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n'.encode();return data

class App:
    def __init__(self,root):
        self.root=root;root.title(APP+'  |  Windows beta 1.0');root.geometry('1050x780');root.minsize(850,640);self.q=queue.Queue();self.active=False;self.stop=threading.Event();self.files=[];self.cfg=load(HOME/'settings.json',{}) or {};self.roles={};self.model_widgets={};self.buttons=[]
        style=ttk.Style(root)
        try:style.theme_use('vista' if sys.platform=='win32' else 'clam')
        except tk.TclError:pass
        style.configure('TFrame',padding=0);style.configure('Title.TLabel',font=('Segoe UI',15,'bold'));style.configure('Hint.TLabel',foreground='#586573');style.configure('Accent.TButton',font=('Segoe UI',10,'bold'))
        outer=ttk.Frame(root,padding=16);outer.pack(fill='both',expand=True);ttk.Label(outer,text='科研 PDF 转写工具',style='Title.TLabel').pack(anchor='w');ttk.Label(outer,text='独立双提取 · 按需裁决 · 原文溯源 · 本地学习库（测试版）',style='Hint.TLabel').pack(anchor='w',pady=(3,10));self.tabs=ttk.Notebook(outer);self.tabs.pack(fill='both',expand=True)
        self.task=ttk.Frame(self.tabs,padding=12);self.models=ttk.Frame(self.tabs,padding=12);self.logs=ttk.Frame(self.tabs,padding=12);self.learn_tab=ttk.Frame(self.tabs,padding=12)
        for frame,label in [(self.task,'1  批量任务'),(self.models,'2  模型与 API'),(self.logs,'3  运行记录'),(self.learn_tab,'4  经验学习')]:self.tabs.add(frame,text=label)
        self._task();self._models();self._logs();self._learning();self.status=tk.StringVar(value='未启动 · 先配置模型 A、B 和 C');ttk.Label(outer,textvariable=self.status,style='Hint.TLabel').pack(fill='x',pady=(8,0));root.protocol('WM_DELETE_WINDOW',self.close);root.after(100,self.poll)
    def _v(self,k,d):return tk.StringVar(value=str(self.cfg.get(k,d)))
    def _task(self):
        f=self.task;f.columnconfigure(1,weight=1);f.rowconfigure(1,weight=1)
        bar=ttk.Frame(f);bar.grid(row=0,column=0,columnspan=3,sticky='ew',pady=(0,6))
        for text,cmd in [('添加 PDF',self.add_files),('添加文件夹（含子文件夹）',self.add_dir),('清空列表',self.clear_files)]:ttk.Button(bar,text=text,command=cmd).pack(side='left',padx=(0,8))
        self.filebox=tk.Listbox(f,height=7,selectmode='extended');self.filebox.grid(row=1,column=0,columnspan=3,sticky='nsew');scroll=ttk.Scrollbar(f,command=self.filebox.yview);scroll.grid(row=1,column=3,sticky='ns');self.filebox.configure(yscrollcommand=scroll.set)
        self.count=tk.StringVar(value='已选 0 篇');ttk.Label(f,textvariable=self.count).grid(row=2,column=0,columnspan=3,sticky='w',pady=5)
        self.output=self._v('output',str(Path.home()/'Documents'/'ResearchPDFOutput'));ttk.Label(f,text='输出文件夹').grid(row=3,column=0,sticky='w');ttk.Entry(f,textvariable=self.output).grid(row=3,column=1,sticky='ew',padx=6);ttk.Button(f,text='浏览',command=lambda:self.choose_dir(self.output)).grid(row=3,column=2,sticky='e')
        settings=ttk.LabelFrame(f,text='转换设置',padding=9);settings.grid(row=4,column=0,columnspan=3,sticky='ew',pady=10);settings.columnconfigure(1,weight=1);settings.columnconfigure(3,weight=1)
        self.mode=self._v('mode','自适应分组');self.pages=self._v('pages',4);self.workers=self._v('workers',2);self.budget=self._v('budget',1000000);self.corpus=self._v('corpus',2)
        ttk.Label(settings,text='处理模式').grid(row=0,column=0,sticky='w');ttk.Combobox(settings,textvariable=self.mode,values=['自适应分组','整篇','逐页'],state='readonly',width=18).grid(row=0,column=1,sticky='ew',padx=8)
        ttk.Label(settings,text='自适应目标页数').grid(row=0,column=2,sticky='w');ttk.Spinbox(settings,from_=1,to=12,textvariable=self.pages,width=8).grid(row=0,column=3,sticky='ew',padx=8)
        for r,c,label,var in [(1,0,'并行篇数（1–6）',self.workers),(1,2,'任务 Token 上限（0=不限）',self.budget),(2,0,'汇总分卷目标 MB',self.corpus)]:ttk.Label(settings,text=label).grid(row=r,column=c,sticky='w',pady=6);ttk.Entry(settings,textvariable=var,width=12).grid(row=r,column=c+1,sticky='ew',padx=8)
        self.learning_enabled=tk.BooleanVar(value=bool(self.cfg.get('learning_enabled',True)));self.fresh=tk.BooleanVar(value=False);self.ack=tk.BooleanVar(value=False)
        ttk.Checkbutton(settings,text='启用持续学习（只自动晋升机械验证的安全规则）',variable=self.learning_enabled).grid(row=3,column=0,columnspan=4,sticky='w',pady=3)
        ttk.Checkbutton(settings,text='新版本重跑（不复用既有请求，将重新消耗额度）',variable=self.fresh).grid(row=4,column=0,columnspan=4,sticky='w',pady=3)
        ttk.Checkbutton(settings,text='已核对上次未知用量并同意重试（仅异常恢复时勾选）',variable=self.ack).grid(row=5,column=0,columnspan=4,sticky='w',pady=3)
        ttk.Label(f,text='预算为客户端估算，实际账单以服务商为准。含未决或未完成的文献单独输出。',style='Hint.TLabel',wraplength=850).grid(row=5,column=0,columnspan=3,sticky='w')
        ctl=ttk.Frame(f);ctl.grid(row=6,column=0,columnspan=3,sticky='ew',pady=10);self.start_btn=ttk.Button(ctl,text='开始 / 恢复任务',style='Accent.TButton',command=self.start);self.start_btn.pack(side='left');self.pause_btn=ttk.Button(ctl,text='暂停后续请求',command=self.pause,state='disabled');self.pause_btn.pack(side='left',padx=8);ttk.Button(ctl,text='打开输出文件夹',command=self.open_output).pack(side='right')
    def _models(self):
        f=self.models;f.columnconfigure(0,weight=1)
        ttk.Label(f,text='首版支持 OpenAI Responses API 及经你实测兼容的 HTTPS 端点。密钥仅存在当前进程，不写入配置。',wraplength=900,style='Hint.TLabel').grid(row=0,column=0,sticky='w',pady=(0,6))
        self.csource=self._v('csource','复用 A 的地址和密钥');cbar=ttk.Frame(f);cbar.grid(row=1,column=0,sticky='ew');ttk.Label(cbar,text='C 的凭据').pack(side='left');ttk.Combobox(cbar,textvariable=self.csource,values=['复用 A 的地址和密钥','复用 B 的地址和密钥','独立配置 C'],state='readonly',width=25).pack(side='left',padx=6)
        sub=ttk.Notebook(f);sub.grid(row=2,column=0,sticky='nsew',pady=8);f.rowconfigure(2,weight=1)
        for r,title in [('A','A · 主提取'),('B','B · 独立提取'),('C','C · 争议裁决')]:
            box=ttk.Frame(sub,padding=16);sub.add(box,text=title);box.columnconfigure(1,weight=1);stored=self.cfg.get('roles',{}).get(r,{})
            fields={'base':tk.StringVar(value=stored.get('base','https://api.openai.com/v1')),'key':tk.StringVar(value=''),'model':tk.StringVar(value=stored.get('model','gpt-6.2-astra')),'effort':tk.StringVar(value=stored.get('effort','max' if r=='C' else 'high')),'max_output':tk.StringVar(value=stored.get('max_output',32768)),'input_price':tk.StringVar(value=stored.get('input_price',8.0)),'output_price':tk.StringVar(value=stored.get('output_price',40.0)),'strict':tk.BooleanVar(value=stored.get('strict',True))};self.roles[r]=fields
            for i,(key,label) in enumerate([('base','Base URL（含 /v1）'),('key','API Key'),('model','模型 ID'),('effort','思考强度'),('max_output','每次最大输出 Token'),('input_price','输入 USD/百万 Token'),('output_price','输出 USD/百万 Token')]):
                ttk.Label(box,text=label).grid(row=i,column=0,sticky='w',pady=8)
                if key=='model':widget=ttk.Combobox(box,textvariable=fields[key],values=['gpt-6.2-astra','gpt-6.2-sol']);self.model_widgets[r]=widget
                elif key=='effort':widget=ttk.Combobox(box,textvariable=fields[key],values=['','low','medium','high','xhigh','max','none','minimal'],state='readonly')
                else:widget=ttk.Entry(box,textvariable=fields[key],show='•' if key=='key' else '')
                widget.grid(row=i,column=1,sticky='ew',padx=12,pady=6)
                if key=='key':ttk.Button(box,text='使用 A 的密钥',command=lambda r=r:self.roles[r]['key'].set(self.roles['A']['key'].get())).grid(row=i,column=2)
            ttk.Checkbutton(box,text='严格 JSON Schema（取消则使用 JSON object + 本地验证）',variable=fields['strict']).grid(row=7,column=0,columnspan=3,sticky='w',pady=8)
            controls=ttk.Frame(box);controls.grid(row=8,column=0,columnspan=3,sticky='w',pady=8)
            ttk.Button(controls,text='获取可用模型',command=lambda r=r:self.model_list(r)).pack(side='left',padx=(0,8));ttk.Button(controls,text='实际 PDF 能力测试（会消耗 API）',command=lambda r=r:self.live_test(r)).pack(side='left')
            ttk.Label(box,text='价格栏用于估算，须与你实际模型费率一致。空思考强度表示不发送该参数。模型列表不保证支持 PDF。',wraplength=770,style='Hint.TLabel').grid(row=9,column=0,columnspan=3,sticky='w',pady=6)
        ttk.Label(f,text='若 B 与 A 使用同一 Key，可复制；C 默认复用 A 的凭据，但使用 C 自己的模型与思考强度。不同 Key 不代表独立错误。',wraplength=900,style='Hint.TLabel').grid(row=3,column=0,sticky='w')
    def _logs(self):
        self.logs.rowconfigure(0,weight=1);self.logs.columnconfigure(0,weight=1);self.logbox=tk.Text(self.logs,wrap='word',state='disabled',height=20);self.logbox.grid(row=0,column=0,sticky='nsew');sc=ttk.Scrollbar(self.logs,command=self.logbox.yview);sc.grid(row=0,column=1,sticky='ns');self.logbox.configure(yscrollcommand=sc.set);ttk.Button(self.logs,text='打开 QUALITY.md',command=lambda:self.open_file(Path(self.output.get())/'QUALITY.md')).grid(row=1,column=0,sticky='w',pady=8)
    def _learning(self):
        f=self.learn_tab;f.columnconfigure(1,weight=1);f.rowconfigure(2,weight=1);self.profile_name=self._v('profile','default');ttk.Label(f,text='本地用户画像名称').grid(row=0,column=0,sticky='w');ttk.Entry(f,textvariable=self.profile_name).grid(row=0,column=1,sticky='ew',padx=6);ttk.Button(f,text='加载 / 新建',command=self.load_profile).grid(row=0,column=2)
        ttk.Label(f,text='可记录医学领域、文献类型、常见术语。该画像仅作为转写背景，不可用于删减或筛选原文。',wraplength=820,style='Hint.TLabel').grid(row=1,column=0,columnspan=3,sticky='w',pady=8)
        self.profile_edit=tk.Text(f,height=12,wrap='word');self.profile_edit.grid(row=2,column=0,columnspan=3,sticky='nsew');bar=ttk.Frame(f);bar.grid(row=3,column=0,columnspan=3,sticky='ew',pady=8)
        for name,cmd in [('保存画像',self.save_profile),('打开学习文件夹',self.open_learning),('回退上一规则版本',self.rollback)]:ttk.Button(bar,text=name,command=cmd).pack(side='left',padx=(0,8))
        ttk.Label(f,text='MEMORY.md / SKILL.md：机械验证规则；CASES.jsonl：候选和验证记录；版本可回退。复杂语义裁决不自动变成可靠事实。',wraplength=820,style='Hint.TLabel').grid(row=4,column=0,columnspan=3,sticky='w');self.load_profile()
    def profile_path(self):
        name=self.profile_name.get().strip()
        if not re.fullmatch(r'[\w-]{1,60}',name,re.UNICODE):raise ValueError('画像名称只允许字母、数字、汉字、下划线、短横线')
        return HOME/'profiles'/name
    def load_profile(self):
        try:
            l=Learning(self.profile_path());self.profile_edit.delete('1.0','end');self.profile_edit.insert('1.0',(l.path/'USER_PROFILE.md').read_text(encoding='utf-8'))
        except Exception as e:messagebox.showerror('画像',str(e))
    def save_profile(self):
        if self.active:return
        try:write_text(self.profile_path()/'USER_PROFILE.md',self.profile_edit.get('1.0','end-1c'));messagebox.showinfo('画像','已保存在本机。')
        except Exception as e:messagebox.showerror('画像',str(e))
    def open_learning(self):
        try:open_path(Learning(self.profile_path()).path)
        except Exception as e:messagebox.showerror('学习库',str(e))
    def rollback(self):
        if self.active:return
        if messagebox.askyesno('回退规则','回退至上一版本的规则集？历史证据仍保留。'):
            l=Learning(self.profile_path());messagebox.showinfo('回退','已回退。' if l.rollback() else '没有可回退的规则版本。')
    def choose_dir(self,var):
        p=filedialog.askdirectory();
        if p:var.set(p)
    def add_files(self):
        if not self.active:self._add(filedialog.askopenfilenames(filetypes=[('PDF','*.pdf'),('All files','*.*')]))
    def add_dir(self):
        if self.active:return
        d=filedialog.askdirectory()
        if d:self._add(str(p) for p in Path(d).rglob('*') if p.is_file() and p.suffix.lower()=='.pdf')
    def _add(self,files):
        for p in files:
            p=str(Path(p).resolve())
            if p not in self.files:self.files.append(p);self.filebox.insert('end',p)
        self.count.set(f'已选 {len(self.files)} 篇')
    def clear_files(self):
        if self.active:return
        self.files=[];self.filebox.delete(0,'end');self.count.set('已选 0 篇')
    def open_file(self,path):
        if Path(path).exists():open_path(path)
        else:messagebox.showinfo('文件','尚未生成该文件。')
    def open_output(self):
        p=Path(self.output.get()).expanduser();p.mkdir(parents=True,exist_ok=True);open_path(p)
    def profile(self,r):
        x={k:v.get() for k,v in self.roles[r].items()};source=self.csource.get()
        if r=='C' and source!='独立配置 C':
            cred=self.roles['A' if source.startswith('复用 A') else 'B'];x['base']=cred['base'].get();x['key']=cred['key'].get()
        return Profile(x['base'].strip().rstrip('/'),x['key'].strip(),x['model'].strip(),x['effort'],int(x['max_output']),float(x['input_price']),float(x['output_price']),bool(x['strict'])).checked()
    def _save_settings(self):
        cfg={k:getattr(self,k).get() for k in ('output','mode','pages','workers','budget','corpus','csource','learning_enabled')};cfg['profile']=self.profile_name.get();cfg['roles']={r:{k:v.get() for k,v in d.items() if k!='key'} for r,d in self.roles.items()};save(HOME/'settings.json',cfg)
    def start(self):
        if self.active:return
        try:
            if not self.files:raise ValueError('请先选择 PDF 文件')
            profiles={r:self.profile(r) for r in ('A','B','C')};opts=Options({'自适应分组':'auto','整篇':'whole','逐页':'page'}[self.mode.get()],int(self.pages.get()),int(self.workers.get()),int(self.budget.get()),int(float(self.corpus.get())*1e6),self.ack.get(),self.fresh.get());p=Path(self.output.get()).expanduser().resolve()
            if not 1<=opts.workers<=6 or not 1<=opts.group_pages<=12 or opts.token_limit<0 or opts.corpus_bytes<10000:raise ValueError('任务参数超出范围')
            info='\n'.join(f'{r}: {v.base} / {v.model} / {v.effort or "default"}' for r,v in profiles.items());budget='不限（实际收费）' if not opts.token_limit else f'{opts.token_limit:,} Tokens（尽力控制）'
            if not messagebox.askyesno('确认上传及 API 使用',f'将把所选 PDF（包括全文和页面图像）、必要文字锚点及少量画像/学习提示发送给以下服务：\n\n{info}\n\n任务预算：{budget}\nAPI 调用可能产生费用；请确认你有权向这些服务上传文件。勿上传未经授权的患者可识别资料。\n\n是否开始？'):return
            write_text(self.profile_path()/'USER_PROFILE.md',self.profile_edit.get('1.0','end-1c'));learning=Learning(self.profile_path(),self.learning_enabled.get());self._save_settings();self.active=True;self.stop.clear();self.start_btn.configure(state='disabled');self.pause_btn.configure(state='normal');self.tabs.select(self.logs);self.status.set('运行中：本机只进行轻量文件操作');files=list(self.files)
            def run():
                try:
                    res=Runner(profiles,opts,p,learning,progress=lambda m:self.q.put(('log',m)),stop=self.stop).run(files);self.q.put(('done',res))
                except Exception as e:self.q.put(('failed',str(e) if isinstance(e,(ValueError,APIError)) else '本地运行失败；检查输出权限和依赖。'))
            threading.Thread(target=run,daemon=False).start()
        except Exception as e:messagebox.showerror('配置错误',str(e))
    def pause(self):self.stop.set();self.status.set('暂停中：已发出的 API 请求仍可能完成并计费。');self.pause_btn.configure(state='disabled')
    def model_list(self,r):
        if self.active:return
        try:p=self.profile(r)
        except Exception as e:messagebox.showerror('配置',str(e));return
        def run():
            try:self.q.put(('models',(r,Responses(timeout=45).models(p))))
            except APIError as e:self.q.put(('notice',str(e)))
        threading.Thread(target=run,daemon=True).start()
    def live_test(self,r):
        if self.active:return
        try:p=self.profile(r)
        except Exception as e:messagebox.showerror('配置',str(e));return
        if not messagebox.askyesno('实际接口测试',f'向 {p.base} 发送一个内置、非科研的1页测试 PDF，调用 {p.model}（{p.effort or "default"}）。可能消耗 API 额度，是否继续？'):return
        self.active=True;self.start_btn.configure(state='disabled');self.status.set(f'正在测试 {r} 的 PDF + JSON 能力')
        def run():
            try:
                data=test_pdf()
                with tempfile.TemporaryDirectory() as t:
                    path=Path(t)/'fixture.pdf';path.write_bytes(data);src=read_source(path);learn={'hints':[],'profile':''};prompt=make_prompt(r,src,[1],[1],learn,{'test':'Test candidate unavailable; use original evidence.'} if r=='C' else None);result,u,rid,sec=Responses(timeout=300).call(p,data,'fixture.pdf',prompt,C_SCHEMA if r=='C' else schema());pages=page_map({'pages':result['pages']},[1]);errs=validate_page(pages[1],src['pages'][0]);ok=not errs and not any(i['severity']=='material' for i in pages[1]['issues']);record=usage_record(u,p);msg=f'{r} 测试：'+('通过基础结构与来源检查' if ok else '收到响应，但结构/完整性未通过检查')+f'；输入 {record["input_tokens"]}，输出 {record["output_tokens"]} Token；{sec:.1f} 秒。不是论文精度证明。'
                    self.q.put(('test_done',msg))
            except APIError as e:self.q.put(('test_done',f'{r} 测试失败：{e}'))
            except Exception:self.q.put(('test_done',f'{r} 测试失败：本地或响应结构错误'))
        threading.Thread(target=run,daemon=False).start()
    def log(self,msg):self.logbox.configure(state='normal');self.logbox.insert('end',str(msg)+'\n');self.logbox.see('end');self.logbox.configure(state='disabled')
    def idle(self):self.active=False;self.start_btn.configure(state='normal');self.pause_btn.configure(state='disabled');self.ack.set(False);self.fresh.set(False)
    def poll(self):
        try:
            while True:
                kind,value=self.q.get_nowait()
                if kind=='log':self.log(value);self.status.set(str(value)[:160])
                elif kind=='models':r,vals=value;self.model_widgets[r].configure(values=vals);messagebox.showinfo('模型列表',f'{r} 返回 {len(vals)} 个模型。请自行选择支持 PDF 的模型。')
                elif kind=='notice':messagebox.showinfo('接口',value)
                elif kind=='test_done':self.idle();self.log(value);self.status.set(value[:160]);messagebox.showinfo('测试结果',value)
                elif kind=='done':
                    self.idle();counts={k:sum(x['status']==k for x in value) for k in ('processed','needs_review','incomplete')};s=f'完成 {counts["processed"]} 篇；待核查 {counts["needs_review"]} 篇；未完成 {counts["incomplete"]} 篇。';self.log(s);self.status.set(s);messagebox.showinfo('任务结束',s+'\n请查看 INDEX.md、QUALITY.md 和各状态汇总。')
                elif kind=='failed':self.idle();self.status.set('任务未完成');messagebox.showerror('运行失败',value)
        except queue.Empty:pass
        self.root.after(100,self.poll)
    def close(self):
        if self.active:messagebox.showinfo('任务仍在运行','请先暂停并等待已发出的请求完成，再退出。');self.pause();return
        try:self._save_settings()
        except Exception:pass
        self.root.destroy()

if __name__=='__main__':
    root=tk.Tk();App(root);root.mainloop()
