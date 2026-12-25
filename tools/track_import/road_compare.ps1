# SPDX-License-Identifier: GPL-2.0-or-later
[CmdletBinding()]
param(
    [string]$DataRoot = 'H:\DC-Track-Test',
    [string]$Trial = 'H:\DC-Track-Test\work\road-trial-b99fdu63',
    [string]$Game = 'H:\ws-c68eb0ceaa\out\DriveClubGame.diagnostics.exe',
    [switch]$Contact,
    [switch]$ProviderCheck,
    [switch]$Realign,
    [switch]$AiCrest,
    [switch]$Offline
)
$ErrorActionPreference = 'Stop'
$Work = Join-Path $DataRoot 'work'
$Tools = Join-Path $Work ('road-tools-' + [guid]::NewGuid().ToString('N'))
$Private = Join-Path $Tools 'python'
$Library = Join-Path $Tools 'library'
$Diagnostic = Join-Path $Tools 'environment.json'
$OriginalLib = $env:LIBCAPSTONE_PATH
$OriginalTls = [Net.ServicePointManager]::SecurityProtocol
$Info = [ordered]@{ system = $null; isolated = $null; stage = 'setup' }
function Get-RoadDependency([string]$Url, [string]$Hash, [string]$Destination) {
    $Zip = Join-Path $Tools ($Hash + '.zip')
    # Reuse only a previously downloaded, hash-verified archive. Never run
    # the interpreter or libraries in an earlier experiment directory.
    $Cached = Get-ChildItem -LiteralPath $Work -Directory -Filter 'road-tools-*' |
        ForEach-Object { Join-Path $_.FullName ($Hash + '.zip') } |
        Where-Object { (Test-Path -LiteralPath $_ -PathType Leaf) -and
            (Get-FileHash -LiteralPath $_ -Algorithm SHA256).Hash -eq $Hash } |
        Select-Object -First 1
    if ($Cached) { Copy-Item -LiteralPath $Cached -Destination $Zip }
    else { Invoke-WebRequest -UseBasicParsing -Uri $Url -OutFile $Zip -TimeoutSec 120 }
    if ((Get-FileHash -LiteralPath $Zip -Algorithm SHA256).Hash -ne $Hash) {
        throw "Download checksum mismatch for $Zip"
    }
    [IO.Compression.ZipFile]::ExtractToDirectory($Zip, $Destination)
}
New-Item -ItemType Directory -Path $Tools -ErrorAction Stop | Out-Null
try {
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    [Net.ServicePointManager]::SecurityProtocol = $OriginalTls -bor [Net.SecurityProtocolType]::Tls12
    if ($Contact -and ($ProviderCheck -or $Realign -or $AiCrest -or $Offline)) {
        throw 'Use Contact alone'
    }
    if ($ProviderCheck) {
        if ($Realign -or $AiCrest -or $Offline) { throw 'Use ProviderCheck alone' }
        $Control = Join-Path $Work 'road-compare-6nv_t5y4\evidence.zip'
    }
    if ($Realign -and $AiCrest) { throw 'Realign uses the existing verified diagnostics' }
    if ($Realign) {
        $Game = 'H:\ws-0132fcc403\out\DriveClubGame.diagnostics.exe'
        $Control = Join-Path $Work 'road-compare-6nv_t5y4\evidence.zip'
    }
    if ($AiCrest -or $ProviderCheck) {
        $Info.stage = 'CLANG64 crest diagnostics build'
        $Source = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\..')).Path
        $Name = Split-Path -Leaf $Source
        if ($Source -cnotmatch '^H:\\ws-[a-f0-9]{10}$' -or $Offline) {
            throw 'Use -AiCrest only from the fresh fixed-format H: worktree'
        }
        $Game = Join-Path $Source 'out\DriveClubGame.diagnostics.exe'
        if (Test-Path -LiteralPath $Game) { throw 'Expected fresh build directory' }
        $OldSystem = $env:MSYSTEM
        try {
            $env:MSYSTEM = 'CLANG64'
            & 'H:\MSYS2\usr\bin\bash.exe' -lc "cd /h/$Name && MSYS2_ROOT=/h/MSYS2 BB_DIAGNOSTICS=ON bash build.sh"
            if ($LASTEXITCODE -ne 0) { throw "See $Source\out\gpu-diagnostics-build.log" }
        } finally { $env:MSYSTEM = $OldSystem }
        $Info.build = (Get-FileHash -Algorithm SHA256 -LiteralPath $Game).Hash.ToLowerInvariant()
    }
    $Info.stage = 'wheel tag library'
    Get-RoadDependency 'https://files.pythonhosted.org/packages/20/12/38679034af332785aac8774540895e234f4d07f7545804097de4b666afd8/packaging-25.0-py3-none-any.whl' '29572ef2b1f17581046b3a2227d5c611fb25ec70ca1ba8554b24b0e69331a484' $Library
    $HostPython = Get-Command python.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    $Probe = Join-Path $PSScriptRoot 'road_python.py'
    if ($HostPython -and $HostPython.Source -notlike '*\Microsoft\WindowsApps\*') {
        try {
            $Info.system = & $HostPython.Source -I $Probe $Library | ConvertFrom-Json
            Write-Host "Original Python: $($HostPython.Source)"
            Write-Host ($Info.system | ConvertTo-Json -Depth 4)
        } catch { Write-Warning 'Host tag probe unavailable. Using isolated x64 interpreter.' }
    }
    $Info.stage = 'private CPython'
    Get-RoadDependency 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip' '4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3' $Private
    $Python = Join-Path $Private 'python.exe'
    if ($Contact) {
        Add-Content -LiteralPath (Join-Path $Private 'python312._pth') -Value @('', $Library, $PSScriptRoot) -Encoding ASCII
        $Info.isolated = & $Python -I $Probe $Library | ConvertFrom-Json
        if ($LASTEXITCODE -ne 0) { throw 'Private interpreter unavailable' }
        $Info.stage = 'ready'
        [IO.File]::WriteAllText($Diagnostic, ($Info | ConvertTo-Json -Depth 6))
        & $Python -I (Join-Path $PSScriptRoot 'contact_trial.py') --data-root $DataRoot --environment $Diagnostic
        if ($LASTEXITCODE -ne 0) { throw 'Contact trial stopped. Return the printed evidence.zip.' }
        return
    }
    $Info.stage = 'Capstone'
    Get-RoadDependency 'https://files.pythonhosted.org/packages/da/72/ff7894c2fb5716d9a3ce9c27ba34b29d991a11d8442d2ef0fcdc5564ba7e/capstone-5.0.6-py3-none-win_amd64.whl' '761c3deae00b22ac697081cdae1383bb90659dd0d79387a09cf5bdbb22b17064' $Library
    $env:LIBCAPSTONE_PATH = Join-Path $Library 'capstone\lib'
    Add-Content -LiteralPath (Join-Path $Private 'python312._pth') -Value @('', $Library, $PSScriptRoot) -Encoding ASCII
    $Info.stage = 'x64 decode self-test'
    $Info.isolated = & $Python -I $Probe $Library verify | ConvertFrom-Json
    if ($LASTEXITCODE -ne 0 -or !$Info.isolated.decoder_self_check) { throw 'Capstone self-test failed' }
    $Info.stage = 'ready'
    [IO.File]::WriteAllText($Diagnostic, ($Info | ConvertTo-Json -Depth 6))
    Write-Host 'Verified isolated CPython x64 and Capstone 5.0.6'
    $Options = @('--data-root',$DataRoot,'--trial',$Trial,'--environment',$Diagnostic)
    if ($AiCrest -or $ProviderCheck) { $Options += @('--ai-exe-sha256',$Info.build) }
    if ($Realign -or $ProviderCheck) { $Options += @('--realign',$Control) }
    if (!$Offline) { $Options += @('--exe',$Game) }
    & $Python -I (Join-Path $PSScriptRoot 'road_compare.py') @Options
    if ($LASTEXITCODE -ne 0) { throw 'Comparison stopped. Return the printed evidence.zip even on failure.' }
} catch {
    if ($Info.stage -ne 'ready') {
        $Info.error = $_.Exception.Message
        [IO.File]::WriteAllText($Diagnostic, ($Info | ConvertTo-Json -Depth 6))
        $Zip = Join-Path $Tools 'evidence.zip'
        Compress-Archive -LiteralPath $Diagnostic -DestinationPath $Zip
        Write-Host "Setup stopped. Return: $Zip"
    }
    throw
} finally {
    $env:LIBCAPSTONE_PATH = $OriginalLib
    [Net.ServicePointManager]::SecurityProtocol = $OriginalTls
}
