# OneFeed 安装包验证脚本（请在普通 PowerShell 窗口里跑，不要在 DSH agent shell 里跑）
# 用法: powershell -ExecutionPolicy Bypass -File scripts\verify-installer.ps1
param(
  [string]$Installer = "$PSScriptRoot\..\dist\OneFeed-Setup-0.4.0-win64.exe",
  [string]$Dir = "$env:TEMP\onefeed-verify"
)
$ErrorActionPreference = 'Stop'
if (-not (Test-Path $Installer)) { throw "找不到安装包: $Installer" }
if (Test-Path $Dir) { Remove-Item -Recurse -Force $Dir }
$tmp = Join-Path $env:USERPROFILE 'onefeed-verify-tmp'
New-Item -ItemType Directory -Force -Path $tmp | Out-Null
$env:TEMP = $tmp
$env:TMP = $tmp
$log = Join-Path $tmp 'onefeed-verify.log'
Write-Host "[1/4] 静默安装到 $Dir"
$p = Start-Process -FilePath $Installer -ArgumentList '/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART',"/DIR=$Dir","/LOG=$log" -PassThru -Wait
"    exit=$($p.ExitCode)"
$exe = Join-Path $Dir 'OneFeed.exe'
if (-not (Test-Path $exe)) { Write-Host 'FAIL: 安装后没有 OneFeed.exe'; Get-Content $log -Tail 20; exit 1 }
$plugins = Get-ChildItem (Join-Path $Dir '_internal\plugins') -Directory -ErrorAction SilentlyContinue
"[2/4] 插件 $(@($plugins).Count) 个: $((@($plugins).Name) -join ', ')"
if (@($plugins).Count -ne 7) { Write-Host 'FAIL: 插件数不是 7'; exit 1 }
Write-Host '[3/4] 起服务并请求 /api/health'
$home = Join-Path $env:USERPROFILE 'onefeed-verify-home'
if (Test-Path $home) { Remove-Item -Recurse -Force $home }
$env:ONEFEED_HOME = $home
$srv = Start-Process -FilePath $exe -ArgumentList '--no-browser','--port','18977' -PassThru
$ok = $false
for ($i = 0; $i -lt 40; $i++) {
  Start-Sleep -Milliseconds 750
  try { $resp = Invoke-WebRequest 'http://127.0.0.1:18977/api/health' -TimeoutSec 2 -UseBasicParsing; if ($resp.StatusCode -eq 200) { $ok = $true; break } } catch {}
}
if ($srv -and -not $srv.HasExited) { Stop-Process -Id $srv.Id -Force }
if (-not $ok) { Write-Host 'FAIL: /api/health 没起来'; exit 1 }
Write-Host '    health OK'
Write-Host '[4/4] 静默卸载'
$un = Join-Path $Dir 'unins000.exe'
if (Test-Path $un) { $u = Start-Process -FilePath $un -ArgumentList '/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART' -PassThru -Wait; "    uninstall exit=$($u.ExitCode)" } else { Write-Host '    WARN: 没找到 unins000.exe' }
Start-Sleep -Seconds 2
if (Test-Path $Dir) { Write-Host '    WARN: 安装目录没删干净，残留:'; Get-ChildItem $Dir | Select-Object -First 10 Name }
else { Write-Host '    目录已清理' }
Remove-Item -Recurse -Force $home -ErrorAction SilentlyContinue
Remove-Item -Recurse -Force $tmp -ErrorAction SilentlyContinue
Write-Host 'PASS: 安装 / 启动 / 卸载 全流程通过'
