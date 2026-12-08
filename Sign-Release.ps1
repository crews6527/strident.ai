#requires -Version 5.1
<#
.SYNOPSIS
    Signs SHA256SUMS.txt into SHA256SUMS.sig, or verifies the signature already there.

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

    The update checks the signature with the key installed by the previous release, falling
    back to release_key.json in the package before the first signed installation, and refuses
    a package that is unsigned while a key is expected.

.PARAMETER KeyFile
    Private key file, release-key.private.xml by default, resolved next to this script.

.PARAMETER CreateKey
    Create a new RSA private key and the matching public release_key.json. Refuses to
    overwrite an existing one. Signs nothing: run Verify-Manifest.cmd --write so the
    manifest lists release_key.json, then run this script without -CreateKey to sign it.

.PARAMETER Bits
    Key size for -CreateKey, 3072 by default. Less than 2048 is refused.

.PARAMETER KeyId
    Identifier recorded in release_key.json and SHA256SUMS.sig; they must match.

.PARAMETER Verify
    Check SHA256SUMS.sig against the key instead of signing.

.EXAMPLE
    .\Sign-Release.ps1 -CreateKey
.EXAMPLE
    .\Sign-Release.ps1
.EXAMPLE
    .\Sign-Release.ps1 -Verify
#>
[CmdletBinding()]
param(
    [string]$KeyFile = 'release-key.private.xml',
    [switch]$CreateKey,
    [int]$Bits = 3072,
    [string]$KeyId = 'strident-release-1',
    [switch]$Verify
)

$RepoRoot = $PSScriptRoot
$manifest = Join-Path $RepoRoot 'SHA256SUMS.txt'
$signaturePath = Join-Path $RepoRoot 'SHA256SUMS.sig'
$publicPath = Join-Path $RepoRoot 'release_key.json'
$keyPath = if ([IO.Path]::IsPathRooted($KeyFile)) { $KeyFile } else { Join-Path $RepoRoot $KeyFile }

try {
    if (-not (Test-Path -LiteralPath $manifest)) { throw 'SHA256SUMS.txt was not found next to this script. Run Verify-Manifest.cmd --write first.' }
    if ($Bits -lt 2048) { throw "Use at least 2048 bits, not $Bits." }
    if ($CreateKey -and $Verify) { throw 'Use -CreateKey or -Verify, not both.' }
    if ($CreateKey -and (Test-Path -LiteralPath $keyPath)) {
        throw "Refusing to overwrite the existing private key $keyPath. Move it away first if you really mean to replace it."
    }

    $rsa = New-Object System.Security.Cryptography.RSACryptoServiceProvider $Bits
    try {
        if ($CreateKey) {
            Set-Content -LiteralPath $keyPath -Value $rsa.ToXmlString($true) -Encoding ASCII
            Write-Host "Created $keyPath. Move it off this folder, keep it private, and never commit it."
        } else {
            if (-not (Test-Path -LiteralPath $keyPath)) {
                throw "Private key $keyPath not found. Run .\Sign-Release.ps1 -CreateKey once, then keep that file private."
            }
            $rsa.FromXmlString((Get-Content -LiteralPath $keyPath -Raw))
        }

        $parameters = $rsa.ExportParameters($false)
        $hex = { param([byte[]]$bytes) (($bytes | ForEach-Object { $_.ToString('x2') }) -join '') }
        $publicKey = [ordered]@{
            algorithm = 'rsa-sha256'
            key_id    = $KeyId
            n         = (& $hex $parameters.Modulus)
            e         = [Convert]::ToInt64((& $hex $parameters.Exponent), 16)
        }
        $publicJson = ($publicKey | ConvertTo-Json -Compress)
        # release_key.json is a shipped file, so its bytes are in SHA256SUMS.txt. Set-Content added a
        # trailing CRLF on every run (and Windows Git then stores it with LF), which changed the file
        # after the manifest was built and left a signed tree whose own checksum no longer matched.
        # Write the exact bytes, and only when the key on disk is not already this one.
        $existingJson = if (Test-Path -LiteralPath $publicPath) { Get-Content -LiteralPath $publicPath -Raw } else { $null }
        if ($CreateKey -and ($keyPath -ne (Join-Path $RepoRoot 'release-key.private.xml'))) {
            # Creating a successor key writes only its private file; release_key.json keeps
            # naming the key that currently signs releases.
        } elseif ($CreateKey -or $null -eq $existingJson) {
            [IO.File]::WriteAllText($publicPath, $publicJson, (New-Object System.Text.ASCIIEncoding))
        } elseif ($existingJson.Trim() -ne $publicJson) {
            [IO.File]::WriteAllText($publicPath, $publicJson, (New-Object System.Text.ASCIIEncoding))
            throw "$publicPath did not match this key, so it was rewritten. Rebuild SHA256SUMS.txt with .\Verify-Manifest.cmd --write, then run this again."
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
