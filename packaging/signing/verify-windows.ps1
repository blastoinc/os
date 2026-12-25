# Require a trusted, timestamped Authenticode signature on each file.
# If AZURE_SIGNER_NAME is set, the publisher must match it exactly.
# If AZURE_SIGNER_NAME is unset, the publisher must be non-empty.
param(
    [Parameter(Mandatory = $true)]
    [string[]] $Path
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

if (!$Path -or $Path.Count -eq 0) {
    throw 'Name at least one Windows file to verify.'
}

foreach ($file in $Path) {
    if (!(Test-Path -LiteralPath $file -PathType Leaf)) {
        throw "Expected an ordinary file at $file."
    }
    $signature = Get-AuthenticodeSignature -LiteralPath $file
    if ($signature.Status -ne 'Valid') {
        throw "$file needs a valid Authenticode signature. Status: $($signature.Status)"
    }
    if (!$signature.TimeStamperCertificate) {
        throw "$file has no timestamp."
    }
    if (!$signature.SignerCertificate) {
        throw "$file has no signer certificate."
    }
    $name = $signature.SignerCertificate.GetNameInfo(
        [System.Security.Cryptography.X509Certificates.X509NameType]::SimpleName, $false)
    if ([string]::IsNullOrWhiteSpace($name)) {
        throw "$file has an empty publisher."
    }
    if (![string]::IsNullOrWhiteSpace($env:AZURE_SIGNER_NAME) -and $name -cne $env:AZURE_SIGNER_NAME) {
        throw "$file was signed by an unexpected publisher."
    }
    Write-Output "Verified $file"
}
