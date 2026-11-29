#requires -Version 5.1
<#
.SYNOPSIS
    Proves that Tag-Strident-Release.ps1 refuses an unsigned or stale release manifest.

.DESCRIPTION
    Builds a throwaway git repository holding the tag script and steps it through four
    states: no release key (allowed, and recorded as unsigned), a key without a signature
    (refused), a signature that does not match the manifest (refused), and a matching
    signature (allowed). It creates no tag and pushes nothing; it only runs the script
    with -VerifySignature and -DryRun, so it is safe on any machine with git.

.EXAMPLE
    powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tests\tag_signature_smoke.ps1
#>
param([string]$Work)

$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$tagScript = Join-Path $repo 'Tag-Strident-Release.ps1'
if (-not (Test-Path -LiteralPath $tagScript)) { throw "Tag-Strident-Release.ps1 was not found in $repo." }

$root = if ($Work) { $Work } else { Join-Path ([IO.Path]::GetTempPath()) ('strident-tag-smoke-' + [guid]::NewGuid().ToString('N').Substring(0, 8)) }
New-Item -ItemType Directory -Force -Path $root | Out-Null
$root = (Resolve-Path -LiteralPath $root).Path
Copy-Item -LiteralPath $tagScript -Destination (Join-Path $root 'Tag-Strident-Release.ps1')

function Write-Manifest {
    $files = Get-ChildItem -LiteralPath $root -Recurse -File |
        Where-Object { $_.FullName -notmatch '[\\/]\.git[\\/]' -and $_.Name -ne 'SHA256SUMS.txt' -and $_.Name -ne 'SHA256SUMS.sig' } |
        Sort-Object FullName
    $lines = foreach ($file in $files) {
        $relative = $file.FullName.Substring($root.Length + 1).Replace('\', '/')
        $hash = (Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
        "$hash  $relative"
    }
    [IO.File]::WriteAllText((Join-Path $root 'SHA256SUMS.txt'), (($lines -join "`n") + "`n"), (New-Object Text.UTF8Encoding($false)))
}

function New-SmokeKey {
    $rsa = New-Object System.Security.Cryptography.RSACryptoServiceProvider 2048
    $modulus = ($rsa.ExportParameters($false).Modulus | ForEach-Object { $_.ToString('x2') }) -join ''
    $key = [ordered]@{ algorithm = 'rsa-sha256'; key_id = 'smoke-key'; n = $modulus; e = 65537 }
    [IO.File]::WriteAllText((Join-Path $root 'release_key.json'), ($key | ConvertTo-Json -Compress), (New-Object Text.UTF8Encoding($false)))
    return $rsa
}

function Write-Signature {
    param($Rsa, [byte[]]$Data)
    $signed = [ordered]@{
        algorithm = 'rsa-sha256'
        key_id    = 'smoke-key'
        signature = [Convert]::ToBase64String($Rsa.SignData($Data, 'SHA256'))
    }
    [IO.File]::WriteAllText((Join-Path $root 'SHA256SUMS.sig'), ($signed | ConvertTo-Json -Compress), (New-Object Text.UTF8Encoding($false)))
}

function Invoke-TagScript {
    param([switch]$DryRun)
    $head = (& git rev-parse HEAD).Trim()
    $arguments = @('-Commit', $head, '-VerifySignature')
    if ($DryRun) { $arguments = @('-Commit', $head, '-DryRun') }
    $text = & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $root 'Tag-Strident-Release.ps1') @arguments 2>&1
    return [pscustomobject]@{
        Code = $LASTEXITCODE
        Text = (($text | ForEach-Object { "$_" }) -join "`n")
    }
}

Push-Location $root
try {
    & git init -q
    if ($LASTEXITCODE -ne 0) { throw 'git init failed; install git first.' }
    & git config user.name 'Smoke Test'
    & git config user.email 'smoke@example.invalid'
    & git config commit.gpgsign false
    New-Item -ItemType Directory -Force -Path (Join-Path $root 'pcs_agent') | Out-Null
    [IO.File]::WriteAllText((Join-Path $root 'pcs_agent\__init__.py'), "__version__ = `"3.3.10`"`n", (New-Object Text.UTF8Encoding($false)))
    Write-Manifest
    & git add -A
    & git commit -qm 'unsigned release'

    $failures = New-Object System.Collections.Generic.List[string]
    function Assert-Result {
        param([string]$Name, [int]$Expected, [string]$Pattern, $Result)
        if ($Result.Code -ne $Expected) {
            $failures.Add("$Name`: exit $($Result.Code), expected $Expected")
            Write-Host "FAIL: $Name (exit $($Result.Code), expected $Expected)" -ForegroundColor Red
            Write-Host $Result.Text
            return
        }
        if ($Pattern -and $Result.Text -notmatch $Pattern) {
            $failures.Add("$Name`: output did not match '$Pattern'")
            Write-Host "FAIL: $Name (output did not match '$Pattern')" -ForegroundColor Red
            Write-Host $Result.Text
            return
        }
        Write-Host "PASS: $Name" -ForegroundColor Green
    }

    $unsigned = Invoke-TagScript
    Assert-Result 'an unsigned commit is allowed and recorded as unsigned' 0 'Release signature: none' $unsigned

    $rsa = New-SmokeKey
    try {
        & git add release_key.json
        & git commit -qm 'add release key'
        $missing = Invoke-TagScript
        Assert-Result 'a key without SHA256SUMS.sig is refused' 1 'SHA256SUMS.sig is missing' $missing

        $manifest = [IO.File]::ReadAllBytes((Join-Path $root 'SHA256SUMS.txt'))
        Write-Signature -Rsa $rsa -Data ([Text.Encoding]::ASCII.GetBytes('some other manifest'))
        & git add SHA256SUMS.sig
        & git commit -qm 'signature over other bytes'
        $stale = Invoke-TagScript
        Assert-Result 'a signature that does not match is refused' 1 'does not match SHA256SUMS.txt' $stale

        Write-Signature -Rsa $rsa -Data $manifest
        & git add SHA256SUMS.sig
        & git commit -qm 'matching signature'
        $signed = Invoke-TagScript
        Assert-Result 'a matching signature is accepted' 0 'Release signature: verified' $signed

        $dry = Invoke-TagScript -DryRun
        Assert-Result 'a dry run reports the verified signature' 0 'DRY RUN OK' $dry
        if ($dry.Text -notmatch 'Release signature: verified') {
            $failures.Add('a dry run did not report the verified signature')
            Write-Host 'FAIL: a dry run did not report the verified signature' -ForegroundColor Red
        }
    } finally {
        if ($rsa) { $rsa.Dispose() }
    }

    if ($failures.Count -gt 0) {
        Write-Host "FAILED: $($failures.Count) signature check(s) behaved unexpectedly. The scratch repository is at $root." -ForegroundColor Red
        exit 1
    }
    Write-Host 'OK: the tag script refuses an unsigned or stale manifest and records a verified one.' -ForegroundColor Green
    exit 0
} finally {
    Pop-Location
}
