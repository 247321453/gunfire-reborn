# 枪火重生存档编辑器 1.2 源码

这是 Windows 离线存档编辑器。可以修改灵玉、编辑神兵宝库的 16 个槽位，以及调整武器的词条和前缀。1.2 的词条显示按双子、橙色、蓝色、绿色排序，同品质沿用添加列表的顺序。

## 直接运行源码

在 Windows 上安装 64 位 Python 3.13，保留安装程序默认提供的 Tcl/Tk。发布版使用 CPython 3.13.5 构建。在解压后的本文件所在目录打开 PowerShell，依次执行以下命令。

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

首次使用 pip 安装依赖通常需要联网。编辑器从本地读取资料表和自行选择的存档。编辑在内存中进行，点击“另存为”并确认目标后才写入文件。选择原存档路径时会覆盖原文件。

## 自行构建 EXE

在同一目录、同一虚拟环境执行以下命令。

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\build_editor.ps1 -Python .\.venv\Scripts\python.exe
```

构建脚本先用临时合成存档运行 21 项测试，再核对离线资料表的武器适配规则，最后使用 PyInstaller 打包。输出文件为 `dist\枪火重生存档编辑器1.2.exe`。

## 核对发布版文件

本次发布的 `枪火重生存档编辑器1.2.exe` 大小为 **13,909,996 字节**。在下载的 EXE 所在目录运行以下命令，核对收到的文件是否与发布时一致。

```powershell
(Get-FileHash -LiteralPath '.\枪火重生存档编辑器1.2.exe' -Algorithm SHA256).Hash
```

发布版 SHA-256 为 `4EC2A13C9CCC71BB5C1F2EEDB4C3EE43E7E05AD6803B7AB77AA70A1CF58769D5`。重新打包时，构建时间和环境可能影响整个 EXE 的哈希。

## 源码从哪里看

| 文件 | 内容 |
| --- | --- |
| `main.py`、`editor_ui.py` | 启动入口、中文界面、槽位选择、词条排序和保存对话框 |
| `save_document.py` | 字段修改、武器验证、保存前的重新解码核对，以及临时文件写入和原子替换 |
| `outer_codec.py`、`vault_codec.py` | 存档外层和宝库的编码、解码及校验 |
| `catalog.py`、`catalog.json`、`resources/` | 离线武器、词条、前缀资料及存档格式参数 |
| `synthetic_fixture.py`、`test_editor.py` | 测试存档生成和回归测试 |
| `catalog-research/` | 资料表的来源数据、生成工具与适配规则校验 |
| `build_editor.ps1`、`requirements*.txt` | 打包命令及依赖版本 |
