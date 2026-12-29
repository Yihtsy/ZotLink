param([string]$Folder, [string]$Action = 'locate')
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
function Notify([string]$Text) {
    [System.Windows.Forms.MessageBox]::Show($Text, 'ZotLink') | Out-Null
}
try {
    $base = Join-Path $env:LOCALAPPDATA 'ZotLink\windows-menu'
    $configPath = Join-Path $base 'root.json'
    if (Test-Path -LiteralPath $configPath) {
        $config = Get-Content -LiteralPath $configPath -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($config.root) {
            $rootPath = [IO.Path]::GetFullPath($config.root).TrimEnd('\', '/')
            $folderPath = [IO.Path]::GetFullPath($Folder).TrimEnd('\', '/')
            if ($Action -in @('import-pdf', 'locate-pdf')) { $folderPath = [IO.Path]::GetDirectoryName($folderPath) }
            $inside = $folderPath.Equals($rootPath, [StringComparison]::OrdinalIgnoreCase) -or
                $folderPath.StartsWith($rootPath + '\', [StringComparison]::OrdinalIgnoreCase)
            if (-not $inside) {
                Notify '该文件夹不在 ZotLink 设置的附件顶层目录内，请检查路径或顶层目录设置。'
                exit
            }
        }
    }
    if (-not (Get-Process zotero -ErrorAction SilentlyContinue)) {
        Notify 'Zotero 尚未开启，请先启动 Zotero 再重试。'
        exit
    }
    $id = [Guid]::NewGuid().ToString('N')
    $request = Join-Path $base ($id + '.request.json')
    $response = Join-Path $base ($id + '.response.json')
    $status = Join-Path $base ($id + '.status.json')
    $temporary = Join-Path $base ($id + '.tmp')
    @{ path = $Folder; action = $Action; createdAt = [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds() } |
        ConvertTo-Json -Compress | Set-Content -LiteralPath $temporary -Encoding UTF8
    Move-Item -LiteralPath $temporary -Destination $request
    $submitted = [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()
    $phase = 'waiting'
    $stamp = $submitted
    while ($true) {
        if (Test-Path -LiteralPath $response) {
            $result = Get-Content -LiteralPath $response -Raw -Encoding UTF8 | ConvertFrom-Json
            if (-not $result.ok) { Notify $result.message }
            exit
        }
        if (Test-Path -LiteralPath $status) {
            $state = Get-Content -LiteralPath $status -Raw -Encoding UTF8 | ConvertFrom-Json
            $phase = $state.phase
            $stamp = [long]$state.time
        }
        if ([DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds() - $stamp -ge 60000) {
            if (Test-Path -LiteralPath $response) { continue }
            Remove-Item -LiteralPath $request -Force -ErrorAction SilentlyContinue
            if (Test-Path -LiteralPath $response) { continue }
            if ($phase -eq 'running') { Notify 'ZotLink 执行超过 60 秒，可能仍在处理。请先核对文库，避免重复导入。' }
            elseif ($phase -eq 'queued') { Notify 'ZotLink 排队连接已中断，请检查插件和文库状态。' }
            else { Notify 'ZotLink 未响应，请确认插件已启用并等待 Zotero 完成启动后重试。' }
            exit
        }
        Start-Sleep -Milliseconds 250
    }
} catch {
    Notify $_.Exception.Message
} finally {
    foreach ($file in @($request, $response, $temporary, $status)) {
        if ($file -and (Test-Path -LiteralPath $file)) {
            Remove-Item -LiteralPath $file -Force -ErrorAction SilentlyContinue
        }
    }
}
