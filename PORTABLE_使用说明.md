# Research PDF Converter · Windows x64 便携测试版

本说明适用于已经由 Windows 构建环境生成的 `ResearchPDFConverter_Windows_x64_Portable.zip`，不适用于包含源码的构建包。

1. 完整解压 ZIP 到普通文件夹（不要在压缩包内直接打开程序）。
2. 双击 `ResearchPDFConverter.exe`。保留旁边的 `_internal` 目录。
3. 在软件内配置自己的 API Key 并选择文献。使用者不需要安装 Python，也不需要管理员权限；首次启动不需要安装软件依赖。API 实际调用需要网络。
4. 输出文件夹由你选择。配置（不含 API Key）及学习库保存在当前 Windows 用户的 `%LOCALAPPDATA%\ResearchPDFConverter`，升级前可自行备份。

当前是未签名的内部测试版，不是商店正式发布版。系统可能显示未知发布者提示；仅在确认来源及校验值后使用，不需要关闭系统安全功能。若程序启动失败，请保留报错并反馈。

测试说明：软件逻辑和打包启动检查不等同于真实 API 调用成功或科研文献精度验收。
