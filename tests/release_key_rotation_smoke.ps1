#requires -Version 5.1
<#
.SYNOPSIS
    Proves that Sign-Release.ps1 creates a successor key without overwriting release_key.json,
    and that -AddKey publishes it in release_keys.json while leaving release_key.json naming
    the current signer.

.DESCRIPTION
    Builds a throwaway folder holding Sign-Release.ps1 and steps through the rotation's key
    management: the first key is created with the default file and becomes release_key.json;
    the successor is created with a non-default -KeyFile and must not touch release_key.json;
    -AddKey then publishes the successor in release_keys.json beside the current key. The
    script checks both files after each step. It creates no signature and pushes nothing.

.EXAMPLE
    powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tests\release_key_rotation_smoke.ps1
#>
param([string]$Work)

$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$signScript = Join-Path $repo 'Sign-Release.ps1'
if (-not (Test-Path -LiteralPath $signScript)) { throw "Sign-Release.ps1 was not found in $repo." }

$root = if ($Work) { $Work } else { Join-Path ([IO.Path]::GetTempPath()) ('strident-rotation-smoke-' + [guid]::NewGuid().ToString('N').Substring(0, 8)) }
New-Item -ItemType Directory -Force -Path $root | Out-Null
$root = (Resolve-Path -LiteralPath $root).Path
Copy-Item -LiteralPath $signScript -Destination (Join-Path $root 'Sign-Release.ps1')
# CreateKey expects a manifest beside it; an empty one is enough for key management.
[IO.File]::WriteAllText((Join-Path $root 'SHA256SUMS.txt'), '', (New-Object Text.UTF8Encoding($false)))

$hostExe = (Get-Process -Id $PID).Path
if (-not $hostExe) { $hostExe = 'powershell.exe' }

$script:failures = 0
function Assert-Equal {
    param([string]$Label, $Actual, $Expected)
    if ($Actual -ne $Expected) {
        Write-Host "FAILED: $Label (got '$Actual', expected '$Expected')" -ForegroundColor Red
        $script:failures++
    } else {
        Write-Host "PASS: $Label"
    }
}

function Invoke-Sign {
    param([string[]]$Arguments)
    $text = & $hostExe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $root 'Sign-Release.ps1') @Arguments 2>&1
    if ($LASTEXITCODE -ne 0) {
        throw "Sign-Release.ps1 failed (exit $LASTEXITCODE):`n$($text -join "`n")"
    }
    return $text
}

Push-Location $root
try {
    # 1. First key: default file also writes release_key.json.
    Invoke-Sign -Arguments @('-CreateKey', '-KeyId', 'smoke-key-1') | Out-Null
    if (-not (Test-Path -LiteralPath (Join-Path $root 'release-key.private.xml'))) { throw 'first private key was not created' }
    $current = (Get-Content -LiteralPath (Join-Path $root 'release_key.json') -Raw | ConvertFrom-Json).key_id
    Assert-Equal 'the first key becomes release_key.json' $current 'smoke-key-1'

    # 2. Successor key: a non-default -KeyFile must NOT overwrite release_key.json.
    Invoke-Sign -Arguments @('-CreateKey', '-KeyFile', 'release-key-2.private.xml', '-KeyId', 'smoke-key-2') | Out-Null
    if (-not (Test-Path -LiteralPath (Join-Path $root 'release-key-2.private.xml'))) { throw 'successor private key was not created' }
    if (Test-Path -LiteralPath (Join-Path $root 'release_key.json')) {
        $stillCurrent = (Get-Content -LiteralPath (Join-Path $root 'release_key.json') -Raw | ConvertFrom-Json).key_id
        Assert-Equal 'creating the successor leaves release_key.json naming the current signer' $stillCurrent 'smoke-key-1'
    }
    if (Test-Path -LiteralPath (Join-Path $root 'release_keys.json')) {
        throw 'release_keys.json must not exist until -AddKey runs'
    }

    # 3. Publish the successor's public half.
    Invoke-Sign -Arguments @('-AddKey', '-KeyFile', 'release-key-2.private.xml', '-KeyId', 'smoke-key-2') | Out-Null
    $set = (Get-Content -LiteralPath (Join-Path $root 'release_keys.json') -Raw | ConvertFrom-Json).keys
    $ids = @($set | ForEach-Object { [string]$_.key_id })
    Assert-Equal 'release_keys.json lists both keys' ($ids -join ',') 'smoke-key-1,smoke-key-2'
    if (Test-Path -LiteralPath (Join-Path $root 'release_key.json')) {
        $stillCurrent2 = (Get-Content -LiteralPath (Join-Path $root 'release_key.json') -Raw | ConvertFrom-Json).key_id
        Assert-Equal 'publishing the successor leaves release_key.json naming the current signer' $stillCurrent2 'smoke-key-1'
    }

    if ($script:failures -gt 0) {
        Write-Host "FAILED: $script:failures rotation check(s) behaved unexpectedly." -ForegroundColor Red
        exit 1
    }
    Write-Host 'OK: the successor key is created without overwriting release_key.json, and -AddKey publishes it in release_keys.json.' -ForegroundColor Green
    exit 0
} finally {
    Pop-Location
}