# Start, restart, check or stop the LINE test bot on this computer.
#
#   start_bot.ps1            stop what is running, open a new tunnel, start the bot, tell LINE
#   start_bot.ps1 -Status    is it reachable right now?
#   start_bot.ps1 -Stop      stop the bot and the tunnel
#
# The bot and the tunnel run in their own minimised windows. Closing those windows stops them.
param([switch]$Status, [switch]$Stop)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$Python = Join-Path $Root ".venv\Scripts\python.exe"
$StateFolder = Join-Path $Root "data\state"
$TunnelLog = Join-Path $StateFolder "tunnel.log"
$Port = 8788
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$env:PYTHONPATH = "src"
$env:PYTHONIOENCODING = "utf-8"

function Get-BotProcess {
    Get-CimInstance Win32_Process | Where-Object {
        ($_.Name -eq "cloudflared.exe" -and $_.CommandLine -like "*127.0.0.1:$Port*") -or
        ($_.Name -like "python*" -and ($_.CommandLine -like "*p6ri.composition*--line*" -or
                                       $_.CommandLine -like "*speech_worker.py*" -or
                                       $_.CommandLine -like "*meaning_worker.py*"))
    }
}

function Stop-Bot {
    $found = @(Get-BotProcess)
    foreach ($one in $found) {
        Stop-Process -Id $one.ProcessId -Force -ErrorAction SilentlyContinue
    }
    return $found.Count
}

function Get-TunnelUrl {
    if (-not (Test-Path $TunnelLog)) { return "" }
    $match = [regex]::Matches((Get-Content $TunnelLog -Raw), "https://(?!api\.)[a-z0-9]+(-[a-z0-9]+)+\.trycloudflare\.com")
    if ($match.Count) { return $match[$match.Count - 1].Value }
    return ""
}

function Test-Health([string]$Url) {
    try { return (Invoke-WebRequest -UseBasicParsing -Uri "$Url/health" -TimeoutSec 10).StatusCode -eq 200 }
    catch { return $false }
}

if ($Stop) {
    Write-Host "ปิดแล้ว $(Stop-Bot) โปรเซส"
    exit 0
}

if ($Status) {
    $url = Get-TunnelUrl
    $running = @(Get-BotProcess).Count
    if ($url -and (Test-Health $url)) { Write-Host "บอทออนไลน์ (โปรเซส $running)"; exit 0 }
    Write-Host "บอทไม่ออนไลน์ (โปรเซส $running) ให้ดับเบิลคลิก start_bot.cmd"
    exit 1
}

if (-not (Test-Path $Python)) { Write-Host "ไม่พบ $Python"; exit 1 }
$cloudflared = (Get-Command cloudflared -ErrorAction SilentlyContinue).Source
if (-not $cloudflared) { Write-Host "ไม่พบโปรแกรม cloudflared"; exit 1 }

Write-Host "1/4 ปิดของเก่า ($(Stop-Bot) โปรเซส)"
Start-Sleep -Seconds 2
New-Item -ItemType Directory -Force $StateFolder | Out-Null
if (Test-Path $TunnelLog) { Remove-Item $TunnelLog -Force }

Write-Host "2/4 เปิดอุโมงค์"
Start-Process -FilePath $cloudflared -WindowStyle Minimized -ArgumentList @(
    "tunnel", "--url", "http://127.0.0.1:$Port", "--logfile", "`"$TunnelLog`"")
$url = ""
foreach ($i in 1..30) {
    Start-Sleep -Seconds 2
    $url = Get-TunnelUrl
    if ($url) { break }
}
if (-not $url) { Write-Host "อุโมงค์ไม่ให้ที่อยู่ภายใน 60 วินาที ตรวจอินเทอร์เน็ตแล้วลองใหม่"; exit 1 }

Write-Host "3/4 เปิดบอท"
Start-Process -FilePath $Python -WindowStyle Minimized -WorkingDirectory $Root -ArgumentList @(
    "-u", "-m", "p6ri.composition", "--line", "data\knowledge\knowledge.db", "--public-url", $url)
$ready = $false
foreach ($i in 1..18) {
    Start-Sleep -Seconds 5
    if (Test-Health $url) { $ready = $true; break }
}
if (-not $ready) { Write-Host "บอทยังไม่ตอบภายใน 90 วินาที ดูข้อความในหน้าต่างบอทที่ย่อไว้"; exit 1 }

Write-Host "4/4 แจ้งที่อยู่ใหม่ให้ LINE"
foreach ($i in 1..4) {  # a new address may need a moment before LINE accepts it
    $ErrorActionPreference = "Continue"
    & $Python -X utf8 scripts\line_webhook.py set $url | Out-Null
    $code = $LASTEXITCODE
    $ErrorActionPreference = "Stop"
    if ($code -eq 0) {
        $ErrorActionPreference = "Continue"  # the menu's links follow the new address
        & $Python -X utf8 scripts\line_richmenu.py install | Out-Null
        if ($LASTEXITCODE -ne 0) { Write-Host "เมนู LINE ยังไม่อัปเดต" }
        Write-Host "พร้อมใช้งาน ทดลองพิมพ์ใน LINE ได้เลย"; exit 0
    }
    Start-Sleep -Seconds 15
}
Write-Host "LINE ยังไม่รับที่อยู่ใหม่ ลองดับเบิลคลิกอีกครั้งในอีกสักครู่"
exit 1
