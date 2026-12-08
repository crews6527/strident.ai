#requires -Version 5.1
<#
.SYNOPSIS
    Creates, pushes and verifies the annotated release tag for a Strident.AI build.

.DESCRIPTION
    Release-tag step for this repository, kept in source so it does not have to be
    retyped. With no arguments the script:

      1. reads the version from pcs_agent/__init__.py;
      2. resolves the release commit from the version itself: an existing vX.Y.Z tag
         whose build reports that version, otherwise the newest commit that reports
         __version__ = "X.Y.Z" and carries a matching SHA256SUMS.sig. A later signed
         commit on the branch tip does not have to be passed by hand, and the commit
         that only set the version is not chosen once a release key exists;
      3. refuses to tag a commit whose pcs_agent/__init__.py reports a different version;
      4. builds the release archive (dist\strident-ai-X.Y.Z.zip, a git archive of that
         commit) and hashes it;
      5. refuses to tag when the download could not follow: gh must be on PATH and the
         remote must name a github.com repository, unless -RepoSlug says which one;
      6. creates the annotated tag vX.Y.Z at that commit only when it is missing, with
         the archive name and SHA-256 in the tag message, which is the release note
         that travels with the tag;
      7. pushes just that tag ref to the remote;
      8. confirms with git ls-remote that the remote reports the tag on that commit; and
      9. publishes the archive as the GitHub release asset for that tag, with the hash in
         the release notes, then reads the release back from the API and compares the
         asset GitHub reports with this file - so the customer-facing download is the
         archive the tag hashes. A re-run uploads nothing when it already matches.

    SHA256SUMS.txt covers the tracked source files of the commit. The archive hash covers
    the bytes a customer downloads, installer included, which is a different claim: a
    manifest that verifies says nothing about a truncated or repacked ZIP. GitHub's
    "Source code" ZIPs are generated from the repository on demand, so they are not this
    file and do not hash to the same value; the install instructions send customers to
    the release asset for that reason.

    A commit carrying release_key.json must also carry a matching SHA256SUMS.sig, or the
    script refuses to tag it. The signature result is recorded in the annotated tag message.
    Once release_key.json ships in this checkout, resolution requires a matching signature:
    if no commit for the version has one, the script stops and names the commit that reports
    the version without a usable signature, instead of tagging an unsigned commit. Before
    the first release key exists there is nothing to verify, so the commit that set
    __version__ is tagged and recorded as unsigned.

    Re-running is safe. An existing local tag is accepted only when it already points
    at the release commit, and a tag already published at that commit is not pushed
    again. A tag that points somewhere else stops the script instead of being moved.
    The script creates the GitHub release for the tag when it does not exist yet, adds the
    archive to an existing one that lacks it, and never replaces an asset that is already
    published with different bytes. It does not move any branch.

.PARAMETER Version
    Release version such as 3.3.9. Defaults to pcs_agent.__version__.

.PARAMETER Commit
    Commit the tag must point at, for example c0a782b. Defaults to the release commit
    of the current version: the commit an existing vX.Y.Z tag already points at,
    otherwise the newest commit that reports the version and carries a matching
    release signature, or, before a release key ships, the commit that set __version__.

.PARAMETER ArchiveDir
    Folder, relative to this checkout, that receives the release archive. Defaults to
    dist. A dry run builds the archive under the temporary folder and deletes it.

.PARAMETER RepoSlug
    GitHub repository, owner/repo, that receives the release asset. Defaults to the
    github.com repository the remote URL names; a remote that is not on github.com stops
    the script before it tags, unless this is passed.

.PARAMETER Remote
    Git remote that receives the tag. Defaults to origin.

.PARAMETER DryRun
    Resolves the version and the release commit, checks that the commit reports that
    version, builds and hashes the archive, and prints the download URL it would publish,
    but creates no tag, pushes nothing, uploads nothing, and reads no remote refs. Use it
    to prove the no-argument commit resolution works without publishing a release.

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
    [string]$ArchiveDir = 'dist',
    [string]$RepoSlug = '',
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

$script:ResolutionProblem = ''

function Find-ReleaseCommit {
    param([string]$Tag, [string]$Version)
    $script:ResolutionProblem = ''
    $pattern = '__version__\s*=\s*"' + [regex]::Escape($Version) + '"'

    # An existing tag at a matching build is the release commit by definition.
    $tagged = (& git rev-parse -q --verify "refs/tags/$Tag^{commit}" 2>$null)
    if ($LASTEXITCODE -eq 0 -and $tagged) {
        $taggedSha = ($tagged | Select-Object -First 1).Trim()
        $taggedText = Get-BuildVersionText $taggedSha
        if ($taggedText -and $taggedText -match $pattern) { return $taggedSha }
    }

    # Otherwise prefer the newest commit that reports this version and carries a matching
    # signature. Commits that touch the version or the key files are the candidates: a signed
    # release commit can change nothing but release_key.json, SHA256SUMS.txt and SHA256SUMS.sig.
    # --all includes the remote-tracking refs a fetch just updated, so an installed copy whose
    # HEAD is an older commit still finds the release commit the fetch brought in.
    $history = @(& git log --all HEAD --format=%H -- 'pcs_agent/__init__.py' 'release_key.json' 'release_keys.json' 'SHA256SUMS.sig' 2>$null)
    $setVersion = $null
    $reasons = @()
    foreach ($candidate in $history) {
        $sha = $candidate.Trim()
        if (-not $sha) { continue }
        $text = Get-BuildVersionText $sha
        if (-not $text -or $text -notmatch $pattern) { continue }

        $state = Get-CommitSignatureState $sha
        if ($state.Kind -eq 'verified') { return $sha }
        if ($state.Kind -eq 'invalid') { $reasons += ('commit ' + $sha + ' reports ' + $Version + ' but ' + $state.Text.TrimEnd('.')) }

        # The commit that introduced this version, for a release with no key yet.
        if (-not $setVersion) {
            $parentText = Get-BuildVersionText ($sha + '^')
            if (-not $parentText -or $parentText -notmatch $pattern) { $setVersion = $sha }
        }
    }

    if ($reasons.Count -gt 0) {
        $script:ResolutionProblem = 'No commit reports version ' + $Version + ' with a matching SHA256SUMS.sig, so there is no signed release commit to tag: ' + ($reasons -join '; ') + '. Sign that commit with Sign-Release.ps1, commit SHA256SUMS.sig with it, fetch ' + $Remote + ' if it is not here, and run this again.'
        return $null
    }
    if ($setVersion -and (Test-CheckoutShipsKey)) {
        $script:ResolutionProblem = 'No commit reports version ' + $Version + ' with a matching SHA256SUMS.sig, so there is no signed release commit to tag. This checkout ships release_key.json, so it will not tag an unsigned commit: sign the release manifest with Sign-Release.ps1, commit SHA256SUMS.sig with it, and run this again.'
        return $null
    }
    return $setVersion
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

function Test-ReleaseSignature {
    param([string]$Sha)
    $manifest = Read-CommitFileBytes $Sha 'SHA256SUMS.txt'
    if ($null -eq $manifest) { throw "Commit $Sha does not contain SHA256SUMS.txt." }
    $keyBytes = Read-CommitFileBytes $Sha 'release_key.json'
    $setBytes = Read-CommitFileBytes $Sha 'release_keys.json'
    if ($null -eq $keyBytes -and $null -eq $setBytes) {
        return 'Release signature: none (no release key in this commit, so packages install unsigned).'
    }
    $keyFile = if ($null -ne $setBytes) { 'release_keys.json' } else { 'release_key.json' }

    $signatureBytes = Read-CommitFileBytes $Sha 'SHA256SUMS.sig'
    if ($null -eq $signatureBytes) {
        throw "SHA256SUMS.sig is missing from commit $Sha while $keyFile is present. Run Sign-Release.ps1 and commit the signature with the manifest."
    }
    $signature = [Text.Encoding]::UTF8.GetString($signatureBytes) | ConvertFrom-Json

    if ($null -ne $setBytes) {
        $document = [Text.Encoding]::UTF8.GetString($setBytes) | ConvertFrom-Json
        $entries = @($document.keys)
        if ($entries.Count -eq 0) { throw "release_keys.json in commit $Sha does not list any keys." }
    } else {
        $entries = @([Text.Encoding]::UTF8.GetString($keyBytes) | ConvertFrom-Json)
    }
    $ids = @($entries | ForEach-Object { [string]$_.key_id })
    if (($ids | Select-Object -Unique).Count -ne $ids.Count) {
        throw "$keyFile in commit $Sha lists the same key_id twice."
    }
    # release_key.json names the key that currently signs releases, so when both files ship it
    # must name a key the set lists and the key that actually signed this commit.
    if ($null -ne $keyBytes -and $null -ne $setBytes) {
        $legacy = [Text.Encoding]::UTF8.GetString($keyBytes) | ConvertFrom-Json
        if ($ids -notcontains [string]$legacy.key_id) {
            throw "release_key.json in commit $Sha names key '$($legacy.key_id)', which release_keys.json does not list."
        }
        if ([string]$legacy.key_id -ne [string]$signature.key_id) {
            throw "release_key.json in commit $Sha names key '$($legacy.key_id)', but SHA256SUMS.sig was made by '$($signature.key_id)'; release_key.json must name the key that currently signs releases."
        }
    }

    $key = $null
    $modulus = $null
    foreach ($entry in $entries) {
        $hex = ([string]$entry.n).Trim()
        if ($hex -notmatch '^[0-9a-fA-F]+$') { throw "$keyFile in commit $Sha does not hold a usable modulus." }
        if ($hex.Length % 2) { $hex = '0' + $hex }
        $bytes = New-Object byte[] ($hex.Length / 2)
        for ($i = 0; $i -lt $bytes.Length; $i++) { $bytes[$i] = [Convert]::ToByte($hex.Substring($i * 2, 2), 16) }
        if ([string]$entry.key_id -ne [string]$signature.key_id) { continue }
        $key = $entry
        $modulus = $bytes
    }
    if ($null -eq $key) {
        throw "SHA256SUMS.sig in commit $Sha belongs to '$($signature.key_id)', which $keyFile in that commit does not list."
    }
    $bits = ($modulus.Length - 1) * 8
    $top = [int]$modulus[0]
    while ($top -gt 0) { $bits++; $top = $top -shr 1 }
    if ($bits -lt 2048) { throw "$keyFile in commit $Sha uses a $bits-bit modulus; a release key must be at least 2048 bits." }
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

    try { $raw = [Convert]::FromBase64String([string]$signature.signature) } catch { throw $mismatch }
    $value = New-Object byte[] ($size + 1)
    for ($i = 0; $i -lt $raw.Length -and $i -lt $size; $i++) { $value[$i] = $raw[$raw.Length - 1 - $i] }
    $mod = New-Object byte[] ($size + 1)
    for ($i = 0; $i -lt $size; $i++) { $mod[$i] = $modulus[$size - 1 - $i] }
    Add-Type -AssemblyName System.Numerics
    $m = [System.Numerics.BigInteger]::ModPow([System.Numerics.BigInteger]::new($value), [System.Numerics.BigInteger]::new([long]$key.e), [System.Numerics.BigInteger]::new($mod))
    $mBytes = $m.ToByteArray()
    $block = New-Object byte[] $size
    for ($i = 0; $i -lt $mBytes.Length -and $i -lt $size; $i++) { $block[$size - 1 - $i] = $mBytes[$i] }
    for ($i = 0; $i -lt $size; $i++) { if ($block[$i] -ne $expected[$i]) { throw $mismatch } }
    return "Release signature: verified with key '$($key.key_id)' (rsa-sha256, $bits-bit modulus)."
}

function Get-CommitSignatureState {
    # Whether this commit ships release_key.json, and whether its signature verifies.
    param([string]$Sha)
    if ($null -eq (Read-CommitFileBytes $Sha 'SHA256SUMS.txt')) {
        return [pscustomobject]@{ Kind = 'none'; Text = "Commit $Sha does not contain SHA256SUMS.txt, so it has no release signature." }
    }
    if ($null -eq (Read-CommitFileBytes $Sha 'release_key.json') -and $null -eq (Read-CommitFileBytes $Sha 'release_keys.json')) {
        return [pscustomobject]@{ Kind = 'none'; Text = "Release signature: none (no release key in commit $Sha, so packages install unsigned)." }
    }
    try { $text = Test-ReleaseSignature $Sha } catch {
        return [pscustomobject]@{ Kind = 'invalid'; Text = [string]$_.Exception.Message }
    }
    if ($text -like 'Release signature: verified*') { return [pscustomobject]@{ Kind = 'verified'; Text = $text } }
    return [pscustomobject]@{ Kind = 'invalid'; Text = $text }
}

function New-ReleaseArchive {
    # The archive a customer unzips, built from the release commit and hashed, so the tag
    # records the exact download rather than only the source tree the manifest covers.
    param([string]$Sha, [string]$Version, [string]$Folder)
    New-Item -ItemType Directory -Path $Folder -Force | Out-Null
    $name = 'strident-ai-' + $Version + '.zip'
    $path = Join-Path $Folder $name
    & git archive --format=zip ('--prefix=strident-ai-' + $Version + '/') -o $path $Sha
    if ($LASTEXITCODE -ne 0) { throw "Could not build the release archive from commit $Sha." }
    $hash = (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant()
    return [pscustomobject]@{ Name = $name; Path = $path; Sha256 = $hash }
}

function Get-RemoteUrl {
    param([string]$Name)
    $url = @(& git remote get-url $Name 2>$null)
    if ($LASTEXITCODE -ne 0 -or $url.Count -eq 0) { return $null }
    return ([string]$url[0]).Trim()
}

function Get-RepoSlugFromRemote {
    # https://github.com/owner/repo.git, git@github.com:owner/repo.git and
    # ssh://git@github.com/owner/repo name the same repository. A local path or a mirror
    # returns nothing, so the script never publishes to a repository it had to guess.
    param([string]$Url)
    if (-not $Url) { return $null }
    $match = [regex]::Match($Url, '^(?:https?://|ssh://git@|git@)github\.com[/:]([^/]+)/([^/]+?)(?:\.git)?/?$')
    if (-not $match.Success) { return $null }
    return ($match.Groups[1].Value + '/' + $match.Groups[2].Value)
}

function Get-DownloadUrl {
    param([string]$Slug, [string]$Tag, [string]$Name)
    return ('https://github.com/' + $Slug + '/releases/download/' + $Tag + '/' + $Name)
}

function Get-ReleaseInfo {
    # The release for a tag, or $null when GitHub says there is none. Any other failure is
    # thrown: a release that cannot be read is not a reason to create a second one.
    param([string]$Slug, [string]$Tag)
    $output = @(& gh api ('repos/' + $Slug + '/releases/tags/' + $Tag) 2>&1)
    if ($LASTEXITCODE -ne 0) {
        $text = ($output | Out-String).Trim()
        if ($text -match 'HTTP 404') { return $null }
        throw ('Could not read release ' + $Tag + ' from ' + $Slug + ': ' + $text)
    }
    if ($output.Count -eq 0) { return $null }
    return (($output | Out-String) | ConvertFrom-Json)
}

function Test-ReleaseAsset {
    # Whether the asset GitHub reports is the file this run hashed. GitHub reports a sha256
    # digest for an uploaded asset; when it does not, the byte count is all there is to
    # compare, and the caller says that rather than implying the digest matched.
    param($Asset, $Archive)
    $localBytes = (Get-Item -LiteralPath $Archive.Path).Length
    if ($null -eq $Asset.size -or [long]$Asset.size -ne [long]$localBytes) {
        return [pscustomobject]@{ Ok = $false; Text = ('GitHub reports ' + $Asset.name + ' as ' + $Asset.size + ' bytes, but ' + $Archive.Name + ' is ' + $localBytes + ' bytes.') }
    }
    $digest = [string]$Asset.digest
    if ($digest) {
        if ($digest -ne ('sha256:' + $Archive.Sha256)) {
            return [pscustomobject]@{ Ok = $false; Text = ('GitHub reports ' + $Asset.name + ' with digest ' + $digest + ', but ' + $Archive.Name + ' hashes to sha256:' + $Archive.Sha256 + '.') }
        }
        return [pscustomobject]@{ Ok = $true; Text = ($Asset.name + ' matches sha256:' + $Archive.Sha256) }
    }
    return [pscustomobject]@{ Ok = $true; Text = ($Asset.name + ' is ' + $localBytes + ' bytes; GitHub reported no digest, so only the bytes were compared') }
}

function New-ReleaseNotes {
    param([string]$Version, $Archive, [string]$Tag)
    $lines = @(
        ('Strident.AI ' + $Version + ' desktop release.'),
        '',
        ('Download: ' + $Archive.Name),
        ('SHA-256: ' + $Archive.Sha256),
        '',
        'This archive is the release. GitHub''s "Source code" ZIPs are generated from the',
        'repository on demand and are not this file, so their bytes and hash differ.',
        '',
        'Check the download before extracting, in PowerShell:',
        ('  Get-FileHash ./' + $Archive.Name + ' -Algorithm SHA256'),
        'or on macOS:',
        ('  shasum -a 256 ' + $Archive.Name),
        '',
        'Then extract the whole archive and follow START-HERE.txt: Install-Strident.cmd,',
        'then Launch-Strident.cmd. Keep the previous installation until the new copy',
        'passes live use. Installation and acceptance: docs/desktop-recovery.md.',
        '',
        ('The tag message for ' + $Tag + ' records the same hash. SHA256SUMS.txt inside the'),
        'archive covers its files and release_key.json verifies it; neither authenticates',
        'the ZIP itself, so compare the hash above.'
    )
    return ($lines -join [Environment]::NewLine) + [Environment]::NewLine
}

function Publish-ReleaseDownload {
    # Make the archive the release's download, then read it back. An asset that is already
    # there is compared, never replaced: a published download that changed under a customer
    # or a mirror is worse than a stopped release.
    param($Archive, [string]$Tag, [string]$Version, [string]$Slug)
    $release = Get-ReleaseInfo $Slug $Tag
    $asset = $null
    if ($release) {
        $asset = @($release.assets) | Where-Object { $_.name -eq $Archive.Name } | Select-Object -First 1
    }

    if ($asset) {
        $state = Test-ReleaseAsset $asset $Archive
        if (-not $state.Ok) {
            throw ($state.Text + ' Nothing was uploaded: the release already publishes a different ' + $Archive.Name + '. Delete that asset, or publish this build under a new version.')
        }
        Write-Host ('Release ' + $Tag + ' already publishes ' + $Archive.Name + ' (' + $state.Text + '); nothing was uploaded.')
    } elseif ($release) {
        Write-Host ('Release ' + $Tag + ' exists without ' + $Archive.Name + '; uploading it...')
        & gh release upload $Tag $Archive.Path --repo $Slug
        if ($LASTEXITCODE -ne 0) { throw ('gh release upload failed for ' + $Archive.Name + '. The tag is pushed; run this script again to retry the upload.') }
    } else {
        $notesPath = Join-Path ([IO.Path]::GetTempPath()) ('strident-release-notes-' + [guid]::NewGuid().ToString('N') + '.md')
        [IO.File]::WriteAllText($notesPath, (New-ReleaseNotes $Version $Archive $Tag))
        try {
            # gh release create prints the release page URL to stdout. Out-Null keeps that out
            # of this function's output, so the caller gets only the asset download URL.
            & gh release create $Tag $Archive.Path --repo $Slug --title ('Strident.AI ' + $Version) --notes-file $notesPath | Out-Null
            if ($LASTEXITCODE -ne 0) { throw ('gh release create failed for ' + $Tag + '. The tag is pushed; run this script again to retry publishing ' + $Archive.Name + '.') }
        } finally {
            try { Remove-Item -LiteralPath $notesPath -Force -ErrorAction Stop } catch { }
        }
    }

    # GitHub is the record of what the download is, so the check is what it reports now.
    $release = Get-ReleaseInfo $Slug $Tag
    if (-not $release) { throw ('GitHub does not list release ' + $Tag + ' in ' + $Slug + ' after publishing ' + $Archive.Name + '.') }
    $asset = @($release.assets) | Where-Object { $_.name -eq $Archive.Name } | Select-Object -First 1
    if (-not $asset) { throw ('Release ' + $Tag + ' in ' + $Slug + ' does not hold ' + $Archive.Name + ' after publishing it.') }
    $state = Test-ReleaseAsset $asset $Archive
    if (-not $state.Ok) { throw ($state.Text + ' The published download does not match this build.') }
    Write-Host ('GitHub reports ' + $state.Text + '.')
    if ($asset.browser_download_url) { return [string]$asset.browser_download_url }
    return (Get-DownloadUrl $Slug $Tag $Archive.Name)
}

function Test-CheckoutShipsKey {
    # Whether the checkout being tagged from ships release_key.json. `git ls-tree` exits 0
    # with no output when the path is absent, while `git cat-file -e` writes a fatal line on
    # stderr that Windows PowerShell 5.1 turns into a terminating error under
    # $ErrorActionPreference = 'Stop' (seen in CI with git 2.56).
    $listed = @(& git ls-tree --name-only HEAD 'release_key.json' 2>$null)
    return ($LASTEXITCODE -eq 0 -and $listed -contains 'release_key.json')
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
    if ($RepoSlug -and $RepoSlug -notmatch '^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$') { throw "Not an owner/repo slug: '$RepoSlug'." }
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
        if (-not $sha -and $script:ResolutionProblem) { throw $script:ResolutionProblem }
        if (-not $sha -and -not $DryRun) {
            Write-Host "The release commit for $Version is not in this clone; fetching $Remote..."
            & git fetch $Remote 2>&1 | Out-Null
            if ($LASTEXITCODE -ne 0) { throw "git fetch $Remote failed. Confirm this clone can read $Remote, then run this again." }
            $sha = Find-ReleaseCommit $tag $Version
            if (-not $sha -and $script:ResolutionProblem) { throw $script:ResolutionProblem }
        }
        if (-not $sha) {
            throw "Could not find a commit that reports __version__ = ""$Version"" in pcs_agent/__init__.py. Pass -Commit."
        }
        Write-Host "Resolved release commit $sha for $Version."
    }

    $build = Get-BuildVersionText $sha
    if (-not $build) { throw "Commit $sha does not contain pcs_agent/__init__.py." }
    $expected = '__version__\s*=\s*"' + [regex]::Escape($Version) + '"'
    if ($build -notmatch $expected) {
        throw "Commit $sha does not report version $Version. Tag the commit whose build version matches, or pass -Version."
    }

    $signature = Test-ReleaseSignature $sha
    Write-Host $signature
    if ($VerifySignature) {
        Write-Host "SIGNATURE OK: commit $sha is ready to tag as $tag." -ForegroundColor Green
        $global:LASTEXITCODE = 0
        return
    }

    # A dry run hashes the archive the release would publish but keeps nothing.
    $archiveFolder = if ($DryRun) {
        Join-Path ([System.IO.Path]::GetTempPath()) ('strident-archive-' + [guid]::NewGuid().ToString('N'))
    } else {
        Join-Path $RepoRoot $ArchiveDir
    }
    $archive = New-ReleaseArchive $sha $Version $archiveFolder
    Write-Host ('Package: ' + $archive.Name)
    Write-Host ('SHA256: ' + $archive.Sha256)
    $slug = $RepoSlug
    if (-not $slug) { $slug = Get-RepoSlugFromRemote (Get-RemoteUrl $Remote) }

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
        Write-Host ('Dry run: would write ' + (Join-Path $ArchiveDir $archive.Name) + ' and record its SHA256 in the tag message.')
        if ($slug) {
            Write-Host ('Dry run: would publish it as the release asset for ' + $tag + ' in ' + $slug + ', downloaded from ' + (Get-DownloadUrl $slug $tag $archive.Name))
        } else {
            Write-Host 'Dry run: the remote is not a github.com repository, so a real run would stop before tagging; pass -RepoSlug owner/repo.'
        }
        # A scanner can hold the fresh ZIP for a moment; a leftover temp file is not a
        # reason to report the dry run as failed.
        try {
            Remove-Item -LiteralPath $archiveFolder -Recurse -Force -ErrorAction Stop
        } catch {
            Write-Host ('Kept the dry-run archive at ' + $archiveFolder + ': ' + $_.Exception.Message)
        }
        Write-Host "DRY RUN OK: $Version resolves to $sha. No tag was created and nothing was pushed." -ForegroundColor Green
        $global:LASTEXITCODE = 0
        return
    }

    # The tag names a download, so do not publish it when that download cannot follow.
    if (-not (Get-Command gh -ErrorAction SilentlyContinue)) {
        throw ('gh (GitHub CLI) is not installed or not on PATH, so the download ' + $tag + ' names could not be published. Install it and run gh auth login, or push the tag by hand if this release needs no GitHub download.')
    }
    if (-not $slug) {
        throw ('Remote ' + $Remote + ' is not a github.com repository, so there is nowhere to publish ' + $archive.Name + '. Pass -RepoSlug owner/repo, or push the tag by hand if this release needs no GitHub download.')
    }

    & git rev-parse -q --verify "refs/tags/$tag" 2>$null | Out-Null
    if ($LASTEXITCODE -ne 0) {
        $message = "Strident.AI $Version" + [Environment]::NewLine + [Environment]::NewLine + $signature +
            [Environment]::NewLine + [Environment]::NewLine +
            ('Package: ' + $archive.Name + ' (git archive of ' + $sha + ')') +
            [Environment]::NewLine + ('SHA256: ' + $archive.Sha256)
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

    Write-Host ('Publishing ' + $archive.Name + ' as the download for ' + $tag + ' in ' + $slug + '...')
    $downloadUrl = Publish-ReleaseDownload $archive $tag $Version $slug

    Write-Host ("OK: $Remote has $tag on $sha (Strident.AI $Version).")
    Write-Host ('Download: ' + $downloadUrl) -ForegroundColor Green
    Write-Host ('SHA256: ' + $archive.Sha256 + '  (local archive: ' + $archive.Path + ')') -ForegroundColor Green
} catch {
    Write-Host ("STOPPED: " + $_.Exception.Message) -ForegroundColor Red
    exit 1
} finally {
    Pop-Location
}
