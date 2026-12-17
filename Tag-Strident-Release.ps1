#requires -Version 5.1
<#
.SYNOPSIS
    Creates, pushes and verifies the annotated release tag for a Strident.AI build.

.DESCRIPTION
    Release-tag step for this repository, kept in source so it does not have to be
    retyped. With no arguments the script:

      1. reads the version from pcs_agent/__init__.py;
      2. resolves the release commit from the version itself: an existing vX.Y.Z tag
         whose build reports that version, otherwise the commit that set
         __version__ = "X.Y.Z". A later documentation commit on the branch tip does
         not have to be passed by hand. Once the checked-out branch ships
         release_key.json, a signed commit is required: the commit that set the version
         can predate the key, so the script resolves the newest commit that reports that
         version and carries a matching SHA256SUMS.sig, and stops with a clear message
         when there is none;
      3. refuses to tag a commit whose pcs_agent/__init__.py reports a different version;
      4. creates the annotated tag vX.Y.Z at that commit only when it is missing;
      5. pushes just that tag ref to the remote; and
      6. confirms with git ls-remote that the remote reports the tag on that commit.

    A commit carrying release_key.json must also carry a matching SHA256SUMS.sig, or the
    script refuses to tag it. The signature result is recorded in the annotated tag message,
    and an explicit -Commit that is unsigned while the branch ships a key is reported as a
    warning rather than silently accepted.

    Re-running is safe. An existing local tag is accepted only when it already points
    at the release commit, and a tag already published at that commit is not pushed
    again. A tag that points somewhere else stops the script instead of being moved.
    The script does not create a GitHub release page and does not move any branch.

.PARAMETER Version
    Release version such as 3.3.9. Defaults to pcs_agent.__version__.

.PARAMETER Commit
    Commit the tag must point at, for example c0a782b. Defaults to the release commit
    of the current version: the commit that set __version__, or the commit an existing
    vX.Y.Z tag already points at.

.PARAMETER Remote
    Git remote that receives the tag. Defaults to origin.

.PARAMETER DryRun
    Resolves the version and the release commit, checks that the commit reports that
    version, and prints what would happen, but creates no tag, pushes nothing, and
    reads no remote refs. Use it to prove the no-argument commit resolution works
    without publishing a release tag.

.PARAMETER VerifySignature
    Check the release signature of the resolved commit and exit 0 or 1 without creating
    or pushing a tag. With a release_key.json in that commit the manifest must carry a
    matching SHA256SUMS.sig; without one the commit is reported as unsigned, which the
    tag message also records.

.EXAMPLE
    .\Tag-Strident-Release.ps1 -VerifySignature

.EXAMPLE
    .\Tag-Strident-Release.ps1 -DryRun

.EXAMPLE
    .\Tag-Strident-Release.ps1 -Commit c0a782b

.EXAMPLE
    .\Tag-Strident-Release.ps1 -Version 3.4.0 -Commit origin/strident.ai
#>
[CmdletBinding()]
param(
    [string]$Version = '',
    [string]$Commit = '',
    [string]$Remote = 'origin',
    [switch]$DryRun,
    [switch]$VerifySignature
)

$RepoRoot = $PSScriptRoot

function Get-RemoteTagCommit {
    param([string]$Name)
    $lines = @(& git ls-remote $Remote "refs/tags/$Name" "refs/tags/$Name^{}" 2>$null)
    if ($LASTEXITCODE -ne 0) { throw "Could not read tags from $Remote." }
    $base = [regex]::Escape("refs/tags/$Name")
    # An annotated tag has a ^{} peeled ref pointing at the commit; prefer that.
    foreach ($line in $lines) {
        if ($line -match ('^([0-9a-fA-F]+)\t' + $base + '\^\{\}$')) { return $matches[1] }
    }
    foreach ($line in $lines) {
        if ($line -match ('^([0-9a-fA-F]+)\t' + $base + '$')) { return $matches[1] }
    }
    return $null
}

function Get-BuildVersionText {
    param([string]$Sha)
    $text = (& git show ($Sha + ':pcs_agent/__init__.py') 2>$null)
    if ($LASTEXITCODE -ne 0) { return $null }
    return ($text -join "`n")
}

function Find-ReleaseCommit {
    param([string]$Tag, [string]$Version)
    $pattern = '__version__\s*=\s*"' + [regex]::Escape($Version) + '"'

    # An existing tag at a matching build is the release commit by definition.
    $tagged = (& git rev-parse -q --verify "refs/tags/$Tag^{commit}" 2>$null)
    if ($LASTEXITCODE -eq 0 -and $tagged) {
        $taggedSha = ($tagged | Select-Object -First 1).Trim()
        $taggedText = Get-BuildVersionText $taggedSha
        if ($taggedText -and $taggedText -match $pattern) { return $taggedSha }
    }

    # Otherwise tag the commit that introduced this version, not a later one.
    $history = @(& git log --format=%H -- 'pcs_agent/__init__.py' 2>$null)
    foreach ($candidate in $history) {
        $sha = $candidate.Trim()
        if (-not $sha) { continue }
        $text = Get-BuildVersionText $sha
        if (-not $text -or $text -notmatch $pattern) { continue }
        $parentText = Get-BuildVersionText ($sha + '^')
        if (-not $parentText -or $parentText -notmatch $pattern) { return $sha }
    }
    return $null
}

function Read-CommitFileBytes {
    param([string]$Sha, [string]$Path)
    $info = New-Object System.Diagnostics.ProcessStartInfo
    $info.FileName = 'git'
    $info.Arguments = 'cat-file blob ' + $Sha + ':' + $Path
    $info.UseShellExecute = $false
    $info.WorkingDirectory = $RepoRoot  # ProcessStartInfo ignores Push-Location
    $info.RedirectStandardOutput = $true
    $info.RedirectStandardError = $true
    $process = [System.Diagnostics.Process]::Start($info)
    $buffer = New-Object System.IO.MemoryStream
    try {
        $process.StandardOutput.BaseStream.CopyTo($buffer)
        $process.WaitForExit()
        if ($process.ExitCode -ne 0) { return $null }
        return ,($buffer.ToArray())
    } finally {
        $buffer.Dispose()
        $process.Dispose()
    }
}

function Test-BranchShipsKey {
    <# Whether the checked-out branch ships a public release key, so releases must be signed. #>
    return ($null -ne (Read-CommitFileBytes 'HEAD' 'release_key.json'))
}

function Get-SignatureState {
    param([string]$Sha)
    <#
        Signature state of one commit: State 'signed', 'unsigned' or 'invalid', and Message.
        The checks Test-ReleaseSignature enforces, but without stopping the caller, so a
        resolution can look at several commits before it refuses.
    #>
    $manifest = Read-CommitFileBytes $Sha 'SHA256SUMS.txt'
    if ($null -eq $manifest) {
        return @{ State = 'invalid'; Message = "Commit $Sha does not contain SHA256SUMS.txt." }
    }
    $keyBytes = Read-CommitFileBytes $Sha 'release_key.json'
    if ($null -eq $keyBytes) {
        return @{ State = 'unsigned'
                  Message = 'Release signature: none (no release_key.json in this commit, so packages install unsigned).' }
    }
    try {
        $key = [Text.Encoding]::UTF8.GetString($keyBytes) | ConvertFrom-Json
    } catch {
        return @{ State = 'invalid'; Message = "release_key.json in commit $Sha is not usable: " + $_.Exception.Message }
    }

    $hex = ([string]$key.n).Trim()
    if ($hex -notmatch '^[0-9a-fA-F]+$') {
        return @{ State = 'invalid'; Message = "release_key.json in commit $Sha does not hold a usable modulus." }
    }
    if ($hex.Length % 2) { $hex = '0' + $hex }
    $modulus = New-Object byte[] ($hex.Length / 2)
    for ($i = 0; $i -lt $modulus.Length; $i++) { $modulus[$i] = [Convert]::ToByte($hex.Substring($i * 2, 2), 16) }
    $bits = ($modulus.Length - 1) * 8
    $top = [int]$modulus[0]
    while ($top -gt 0) { $bits++; $top = $top -shr 1 }
    if ($bits -lt 2048) {
        return @{ State = 'invalid'; Message = "release_key.json in commit $Sha uses a $bits-bit modulus; a release key must be at least 2048 bits." }
    }

    $signatureBytes = Read-CommitFileBytes $Sha 'SHA256SUMS.sig'
    if ($null -eq $signatureBytes) {
        return @{ State = 'invalid'; Message = "SHA256SUMS.sig is missing from commit $Sha while release_key.json is present. Run Sign-Release.ps1 and commit the signature with the manifest." }
    }
    try {
        $signature = [Text.Encoding]::UTF8.GetString($signatureBytes) | ConvertFrom-Json
    } catch {
        return @{ State = 'invalid'; Message = "SHA256SUMS.sig in commit $Sha is not readable: " + $_.Exception.Message }
    }
    if ($signature.key_id -ne $key.key_id) {
        return @{ State = 'invalid'; Message = "SHA256SUMS.sig in commit $Sha belongs to '$($signature.key_id)', not to '$($key.key_id)'." }
    }
    $mismatch = "SHA256SUMS.sig in commit $Sha does not match SHA256SUMS.txt. Regenerate the manifest, sign it with Sign-Release.ps1, and commit both."

    $size = $modulus.Length
    $digestInfo = [byte[]](0x30, 0x31, 0x30, 0x0d, 0x06, 0x09, 0x60, 0x86, 0x48, 0x01, 0x65, 0x03, 0x04, 0x02, 0x01, 0x05, 0x00, 0x04, 0x20)
    $digest = [Security.Cryptography.SHA256]::Create().ComputeHash($manifest)
    $expected = New-Object byte[] $size
    $expected[1] = 1
    $fill = $size - 3 - $digestInfo.Length - $digest.Length
    for ($i = 0; $i -lt $fill; $i++) { $expected[2 + $i] = 0xff }
    [Array]::Copy($digestInfo, 0, $expected, 2 + $fill + 1, $digestInfo.Length)
    [Array]::Copy($digest, 0, $expected, 2 + $fill + 1 + $digestInfo.Length, $digest.Length)

    try { $raw = [Convert]::FromBase64String([string]$signature.signature) } catch { return @{ State = 'invalid'; Message = $mismatch } }
    $value = New-Object byte[] ($size + 1)
    for ($i = 0; $i -lt $raw.Length -and $i -lt $size; $i++) { $value[$i] = $raw[$raw.Length - 1 - $i] }
    $mod = New-Object byte[] ($size + 1)
    for ($i = 0; $i -lt $size; $i++) { $mod[$i] = $modulus[$size - 1 - $i] }
    Add-Type -AssemblyName System.Numerics
    $m = [System.Numerics.BigInteger]::ModPow([System.Numerics.BigInteger]::new($value), [System.Numerics.BigInteger]::new([long]$key.e), [System.Numerics.BigInteger]::new($mod))
    $mBytes = $m.ToByteArray()
    $block = New-Object byte[] $size
    for ($i = 0; $i -lt $mBytes.Length -and $i -lt $size; $i++) { $block[$size - 1 - $i] = $mBytes[$i] }
    for ($i = 0; $i -lt $size; $i++) { if ($block[$i] -ne $expected[$i]) { return @{ State = 'invalid'; Message = $mismatch } } }
    return @{ State = 'signed'
              Message = "Release signature: verified with key '$($key.key_id)' (rsa-sha256, $bits-bit modulus)." }
}

function Test-ReleaseSignature {
    param([string]$Sha)
    $state = Get-SignatureState $Sha
    if ($state.State -eq 'invalid') { throw $state.Message }
    return $state.Message
}

function Find-SignedReleaseCommit {
    param([string]$Version)
    <#
        Newest commit on this branch that reports the version and carries a signature
        matching its own release_key.json. Looking from the tip back stops at the commit
        before the version was set. Returns Sha (empty when none) and the reasons the
        candidates were refused.
    #>
    $pattern = '__version__\s*=\s*"' + [regex]::Escape($Version) + '"'
    $reasons = @()
    $history = @(& git rev-list --max-count=200 HEAD 2>$null)
    foreach ($candidate in $history) {
        $sha = $candidate.Trim()
        if (-not $sha) { continue }
        $text = Get-BuildVersionText $sha
        if (-not $text -or $text -notmatch $pattern) { break }
        $state = Get-SignatureState $sha
        if ($state.State -eq 'signed') { return @{ Sha = $sha; Reasons = $reasons } }
        $reasons += ($sha.Substring(0, [Math]::Min(12, $sha.Length)) + ': ' + $state.Message)
    }
    return @{ Sha = ''; Reasons = $reasons }
}

Push-Location $RepoRoot
try {
    if (-not (Get-Command git -ErrorAction SilentlyContinue)) { throw 'git is not installed or not on PATH.' }

    $initFile = Join-Path $RepoRoot 'pcs_agent/__init__.py'
    if (-not (Test-Path -LiteralPath $initFile)) { throw 'pcs_agent/__init__.py was not found next to this script.' }

    if (-not $Version) {
        $found = Select-String -LiteralPath $initFile -Pattern '^__version__\s*=\s*"([0-9]+\.[0-9]+\.[0-9]+)"' | Select-Object -First 1
        if (-not $found) { throw 'Could not read __version__ = "x.y.z" from pcs_agent/__init__.py.' }
        $Version = $found.Matches[0].Groups[1].Value
    }
    if ($Version -notmatch '^[0-9]+\.[0-9]+\.[0-9]+$') { throw "Not a release version: '$Version'." }
    $tag = 'v' + $Version

    if ($Commit) {
        $resolved = (& git rev-parse -q --verify "$Commit^{commit}" 2>$null)
        if (($LASTEXITCODE -ne 0 -or -not $resolved) -and $DryRun) {
            throw "Commit '$Commit' was not found in this clone. A dry run does not fetch; run without -DryRun or fetch $Remote first."
        }
        if ($LASTEXITCODE -ne 0 -or -not $resolved) {
            Write-Host "Commit '$Commit' is not in this clone; fetching $Remote..."
            & git fetch $Remote 2>&1 | Out-Null
            if ($LASTEXITCODE -ne 0) { throw "git fetch $Remote failed." }
            $resolved = (& git rev-parse -q --verify "$Commit^{commit}" 2>$null)
            if ($LASTEXITCODE -ne 0 -or -not $resolved) { throw "Commit '$Commit' was not found after fetching $Remote." }
        }
        $sha = ($resolved | Select-Object -First 1).Trim()
    } else {
        $sha = Find-ReleaseCommit $tag $Version
        if (-not $sha -and -not $DryRun) {
            Write-Host "The release commit for $Version is not in this clone; fetching $Remote..."
            & git fetch $Remote 2>&1 | Out-Null
            if ($LASTEXITCODE -eq 0) { $sha = Find-ReleaseCommit $tag $Version }
        }
        if (-not $sha) {
            throw "Could not find the commit that set __version__ = ""$Version"" in pcs_agent/__init__.py. Pass -Commit."
        }
        Write-Host "Resolved release commit $sha for $Version."

        # Once the branch ships a key, the commit that set the version can still predate it. Prefer
        # the newest commit that reports this version and verifies, and refuse rather than tag an
        # older unsigned commit in its place.
        $existingTag = (& git rev-parse -q --verify "refs/tags/$tag^{commit}" 2>$null)
        $existingTagSha = if ($existingTag) { ($existingTag | Select-Object -First 1).Trim() } else { '' }
        if ((Test-BranchShipsKey) -and $existingTagSha -ne $sha) {
            $signed = Find-SignedReleaseCommit $Version
            if (-not $signed.Sha) {
                $details = if ($signed.Reasons.Count) { ' ' + ($signed.Reasons -join '; ') } else { '' }
                throw ("No commit reporting version $Version carries a matching SHA256SUMS.sig, and this branch ships release_key.json, so tagging $sha would release it unsigned.$details Sign the release first: run Verify-Manifest.cmd --write, then .\Sign-Release.ps1, then .\Sign-Release.ps1 -Verify, and commit release_key.json, SHA256SUMS.txt and SHA256SUMS.sig together. Then run this script again.")
            }
            if ($signed.Sha -ne $sha) {
                $sha = $signed.Sha
                Write-Host "Resolved signed release commit $sha for $Version."
            }
        }
    }

    $build = Get-BuildVersionText $sha
    if (-not $build) { throw "Commit $sha does not contain pcs_agent/__init__.py." }
    $expected = '__version__\s*=\s*"' + [regex]::Escape($Version) + '"'
    if ($build -notmatch $expected) {
        throw "Commit $sha does not report version $Version. Tag the commit whose build version matches, or pass -Version."
    }

    $signature = Test-ReleaseSignature $sha
    Write-Host $signature
    if ($signature -like 'Release signature: none*' -and (Test-BranchShipsKey)) {
        Write-Warning ("Commit $sha is unsigned while this branch ships release_key.json, so the tag will record 'none'. Sign the release and tag the signed commit unless you mean to tag this one.")
    }
    if ($VerifySignature) {
        Write-Host "SIGNATURE OK: commit $sha is ready to tag as $tag." -ForegroundColor Green
        $global:LASTEXITCODE = 0
        return
    }

    if ($DryRun) {
        & git rev-parse -q --verify "refs/tags/$tag" 2>$null | Out-Null
        if ($LASTEXITCODE -eq 0) {
            $existing = (& git rev-parse -q --verify "refs/tags/$tag^{commit}" 2>$null)
            if ($LASTEXITCODE -ne 0) { throw "Tag $tag exists but does not resolve to a commit." }
            $existing = ($existing | Select-Object -First 1).Trim()
            if ($existing -ne $sha) { throw "Tag $tag already exists at $existing, not $sha." }
            Write-Host "Dry run: $tag already exists at $sha, so there is nothing to create."
        } else {
            Write-Host "Dry run: would create annotated tag $tag at $sha and push refs/tags/$tag to $Remote."
        }
        Write-Host "DRY RUN OK: $Version resolves to $sha. No tag was created and nothing was pushed." -ForegroundColor Green
        $global:LASTEXITCODE = 0
        return
    }

    & git rev-parse -q --verify "refs/tags/$tag" 2>$null | Out-Null
    if ($LASTEXITCODE -ne 0) {
        $message = "Strident.AI $Version" + [Environment]::NewLine + [Environment]::NewLine + $signature
        & git tag -a $tag $sha -m $message
        if ($LASTEXITCODE -ne 0) { throw "Could not create tag $tag." }
        Write-Host "Created annotated tag $tag at $sha."
    } else {
        $existing = (& git rev-parse -q --verify "refs/tags/$tag^{commit}" 2>$null)
        if ($LASTEXITCODE -ne 0) { throw "Tag $tag exists but does not resolve to a commit." }
        $existing = ($existing | Select-Object -First 1).Trim()
        if ($existing -ne $sha) { throw "Tag $tag already exists at $existing, not $sha. Nothing was pushed." }
        Write-Host "Tag $tag already exists at $sha."
    }

    $remoteSha = Get-RemoteTagCommit $tag
    if ($remoteSha) {
        if ($remoteSha -ne $sha) { throw "$Remote already has $tag at $remoteSha, not $sha. Nothing was pushed." }
        Write-Host "$Remote already has $tag at $sha."
    } else {
        & git push $Remote "refs/tags/$tag"
        if ($LASTEXITCODE -ne 0) { throw "git push $Remote refs/tags/$tag failed. Confirm you can push to this repository." }
        Write-Host "Pushed $tag to $Remote."
        $remoteSha = Get-RemoteTagCommit $tag
        if (-not $remoteSha) { throw "$Remote does not list $tag after the push." }
        if ($remoteSha -ne $sha) { throw "$Remote has $tag at $remoteSha, expected $sha." }
    }

    Write-Host "OK: $Remote has $tag on $sha (Strident.AI $Version)." -ForegroundColor Green
} catch {
    Write-Host ("STOPPED: " + $_.Exception.Message) -ForegroundColor Red
    exit 1
} finally {
    Pop-Location
}
