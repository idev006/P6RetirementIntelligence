# Open the benefit calculator to the team's phones through a temporary tunnel, check it, or close it.
#
#   start_calc.ps1            stop what is running, open a new tunnel, start the calculator, show the team link
#   start_calc.ps1 -Status    is it reachable right now? shows the team link
#   start_calc.ps1 -Stop      close the calculator and the tunnel
#   start_calc.ps1 -NewCode   make a new team code (old links stop working), then start
#
# The calculator and the tunnel run in their own minimised windows. Closing those windows stops them.
# The LINE bot is not touched.
param([switch]$Status, [switch]$Stop, [switch]$NewCode)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$Python = Join-Path $Root ".venv\Scripts\python.exe"
$Folder = Join-Path $Root "data\calc"
$TunnelLog = Join-Path $Folder "tunnel.log"
$CodeFile = Join-Path $Folder "trial_code.txt"
$LinkFile = Join-Path $Folder "team_link.txt"
$Port = 8770
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$env:PYTHONPATH = "src"
$env:PYTHONIOENCODING = "utf-8"

function Get-CalcProcess {
    Get-CimInstance Win32_Process | Where-Object {
        ($_.Name -eq "cloudflared.exe" -and $_.CommandLine -like "*127.0.0.1:$Port*") -or
        ($_.Name -like "python*" -and $_.CommandLine -like "*p6ri.composition*--calc*")
    }
}

function Stop-Calc {
    $found = @(Get-CalcProcess)
    foreach ($one in $found) { Stop-Process -Id $one.ProcessId -Force -ErrorAction SilentlyContinue }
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

function Show-Link([string]$Url) {
    $code = (Get-Content $CodeFile -Raw).Trim()
    $link = "$Url/#/?team=$code"
    Set-Content -Path $LinkFile -Value $link -Encoding utf8
    Write-Host ""
    Write-Host "ลิงก์สำหรับทีมงาน (ส่งเฉพาะในทีม):"
    Write-Host $link
    Write-Host ""
    Write-Host "บันทึกไว้ที่ data\calc\team_link.txt"
}

function Update-Menu {  # the LINE menu's calculator button follows the new address
    $ErrorActionPreference = "Continue"
    & $Python -X utf8 scripts\line_richmenu.py install | Out-Null
    if ($LASTEXITCODE -ne 0) { Write-Host "เมนู LINE ยังไม่อัปเดต" }
}

if ($Stop) {
    Write-Host "ปิดแล้ว $(Stop-Calc) โปรเซส"
    exit 0
}

if ($Status) {
    $url = Get-TunnelUrl
    if ($url -and (Test-Health $url)) { Write-Host "เครื่องคำนวณออนไลน์"; Show-Link $url; exit 0 }
    Write-Host "เครื่องคำนวณไม่ออนไลน์ ให้ดับเบิลคลิก start_calc.cmd"
    exit 1
}

if (-not (Test-Path $Python)) { Write-Host "ไม่พบ $Python"; exit 1 }
$cloudflared = (Get-Command cloudflared -ErrorAction SilentlyContinue).Source
if (-not $cloudflared) { Write-Host "ไม่พบโปรแกรม cloudflared"; exit 1 }

Write-Host "1/3 ปิดของเก่า ($(Stop-Calc) โปรเซส)"
Start-Sleep -Seconds 2
New-Item -ItemType Directory -Force $Folder | Out-Null
if (Test-Path $TunnelLog) { Remove-Item $TunnelLog -Force }
if ($NewCode -and (Test-Path $CodeFile)) { Remove-Item $CodeFile -Force; Write-Host "สร้างรหัสทีมงานใหม่ ลิงก์เก่าใช้ไม่ได้แล้ว" }

Write-Host "2/3 เปิดเครื่องคำนวณ"
Start-Process -FilePath $Python -WindowStyle Minimized -WorkingDirectory $Root -ArgumentList @(
    "-X", "utf8", "-u", "-m", "p6ri.composition", "--calc", "--no-browser")
$ready = $false
foreach ($i in 1..30) {
    Start-Sleep -Seconds 1
    if (Test-Health "http://127.0.0.1:$Port") { $ready = $true; break }
}
if (-not $ready) { Write-Host "เครื่องคำนวณไม่ตอบ ดูข้อความในหน้าต่างที่ย่อไว้"; exit 1 }

Write-Host "3/3 เปิดอุโมงค์"
Start-Process -FilePath $cloudflared -WindowStyle Minimized -ArgumentList @(
    "tunnel", "--url", "http://127.0.0.1:$Port", "--logfile", "`"$TunnelLog`"")
$url = ""
foreach ($i in 1..30) {
    Start-Sleep -Seconds 2
    $url = Get-TunnelUrl
    if ($url) { break }
}
if (-not $url) { Write-Host "อุโมงค์ไม่ให้ที่อยู่ภายใน 60 วินาที ตรวจอินเทอร์เน็ตแล้วลองใหม่"; exit 1 }
foreach ($i in 1..24) {  # a new address needs a moment before it can be reached
    if (Test-Health $url) { Show-Link $url; Update-Menu; exit 0 }
    Start-Sleep -Seconds 5
}
Show-Link $url
Update-Menu
Write-Host "ที่อยู่ยังไม่ตอบจากภายนอก ลองเปิดลิงก์ในอีกสักครู่ หรือรัน start_calc.cmd -Status"
exit 1
