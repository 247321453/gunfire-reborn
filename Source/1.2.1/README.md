# 枪火重生存档编辑器 1.2.1（非官方修复版）

基于[原帖](https://tieba.baidu.com/p/11272464952)的 1.2 源码修改。使用方法与修复范围见压缩包内的《使用与更新说明》。

## 改动

- `steam_accounts.py` 根据存档位置和系统登记的 Steam 安装目录，识别本机具有该游戏存档目录的账号。只检查目录名和目录是否存在，不读取其他存档内容。
- `vault_codec.py` 和 `save_document.py` 优先使用存档的建档信息。加密宝库验证失败时，才尝试本机候选账号。保留完整性校验，保存时沿用成功解密的账号，导出后重新解码核对。
- `test_editor.py` 增加建档账号不一致、路径识别、损坏数据拒绝和无需回退时不查询本机账号的测试。界面标题和构建版本更新至 1.2.1。

## 从源码构建

使用 Windows x64、Python 3.10.10（含 Tcl/Tk）。在源码目录打开 PowerShell 并运行以下命令。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\build_editor.ps1 -Python .\.venv\Scripts\python.exe
```

构建脚本运行 24 项测试并核对资料表，成功后将 EXE 写入 dist 目录。安装依赖需要联网，编辑器运行时无需联网。

随附 EXE 的 SHA-256 为 `DC26072CF1638BDCF4BCD8CA0D557C572BCF7BD48AF659FA905F71257425CB44`。构建时间和环境可能影响重新打包后的文件哈希。
