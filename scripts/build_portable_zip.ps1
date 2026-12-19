<#
.SYNOPSIS
    Builds GEMA-Portable-Windows.zip using the official Python 3.12 Embeddable Package
    so any SENA instructor can download, unzip, and double-click Iniciar_GEMA.bat without
    installing Python or using a terminal.
#>

$ErrorActionPreference = "Stop"

$PythonVersion = "3.12.10"
$EmbedZipUrl = "https://www.python.org/ftp/python/$PythonVersion/python-$PythonVersion-embed-amd64.zip"
$GetPipUrl = "https://bootstrap.pypa.io/get-pip.py"

$RootDir = Split-Path -Parent $PSScriptRoot
$DistDir = Join-Path $RootDir "dist"
$StageDir = Join-Path $DistDir "GEMA-Portable-Windows"
$PythonDir = Join-Path $StageDir "python"
$OutputZip = Join-Path $DistDir "GEMA-Portable-Windows.zip"

Write-Host "==> Cleaning previous build..."
if (Test-Path $StageDir) { Remove-Item -Recurse -Force $StageDir }
if (Test-Path $OutputZip) { Remove-Item -Force $OutputZip }
New-Item -ItemType Directory -Force -Path $PythonDir | Out-Null

$EmbedZip = Join-Path $DistDir "python-embed.zip"
$GetPipPy = Join-Path $DistDir "get-pip.py"

if (-not (Test-Path $EmbedZip)) {
    Write-Host "==> Downloading official Python $PythonVersion embeddable package..."
    Invoke-WebRequest -Uri $EmbedZipUrl -OutFile $EmbedZip
}
if (-not (Test-Path $GetPipPy)) {
    Write-Host "==> Downloading get-pip.py..."
    Invoke-WebRequest -Uri $GetPipUrl -OutFile $GetPipPy
}

Write-Host "==> Extracting embedded Python..."
Expand-Archive -Path $EmbedZip -DestinationPath $PythonDir -Force

# Enable site-packages and parent folder import in python312._pth
$PthFile = Get-ChildItem -Path $PythonDir -Filter "python*._pth" | Select-Object -First 1
$PthContent = Get-Content $PthFile.FullName
$PthContent = $PthContent -replace "^#import site", "import site"
$PthContent += ".."
Set-Content -Path $PthFile.FullName -Value $PthContent -Encoding ASCII

$EmbedPython = Join-Path $PythonDir "python.exe"

Write-Host "==> Bootstrapping pip inside embedded Python..."
& $EmbedPython $GetPipPy --no-warn-script-location

Write-Host "==> Installing GEMA dependencies (no pytest needed in portable zip)..."
$PortableReqs = Join-Path $DistDir "requirements-portable.txt"
Get-Content (Join-Path $RootDir "requirements.txt") | Where-Object { $_ -notmatch "^pytest" } | Set-Content $PortableReqs
& $EmbedPython -m pip install --no-cache-dir --no-warn-script-location -r $PortableReqs

Write-Host "==> Copying GEMA application files (excluding .env and local gema.db)..."
Copy-Item -Recurse -Path (Join-Path $RootDir "app") -Destination (Join-Path $StageDir "app")
Copy-Item -Path (Join-Path $RootDir "Iniciar_GEMA.bat") -Destination $StageDir
Copy-Item -Path (Join-Path $RootDir "gema.ico") -Destination $StageDir
Copy-Item -Path (Join-Path $RootDir ".env.example") -Destination $StageDir
Copy-Item -Path (Join-Path $RootDir "LICENSE") -Destination $StageDir
Copy-Item -Path (Join-Path $RootDir "README.md") -Destination $StageDir

# Create clean data/docs folder and copy ONLY public PDFs if present
$StageDocs = Join-Path $StageDir "data\docs"
New-Item -ItemType Directory -Force -Path $StageDocs | Out-Null
$LocalDocs = Join-Path $RootDir "data\docs"
if (Test-Path $LocalDocs) {
    Get-ChildItem -Path $LocalDocs -Filter "*.pdf" | Copy-Item -Destination $StageDocs
}

# Strip __pycache__ folders before zipping
Get-ChildItem -Path $StageDir -Recurse -Directory -Filter "__pycache__" | Remove-Item -Recurse -Force

Write-Host "==> Creating $OutputZip ..."
Compress-Archive -Path $StageDir -DestinationPath $OutputZip -CompressionLevel Optimal

$SizeMB = [math]::Round((Get-Item $OutputZip).Length / 1MB, 1)
Write-Host "==> DONE! Portable package ready: $OutputZip ($SizeMB MB)"
