param(
    [Parameter(Mandatory = $false)]
    [string]$Version,

    [Parameter(Mandatory = $false)]
    [string]$Notes = "",

    [switch]$LocalBuildOnly
)

$ErrorActionPreference = "Stop"

# 1. Python 탐색
$python = Join-Path $env:LOCALAPPDATA "Programs\Python\Python312\python.exe"
if (-not (Test-Path $python)) {
    $cmd = Get-Command python -ErrorAction SilentlyContinue | Where-Object { $_.Source -notmatch 'WindowsApps' } | Select-Object -First 1
    if ($cmd) { $python = $cmd.Source } else { throw "Python 3.12를 찾을 수 없습니다." }
}

# 2. 버전 업데이트 (지정 시)
if ($Version) {
    $cleanVer = $Version.TrimStart('v')
    & $python -c "import configparser; c=configparser.ConfigParser(); c.read('config.ini', encoding='utf-8'); c.set('VERSION', 'current_version', '$cleanVer'); f=open('config.ini', 'w', encoding='utf-8'); c.write(f); f.close()"
    Write-Host "[OK] config.ini 버전 업데이트: $cleanVer" -ForegroundColor Green
} else {
    $cleanVer = (& $python -c "import configparser; c=configparser.ConfigParser(); c.read('config.ini', encoding='utf-8'); print(c.get('VERSION', 'current_version').strip())").Trim()
}
$tag = "v$cleanVer"

# 3. 문법 검증
Write-Host "[1/3] 문법 검증 중..." -ForegroundColor Cyan
& $python -m py_compile main_pyside.py ui_pyside.py login_ui.py logic.py database.py local_credentials.py updater.py
if ($LASTEXITCODE -ne 0) { throw "문법 검증 실패" }

# 4. 로컬 빌드 전용 옵션
if ($LocalBuildOnly) {
    Write-Host "[2/3] 로컬 PyInstaller 빌드 중..." -ForegroundColor Cyan
    & $python -m PyInstaller AuctionManager.spec --clean --noconfirm
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller 빌드 실패" }
    Write-Host "[OK] 빌드 완료: dist\AuctionManager.exe" -ForegroundColor Green
    exit 0
}

# 5. Git 커밋 & 푸시 (GitHub Actions가 자동 빌드/릴리스 수행)
$gitExe = "C:\Program Files\Git\cmd\git.exe"
if (-not (Test-Path $gitExe)) {
    $gitCmd = Get-Command git -ErrorAction SilentlyContinue
    if ($gitCmd) { $gitExe = $gitCmd.Source } else { throw "git이 설치되어 있지 않습니다. 'winget install --id Git.Git -e'로 설치 후 저장소를 연결하세요." }
}
if (-not (Test-Path ".git")) {
    throw "현재 폴더가 Git 저장소로 초기화되지 않았습니다. git init 및 remote origin(freizer93/AuctionManager) 연결이 필요합니다."
}

$commitMsg = if ($Notes) { "release: $tag - $Notes" } else { "release: $tag" }
Write-Host "[2/3] 변경 사항 커밋 중 ($commitMsg)..." -ForegroundColor Cyan
& $gitExe add -A
& $gitExe commit -m $commitMsg

$branch = (& $gitExe rev-parse --abbrev-ref HEAD).Trim()
if (-not $branch -or $branch -eq "HEAD") { $branch = "master" }

Write-Host "[3/3] 태그($tag) 생성 및 GitHub 푸시 중 ($branch)..." -ForegroundColor Cyan
& $gitExe tag -f $tag
& $gitExe push origin $branch
& $gitExe push origin $tag --force

Write-Host "[OK] 푸시 완료! GitHub Actions가 자동으로 AuctionManager.exe를 빌드하고 $tag 릴리스를 배포합니다." -ForegroundColor Green
