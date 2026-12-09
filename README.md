# 枪火重生存档编辑器 · WPF 版

这是原 Python 编辑器的 C# 移植版，面向 Windows 和 .NET Framework 4.8（`net48`）。运行不需要 Python，也不用单独安装 Newtonsoft.Json：它由 Costura 打包进 EXE。武器资料表及存档参数编译进核心程序集；不会联网、自动找存档或接触游戏进程。

## 使用

1. 先备份原存档，退出游戏再编辑。
2. 启动 `GunfireReborn.Editor.exe`（保留同目录的 `GunfireReborn.Core.dll`），点击「打开存档…」选择 PC 版 EF2S `.dat` 文件。也可把 `.dat` 文件路径作为启动参数传入。
3. 修改灵玉或编辑宝库武器。可添加、替换、复制和移除武器，还可以按名称、ID 或品质搜索词条并配置兼容的前缀。
4. 点击「另存为…」。建议写到新路径并确认结果，再替换游戏里的文件。界面上的「应用」只更新内存，不会修改原文件。

未修改的存档按原字节导出；只修改灵玉时保留原宝库密文。保存前重新解码验证，并检查灵玉和宝库以外的字段；校验通过后才使用同目录的临时文件完成替换。保留未收录的原始词条和前缀；已知不兼容的词条须手动移除或更换。对不支持的格式或序列化类型会报错，不尝试强制写入。

## 构建和测试

使用 Visual Studio 2022（安装「.NET 桌面开发」和 .NET Framework 4.8 开发人员包），打开 `GunfireReborn.sln`。或者在 Windows 上用 .NET SDK 从仓库根目录执行：

```powershell
dotnet build .\wpf\GunfireReborn.sln -c Release
.\wpf\GunfireReborn.Editor\bin\Release\net48\GunfireReborn.Editor.exe
```

发布时分发 `wpf/GunfireReborn.Editor/bin/Release/net48/` 中的 `GunfireReborn.Editor.exe`、`GunfireReborn.Editor.exe.config` 和 `GunfireReborn.Core.dll` 即可。

```powershell
# 原生 C# 回归测试，不需要 Python
.\wpf\GunfireReborn.Tests\bin\Release\net48\GunfireReborn.Tests.exe

# 可选：在已安装原版 requirements.txt 的 Python 环境中运行跨语言验证
python .\wpf\verify_interop.py
```

测试只使用合成存档。跨语言验证由原版生成 EF2S 文件，交由 C# 编辑，再用原版读取并核对灵玉、武器、未知字段和宝库密文。

| 项目 | 职责 |
| --- | --- |
| `GunfireReborn.Editor` | WPF 主窗口、资料选择器、文件对话框和编辑状态 |
| `GunfireReborn.Core` | 离线资料、EF2S/宝库编解码、数据类型保留、验证和保存 |
| `GunfireReborn.Tests` | 合成存档回归与互读测试入口 |
