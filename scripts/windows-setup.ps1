# Build the unpaired Windows setup executable with the Microsoft compiler.
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $root
$compiler = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
$out = Join-Path $root 'out\windows'
$null = New-Item -ItemType Directory -Path $out -Force
$exe = Join-Path $out 'BlastoSetup.exe'
$flags = @('/nologo', '/warnaserror+', '/platform:anycpu', '/r:System.Management.dll')
& $compiler @flags /target:winexe /r:System.Drawing.dll /r:System.Windows.Forms.dll `
    '/resource:branding/blasto-mark-solid-512.png,blasto.mark' "/out:$exe" windows\*.cs
if ($LASTEXITCODE) { throw 'Windows setup compilation failed' }
if (!(Test-Path -LiteralPath $exe -PathType Leaf)) { throw 'BlastoSetup.exe was not written' }
Write-Output $exe
