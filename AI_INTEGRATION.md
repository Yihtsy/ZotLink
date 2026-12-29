# Local AI integration 本地 AI 调用指南

ZotLink 0.9.0 · Windows · Experimental local interfaces. No MCP server is required or included.

适用于 ZotLink 0.9.0。以下是现有 Windows 本地助手的调用约定，可能随版本变化。插件没有内置 MCP 服务。AI 助手需要获得本地命令执行权限。

## A1. Check the environment 检查环境

Install and enable ZotLink first. Use a confirmed local PDF and a unique output path. The PDF helper can run while Zotero is closed. Imports and navigation require a running Zotero desktop client.

安装并启用插件后，确认助手文件存在。独立 PDF 操作可在 Zotero 关闭后运行，导入和定位要求 Zotero 已开启。以下 PowerShell 示例按顺序运行，先把示例路径改为已下载到本机的测试副本。

~~~powershell
$base = Join-Path $env:LOCALAPPDATA 'ZotLink\windows-menu'
$runner = Join-Path $base 'pdf\runner.py'
$pdf = 'D:\Test\sample.pdf'
if (!(Test-Path -LiteralPath $runner)) { throw 'ZotLink helper missing' }
$file = Get-Item -LiteralPath $pdf -ErrorAction Stop
if ($file.PSIsContainer -or $file.Extension -ne '.pdf' -or ([int]$file.Attributes -band 0x441000)) {
    throw 'Expected a local PDF'
}
py -3 -B -c "import pikepdf, pypdf, requests, pydfdoi"
if ($LASTEXITCODE) { throw 'Check Python dependencies' }
~~~

Use the Python environment selected by py -3 with pydfdoi >= 0.1.4. Online lookups may send identifiers to Crossref or CNKI.

使用 py -3 对应的环境，要求 pydfdoi 至少为 0.1.4。题录查询可能向 Crossref 或知网发送标识符。未经授权不下载云端文件、不批量操作。

## A2. Preview a name 只预览文件名

The following command returns a proposed filename without renaming or writing the PDF. The dash lets ZotLink discover the DOI. Check the JSON even when the process exits successfully.

以下命令按已保存模板预览名称，不移动或写入 PDF。横杠表示自动识别 DOI。第三个参数也可传入已经核实的纯 DOI，此时优先采用该值。只有返回 filename 才表示得到候选名。

~~~powershell
$plan = Join-Path $env:TEMP ("zotlink-" + [guid]::NewGuid().ToString('N') + ".json")
try {
    py -3 -B $runner --plan-rename $pdf '-' $plan
    if ($LASTEXITCODE -or !(Test-Path -LiteralPath $plan)) { throw 'No plan' }
    $result = Get-Content -Raw -Encoding UTF8 -LiteralPath $plan | ConvertFrom-Json
    if (!$result.filename) { throw ($result.reason, $result.message -join ' ') }
    $result.filename
} finally {
    Remove-Item -LiteralPath $plan -ErrorAction SilentlyContinue
}
~~~

## A3. Modify a PDF 修改 PDF

Run one authorized operation at a time. These commands can change the original file. There is no general dry-run switch.

一次只执行一项已获授权的操作。下列命令可能直接修改源文件，没有通用的试运行选项。先备份或使用副本，核验结果后再处理下一篇。

| Mode 模式 | Effect 操作 |
| --- | --- |
| doi-metadata-only | Update DOI metadata and viewer settings · 更新 DOI、DOI URL，可能更新标题和阅读器设置 |
| rename-plus | Apply the saved template · 按模板改名，可能同时更新元数据，保留 CNKI 回退 |
| page-labels | Align page labels and update metadata · 根据题录对齐页码标签并更新元数据 |

~~~powershell
# Only after approval. 仅在获得授权后执行。
py -3 -B $runner --mode rename-plus --no-dialog $pdf
~~~

The worker can queue a request and return immediately. A zero exit code alone does not prove completion.

检查助手目录下的 pdf-report-latest.json。它是共享的最近一批报告，可能被覆盖。核对报告更新时间、目标路径、ok、skipped、message，并回读实际文件。遇到并发或无法确认归属时停止，勿盲目重试。--no-dialog 仅抑制本次普通完成提示。重命名后使用返回的新路径。

## A4. Import or locate 导入或定位

Use the same single-file requests as Explorer. Run only one line below for the intended action. An import can create collections, add items, link attachments or update an existing item.

使用附件顶层目录内的绝对路径，按目的只执行一行。定位文献要求链接路径匹配。导入可能新建分类、条目或复用已有条目、关联文件，并按文件名前缀更新简记。定位文件夹也可能新建分类。

~~~powershell
$helper = Join-Path $base 'folder.vbs'
# Locate an existing linked PDF 定位已入库的文件
cscript.exe //nologo $helper $pdf locate-pdf
# Import one PDF 导入单篇文献
cscript.exe //nologo $helper $pdf import-pdf
# Locate or create the folder's collection 定位或建立分类
cscript.exe //nologo $helper $file.DirectoryName
~~~

The launcher is asynchronous. Verify the item, collection and linked path independently. Do not edit Zotero databases or ZotLink indexes directly.

启动器异步提交，不返回条目键。排队不计入执行超时。用 Zotero 界面或获准的只读 API 核对父条目、所属分类和附件路径。仅有相同 DOI 不代表该路径已关联。超时先核对，禁止直接编辑数据库、机内码索引或内部队列文件。详见[手册 D7、G7、I6](USER_MANUAL.md)。
