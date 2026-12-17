#requires -Version 5.1
<#
.SYNOPSIS
    Creates the release key once, or signs SHA256SUMS.txt into SHA256SUMS.sig, or verifies it.

.DESCRIPTION
    One-time setup, run once on the release PC. The private key stays off this folder:

        .\Sign-Release.ps1 -CreateKey

    That writes release-key.private.xml and the public release_key.json next to SHA256SUMS.txt,
    and prints the block to paste into README.md under "Release signing". It writes no
    signature: release_key.json is not in the manifest yet, so a signature taken now could
    never verify. Add the key to the manifest, then sign:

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
    Create a new RSA private key and release_key.json, and stop there. Refuses to overwrite an
    existing key. It does not sign: the manifest does not cover release_key.json until
    Verify-Manifest.cmd --write has rebuilt it with the key tracked, so a signature made now
    would never verify.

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

function Get-PublicKeyJson {
    param($Rsa, [string]$KeyId)
    <# release_key.json text for this key: what SHA256SUMS.sig is checked against. #>
    $parameters = $Rsa.ExportParameters($false)
    $hex = { param([byte[]]$bytes) (($bytes | ForEach-Object { $_.ToString('x2') }) -join '') }
    $publicKey = [ordered]@{
        algorithm = 'rsa-sha256'
        key_id    = $KeyId
        n         = (& $hex $parameters.Modulus)
        e         = [Convert]::ToInt64((& $hex $parameters.Exponent), 16)
    }
    return ($publicKey | ConvertTo-Json -Compress)
}

try {
    if ($Bits -lt 2048) { throw "Use at least 2048 bits, not $Bits." }
    if ($CreateKey -and $Verify) { throw 'Use -CreateKey or -Verify, not both.' }
    if ($CreateKey -and (Test-Path -LiteralPath $keyPath)) {
        throw "Refusing to overwrite the existing private key $keyPath. Move it away first if you really mean to replace it."
    }
    if (-not $CreateKey -and -not (Test-Path -LiteralPath $manifest)) {
        throw 'SHA256SUMS.txt was not found next to this script. Run Verify-Manifest.cmd --write first.'
    }

    $rsa = New-Object System.Security.Cryptography.RSACryptoServiceProvider $Bits
    try {
        if ($CreateKey) {
            Set-Content -LiteralPath $keyPath -Value $rsa.ToXmlString($true) -Encoding ASCII
            $publicJson = Get-PublicKeyJson $rsa $KeyId
            Set-Content -LiteralPath $publicPath -Value $publicJson -Encoding ASCII

            Write-Host "Created $keyPath. Move it off this folder, keep it private, and never commit it."
            Write-Host ''
            Write-Host 'Public key (release_key.json), pasted into README.md under "Release signing":'
            Write-Host $publicJson
            Write-Host ''
            Write-Host 'No signature was written. SHA256SUMS.txt does not include release_key.json yet, so a'
            Write-Host 'signature made now could never verify. Sign once the manifest covers the key:'
            Write-Host ''
            Write-Host '  git add release_key.json        (a new shipped file: --write refuses it untracked)'
            Write-Host '  .\Verify-Manifest.cmd --write   (rebuild the manifest with the key in it)'
            Write-Host '  .\Sign-Release.ps1              (sign the rebuilt manifest)'
            Write-Host '  .\Sign-Release.ps1 -Verify'
            Write-Host ''
            Write-Host 'Then commit release_key.json, SHA256SUMS.txt and SHA256SUMS.sig together.'
            $global:LASTEXITCODE = 0
            return
        }

        if (-not (Test-Path -LiteralPath $keyPath)) {
            throw "Private key $keyPath not found. Run .\Sign-Release.ps1 -CreateKey once, then keep that file private."
        }
        $rsa.FromXmlString((Get-Content -LiteralPath $keyPath -Raw))

        # A key the manifest does not list cannot be covered by any signature, so signing or verifying
        # before Verify-Manifest.cmd --write would report a result that can never hold.
        if ([IO.File]::ReadAllText($manifest) -notmatch '(?m)^[0-9a-f]{64}  release_key\.json$') {
            throw 'SHA256SUMS.txt does not list release_key.json, so no signature over it could ever verify. Run git add release_key.json, then .\Verify-Manifest.cmd --write, then run this script again.'
        }

        $publicJson = Get-PublicKeyJson $rsa $KeyId
        Set-Content -LiteralPath $publicPath -Value $publicJson -Encoding ASCII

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
        Write-Host 'Public key (release_key.json), pasted into README.md under "Release signing":'
        Write-Host $publicJson
        Write-Host ''
        Write-Host 'Commit release_key.json, SHA256SUMS.txt and SHA256SUMS.sig together.'
    } finally {
        $rsa.Clear()
    }
} catch {
    Write-Host ('STOPPED: ' + $_.Exception.Message) -ForegroundColor Red
    exit 1
}
