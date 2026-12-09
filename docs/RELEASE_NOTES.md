# v1.0 beta.2 — 实现与商业发布边界

- Windows 优先；Python/Tk GUI 与核心模块分离，方便日后封装为 macOS 原生 GUI 或重写界面、复用协议和数据规范。本阶段未完成 macOS App Store 构建、签名或上架。
- 相比 v0.1，按已批准的设计重写核心，采用 PDFium 原生锚点、两个相互隔离的结构化转写请求、结构化差异检查和 C 裁决。采用 PDFium 而非 PyMuPDF 是为了减少未来商业闭源发行的许可证复杂度；并非所有依赖天然可以无条件商用。
- 持续学习实现为保守的规则晋升和候选案例沉淀：对重复发生且可机械检查的错误晋升预定义安全提示，局部配置学习快照；不把任意模型推测自动写入可执行规则。尚无通用候选审批界面、布局自适应学习检索与独立跨模型评估。
- 按文件/页数/文字规模分组，不是已评估的最佳动态分组算法。跨页争议触发 C 或标记，保留物理页边界。预算为客户端估计，非 API 硬限额。当前只提供实时请求。
- 缓存策略为同源 SHA-256、同配置与学习快照；阶段性缓存使失败恢复不必重复已经成功的请求。已结束的待核查结果也会复用；想重新裁决可新版本重跑。

## 未来 Mac App Store / 商用

1. 先验证 Windows 真实接口与转写质量，再开发 Mac 界面、持久化安全凭据、原生系统文件授权、沙盒、签名、打包和发布。Windows/Mac 各自在本平台测试。
2. 应审查实际发行物中全部依赖与许可证，附带必要的 LICENSE / NOTICE；PDFium 和 pypdfium2 的具体组件许可及版本需核查，Python/Tk/httpx/jsonschema 等传递依赖同样要做清单。官方来源：https://github.com/pypdfium2-team/pypdfium2 ; https://pdfium.googlesource.com/pdfium/+/main/LICENSE 。本测试包不包含第三方运行库二进制，启动脚本从 PyPI 安装依赖。
3. Apple Developer Program、App Store Connect、隐私政策、App Privacy 申报、沙盒和网络出站权限、用户选中文档读写、安全存放 Key、数据删除、崩溃恢复、商店审核均需准备。付费下载或合规 IAP 方案另行设计；BYOK 让用户支付 API 费，但并不自动保证通过 Apple 审核。官方：https://developer.apple.com/programs/ ; https://developer.apple.com/app-store/review/guidelines/ ; https://developer.apple.com/documentation/security/app-sandbox 。
4. 不应宣传“无损/绝对准确/节省固定比例”直到完成对照验证。不应使用 OpenAI/ChatGPT 商标暗示官方合作或背书。公开发布前确定产品名、开发者与权利归属、开源许可清单、服务商条款、隐私与用户支持方式。
