# Exercise Authenticode verification with a throwaway certificate.
# This never uses Azure credentials and never signs the distributed CI executable.
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Set-Location -LiteralPath $root

$unsigned = Join-Path $root 'out\windows\BlastoSetup.exe'
if (!(Test-Path -LiteralPath $unsigned -PathType Leaf)) {
    $unsigned = & .\scripts\windows-setup.ps1 | Select-Object -Last 1
}
$before = Get-AuthenticodeSignature -LiteralPath $unsigned
if ($before.Status -ne 'NotSigned') {
    throw "The distributed CI executable must stay unsigned. Status: $($before.Status)"
}

$folder = Join-Path ([IO.Path]::GetTempPath()) ("blasto-auth-" + [Guid]::NewGuid().ToString('N'))
$null = New-Item -ItemType Directory -Path $folder
$publisher = 'Blasto Fixture Publisher'
$cert = $null
$stores = @()

function Add-Trust([string] $storeName, $certificate) {
    $store = New-Object System.Security.Cryptography.X509Certificates.X509Store($storeName, 'LocalMachine')
    $store.Open('ReadWrite')
    $store.Add($certificate)
    $script:stores += $store
}

function Assert-Rejected([string] $path, [string] $reason) {
    $failed = $false
    try {
        & .\packaging\signing\verify-windows.ps1 -Path $path
    } catch {
        $failed = $true
    }
    if (!$failed) { throw "The verifier accepted $reason." }
}

try {
    $cert = New-SelfSignedCertificate -Type CodeSigningCert -Subject "CN=$publisher" `
        -CertStoreLocation 'Cert:\CurrentUser\My' -HashAlgorithm SHA256 -KeyExportPolicy Exportable `
        -NotAfter (Get-Date).AddDays(1)
    Add-Trust 'Root' $cert
    Add-Trust 'TrustedPublisher' $cert

    $timestamped = Join-Path $folder 'timestamped.exe'
    $plain = Join-Path $folder 'untimestamped.exe'
    Copy-Item -LiteralPath $unsigned -Destination $timestamped
    Copy-Item -LiteralPath $unsigned -Destination $plain

    $plainResult = Set-AuthenticodeSignature -LiteralPath $plain -Certificate $cert -HashAlgorithm SHA256
    if ($plainResult.Status -ne 'Valid') {
        throw "Throwaway signing without a timestamp failed. Status: $($plainResult.Status)"
    }
    $stampedResult = Set-AuthenticodeSignature -LiteralPath $timestamped -Certificate $cert -HashAlgorithm SHA256
    if ($stampedResult.Status -ne 'Valid') {
        throw "Throwaway signing before the timestamp failed. Status: $($stampedResult.Status). $($stampedResult.StatusMessage)"
    }
    $signtool = Get-ChildItem -Path (Join-Path ${env:ProgramFiles(x86)} 'Windows Kits\10\bin') `
        -Filter signtool.exe -Recurse -ErrorAction SilentlyContinue |
        Where-Object { $_.Directory.Name -eq 'x64' } |
        Sort-Object FullName -Descending |
        Select-Object -First 1
    if (!$signtool) { throw 'signtool.exe was not found on this Windows runner.' }
    & $signtool.FullName timestamp /tr 'http://timestamp.acs.microsoft.com' /td SHA256 $timestamped
    if ($LASTEXITCODE) { throw "RFC3161 timestamp failed with exit $LASTEXITCODE." }
    $stamped = Get-AuthenticodeSignature -LiteralPath $timestamped
    if ($stamped.Status -ne 'Valid' -or !$stamped.TimeStamperCertificate) {
        throw "Throwaway timestamp failed. Status: $($stamped.Status)"
    }

    $env:AZURE_SIGNER_NAME = ''
    & .\packaging\signing\verify-windows.ps1 -Path $timestamped
    $env:AZURE_SIGNER_NAME = $publisher
    & .\packaging\signing\verify-windows.ps1 -Path $timestamped
    $env:AZURE_SIGNER_NAME = 'Unexpected Publisher'
    Assert-Rejected $timestamped 'a signed file from an unexpected publisher'
    $env:AZURE_SIGNER_NAME = ''
    Assert-Rejected $plain 'a signed file with no timestamp'
    Assert-Rejected $unsigned 'an unsigned executable'

    $after = Get-AuthenticodeSignature -LiteralPath $unsigned
    if ($after.Status -ne 'NotSigned') {
        throw "The distributed CI executable was signed. Status: $($after.Status)"
    }
} finally {
    Remove-Item Env:AZURE_SIGNER_NAME -ErrorAction SilentlyContinue
    foreach ($store in $stores) {
        if ($cert) { $store.Remove($cert) }
        $store.Close()
    }
    if ($cert) {
        Remove-Item -LiteralPath "Cert:\CurrentUser\My\$($cert.Thumbprint)" -ErrorAction SilentlyContinue
    }
    Remove-Item -LiteralPath $folder -Recurse -Force -ErrorAction SilentlyContinue
}
