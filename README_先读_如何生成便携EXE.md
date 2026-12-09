# 无须在个人电脑安装 Python：Windows 云构建包

**这份 ZIP 是源码及自动构建配置，不是已经编译的 Windows 便携软件。** 当前工作环境是 Linux，尚未实际运行 Windows 打包流程。应用源码和上一版相同；新增独立入口、离线打包检查和云构建工作流。

## 一次性设置（使用 GitHub 私有仓库）

1. 在 https://github.com/new 创建一个自己的 Private 仓库。不要把仓库设成公开，除非你明确希望公开源码。
2. 解压此包，将其中所有文件和目录（包括 `.github/workflows/windows-portable.yml`）上传到仓库根目录，不要多套一层文件夹。确认仓库界面能看到 `app.py`、`rpc/` 和 `.github/workflows/windows-portable.yml`。可以用 GitHub Desktop 或网页上传。
3. 打开仓库的 Actions 页面，选择 **Build Windows portable ZIP**，点击 **Run workflow**。
4. 运行成功后，在该次运行的 Artifacts 中下载 `ResearchPDFConverter-Windows-x64-Portable`。解开下载包，取出 `ResearchPDFConverter_Windows_x64_Portable.zip` 和 SHA256.txt。再将便携 ZIP 完整解压，双击其中 `ResearchPDFConverter.exe`。

以后更新源码时可以重新运行同一工作流，无需重复搭建环境。GitHub 私有仓库的托管构建会使用账号的 Actions 配额；注意当前免费配额和计费设置，不要启用不需要的额外付费。工作流仅手动触发，不会定期运行。

## 自动检查内容

- 源码单元及集成测试；任何失败即停止。
- 使用 Windows 64 位 Python 3.12 与 PyInstaller 生成带解释器及依赖的目录式 EXE。
- 启动打包后的 EXE，检查真实 PDFium 文字读取、PDF 分页、JSON Schema 和 Tk 界面初始化；不使用真实文献，不发任何 API 请求。
- 只有检查通过后才上传构建产物及 SHA256。

## 安全和边界

不要上传自己的 API Key、私人配置、原始科研文献、病例资料、学习库或输出结果。构建过程不需要 OpenAI API Key，不需要把密钥配置到 GitHub。下载的软件仍需使用自己的 API Key 进行真实科研精度测试。未签名测试版不是面向公众的正式安装包；后续商业分发须审核第三方依赖许可证、代码签名及隐私条款。
