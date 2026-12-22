# Agent's Skyblock Mod Kit - Windows wrapper for skyblock_setup.py
#
# Examples:
#   .\install-agent-mods.ps1
#   .\install-agent-mods.ps1 plan --profile extras
#   .\install-agent-mods.ps1 install --mc-version 26.3 --profile core
#   .\install-agent-mods.ps1 install --mods-dir "C:\path\to\instance\minecraft\mods"
#
# With no arguments this runs: install --profile recommended

param(
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$Rest
)

$ErrorActionPreference = 'Stop'
$script = Join-Path $PSScriptRoot 'skyblock_setup.py'
if (-not (Test-Path -LiteralPath $script)) {
    throw "skyblock_setup.py not found next to this wrapper: $script"
}

$python = $null
foreach ($candidate in @('python', 'py')) {
    $cmd = Get-Command $candidate -ErrorAction SilentlyContinue
    if ($cmd) {
        $python = $cmd.Source
        break
    }
}
if (-not $python) {
    throw 'Python 3.10+ was not found. Install it from https://www.python.org/downloads/ and tick "Add python.exe to PATH".'
}

if (-not $Rest -or $Rest.Count -eq 0) {
    $Rest = @('install', '--profile', 'recommended')
}

& $python $script @Rest
exit $LASTEXITCODE
