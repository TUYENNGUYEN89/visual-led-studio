<#
.SYNOPSIS
  1-Click Zero-Cost Setup, Local Build & Git Bootstrapper for LuminaLED Pinterest Engine.
.EXAMPLE
  .\setup_zero_cost.ps1
  .\setup_zero_cost.ps1 -NonInteractive -InstallDeps
  .\setup_zero_cost.ps1 -GitRemoteUrl "https://github.com/YOUR_USER/visual-led-studio.git"
#>
param(
    [switch]$NonInteractive,
    [switch]$InstallDeps,
    [string]$BaseUrl = "",
    [string]$PinterestVerify = "",
    [string]$PayhipUrl = "",
    [string]$BeehiivUrl = "",
    [string]$GitRemoteUrl = ""
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ProjectRoot

function Resolve-PythonExe {
    $candidates = @(
        "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe",
        "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe",
        "$env:LOCALAPPDATA\Programs\Python\Python310\python.exe",
        "C:\Python312\python.exe",
        "C:\Python311\python.exe"
    )
    foreach ($c in $candidates) {
        if (Test-Path $c) { return $c }
    }
    $cmd = Get-Command python -ErrorAction SilentlyContinue
    if ($cmd -and ($cmd.Source -notlike "*WindowsApps*")) { return $cmd.Source }
    throw "Khong tim thay Python 3.10+. Vui long cai Python tu https://www.python.org/downloads/."
}

$Py = Resolve-PythonExe
Write-Host "=== LuminaLED Zero-Cost Autopilot Setup ===" -ForegroundColor Cyan
Write-Host "[1/6] Python detected: $Py" -ForegroundColor Green

# Optional interactive configuration of site_config.json
$ConfigPath = Join-Path $ProjectRoot "site_config.json"
$Config = Get-Content $ConfigPath -Raw -Encoding UTF8 | ConvertFrom-Json

if (-not $NonInteractive) {
    Write-Host "`n[2/6] Cau hinh nhanh site_config.json (nhan Enter de giu gia tri hien tai):" -ForegroundColor Yellow
    $inBase = Read-Host "  Base URL (VD: https://luminaled.pages.dev) [$($Config.base_url)]"
    if ($inBase.Trim()) { $BaseUrl = $inBase.Trim() }

    $inVerify = Read-Host "  Pinterest Claim Verify Code [$($Config.pinterest_domain_verify)]"
    if ($inVerify.Trim()) { $PinterestVerify = $inVerify.Trim() }

    $inPayhip = Read-Host "  Payhip Store URL [$($Config.payhip_store_url)]"
    if ($inPayhip.Trim()) { $PayhipUrl = $inPayhip.Trim() }

    $inBeehiiv = Read-Host "  Beehiiv Subscribe URL [$($Config.beehiiv_subscribe_url)]"
    if ($inBeehiiv.Trim()) { $BeehiivUrl = $inBeehiiv.Trim() }
}

$changedConfig = $false
if ($BaseUrl) { $Config.base_url = $BaseUrl.TrimEnd("/"); $changedConfig = $true }
if ($PinterestVerify) { $Config.pinterest_domain_verify = $PinterestVerify; $changedConfig = $true }
if ($PayhipUrl) {
    $Config.payhip_store_url = $PayhipUrl
    $Config.affiliate_links.payhip_vj_pack = $PayhipUrl
    $Config.affiliate_links.payhip_blueprint = $PayhipUrl
    $changedConfig = $true
}
if ($BeehiivUrl) {
    $Config.beehiiv_subscribe_url = $BeehiivUrl
    $Config.affiliate_links.beehiiv_free = $BeehiivUrl
    $changedConfig = $true
}

if ($changedConfig) {
    $Config | ConvertTo-Json -Depth 6 | Set-Content $ConfigPath -Encoding UTF8
    Write-Host "  -> Da cap nhat site_config.json!" -ForegroundColor Green
}

# Check Pillow & optionally install
Write-Host "`n[3/6] Kiem tra thu vien Pillow..." -ForegroundColor Yellow
$hasPillow = (& $Py -c "import importlib.util; print('1' if importlib.util.find_spec('PIL') else '0')").Trim()
if ($hasPillow -ne "1" -and $InstallDeps) {
    Write-Host "  -> Dang cai Pillow..." -ForegroundColor Cyan
    & $Py -m pip install -r requirements.txt
    $hasPillow = (& $Py -c "import importlib.util; print('1' if importlib.util.find_spec('PIL') else '0')").Trim()
}

# Run local build & verification
Write-Host "`n[4/6] Chay kiem tra toan bo pipeline (Auto-Write Dry-Run -> Pins -> Blog -> RSS 2.0 -> Dispatch Dry-Run)..." -ForegroundColor Yellow
& $Py scripts\auto_write_post.py --dry-run --count 3
if ($hasPillow -eq "1") {
    & $Py scripts\generate_pins.py
} else {
    Write-Host "  [Luu y] May chua cai Pillow -> chay che do --manifest-only (GitHub Actions / Cloudflare Pages se tu cai Pillow va xuat anh 1000x1500 JPG)." -ForegroundColor DarkYellow
    & $Py scripts\generate_pins.py --manifest-only
}
& $Py scripts\build_site.py
& $Py -c "import xml.etree.ElementTree as ET; r=ET.parse('public/rss.xml').getroot(); assert r.attrib.get('version')=='2.0'; print('[QC] RSS 2.0 Hop le:', len(r.findall('./channel/item')), 'items')"
& $Py scripts\dispatch_pin.py --dry-run --max-pins 3

# Initialize Git repository if not already initialized
Write-Host "`n[5/6] Khoi tao Git Repository..." -ForegroundColor Yellow
if (-not (Test-Path (Join-Path $ProjectRoot ".git"))) {
    git init -b main
    Write-Host "  -> Da khoi tao Git branch main." -ForegroundColor Green
} else {
    Write-Host "  -> Git repository da ton tai." -ForegroundColor Green
}

git add .
$gitName = git config user.name 2>$null
$gitEmail = git config user.email 2>$null
if (-not $gitName) { git config user.name "LuminaLED Studio" }
if (-not $gitEmail) { git config user.email "hello@example.com" }
$status = git status --porcelain
if ($status) {
    git commit -m "feat: initialize LuminaLED zero-cost Pinterest automation engine"
    Write-Host "  -> Da commit toan bo ma nguon len nhanh main." -ForegroundColor Green
} else {
    Write-Host "  -> Working tree sach, khong co thay doi moi can commit." -ForegroundColor Green
}

Write-Host "`n[6/6] Buoc day len GitHub & Bat Autopilot 0 Dong:" -ForegroundColor Cyan
if ($GitRemoteUrl) {
    $remotes = git remote
    if ($remotes -contains "origin") {
        git remote set-url origin $GitRemoteUrl
    } else {
        git remote add origin $GitRemoteUrl
    }
    git push -u origin main
    Write-Host "  -> Da push len $GitRemoteUrl!" -ForegroundColor Green
} else {
    Write-Host "  1. Tao 1 repo moi tren https://github.com/new (vi du: visual-led-studio)"
    Write-Host "  2. Chay 2 lenh sau de day code len GitHub:"
    Write-Host "     git remote add origin https://github.com/<USERNAME>/<REPO>.git" -ForegroundColor White
    Write-Host "     git push -u origin main" -ForegroundColor White
    Write-Host "  3. Noi repo vao Cloudflare Pages (0d) + Import automation/make_pinterest_webhook_blueprint.json vao Make.com Free + Dan MAKE_WEBHOOK_URL (va GEMINI_API_KEY mien phi neu muon AI tu viet bai) vao GitHub Secrets!"
}
Write-Host "`nHoan tat! He thong san sang chay tu dong 100% o muc `$0/thang." -ForegroundColor Green
