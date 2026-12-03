#requires -Version 5.1
<#
.SYNOPSIS
    Proves that Tag-Strident-Release.ps1 refuses an unsigned or stale release manifest, and
    that it resolves the release commit through a signature rather than the commit that set
    the version.

.DESCRIPTION
    Builds a throwaway git repository holding the tag script and steps it through the states a
    release can be in: no release key (allowed, and recorded as unsigned), a key without a
    signature (refused), a signature that does not match the manifest (refused), and a matching
    signature (allowed). It also runs the no-argument resolution (no -Commit) in those states:

      - a keyless release resolves the commit that set __version__, not a later documentation
        commit;
      - a key with no signature stops and names the commit and the reason instead of tagging
        an unsigned commit;
      - a signature over other bytes stops and names the mismatch;
      - the signed commit wins over the commit that set the version.

    A second scratch repository holds the other stop: a checkout that ships release_key.json
    will not tag a version commit that carries no signature at all. The child script is run
    with the same PowerShell host as this one, so it works under Windows PowerShell 5.1 and
    PowerShell 7. It creates no tag and pushes nothing; every run is -VerifySignature or
    -DryRun, so it is safe on any machine with git.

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
$stopRoot = $root + '-stop'
Copy-Item -LiteralPath $tagScript -Destination (Join-Path $root 'Tag-Strident-Release.ps1')

# Run the child script with this host's own executable, so the smoke test is the shell the
# tagging PC uses instead of assuming powershell.exe exists.
$hostExe = (Get-Process -Id $PID).Path
if (-not $hostExe) { $hostExe = 'powershell.exe' }

function Write-Manifest {
    param([string]$Path = $root)
    $files = Get-ChildItem -LiteralPath $Path -Recurse -File |
        Where-Object { $_.FullName -notmatch '[\\/]\.git[\\/]' -and $_.Name -ne 'SHA256SUMS.txt' -and $_.Name -ne 'SHA256SUMS.sig' } |
        Sort-Object FullName
    $lines = foreach ($file in $files) {
        $relative = $file.FullName.Substring($Path.Length + 1).Replace('\', '/')
        $hash = (Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
        "$hash  $relative"
    }
    [IO.File]::WriteAllText((Join-Path $Path 'SHA256SUMS.txt'), (($lines -join "`n") + "`n"), (New-Object Text.UTF8Encoding($false)))
}

function New-SmokeKey {
    param([string]$Path = $root)
    $rsa = New-Object System.Security.Cryptography.RSACryptoServiceProvider 2048
    $modulus = ($rsa.ExportParameters($false).Modulus | ForEach-Object { $_.ToString('x2') }) -join ''
    $key = [ordered]@{ algorithm = 'rsa-sha256'; key_id = 'smoke-key'; n = $modulus; e = 65537 }
    [IO.File]::WriteAllText((Join-Path $Path 'release_key.json'), ($key | ConvertTo-Json -Compress), (New-Object Text.UTF8Encoding($false)))
    return $rsa
}

function Write-Signature {
    param($Rsa, [byte[]]$Data, [string]$Path = $root)
    $signed = [ordered]@{
        algorithm = 'rsa-sha256'
        key_id    = 'smoke-key'
        signature = [Convert]::ToBase64String($Rsa.SignData($Data, 'SHA256'))
    }
    [IO.File]::WriteAllText((Join-Path $Path 'SHA256SUMS.sig'), ($signed | ConvertTo-Json -Compress), (New-Object Text.UTF8Encoding($false)))
}

function Get-Head {
    param([string]$Path = $root)
    Push-Location $Path
    try { return ((& git rev-parse HEAD | Select-Object -First 1).Trim()) } finally { Pop-Location }
}

function Invoke-TagScript {
    # -Resolve runs the script the way a release does: no -Commit, so it resolves the commit
    # from the version. That path only ever runs as -DryRun here, so nothing is tagged.
    param([string]$Repo = $root, [switch]$DryRun, [switch]$Resolve, [string]$Version)
    $arguments = @()
    if ($Version) { $arguments += @('-Version', $Version) }
    if ($Resolve) {
        $arguments += '-DryRun'
    } else {
        $arguments += @('-Commit', (Get-Head -Path $Repo))
        $arguments += if ($DryRun) { '-DryRun' } else { '-VerifySignature' }
    }
    $text = & $hostExe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Repo 'Tag-Strident-Release.ps1') @arguments 2>&1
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
    $versionCommit = Get-Head

    $script:failures = 0
    function Assert-Result {
        param([string]$Name, [int]$Expected, $Result, [string[]]$Patterns = @(), [string[]]$NotPatterns = @())
        $ok = $Result.Code -eq $Expected
        foreach ($pattern in $Patterns) { if ($Result.Text -notmatch $pattern) { $ok = $false } }
        foreach ($pattern in $NotPatterns) { if ($Result.Text -match $pattern) { $ok = $false } }
        if ($ok) { Write-Host "PASS: $Name" -ForegroundColor Green; return }
        $script:failures++
        Write-Host "FAIL: $Name (exit $($Result.Code), expected $Expected)" -ForegroundColor Red
        Write-Host $Result.Text
    }

    Assert-Result 'an unsigned commit is allowed and recorded as unsigned' 0 (Invoke-TagScript) 'Release signature: none'

    # A later commit that only changes documentation must not become the release commit.
    [IO.File]::WriteAllText((Join-Path $root 'README.md'), "Release notes for this build.`n", (New-Object Text.UTF8Encoding($false)))
    & git add -A
    & git commit -qm 'documentation only'
    $docCommit = Get-Head
    Assert-Result 'a keyless release resolves the version commit, not a later documentation tip' 0 (Invoke-TagScript -Resolve) ('Resolved release commit ' + $versionCommit + ' for 3.3.10'), 'Release signature: none', 'DRY RUN OK' -NotPatterns ('Resolved release commit ' + $docCommit)

    $rsa = New-SmokeKey
    try {
        & git add release_key.json
        & git commit -qm 'add release key'
        $keyCommit = Get-Head
        Assert-Result 'a key without SHA256SUMS.sig is refused' 1 (Invoke-TagScript) 'SHA256SUMS.sig is missing'
        Assert-Result 'a key without a signature stops resolution and names the commit' 1 (Invoke-TagScript -Resolve) 'No commit reports version 3.3.10 with a matching SHA256SUMS.sig', ('commit ' + $keyCommit + ' reports 3.3.10 but SHA256SUMS.sig is missing') -NotPatterns 'Resolved release commit'

        $manifest = [IO.File]::ReadAllBytes((Join-Path $root 'SHA256SUMS.txt'))
        Write-Signature -Rsa $rsa -Data ([Text.Encoding]::ASCII.GetBytes('some other manifest'))
        & git add SHA256SUMS.sig
        & git commit -qm 'signature over other bytes'
        Assert-Result 'a signature that does not match is refused' 1 (Invoke-TagScript) 'does not match SHA256SUMS.txt'
        Assert-Result 'a stale signature stops resolution with its reason' 1 (Invoke-TagScript -Resolve) 'No commit reports version 3.3.10 with a matching SHA256SUMS.sig', 'does not match SHA256SUMS.txt' -NotPatterns 'Resolved release commit'

        Write-Signature -Rsa $rsa -Data $manifest
        & git add SHA256SUMS.sig
        & git commit -qm 'matching signature'
        $signedCommit = Get-Head
        Assert-Result 'a matching signature is accepted' 0 (Invoke-TagScript) 'Release signature: verified'
        Assert-Result 'a dry run reports the verified signature' 0 (Invoke-TagScript -DryRun) 'DRY RUN OK', 'Release signature: verified'
        Assert-Result 'the signed commit wins over the commit that set the version' 0 (Invoke-TagScript -Resolve) ('Resolved release commit ' + $signedCommit + ' for 3.3.10'), 'Release signature: verified', 'DRY RUN OK' -NotPatterns ('Resolved release commit ' + $versionCommit)
    } finally {
        $rsa.Dispose()
    }

    # Sign-Release.ps1 used Set-Content for release_key.json, which appends a trailing CRLF on every
    # run. The manifest hashes that file, so signing a good tree changed a shipped byte and left a
    # signature over a manifest the tree no longer matched; on a Linux checkout the CRLF is stored
    # as LF, so the committed digest failed too. Signing and verifying must leave the key alone.
    $signRoot = $root + '-sign'
    New-Item -ItemType Directory -Force -Path (Join-Path $signRoot 'pcs_agent') | Out-Null
    Copy-Item -LiteralPath (Join-Path $repo 'Sign-Release.ps1') -Destination (Join-Path $signRoot 'Sign-Release.ps1')
    Copy-Item -LiteralPath (Join-Path $root 'pcs_agent\__init__.py') -Destination (Join-Path $signRoot 'pcs_agent\__init__.py')
    Write-Manifest -Path $signRoot
    $signScript = Join-Path $signRoot 'Sign-Release.ps1'
    & $hostExe -NoProfile -ExecutionPolicy Bypass -File $signScript -CreateKey | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Sign-Release.ps1 -CreateKey failed in the smoke repository.' }
    Write-Manifest -Path $signRoot
    & $hostExe -NoProfile -ExecutionPolicy Bypass -File $signScript | Out-Null
    $keyPath = Join-Path $signRoot 'release_key.json'
    $keyBefore = (Get-FileHash -LiteralPath $keyPath -Algorithm SHA256).Hash
    $keyHasCr = [IO.File]::ReadAllBytes($keyPath) -contains 13
    & $hostExe -NoProfile -ExecutionPolicy Bypass -File $signScript -Verify | Out-Null
    $verifyCode = $LASTEXITCODE
    & $hostExe -NoProfile -ExecutionPolicy Bypass -File $signScript | Out-Null
    $signCode = $LASTEXITCODE
    $keyAfter = (Get-FileHash -LiteralPath $keyPath -Algorithm SHA256).Hash
    if ($verifyCode -eq 0 -and $signCode -eq 0 -and $keyBefore -eq $keyAfter -and -not $keyHasCr) {
        Write-Host 'PASS: signing and verifying leave release_key.json byte-identical' -ForegroundColor Green
    } else {
        $script:failures++
        Write-Host ("FAIL: signing changed release_key.json (verify exit {0}, sign exit {1}, before {2}, after {3}, CR in key: {4})" -f $verifyCode, $signCode, $keyBefore, $keyAfter, $keyHasCr) -ForegroundColor Red
    }

    # The other stop: the version's own commit is unsigned and a later commit added the key, so
    # the checkout ships a key while no commit for that version carries a signature.
    New-Item -ItemType Directory -Force -Path $stopRoot | Out-Null
    Copy-Item -LiteralPath $tagScript -Destination (Join-Path $stopRoot 'Tag-Strident-Release.ps1')
    Push-Location $stopRoot
    try {
        & git init -q
        & git config user.name 'Smoke Test'
        & git config user.email 'smoke@example.invalid'
        & git config commit.gpgsign false
        New-Item -ItemType Directory -Force -Path (Join-Path $stopRoot 'pcs_agent') | Out-Null
        [IO.File]::WriteAllText((Join-Path $stopRoot 'pcs_agent\__init__.py'), "__version__ = `"3.3.60`"`n", (New-Object Text.UTF8Encoding($false)))
        Write-Manifest -Path $stopRoot
        & git add -A
        & git commit -qm 'unsigned 3.3.60'

        $rsa = New-SmokeKey -Path $stopRoot
        try {
            [IO.File]::WriteAllText((Join-Path $stopRoot 'pcs_agent\__init__.py'), "__version__ = `"3.3.61`"`n", (New-Object Text.UTF8Encoding($false)))
            Write-Manifest -Path $stopRoot
            & git add -A
            & git commit -qm 'release key and the next version'
        } finally {
            $rsa.Dispose()
        }

        Assert-Result 'a checkout that ships a key will not tag an unsigned version commit' 1 (Invoke-TagScript -Repo $stopRoot -Resolve -Version '3.3.60') 'This checkout ships release_key.json, so it will not tag an unsigned commit', 'No commit reports version 3.3.60 with a matching SHA256SUMS.sig' -NotPatterns 'Resolved release commit'
    } finally {
        Pop-Location
    }

    if ($script:failures -gt 0) {
        Write-Host "FAILED: $script:failures signature check(s) behaved unexpectedly. The scratch repositories are at $root and $stopRoot." -ForegroundColor Red
        exit 1
    }
    Write-Host 'OK: the tag script refuses an unsigned or stale manifest, records a verified one, and resolves the signed commit or stops.' -ForegroundColor Green
    exit 0
} finally {
    Pop-Location
}
