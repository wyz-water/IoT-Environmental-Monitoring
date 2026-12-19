<#
.SYNOPSIS
Reuse a runnable project environment or install missing Python packages.

.DESCRIPTION
Never downloads or installs Python itself. An existing project .venv or
system Python that can already import the desktop dependencies is reused.
Only when those packages are unavailable does the script create .venv from
an existing compatible Python and download Python packages. Mosquitto
remains a separate application and is only detected and reported.

.PARAMETER Python
Optional python.exe considered first. Any existing 64-bit Python 3.10 or
newer is accepted when it can run the project; newer stable versions are
preferred only when a new .venv must be populated.

.PARAMETER Recreate
Delete the existing project .venv and create it again.

.PARAMETER IndexUrl
Optional pip package index, for example a PyPI mirror.

.PARAMETER SkipPipUpgrade
Keep the pip bundled with the virtual environment instead of upgrading it.
#>
[CmdletBinding()]
param(
    [string]$Python = "",
    [switch]$Recreate,
    [string]$IndexUrl = "",
    [switch]$SkipPipUpgrade
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$MinimumVersion = [version]"3.10"
$Root = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot ".."))
$VenvDir = Join-Path $Root ".venv"
$VenvPython = Join-Path $VenvDir "Scripts\python.exe"
$Requirements = Join-Path $Root "requirements.txt"
$RuntimeProbe = "from PySide6 import QtCore, QtGui, QtWidgets; import paho.mqtt.client, numpy, pandas, matplotlib; print('RUNTIME_OK')"
$FullProbe = "from PySide6 import QtCore, QtGui, QtWidgets; import paho.mqtt.client, numpy, pandas, matplotlib, scipy, PyInstaller; print('IMPORTS_OK')"

function Write-Step {
    param([Parameter(Mandatory = $true)][string]$Message)
    Write-Host "[setup] $Message" -ForegroundColor Cyan
}

function Invoke-Checked {
    param(
        [Parameter(Mandatory = $true)][string]$Executable,
        [string[]]$Arguments = @(),
        [Parameter(Mandatory = $true)][string]$Description
    )
    & $Executable @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "$Description failed with exit code $LASTEXITCODE."
    }
}

function Get-InterpreterInfo {
    param(
        [Parameter(Mandatory = $true)][string]$Executable,
        [string[]]$Prefix = @()
    )
    $probe = @("-c", "import sys,struct; print(str(sys.version_info[0])+'.'+str(sys.version_info[1])+'|'+str(struct.calcsize('P')*8)+'|'+sys.executable)")
    $allArguments = @($Prefix) + $probe
    # Older py.exe versions write their "not installed" diagnostic to stderr.
    # Probe missing versions silently; failures are handled from the exit code.
    $PreviousErrorAction = $ErrorActionPreference
    try {
        $ErrorActionPreference = "SilentlyContinue"
        $output = @(& $Executable @allArguments 2>$null)
        $ProbeExitCode = $LASTEXITCODE
    }
    finally {
        $ErrorActionPreference = $PreviousErrorAction
    }
    if ($ProbeExitCode -ne 0 -or $output.Count -eq 0) {
        return $null
    }
    $parts = ([string]($output | Select-Object -Last 1)).Trim() -split '\|', 3
    if ($parts.Count -ne 3 -or $parts[1] -notmatch '^\d+$') {
        return $null
    }
    return [pscustomobject]@{
        Version = $parts[0]
        Bits = [int]$parts[1]
        Executable = $parts[2]
    }
}

function Test-PythonProbe {
    param(
        [Parameter(Mandatory = $true)][string]$Executable,
        [Parameter(Mandatory = $true)][string]$Code
    )
    $PreviousErrorAction = $ErrorActionPreference
    try {
        $ErrorActionPreference = "SilentlyContinue"
        $output = @(& $Executable -c $Code 2>$null)
        $ExitCode = $LASTEXITCODE
    }
    finally {
        $ErrorActionPreference = $PreviousErrorAction
    }
    return ($ExitCode -eq 0) -and (($output -join "`n") -match '(?m)^(RUNTIME_OK|IMPORTS_OK)$')
}

function Test-CompatibleInterpreter {
    param([AllowNull()]$Info)
    if ($null -eq $Info) { return $false }
    if ($Info.Bits -ne 64) { return $false }
    try { $Parsed = [version]$Info.Version }
    catch { return $false }
    return $Parsed -ge $MinimumVersion
}

function Get-PythonCandidates {
    param([string]$Requested = "")
    $RawExecutables = @()
    if ($Requested) {
        if (Test-Path -LiteralPath $Requested -PathType Leaf) {
            $RawExecutables += [System.IO.Path]::GetFullPath($Requested)
        }
        else {
            $Command = Get-Command $Requested -ErrorAction SilentlyContinue
            if ($null -eq $Command) {
                throw "The Python interpreter passed to -Python was not found: $Requested"
            }
            $RawExecutables += $Command.Source
        }
    }
    else {
        foreach ($Name in @("python.exe", "python3.exe")) {
            $Command = Get-Command $Name -ErrorAction SilentlyContinue
            if ($null -ne $Command -and $Command.Source) {
                $RawExecutables += $Command.Source
            }
        }
        $Launcher = Get-Command "py.exe" -ErrorAction SilentlyContinue
        if ($null -ne $Launcher) {
            # A bare py.exe selects the user's default registered interpreter.
            $Default = Get-InterpreterInfo -Executable $Launcher.Source
            if ($null -ne $Default) { $RawExecutables += $Default.Executable }

            $PreviousErrorAction = $ErrorActionPreference
            try {
                $ErrorActionPreference = "SilentlyContinue"
                $ListOutput = @(& $Launcher.Source -0p 2>$null)
            }
            finally {
                $ErrorActionPreference = $PreviousErrorAction
            }
            foreach ($Line in $ListOutput) {
                if ([string]$Line -match '([A-Za-z]:\\.*?\\python\.exe)\s*$') {
                    $RawExecutables += $Matches[1]
                }
            }
        }
    }

    $Seen = @{}
    $Result = @()
    foreach ($Raw in $RawExecutables) {
        if (-not $Raw) { continue }
        try { $FullPath = [System.IO.Path]::GetFullPath($Raw) }
        catch { continue }
        $Key = $FullPath.ToLowerInvariant()
        if ($Seen.ContainsKey($Key)) { continue }
        $Seen[$Key] = $true
        if (-not (Test-Path -LiteralPath $FullPath -PathType Leaf)) { continue }
        $Info = Get-InterpreterInfo -Executable $FullPath
        if ($null -ne $Info) { $Result += $Info }
    }
    return $Result
}

function Order-PythonCandidates {
    param([object[]]$Candidates)
    $Preferred = @("3.11", "3.12", "3.13", "3.14", "3.10")
    $Ordered = @()
    $Used = @{}
    foreach ($Version in $Preferred) {
        foreach ($Candidate in $Candidates) {
            $Key = $Candidate.Executable.ToLowerInvariant()
            if ($Candidate.Version -eq $Version -and -not $Used.ContainsKey($Key)) {
                $Ordered += $Candidate
                $Used[$Key] = $true
            }
        }
    }
    foreach ($Candidate in $Candidates) {
        $Key = $Candidate.Executable.ToLowerInvariant()
        if (-not $Used.ContainsKey($Key)) {
            $Ordered += $Candidate
            $Used[$Key] = $true
        }
    }
    return $Ordered
}

try {
    if (-not (Test-Path -LiteralPath $Requirements -PathType Leaf)) {
        throw "requirements.txt was not found at the repository root."
    }
    if ($IndexUrl -and $IndexUrl -notmatch '^(https?|file)://') {
        throw "-IndexUrl must start with https://, http://, or file://."
    }

    $AlreadyRunnable = $false
    $Selected = $null
    $ReadyPython = $null

    if ($Recreate -and (Test-Path -LiteralPath $VenvDir)) {
        Write-Step "Removing the existing .venv (requested by -Recreate)..."
        Remove-Item -LiteralPath $VenvDir -Recurse -Force
    }

    if (Test-Path -LiteralPath $VenvDir) {
        if (-not (Test-Path -LiteralPath $VenvPython -PathType Leaf)) {
            throw "The existing .venv is incomplete. Rerun with -Recreate."
        }
        $Existing = Get-InterpreterInfo -Executable $VenvPython
        if (-not (Test-CompatibleInterpreter $Existing)) {
            throw "The existing .venv uses an incompatible Python. Rerun with -Recreate to choose an existing compatible interpreter."
        }
        if (Test-PythonProbe -Executable $VenvPython -Code $RuntimeProbe) {
            $AlreadyRunnable = $true
            $ReadyPython = $VenvPython
            Write-Step "Existing .venv is already runnable (Python $($Existing.Version), $($Existing.Bits)-bit). No packages will be downloaded, installed, upgraded, or removed."
        }
        else {
            $Selected = $Existing
            Write-Step "Reusing .venv (Python $($Selected.Version), $($Selected.Bits)-bit); it needs missing Python packages."
        }
    }
    else {
        $Candidates = @(Get-PythonCandidates -Requested $Python)
        $Runnable = $null
        foreach ($Candidate in $Candidates) {
            if ((Test-CompatibleInterpreter $Candidate) -and (Test-PythonProbe -Executable $Candidate.Executable -Code $RuntimeProbe)) {
                $Runnable = $Candidate
                break
            }
        }

        if ($null -ne $Runnable) {
            Write-Step "Existing Python $($Runnable.Version) at $($Runnable.Executable) is already runnable. Reusing its installed packages; nothing will be downloaded or installed."
            # A lightweight view lets the existing run_launcher_v10.bat use this exact
            # interpreter without downloading Python, pip, or third-party packages.
            $BootstrapArguments = @("-m", "venv", "--system-site-packages", "--without-pip", $VenvDir)
            Invoke-Checked -Executable $Runnable.Executable -Arguments $BootstrapArguments -Description "Lightweight environment reuse"
            if (-not (Test-Path -LiteralPath $VenvPython -PathType Leaf) -or -not (Test-PythonProbe -Executable $VenvPython -Code $RuntimeProbe)) {
                throw "The existing packages were found, but the lightweight .venv could not reuse them. Remove .venv and run the launcher with python -m release_v10.entry."
            }
            $AlreadyRunnable = $true
            $ReadyPython = $VenvPython
        }
        else {
            $Compatible = @($Candidates | Where-Object { Test-CompatibleInterpreter $_ })
            if ($Compatible.Count -eq 0) {
                $Detected = if ($Candidates.Count) {
                    ($Candidates | ForEach-Object { "$($_.Version) ($($_.Bits)-bit)" }) -join ", "
                }
                else { "none" }
                throw "No existing 64-bit Python 3.10 or newer was found (detected: $Detected). Setup never downloads or installs Python; install or expose an existing compatible interpreter manually, then rerun."
            }
            $Ordered = @(Order-PythonCandidates -Candidates $Compatible)
            $SelectedBase = $Ordered[0]
            $Selected = $SelectedBase
            Write-Step "No runnable environment found. Creating .venv with existing Python $($Selected.Version) at $($Selected.Executable); only Python packages will be installed."
            $VenvArguments = @("-m", "venv", $VenvDir)
            Invoke-Checked -Executable $Selected.Executable -Arguments $VenvArguments -Description "Virtual environment creation"
            if (-not (Test-Path -LiteralPath $VenvPython -PathType Leaf)) {
                throw "Virtual environment creation did not produce .venv\Scripts\python.exe."
            }
        }
    }

    if (-not $AlreadyRunnable) {
        $IndexArguments = @()
        if ($IndexUrl) { $IndexArguments = @("--index-url", $IndexUrl) }

        if (-not $SkipPipUpgrade) {
            Write-Step "Updating pip inside .venv..."
            $UpgradeArguments = @("-m", "pip", "install", "--disable-pip-version-check", "--no-input", "--upgrade", "pip") + $IndexArguments
            Invoke-Checked -Executable $VenvPython -Arguments $UpgradeArguments -Description "pip upgrade"
        }

        Write-Step "Installing project packages from requirements.txt into the existing interpreter's .venv..."
        $InstallArguments = @("-m", "pip", "install", "--disable-pip-version-check", "--no-input", "--prefer-binary", "-r", $Requirements) + $IndexArguments
        Invoke-Checked -Executable $VenvPython -Arguments $InstallArguments -Description "Dependency installation"

        Write-Step "Checking installed package consistency..."
        Invoke-Checked -Executable $VenvPython -Arguments @("-m", "pip", "check") -Description "pip check"

        Write-Step "Verifying desktop, analysis, diagnostics, and release-builder imports..."
        Invoke-Checked -Executable $VenvPython -Arguments @("-c", $FullProbe) -Description "Import verification"
        $ReadyPython = $VenvPython
    }

    $MosquittoCandidates = @()
    $MosquittoCommand = Get-Command "mosquitto.exe" -ErrorAction SilentlyContinue
    if ($null -ne $MosquittoCommand) { $MosquittoCandidates += $MosquittoCommand.Source }
    foreach ($Variable in @("ProgramFiles", "ProgramFiles(x86)")) {
        $Base = [Environment]::GetEnvironmentVariable($Variable)
        if ($Base) { $MosquittoCandidates += (Join-Path $Base "mosquitto\mosquitto.exe") }
    }
    $MosquittoCandidates += @("D:\Mosquitto\mosquitto.exe", "C:\Mosquitto\mosquitto.exe")
    $Mosquitto = $MosquittoCandidates | Where-Object { $_ -and (Test-Path -LiteralPath $_ -PathType Leaf) } | Select-Object -First 1

    if ($AlreadyRunnable) {
        Write-Host "[setup] Environment ready: $ReadyPython" -ForegroundColor Green
        Write-Host "[setup] Existing runnable packages were reused; no Python or pip packages were installed by this run." -ForegroundColor Green
    }
    else {
        Write-Host "[setup] Python packages installed and verified in: $VenvDir" -ForegroundColor Green
    }
    if ($Mosquitto) {
        Write-Host "[setup] Mosquitto found: $Mosquitto" -ForegroundColor Green
    }
    else {
        Write-Host "[setup] Mosquitto was not found. Python packages are ready; install Eclipse Mosquitto 2.x on the Broker host for MQTT." -ForegroundColor Yellow
    }
    Write-Host "[setup] Next: double-click run_launcher_v10.bat, or run: & '$VenvPython' -m release_v10.entry"
    exit 0
}
catch {
    Write-Host "[setup] ERROR: $($_.Exception.Message)" -ForegroundColor Red
    if ($_.Exception.Message -match '^(pip upgrade|Dependency installation)') {
        Write-Host "[setup] If package download failed, check the network or rerun with -IndexUrl <mirror-url>." -ForegroundColor Yellow
    }
    Write-Host "[setup] Setup never downloads or installs Python itself." -ForegroundColor Yellow
    exit 1
}
