$ErrorActionPreference='Stop'
$source=Get-Content -Raw -Encoding UTF8 (Join-Path $PSScriptRoot '../content/windows-folder.ps1')
$code=$source.Substring($source.IndexOf('    $submitted =')).Split('} catch {')[0]
$code=$code.Replace('[DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()', '$script:clock').Replace('exit','return')
$wait=[scriptblock]::Create($code)
$request='req'; $response='res'; $status='state'
function Test-Path($LiteralPath) {
 if ($LiteralPath -eq 'res') { return ($case -in 'success','failure' -and $script:clock -ge 90000) }
 return $case -ne 'offline'
}
function Get-Content($LiteralPath,[switch]$Raw,$Encoding) {
 if ($LiteralPath -eq 'res') { return (@{ok=($case -eq 'success');message='failed'} | ConvertTo-Json) }
 if ($case -eq 'lost') { return '{"phase":"queued","time":0}' }
 if ($script:clock -ge 75000) { return '{"phase":"running","time":75000}' }
 return (@{phase='queued';time=$script:clock} | ConvertTo-Json)
}
function Start-Sleep($Milliseconds) { $script:clock+=5000; if($script:clock -gt 140000){throw 'timeout guard failed'} }
function Remove-Item($LiteralPath,[switch]$Force,$ErrorAction) { if($LiteralPath -ne 'req'){throw 'unexpected removal'} }
function Notify($text) { $script:notice=$text }
foreach($case in 'success','failure','lost','offline','slow') {
 $script:notice=''; $script:clock=0
 & $wait
 $expected=@{success='^$';failure='failed';lost='排队连接';offline='未响应';slow='执行超过'}
 if($script:notice -notmatch $expected[$case]){throw "$case failed at $script:clock"}
 Write-Output "$case passed at $script:clock"
}
