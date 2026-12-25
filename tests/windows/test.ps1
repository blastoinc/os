# Exercise the production planner and Storage provider on a unique temporary VHDX.
# This test never queries, resizes, reformats or selects the runner's boot volume.
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$compiler = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
$folder = Join-Path ([IO.Path]::GetTempPath()) ("blasto-" + [Guid]::NewGuid().ToString('N'))
$null = New-Item -ItemType Directory -Path $folder
$exe = Join-Path $folder 'BlastoSetup.exe'
$test = Join-Path $folder 'VhdTests.exe'
$image = Join-Path $folder 'fixture.vhdx'
$script = Join-Path $folder 'create.txt'
$flags = @('/nologo', '/warnaserror+', '/platform:anycpu', '/r:System.Management.dll')
& $compiler @flags /target:winexe /r:System.Drawing.dll /r:System.Windows.Forms.dll '/resource:branding/blasto-mark-solid-512.png,blasto.mark' "/out:$exe" windows\*.cs
if ($LASTEXITCODE) { throw 'Windows setup compilation failed' }
& $compiler @flags "/out:$test" windows\Reservation.cs windows\WindowsStorage.cs tests\windows\VirtualDisk.cs
if ($LASTEXITCODE) { throw 'VHD test compilation failed' }

function Test-BlastoPair {
    # Compile a dummy pairing under the Microsoft toolchain. Never launch the wizard.
    $reader = Join-Path $folder 'VerifyPair.exe'
    $iso = Join-Path $folder 'blasto-core-amd64.iso'
    $record = Join-Path $folder 'record.txt'
    try {
        & $compiler @flags "/out:$reader" windows\Media.cs windows\Reservation.cs tests\windows\VerifyPair.cs
        if ($LASTEXITCODE) { throw 'Resource verifier compilation failed' }
        [IO.File]::WriteAllText($iso, 'fixture', [Text.Encoding]::ASCII)
        $digest = (Get-FileHash -Algorithm SHA256 -LiteralPath $iso).Hash.ToLowerInvariant()
        $line = "blasto-dual-v1 amd64 core $digest"
        [IO.File]::WriteAllText($record, $line + [char]10, [Text.Encoding]::ASCII)
        & $compiler @flags /target:winexe /r:System.Drawing.dll /r:System.Windows.Forms.dll '/resource:branding/blasto-mark-solid-512.png,blasto.mark' "/resource:$record,blasto.media" "/out:$exe" windows\*.cs
        if ($LASTEXITCODE) { throw 'Paired wizard compilation failed' }
        $verified = & $reader $exe
        if ($LASTEXITCODE -or $verified -ne $line) { throw 'Wrong embedded pairing' }
        [IO.File]::WriteAllText($iso, 'different', [Text.Encoding]::ASCII)
        $process = Start-Process -FilePath $reader -ArgumentList ('"' + $exe + '"') -Wait -PassThru -NoNewWindow
        if ($process.ExitCode -ne 1) { throw 'Changed media accepted' }
        Write-Output 'Checked an intact pair and refused a changed image without opening Windows storage.'
    }
    finally {
        foreach ($item in @($exe, $reader, $iso, $record)) {
            if (Test-Path -LiteralPath $item) { Remove-Item -LiteralPath $item }
        }
    }
}

Test-BlastoPair

function Get-TestDisk {
    $file = Get-DiskImage -ImagePath $image
    $disk = @($file | Get-Disk)
    if (!$file.Attached -or $disk.Count -ne 1 -or $disk[0].BusType -ne 'File Backed Virtual' -or
        $disk[0].IsBoot -ne $false -or $disk[0].IsSystem -ne $false -or $disk[0].Size -ne 96GB) {
        throw 'Expected a single, newly created, non-system virtual test disk'
    }
    return $disk[0]
}

try {
    if ($image -notmatch '^[a-zA-Z]:\\[A-Za-z0-9. _\\-]+$') { throw 'Unexpected temp path' }
    # Use diskpart only to create and attach this file. Never select a numbered disk.
    @("create vdisk file=""$image"" maximum=98304 type=expandable", 'attach vdisk') |
        Set-Content -LiteralPath $script -Encoding ASCII
    & "$env:WINDIR\System32\diskpart.exe" /s $script
    if ($LASTEXITCODE) { throw 'Could not create temporary VHDX' }
    $raw = Get-TestDisk
    if ($raw.PartitionStyle -ne 'RAW') { throw 'Expected a fresh virtual disk' }
    Initialize-Disk -InputObject $raw -PartitionStyle GPT
    $disk = Get-TestDisk
    if ($disk.PartitionStyle -ne 'GPT' -or !$disk.Guid) { throw 'Missing GPT identity' }
    $msr = '{e3c9e316-0b5c-4db8-817d-f92df00215ae}'
    $initial = @(Get-CimInstance -Namespace root\Microsoft\Windows\Storage -ClassName MSFT_Partition -Filter "DiskNumber=$($disk.Number)")
    Write-Output "New GPT has $($disk.NumberOfPartitions) entries and $($initial.Count) Storage partitions"
    if ($disk.NumberOfPartitions -eq 0 -and $initial.Count -eq 0) {
        $null = New-Partition -InputObject $disk -Offset 320MB -Size 16MB -GptType $msr
    }
    $null = New-Partition -InputObject $disk -Offset 48MB -Size 256MB -GptType '{c12a7328-f81f-11d2-ba4b-00a0c93ec93b}'
    $null = New-Partition -InputObject $disk -Offset 1GB -Size 48GB -GptType '{ebd0a0a2-b9e5-4433-87c0-68b6b72699c7}'
    $null = New-Partition -InputObject $disk -Offset 49GB -Size 1GB -GptType '{de94bba4-06d1-4d40-a16a-bfd50179d6ac}'
    $current = Get-TestDisk
    if ($current.Guid -ne $disk.Guid) { throw 'Virtual disk identity changed' }
    Write-Output "Fixture with $($current.NumberOfPartitions) GPT entries"
    Get-CimInstance -Namespace root\Microsoft\Windows\Storage -ClassName MSFT_Partition -Filter "DiskNumber=$($current.Number)" |
        Sort-Object Offset | Format-Table GptType, Offset, Size, IsSystem, IsBoot, IsOffline, IsShadowCopy
    if ($current.NumberOfPartitions -ne 4) { throw 'Invalid test layout' }
    & $test $current.Guid
    if ($LASTEXITCODE) { throw 'Windows Storage reservation test failed' }
    $after = Get-TestDisk
    if ($after.Guid -ne $disk.Guid -or $after.NumberOfPartitions -ne 6) { throw 'Unexpected final layout' }
}
finally {
    if (Test-Path -LiteralPath $image) {
        if ((Get-DiskImage -ImagePath $image).Attached) { Dismount-DiskImage -ImagePath $image | Out-Null }
        Remove-Item -LiteralPath $image
    }
}
