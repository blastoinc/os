# Exercise the production planner and Storage provider on a unique temporary VHDX.
# This test never queries, resizes, reformats or selects the runner's boot volume.
param([ValidateSet('amd64', 'arm64')][string] $ExpectedCpu = 'amd64', [switch] $ReadInGuest)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
if ($ReadInGuest -and ($ExpectedCpu -cne 'amd64' -or $env:BLASTO_WINDOWS_CHECK -cne 'core-reservation' -or
        $env:GITHUB_JOB -cne 'probe' -or !(Test-Path Function:\Test-DetachedReservation))) {
    throw 'Select the isolated guest check.'
}
if ($ReadInGuest) { [Console]::Error.WriteLine('BLASTO_RESERVATION setup compiler') }
$compiler = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
$folder = Join-Path ([IO.Path]::GetTempPath()) ("blasto-" + [Guid]::NewGuid().ToString('N'))
$null = New-Item -ItemType Directory -Path $folder
$exe = Join-Path $folder 'BlastoSetup.exe'
$test = Join-Path $folder 'VhdTests.exe'
$script = Join-Path $folder 'create.txt'
$flags = @('/nologo', '/warnaserror+', '/platform:anycpu', '/r:System.Management.dll')
& $compiler @flags /target:winexe /r:System.Drawing.dll /r:System.Windows.Forms.dll '/resource:branding/blasto-mark-solid-512.png,blasto.mark' "/out:$exe" windows\*.cs
if ($LASTEXITCODE) { throw 'Windows setup compilation failed' }
& $compiler @flags "/out:$test" windows\Reservation.cs windows\WindowsStorage.cs tests\windows\VirtualDisk.cs
if ($LASTEXITCODE) { throw 'VHD test compilation failed' }

# Match the same native machine code used by setup before creating any test disk.
$cpu = & $test architecture
if ($LASTEXITCODE -or $cpu -cne $ExpectedCpu) { throw 'Unexpected Windows CPU.' }
if ($cpu -ceq 'arm64') {
    $os = Get-CimInstance -ClassName Win32_OperatingSystem -Property ProductType,BuildNumber
    if ($os.ProductType -ne 1 -or [int]$os.BuildNumber -lt 22000) { throw 'Expected a Windows 11 client.' }
    Write-Output "Windows 11 ARM64 build $($os.BuildNumber) verified."
}
Write-Output "Native 64-bit Windows test process matched $cpu media."

# Check the computer class without opening the runner's boot volume or logging host strings.
$guest = & $test guest
if ($LASTEXITCODE -or $guest -cnotin @('recognized', 'unrecognized')) { throw 'Unexpected guest check result.' }
Write-Output "Windows VM host check returned $guest on $cpu. No host identifiers recorded."

function Test-BlastoPair {
    # Compile a dummy pairing under the Microsoft toolchain. Never launch the wizard.
    $reader = Join-Path $folder 'VerifyPair.exe'
    $iso = Join-Path $folder "blasto-core-$cpu.iso"
    $record = Join-Path $folder 'record.txt'
    try {
        & $compiler @flags "/out:$reader" windows\Media.cs windows\Reservation.cs tests\windows\VerifyPair.cs
        if ($LASTEXITCODE) { throw 'Resource verifier compilation failed' }
        [IO.File]::WriteAllText($iso, 'fixture', [Text.Encoding]::ASCII)
        $digest = (Get-FileHash -Algorithm SHA256 -LiteralPath $iso).Hash.ToLowerInvariant()
        $line = "blasto-dual-v1 $cpu core $digest"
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

if ($ReadInGuest) { [Console]::Error.WriteLine('BLASTO_RESERVATION setup pair') }
Test-BlastoPair

# Confirm the end-of-disk limit on sector-aligned synthetic layouts. These
# examples use the same in-memory provider as the Windows BlastoSpec checks.
function Test-ReservationBoundary {
    $probe = Join-Path $folder 'BoundaryTests.exe'
    try {
        & $compiler @flags "/out:$probe" windows\Media.cs windows\Reservation.cs windows\WindowsStorage.cs tests\windows\Probe.cs
        if ($LASTEXITCODE) { throw 'Planner test compilation failed' }
        foreach ($case in 60..63) {
            $observed = @(& $probe $cpu $case $folder)
            if ($LASTEXITCODE) { throw "Planner test $case failed" }
            if ($case -eq 61) {
                if ($observed.Count -ne 3 -or $observed[2] -cne '2') {
                    throw 'The exact fit must create both partitions.'
                }
            }
            elseif ($observed.Count -ne 1 -or $observed[0] -cne '0') {
                throw "One sector short in test $case. Expected no partition requests."
            }
        }
        Write-Output "Windows planner passed four disk boundary checks on $cpu."
    }
    finally {
        if (Test-Path -LiteralPath $probe) { Remove-Item -LiteralPath $probe }
    }
}
if ($ReadInGuest) { [Console]::Error.WriteLine('BLASTO_RESERVATION setup boundary') }
Test-ReservationBoundary

function Get-TestDisk {
    $file = Get-DiskImage -ImagePath $image
    $disk = @($file | Get-Disk)
    if (!$file.Attached -or $disk.Count -ne 1 -or $disk[0].BusType -ne 'File Backed Virtual' -or
        $disk[0].IsBoot -ne $false -or $disk[0].IsSystem -ne $false -or $disk[0].Size -ne 96GB) {
        throw 'Expected a single, newly created, non-system virtual test disk'
    }
    return $disk[0]
}

function Get-TestData([uint64]$ExpectedSize, [uint64]$ExpectedStart) {
    $currentDisk = Get-TestDisk
    if ($currentDisk.Guid -ne $disk.Guid -or $currentDisk.PartitionStyle -ne 'GPT') {
        throw 'Virtual test disk changed'
    }
    $parts = @($currentDisk | Get-Partition | Where-Object { $_.GptType -eq $dataType })
    if ($parts.Count -ne 1 -or !$parts[0].Guid -or $parts[0].Offset -ne $ExpectedStart -or
        $parts[0].Size -ne $ExpectedSize -or $parts[0].DiskNumber -ne $currentDisk.Number -or
        $parts[0].IsBoot -ne $false -or $parts[0].IsSystem -ne $false -or
        $parts[0].DriveLetter -notmatch '^[D-Z]$') { throw 'Unexpected data partition' }
    return $parts[0]
}

function Test-Reservation([ValidateSet('aligned','shared')][string]$Placement) {
    # Shift NTFS and recovery together to leave the final NTFS sector in
    # the same payload block as the start of the boot reservation.
    $start = if ($Placement -eq 'shared') { 1GB + 1MB } else { 1GB }
    $image = Join-Path $folder "fixture-$Placement.vhdx"
    if ($ReadInGuest) { [Console]::Error.WriteLine("BLASTO_RESERVATION $Placement create") }
    Write-Output "Checking $Placement VHDX layout."
    try {
        if ($image -notmatch '^[a-zA-Z]:\\[A-Za-z0-9. _\\-]+$') { throw 'Unexpected temp path' }
        # Use diskpart only to create and attach this file. Never select a numbered disk.
        @("create vdisk file=""$image"" maximum=98304 type=expandable", 'attach vdisk') |
            Set-Content -LiteralPath $script -Encoding ASCII
        & "$env:WINDIR\System32\diskpart.exe" /s $script
        if ($LASTEXITCODE) { throw 'Could not create temporary VHDX' }
        $raw = Get-TestDisk
        if ($raw.PartitionStyle -ne 'RAW') { throw 'Expected a fresh virtual disk' }
        if ($ReadInGuest) { [Console]::Error.WriteLine("BLASTO_RESERVATION $Placement partitions") }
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
        $dataType = '{ebd0a0a2-b9e5-4433-87c0-68b6b72699c7}'
        $created = New-Partition -InputObject $disk -Offset $start -Size 91GB -GptType $dataType -AssignDriveLetter
        $null = New-Partition -InputObject $disk -Offset ($start + 91GB) -Size 1GB -GptType '{de94bba4-06d1-4d40-a16a-bfd50179d6ac}'
        $current = Get-TestDisk
        if ($current.Guid -ne $disk.Guid) { throw 'Virtual disk identity changed' }
        Write-Output "Fixture with $($current.NumberOfPartitions) GPT entries"
        Get-CimInstance -Namespace root\Microsoft\Windows\Storage -ClassName MSFT_Partition -Filter "DiskNumber=$($current.Number)" |
            Sort-Object Offset | Format-Table GptType, Offset, Size, IsSystem, IsBoot, IsOffline, IsShadowCopy
        if ($current.NumberOfPartitions -ne 4) { throw 'Invalid test layout' }
        # Only the data partition just created in this disposable file can be
        # formatted or resized. No drive letter or disk number selects the target.
        $data = Get-TestData 91GB $start
        if ($data.Guid -ne $created.Guid) { throw 'New partition identity changed' }
        if ($ReadInGuest) { [Console]::Error.WriteLine("BLASTO_RESERVATION $Placement volume") }
        $volume = Format-Volume -Partition $data -FileSystem NTFS -NewFileSystemLabel 'BlastoFixture' -Confirm:$false
        if ($volume.FileSystem -ne 'NTFS' -or $volume.DriveLetter -ne $data.DriveLetter) {
            throw 'Expected a new NTFS test volume'
        }
        $marker = [Guid]::NewGuid().ToString('N')
        $path = Join-Path ($data.DriveLetter.ToString() + ':\') ("blasto-" + $marker + '.txt')
        $null = New-Item -Path $path -ItemType File -Value $marker
        & $test $current.Guid before $cpu $Placement
        if ($LASTEXITCODE) { throw 'Full disk refusal test failed' }

        # Model the owner's separate Shrink Volume action in Windows. Never ship
        # a resize operation in the Blasto wizard.
        if ($ReadInGuest) { [Console]::Error.WriteLine("BLASTO_RESERVATION $Placement shrink") }
        $full = Get-TestData 91GB $start
        if ($full.Guid -ne $created.Guid -or ($full | Get-PartitionSupportedSize).SizeMin -gt 57GB) {
            throw 'The new NTFS test partition cannot be shrunk'
        }
        Resize-Partition -InputObject $full -Size 57GB -Confirm:$false
        $smaller = Get-TestData 57GB $start
        if ($smaller.Guid -ne $created.Guid) { throw 'Identity changed on shrink' }
        if ($ReadInGuest) { [Console]::Error.WriteLine("BLASTO_RESERVATION $Placement reserve") }
        & $test $current.Guid reserve $cpu $Placement
        if ($LASTEXITCODE) { throw 'Windows Storage reservation test failed' }
        if ($ReadInGuest) { [Console]::Error.WriteLine("BLASTO_RESERVATION $Placement preserve") }
        $final = Get-TestData 57GB $start
        if ($final.Guid -ne $created.Guid -or $final.DriveLetter -ne $data.DriveLetter -or
            ($final | Get-Volume).HealthStatus -ne 'Healthy' -or [IO.File]::ReadAllText($path) -cne $marker) {
            throw 'NTFS marker or previously allocated volume changed'
        }
        Write-Output 'Shrank only the test NTFS volume by 34 GiB. Marker and volume verified after reservation.'
        $after = Get-TestDisk
        if ($after.Guid -ne $disk.Guid -or $after.NumberOfPartitions -ne 6) { throw 'Unexpected final layout' }
        if ($ReadInGuest) { [Console]::Error.WriteLine("BLASTO_RESERVATION $Placement detach") }
        Dismount-DiskImage -ImagePath $image | Out-Null
        & python tests/windows/InspectVhdx.py $folder $cpu $Placement
        if ($LASTEXITCODE) { throw 'The Linux layout reader rejected the Windows handoff' }
        if ($ReadInGuest) {
            [Console]::Error.WriteLine("BLASTO_RESERVATION $Placement metadata")
            $proof = @(& python -IB tests/windows/InspectVhdx.py $folder $cpu $Placement --guest-reference)
            if ($LASTEXITCODE -or $proof.Count -ne 1 -or $proof[0] -cnotmatch '\A[0-9a-f]{64}\z') {
                throw 'The detached test metadata could not be read.'
            }
            Test-DetachedReservation $image $Placement $proof[0]
        }
    }
    finally {
        if (Test-Path -LiteralPath $image) {
            if ((Get-DiskImage -ImagePath $image).Attached) { Dismount-DiskImage -ImagePath $image | Out-Null }
            Remove-Item -LiteralPath $image
        }
    }
}

Test-Reservation aligned
Test-Reservation shared
