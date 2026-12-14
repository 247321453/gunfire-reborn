[CmdletBinding()]
param(
    [string]$SourceRoot = $PSScriptRoot,
    [string]$Python = 'python',
    [ValidatePattern('^\d+(\.\d+){1,3}$')][string]$Version = '1.2.1'
)
$ErrorActionPreference = 'Stop'
$env:PYTHONIOENCODING = 'utf-8'
$editorSource = (Resolve-Path -LiteralPath $SourceRoot).Path
$appName = "枪火重生存档编辑器$Version"
foreach ($requiredFile in @('main.py', 'editor_ui.py', 'catalog.json', 'resources\archive_constants.json', 'test_editor.py')) {
    if (-not (Test-Path -LiteralPath (Join-Path $editorSource $requiredFile) -PathType Leaf)) {
        throw "缺少源码文件：$requiredFile"
    }
}
$uiText = Get-Content -LiteralPath (Join-Path $editorSource 'editor_ui.py') -Raw -Encoding utf8
$titlePattern = 'APP_TITLE\s*=\s*["'']枪火重生 · 存档编辑器 ' + [regex]::Escape($Version) + '["'']'
if ($uiText -notmatch $titlePattern) {
    throw "APP_TITLE 与输出版本 $Version 不一致，请先修改应用标题。"
}
& $Python -m unittest discover -s $editorSource -p 'test_editor.py' -v
if ($LASTEXITCODE -ne 0) { throw '编辑器回归测试失败。' }
$catalogCheck = Join-Path $editorSource 'catalog-research\verify_compatibility_v1_1.py'
& $Python $catalogCheck
if ($LASTEXITCODE -ne 0) { throw '资料表兼容性校验失败。更新游戏资料时需同时更新版本基线校验。' }
$outputDir = Join-Path $editorSource 'dist'
$buildDir = Join-Path $editorSource 'build'
$catalogFile = Join-Path $editorSource 'catalog.json'
$constantsFile = Join-Path $editorSource 'resources\archive_constants.json'
& $Python -m PyInstaller --noconfirm --onefile --windowed `
    --name $appName --add-data "$catalogFile;." --add-data "$constantsFile;resources" `
    --distpath $outputDir --workpath $buildDir --specpath $editorSource (Join-Path $editorSource 'main.py')
if ($LASTEXITCODE -ne 0) { throw 'EXE 构建失败。' }
$builtFile = Join-Path $outputDir "$appName.exe"
if (-not (Test-Path -LiteralPath $builtFile -PathType Leaf)) { throw '未找到构建成品。' }
Write-Output "EXE: $builtFile"
Write-Output "Bytes: $((Get-Item -LiteralPath $builtFile).Length)"
Write-Output "SHA256: $((Get-FileHash -LiteralPath $builtFile -Algorithm SHA256).Hash)"
