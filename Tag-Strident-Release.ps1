#requires -Version 5.1
<#
.SYNOPSIS
    Creates, pushes and verifies the annotated release tag for a Strident.AI build.

.DESCRIPTION
    Release-tag step for this repository, kept in source so it does not have to be
    retyped. The script:

      1. reads the version from pcs_agent/__init__.py unless -Version is supplied;
      2. resolves the release commit and refuses to tag a commit whose
         pcs_agent/__init__.py reports a different version;
      3. creates the annotated tag vX.Y.Z at that commit only when it is missing;
      4. pushes just that tag ref to the remote; and
      5. confirms with git ls-remote that the remote reports the tag on that commit.

    Re-running is safe. An existing local tag is accepted only when it already points
    at the same commit, and a tag already published at that commit is not pushed
    again. A tag that points somewhere else stops the script instead of being moved.
    The script does not create a GitHub release page and does not move any branch.

.PARAMETER Version
    Release version such as 3.3.9. Defaults to pcs_agent.__version__.

.PARAMETER Commit
    Commit the tag must point at, for example c0a782b. Defaults to HEAD.

.PARAMETER Remote
    Git remote that receives the tag. Defaults to origin.

.EXAMPLE
    .\Tag-Strident-Release.ps1

.EXAMPLE
    .\Tag-Strident-Release.ps1 -Commit c0a782b

.EXAMPLE
    .\Tag-Strident-Release.ps1 -Version 3.4.0 -Commit origin/strident.ai
#>
[CmdletBinding()]
param(
    [string]$Version = '',
    [string]$Commit = 'HEAD',
    [string]$Remote = 'origin'
)

$RepoRoot = $PSScriptRoot

function Get-RemoteTagCommit {
    param([string]$Name)
    $lines = @(& git ls-remote $Remote "refs/tags/$Name" "refs/tags/$Name^{}" 2>$null)
    if ($LASTEXITCODE -ne 0) { throw "Could not read tags from $Remote." }
    $peeled = $lines | Where-Object { $_ -match ([regex]::Escape("refs/tags/$Name{}")) } | Select-Object -First 1
    if ($peeled) { return ($peeled -split "`t")[0] }
    $plain = $lines | Where-Object { $_ -match ("\trefs/tags/" + [regex]::Escape($Name) + '$') } | Select-Object -First 1
    if ($plain) { return ($plain -split "`t")[0] }
    return $null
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

    $resolved = (& git rev-parse -q --verify "$Commit^{commit}" 2>$null)
    if ($LASTEXITCODE -ne 0 -or -not $resolved) {
        Write-Host "Commit '$Commit' is not in this clone; fetching $Remote..."
        & git fetch $Remote 2>&1 | Out-Null
        if ($LASTEXITCODE -ne 0) { throw "git fetch $Remote failed." }
        $resolved = (& git rev-parse -q --verify "$Commit^{commit}" 2>$null)
        if ($LASTEXITCODE -ne 0 -or -not $resolved) { throw "Commit '$Commit' was not found after fetching $Remote." }
    }
    $sha = ($resolved | Select-Object -First 1).Trim()

    $build = (& git show ($sha + ':pcs_agent/__init__.py') 2>$null)
    if ($LASTEXITCODE -ne 0) { throw "Commit $sha does not contain pcs_agent/__init__.py." }
    $expected = '__version__\s*=\s*"' + [regex]::Escape($Version) + '"'
    if (($build -join "`n") -notmatch $expected) {
        throw "Commit $sha does not report version $Version. Tag the commit whose build version matches, or pass -Version."
    }

    & git rev-parse -q --verify "refs/tags/$tag" 2>$null | Out-Null
    if ($LASTEXITCODE -ne 0) {
        & git tag -a $tag $sha -m "Strident.AI $Version"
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
