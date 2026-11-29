#requires -Version 5.1
<#
.SYNOPSIS
    Signs SHA256SUMS.txt into SHA256SUMS.sig, or verifies the signature already there.

.DESCRIPTION
    One-time setup, run once on the release PC. The private key stays off this folder:

        .\Sign-Release.ps1 -CreateKey

    That writes release-key.private.xml, writes the public release_key.json next to
    SHA256SUMS.txt, and prints the block to paste into README.md under "Release signing".
    Then regenerate the manifest, because release_key.json is a shipped file:

        .\Verify-Manifest.cmd --write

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
    Create a new RSA private key. Refuses to overwrite an existing one.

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
        if ($CreateKey) {
            Write-Host 'release_key.json is a shipped file: run Verify-Manifest.cmd --write, then sign again.'
        }
        Write-Host 'Commit release_key.json, SHA256SUMS.txt and SHA256SUMS.sig together.'
    } finally {
        $rsa.Clear()
    }
} catch {
    Write-Host ('STOPPED: ' + $_.Exception.Message) -ForegroundColor Red
    exit 1
}
