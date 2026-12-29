# Read only. Give the SHA-256 and virtual byte count recorded by scripts/export-vm.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string] $Path,
    [Parameter(Mandatory)][string] $Sha256,
    [Parameter(Mandatory)][UInt64] $VirtualBytes
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
if (-not ('Blasto.Vm.ExportDisk' -as [type])) {
    Add-Type -TypeDefinition (Get-Content -LiteralPath (Join-Path $PSScriptRoot 'ExportDisk.cs') -Raw)
}
[Blasto.Vm.ExportDisk]::Check($Path, $Sha256, $VirtualBytes)
Write-Output "Windows read the detached dynamic VHDX. SHA-256 verified. $VirtualBytes virtual bytes, 2 MiB blocks, 512-byte logical sectors."
