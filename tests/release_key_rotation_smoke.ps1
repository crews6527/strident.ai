#requires -Version 5.1
<#
.SYNOPSIS
    Proves that Sign-Release.ps1 creates a successor key without overwriting release_key.json,
    and that signing with a key different from release_key.json rewrites it (current-signer
    semantics) and requires a manifest rebuild before the final signature.

.DESCRIPTION
    Builds a throwaway folder holding Sign-Release.ps1 and steps through key management:
    the first key is created with the default file and becomes release_key.json; the successor
    is created with a non-default -KeyFile and must not touch release_key.json; signing with
    the successor rewrites release_key.json to name it and refuses to sign until the manifest
    is rebuilt. It creates no real release and pushes nothing.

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
    return @{ ExitCode = $LASTEXITCODE; Text = ($text -join "`n") }
}

Push-Location $root
try {
    # 1. First key: default file also writes release_key.json.
    $r = Invoke-Sign -Arguments @('-CreateKey', '-KeyId', 'smoke-key-1')
    if ($r.ExitCode -ne 0) { throw "first CreateKey failed:`n$($r.Text)" }
    if (-not (Test-Path -LiteralPath (Join-Path $root 'release-key.private.xml'))) { throw 'first private key was not created' }
    $current = (Get-Content -LiteralPath (Join-Path $root 'release_key.json') -Raw | ConvertFrom-Json).key_id
    Assert-Equal 'the first key becomes release_key.json' $current 'smoke-key-1'

    # 2. Successor key: a non-default -KeyFile must NOT overwrite release_key.json.
    $r = Invoke-Sign -Arguments @('-CreateKey', '-KeyFile', 'release-key-2.private.xml', '-KeyId', 'smoke-key-2')
    if ($r.ExitCode -ne 0) { throw "successor CreateKey failed:`n$($r.Text)" }
    if (-not (Test-Path -LiteralPath (Join-Path $root 'release-key-2.private.xml'))) { throw 'successor private key was not created' }
    $stillCurrent = (Get-Content -LiteralPath (Join-Path $root 'release_key.json') -Raw | ConvertFrom-Json).key_id
    Assert-Equal 'creating the successor leaves release_key.json naming the current signer' $stillCurrent 'smoke-key-1'

    # 3. Signing with the successor rewrites release_key.json to name it and refuses to sign
    #    until the manifest is rebuilt.
    $r = Invoke-Sign -Arguments @('-KeyFile', 'release-key-2.private.xml', '-KeyId', 'smoke-key-2')
    if ($r.ExitCode -eq 0) { throw "signing with a differing key should have required a rebuild:`n$($r.Text)" }
    if (-not ($r.Text -match 'did not match this key, so it was rewritten')) { throw "unexpected failure:`n$($r.Text)" }
    $rewritten = (Get-Content -LiteralPath (Join-Path $root 'release_key.json') -Raw | ConvertFrom-Json).key_id
    Assert-Equal 'signing with the successor rewrites release_key.json to the signing key' $rewritten 'smoke-key-2'

    # 4. Rebuild the (empty) manifest and sign again: now it succeeds.
    [IO.File]::WriteAllText((Join-Path $root 'SHA256SUMS.txt'), '', (New-Object Text.UTF8Encoding($false)))
    $r = Invoke-Sign -Arguments @('-KeyFile', 'release-key-2.private.xml', '-KeyId', 'smoke-key-2')
    if ($r.ExitCode -ne 0) { throw "final sign failed:`n$($r.Text)" }
    $r = Invoke-Sign -Arguments @('-Verify', '-KeyFile', 'release-key-2.private.xml', '-KeyId', 'smoke-key-2')
    if ($r.ExitCode -ne 0) { throw "verify failed:`n$($r.Text)" }

    if ($script:failures -gt 0) {
        Write-Host "FAILED: $script:failures rotation check(s) behaved unexpectedly." -ForegroundColor Red
        exit 1
    }
    Write-Host 'OK: successor key created without overwriting release_key.json; signing with it rewrites release_key.json and requires a rebuild.' -ForegroundColor Green
    exit 0
} finally {
    Pop-Location
}
