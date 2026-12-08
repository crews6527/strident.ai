#requires -Version 5.1
<#
.SYNOPSIS
    Signs SHA256SUMS.txt into SHA256SUMS.sig, verifies the signature already there, or adds a
    successor key to the published key set.

.DESCRIPTION
    One-time setup, run once on the release PC. The private key stays off this folder:

        .\Sign-Release.ps1 -CreateKey

    That writes release-key.private.xml and the public release_key.json next to
    SHA256SUMS.txt, and prints the block to paste into README.md under "Release signing".
    It signs nothing: release_key.json is a shipped file, so SHA256SUMS.txt does not
    describe this tree until it has been rebuilt with the key in it, and a signature
    written before that rebuild could never verify. Finish the first signed release with:

        git add release_key.json
        .\Verify-Manifest.cmd --write
        .\Sign-Release.ps1
        .\Sign-Release.ps1 -Verify

    Every release after that:

        .\Verify-Manifest.cmd --write
        .\Sign-Release.ps1
        .\Sign-Release.ps1 -Verify

    The update checks the signature with the keys installed by the previous release, falling
    back to the keys in the package before the first signed installation, and refuses a
    package that is unsigned while a key is expected. release_keys.json lists the keys an
    installation trusts, so a successor key can be published before it signs anything.

.RELEASE KEY ROTATION
    Create the successor key once, without touching the current one:

        .\Sign-Release.ps1 -CreateKey -KeyFile release-key-2.private.xml -KeyId strident-release-2
        .\Sign-Release.ps1 -AddKey -KeyFile release-key-2.private.xml -KeyId strident-release-2

    -AddKey writes release-key-2's public half into release_keys.json beside the current key;
    it signs nothing and leaves release_key.json naming the current signer. Then rebuild the
    manifest and sign the key-change release with the CURRENT key, because that is the only key
    installations made before the change accept:

        .\Verify-Manifest.cmd --write
        .\Sign-Release.ps1 -KeyFile release-key.private.xml
        .\Sign-Release.ps1 -Verify -KeyFile release-key.private.xml

    Once a customer installs that release it holds both keys, so the next release can be
    signed with release-key-2.private.xml. Signing with that successor rewrites release_key.json
    to name it (that file always names the key that currently signs releases), so that release
    needs one more Verify-Manifest.cmd --write before its final signature. A key that is already
    lost cannot sign the bridge release: installations still on that key have to be reinstalled
    from a full package.

.PARAMETER KeyFile
    Private key file, release-key.private.xml by default, resolved next to this script.

.PARAMETER CreateKey
    Create a new RSA private key. With the default file it also writes the public
    release_key.json and refuses to overwrite an existing key; with another -KeyFile it only
    creates that key, ready for -AddKey. Signs nothing: run Verify-Manifest.cmd --write so the
    manifest lists the new files, then sign with the key installations already trust.

.PARAMETER AddKey
    Add the public half of -KeyFile to release_keys.json, creating that file from
    release_key.json when it does not exist yet. Signs nothing and leaves release_key.json
    naming the current signer; rebuild and sign the manifest with the current key afterwards.

.PARAMETER Bits
    Key size for -CreateKey, 3072 by default. Less than 2048 is refused.

.PARAMETER KeyId
    Identifier recorded in release_key.json, release_keys.json and SHA256SUMS.sig; they must
    match. Required with -AddKey; with -CreateKey it defaults to strident-release-1, and when
    signing or verifying it is taken from the matching entry in release_keys.json.

.PARAMETER Verify
    Check SHA256SUMS.sig against the key instead of signing.

.EXAMPLE
    .\Sign-Release.ps1 -CreateKey
.EXAMPLE
    .\Sign-Release.ps1
.EXAMPLE
    .\Sign-Release.ps1 -Verify
.EXAMPLE
    .\Sign-Release.ps1 -AddKey -KeyFile release-key-2.private.xml -KeyId strident-release-2
#>
[CmdletBinding()]
param(
    [string]$KeyFile = 'release-key.private.xml',
    [switch]$CreateKey,
    [switch]$AddKey,
    [int]$Bits = 3072,
    [string]$KeyId = '',
    [switch]$Verify
)

$RepoRoot = $PSScriptRoot
$manifest = Join-Path $RepoRoot 'SHA256SUMS.txt'
$signaturePath = Join-Path $RepoRoot 'SHA256SUMS.sig'
$publicPath = Join-Path $RepoRoot 'release_key.json'
$keysPath = Join-Path $RepoRoot 'release_keys.json'
$keyPath = if ([IO.Path]::IsPathRooted($KeyFile)) { $KeyFile } else { Join-Path $RepoRoot $KeyFile }

function Get-PublicKeyEntry {
    param($Rsa, [string]$Id)
    $parameters = $Rsa.ExportParameters($false)
    $hex = { param([byte[]]$bytes) (($bytes | ForEach-Object { $_.ToString('x2') }) -join '') }
    [ordered]@{
        algorithm = 'rsa-sha256'
        key_id    = $Id
        n         = (& $hex $parameters.Modulus)
        e         = [Convert]::ToInt64((& $hex $parameters.Exponent), 16)
    }
}

function Read-KeySet {
    if (-not (Test-Path -LiteralPath $keysPath)) { return }
    $document = Get-Content -LiteralPath $keysPath -Raw | ConvertFrom-Json
    if ($null -eq $document.keys -or @($document.keys).Count -eq 0) {
        throw "$keysPath does not list any keys."
    }
    return @($document.keys)
}

function Write-KeySet {
    param($Entries)
    $document = [ordered]@{ algorithm = 'rsa-sha256'; keys = @($Entries) }
    $json = $document | ConvertTo-Json -Depth 6 -Compress
    [IO.File]::WriteAllText($keysPath, $json, (New-Object System.Text.ASCIIEncoding))
}

try {
    if ($CreateKey -and ($AddKey -or $Verify)) { throw 'Use -CreateKey on its own.' }
    if ($AddKey -and $Verify) { throw 'Use -AddKey or -Verify, not both.' }
    if ($Bits -lt 2048) { throw "Use at least 2048 bits, not $Bits." }
    if (-not $AddKey -and -not (Test-Path -LiteralPath $manifest)) { throw 'SHA256SUMS.txt was not found next to this script. Run Verify-Manifest.cmd --write first.' }
    if ($AddKey -and -not (Test-Path -LiteralPath $keyPath)) {
        throw "Private key $keyPath not found. Create it with -CreateKey -KeyFile <name> -KeyId <id> first."
    }
    if ($AddKey -and -not $KeyId) { throw 'Give the key an id with -KeyId, for example -KeyId strident-release-2.' }
    if ($CreateKey -and (Test-Path -LiteralPath $keyPath)) {
        throw "Refusing to overwrite the existing private key $keyPath. Move it away first if you really mean to replace it."
    }

    $rsa = New-Object System.Security.Cryptography.RSACryptoServiceProvider $Bits
    try {
        if ($AddKey) {
            $rsa.FromXmlString((Get-Content -LiteralPath $keyPath -Raw))
            $entry = Get-PublicKeyEntry $rsa $KeyId
            $entries = @(Read-KeySet)
            if ($entries.Count -eq 0 -and (Test-Path -LiteralPath $publicPath)) {
                $current = Get-Content -LiteralPath $publicPath -Raw | ConvertFrom-Json
                $entries = @([ordered]@{
                    algorithm = 'rsa-sha256'
                    key_id    = [string]$current.key_id
                    n         = [string]$current.n
                    e         = [int64]$current.e
                })
            }
            foreach ($existing in $entries) {
                if ([string]$existing.key_id -eq $KeyId) { throw "$keysPath already lists '$KeyId'." }
                if (([string]$existing.n).Trim().ToLowerInvariant() -eq $entry.n) {
                    throw "That private key is already listed as '$($existing.key_id)' in $keysPath."
                }
            }
            Write-KeySet (@($entries) + @($entry))
            Write-Host "Added key $KeyId to $keysPath. Nothing has been signed and $publicPath is unchanged."
            Write-Host 'Finish the key-change release with the key installations already trust:'
            Write-Host '  .\Verify-Manifest.cmd --write'
            Write-Host '  .\Sign-Release.ps1 -KeyFile release-key.private.xml'
            Write-Host '  .\Sign-Release.ps1 -Verify -KeyFile release-key.private.xml'
            Write-Host "Added to $keysPath (paste under `"Release signing`" in README.md):"
            Write-Host ($entry | ConvertTo-Json -Compress)
            return
        }

        if ($CreateKey) {
            if (-not $KeyId) { $KeyId = 'strident-release-1' }
            Set-Content -LiteralPath $keyPath -Value $rsa.ToXmlString($true) -Encoding ASCII
            Write-Host "Created $keyPath. Move it off this folder, keep it private, and never commit it."
        } else {
            if (-not (Test-Path -LiteralPath $keyPath)) {
                throw "Private key $keyPath not found. Run .\Sign-Release.ps1 -CreateKey once, then keep that file private."
            }
            $rsa.FromXmlString((Get-Content -LiteralPath $keyPath -Raw))
        }

        $entries = @(Read-KeySet)
        if (-not $CreateKey) {
            $own = Get-PublicKeyEntry $rsa $KeyId
            $listed = @($entries | Where-Object {
                ([string]$_.n).Trim().ToLowerInvariant() -eq $own.n -and [int64]$_.e -eq $own.e
            })
            if ($entries.Count -gt 0) {
                if ($KeyId) {
                    if (-not ($listed | Where-Object { [string]$_.key_id -eq $KeyId })) {
                        throw "This private key is not listed as '$KeyId' in $keysPath."
                    }
                } elseif ($listed.Count -eq 1) {
                    $KeyId = [string]$listed[0].key_id
                } elseif ($listed.Count -eq 0) {
                    throw "This private key is not in $keysPath. Add it with -AddKey -KeyId <id> first."
                } else {
                    throw "This private key is listed under several ids in $keysPath; pass -KeyId."
                }
            } elseif (-not $KeyId) {
                $KeyId = 'strident-release-1'
            }
        }

        $publicJson = (Get-PublicKeyEntry $rsa $KeyId) | ConvertTo-Json -Compress
        # release_key.json is a shipped file, so its bytes are in SHA256SUMS.txt. Set-Content added a
        # trailing CRLF on every run (and Windows Git then stores it with LF), which changed the file
        # after the manifest was built and left a signed tree whose own checksum no longer matched.
        # Write the exact bytes, and only when the key on disk is not already this one.
        $existingJson = if (Test-Path -LiteralPath $publicPath) { Get-Content -LiteralPath $publicPath -Raw } else { $null }
        if ($CreateKey -and ($keyPath -eq (Join-Path $RepoRoot 'release-key.private.xml'))) {
            # The default key file is the one whose public half ships as release_key.json, so
            # creating it also publishes that file. A successor key (-KeyFile other than the
            # default) is only a private key until -AddKey publishes its public half.
            [IO.File]::WriteAllText($publicPath, $publicJson, (New-Object System.Text.ASCIIEncoding))
        } elseif ($CreateKey) {
            # Creating a successor key writes only its private file; release_key.json keeps
            # naming the current signer until -AddKey publishes the successor.
        } elseif ($null -eq $existingJson) {
            # The file is missing, so this key has no public record yet; write it and make the
            # manifest describe it before signing.
            [IO.File]::WriteAllText($publicPath, $publicJson, (New-Object System.Text.ASCIIEncoding))
            throw "$publicPath was missing, so it was written. Rebuild SHA256SUMS.txt with .\Verify-Manifest.cmd --write, then run this again."
        } elseif ($existingJson.Trim() -ne $publicJson) {
            # release_key.json names the key that currently signs releases. When that changes,
            # the file changes with it, and the manifest must be rebuilt before signing.
            [IO.File]::WriteAllText($publicPath, $publicJson, (New-Object System.Text.ASCIIEncoding))
            throw "$publicPath named a different key, so it was updated to $KeyId. Rebuild SHA256SUMS.txt with .\Verify-Manifest.cmd --write, then run this again."
        }

        if ($CreateKey) {
            # Signing here would produce a signature that can never verify: adding
            # release_key.json changes SHA256SUMS.txt, so it has to be rebuilt first.
            Write-Host "Wrote $publicPath. It is a shipped file, so SHA256SUMS.txt does not list it yet."
            Write-Host 'Nothing has been signed. Finish the first signed release with:'
            Write-Host '  git add release_key.json'
            Write-Host '  .\Verify-Manifest.cmd --write'
            Write-Host '  .\Sign-Release.ps1'
            Write-Host '  .\Sign-Release.ps1 -Verify'
        } else {
            $data = [IO.File]::ReadAllBytes($manifest)
            if ($Verify) {
                if (-not (Test-Path -LiteralPath $signaturePath)) { throw 'SHA256SUMS.sig is missing. Run .\Sign-Release.ps1 first.' }
                $existing = Get-Content -LiteralPath $signaturePath -Raw | ConvertFrom-Json
                if ($existing.key_id -ne $KeyId) { throw "SHA256SUMS.sig was signed by '$($existing.key_id)', not '$KeyId'." }
                $raw = [Convert]::FromBase64String($existing.signature)
                if (-not $rsa.VerifyData($data, 'SHA256', $raw)) {
                    throw 'The signature does not match SHA256SUMS.txt. Regenerate the manifest, then sign again.'
                }
                Write-Host "OK: SHA256SUMS.sig matches SHA256SUMS.txt for key $KeyId." -ForegroundColor Green
            } else {
                $raw = $rsa.SignData($data, 'SHA256')
                $signature = [ordered]@{
                    algorithm = 'rsa-sha256'
                    key_id    = $KeyId
                    signature = [Convert]::ToBase64String($raw)
                }
                Set-Content -LiteralPath $signaturePath -Value ($signature | ConvertTo-Json -Compress) -Encoding ASCII
                Write-Host "Signed SHA256SUMS.txt into SHA256SUMS.sig with key $KeyId."
            }
            Write-Host ''
            Write-Host 'Commit release_key.json, SHA256SUMS.txt and SHA256SUMS.sig together.'
        }

        Write-Host ''
        Write-Host 'Public key (release_key.json), pasted into README.md under "Release signing":'
        Write-Host $publicJson
    } finally {
        $rsa.Clear()
    }
} catch {
    Write-Host ('STOPPED: ' + $_.Exception.Message) -ForegroundColor Red
    exit 1
}
