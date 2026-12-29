# Test the Linux export with the Windows virtual disk provider, without attaching it.
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
if (!$env:SAMPLE -or $env:SAMPLE.Length -gt 24576 -or $env:SHA -cnotmatch '\A[0-9a-f]{64}\z') {
    throw 'Missing or oversized synthetic export.'
}
$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$check = Join-Path $root 'scripts\check-vhdx.ps1'
$folder = Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString())
$null = New-Item -ItemType Directory -Path $folder
$path = Join-Path $folder 'blasto-core-amd64.vhdx'
function Expect-Refusal([string] $digest, [UInt64] $size, [string] $reason) {
    try {
        & $check -Path $path -Sha256 $digest -VirtualBytes $size
    } catch {
        if (!$_.Exception.ToString().Contains($reason)) { throw }
        return
    }
    throw "Windows accepted a mismatched $reason"
}
try {
    $compressed = [IO.MemoryStream]::new([Convert]::FromBase64String($env:SAMPLE), $false)
    $stream = [IO.Compression.GZipStream]::new($compressed, [IO.Compression.CompressionMode]::Decompress)
    try {
        $disk = [IO.File]::Open($path, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write)
        try {
            $buffer = [byte[]]::new(65536)
            while (($n = $stream.Read($buffer, 0, $buffer.Length)) -gt 0) {
                if ($disk.Length + $n -gt 16MB) { throw 'Oversized test file.' }
                $disk.Write($buffer, 0, $n)
            }
        } finally {
            $disk.Dispose()
        }
    } finally {
        $stream.Dispose()
        $compressed.Dispose()
    }
    $sha = (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash
    if ($sha -ne $env:SHA) { throw 'Damaged synthetic export.' }
    & $check -Path $path -Sha256 $env:SHA -VirtualBytes 16MB
    Expect-Refusal ('0' * 64) 16MB 'checksum mismatch'
    Expect-Refusal $env:SHA 17MB 'virtual size mismatch'
    if ((Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash -cne $sha) {
        throw 'The VHDX changed during inspection.'
    }
    Write-Output 'Windows checked the Linux export, refused the wrong digest and size, and left the file unchanged.'
} finally {
    if (Test-Path -LiteralPath $path) { Remove-Item -LiteralPath $path }
    Remove-Item -LiteralPath $folder
}
