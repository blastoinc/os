# Only the installed guest sees a copy. The NTFS fixture stays detached throughout the read.
function Confirm-ReadGuest($Trial, [string] $State, [string] $Second, [string] $Media) {
    $vm = Get-VM -Id $Trial.Id
    $drives = @(Get-VMHardDiskDrive -VM $vm | Sort-Object ControllerLocation)
    $dvds = @(Get-VMDvdDrive -VM $vm)
    $paths = @($Trial.System)
    if ($Second) { $paths += $Second }
    if ($vm.Id -ne $Trial.Id -or $vm.Name -cne $Trial.Name -or $vm.State -ne $State -or
        $vm.Generation -ne 2 -or $vm.AutomaticCheckpointsEnabled -or (Get-VMNetworkAdapter -VM $vm) -or
        (Get-VMFirmware -VM $vm).SecureBoot -ne 'Off' -or $drives.Count -ne $paths.Count -or
        ($Media -and ($Second -or $dvds.Count -ne 1 -or $dvds[0].Path -ne $Media)) -or
        (!$Media -and $dvds.Count)) { throw 'Unexpected reservation VM.' }
    for ($i = 0; $i -lt $paths.Count; $i++) {
        if ($drives[$i].ControllerType -ne 'SCSI' -or $drives[$i].ControllerNumber -ne 0 -or
            $drives[$i].ControllerLocation -ne $i -or $drives[$i].Path -ne $paths[$i]) {
            throw 'Unexpected reservation disk.'
        }
    }
    return $vm
}

function Confirm-ReadFile([string] $Path, [uint64] $Size) {
    $file = Get-Item -LiteralPath $Path
    if ($file.FullName -ne $Path -or $file.PSIsContainer -or
        $file.Attributes.HasFlag([IO.FileAttributes]::ReparsePoint) -or
        $file.Directory.Attributes.HasFlag([IO.FileAttributes]::ReparsePoint)) {
        throw 'Expect an ordinary test file.'
    }
    $disk = Get-VHD -Path $Path
    if ($disk.Path -ne $Path -or $disk.Size -ne $Size -or $disk.VhdFormat -ne 'VHDX' -or
        $disk.LogicalSectorSize -ne 512 -or $disk.Attached -or $disk.ParentPath -or
        $disk.VhdType -ne 'Dynamic') { throw 'Unexpected detached test disk.' }
}

function Invoke-ReadBoot($Trial, [string] $Step, [string] $Reference, [string] $Second, [string] $Media,
                         [string] $CopyHash) {
    $reading = $Step -cin @('aligned', 'shared')
    if ($reading) {
        if ($Media -or $Step -cne $Trial.Next -or $Reference -cnotmatch '\A[0-9a-f]{64}\z' -or
            $Second -ne (Join-Path $Trial.Root "read-$Step.vhdx") -or $CopyHash -notmatch '\A[0-9a-f]{64}\z') {
            throw 'Unexpected test copy.'
        }
    } elseif ($Step -cne 'install' -or !$Media -or $Reference -or $Second -or $CopyHash) {
        throw 'Expected only the installer DVD.'
    }
    # Both owner boots start with just the installed Core disk. Never assume
    # that the order of two disks at startup matches their controller slots.
    $vm = Confirm-ReadGuest $Trial 'Off' '' $Media
    if ($reading) { [Console]::Error.WriteLine("BLASTO_RESERVATION $Step start") }
    Start-VM -VM $vm
    $null = Confirm-ReadGuest $Trial 'Running' '' $Media
    $expected = if ($reading) { "$Step $Reference" } else { $Step }
    $clock = [Diagnostics.Stopwatch]::StartNew()
    $Trial.Process.StandardInput.WriteLine($expected)
    $Trial.Process.StandardInput.Flush()
    if ($reading) {
        $ready = $Trial.Process.StandardOutput.ReadLineAsync()
        if (!$ready.Wait([timespan]::FromMinutes(8)) -or $ready.Result -cne "ready $Step") {
            throw 'Guest did not confirm an isolated system disk.'
        }
        [Console]::Error.WriteLine("BLASTO_RESERVATION $Step attach")
        Confirm-ReadFile $Second 96GB
        if ((Get-FileHash -LiteralPath $Second -Algorithm SHA256).Hash -ne $CopyHash) {
            throw 'The detached copy changed before attachment.'
        }
        $vm = Confirm-ReadGuest $Trial 'Running' '' ''
        Add-VMHardDiskDrive -VM $vm -ControllerType SCSI -ControllerNumber 0 -ControllerLocation 1 -Path $Second
        $null = Confirm-ReadGuest $Trial 'Running' $Second ''
        $Trial.Process.StandardInput.WriteLine("attached $Step")
        $Trial.Process.StandardInput.Flush()
    }
    $read = $Trial.Process.StandardOutput.ReadLineAsync()
    $remaining = [timespan]::FromMinutes(32) - $clock.Elapsed
    if ($remaining -le [timespan]::Zero -or !$read.Wait($remaining) -or $read.Result -cne "verified $Step") {
        throw 'Incomplete guest read.'
    }
    if ($reading) { [Console]::Error.WriteLine("BLASTO_RESERVATION $Step stop") }
    Stop-VM -VM $vm -Confirm:$false
    $null = Confirm-ReadGuest $Trial 'Off' $Second $Media
}

function Test-DetachedReservation([string] $Fixture, [ValidateSet('aligned','shared')] [string] $Layout,
                                 [string] $Reference) {
    $dir = Split-Path -Parent $Fixture
    if ((Split-Path -Parent $dir) -ne [IO.Path]::GetTempPath().TrimEnd([IO.Path]::DirectorySeparatorChar) -or
        (Split-Path -Leaf $dir) -cnotmatch '\Ablasto-[0-9a-f]{32}\z' -or
        $Fixture -ne (Join-Path $dir "fixture-$Layout.vhdx") -or
        $Reference -cnotmatch '\A[0-9a-f]{64}\z' -or $Layout -cne $readTrial.Next) {
        throw 'Unexpected Windows test fixture.'
    }
    Confirm-ReadFile $Fixture 96GB
    [Console]::Error.WriteLine("BLASTO_RESERVATION $Layout copy")
    $original = (Get-FileHash -LiteralPath $Fixture -Algorithm SHA256).Hash
    $copy = Join-Path $readTrial.Root "read-$Layout.vhdx"
    [IO.File]::Copy($Fixture, $copy, $false)
    Confirm-ReadFile $copy 96GB
    if ((Get-FileHash -LiteralPath $copy -Algorithm SHA256).Hash -ne $original) {
        throw 'The detached test copy differs.'
    }
    Invoke-ReadBoot $readTrial $Layout $Reference $copy '' $original
    [Console]::Error.WriteLine("BLASTO_RESERVATION $Layout original")
    $vm = Confirm-ReadGuest $readTrial 'Off' $copy ''
    Get-VMHardDiskDrive -VM $vm | Where-Object { $_.Path -eq $copy } | Remove-VMHardDiskDrive -Confirm:$false
    $null = Confirm-ReadGuest $readTrial 'Off' '' ''
    Confirm-ReadFile $Fixture 96GB
    if ((Get-FileHash -LiteralPath $Fixture -Algorithm SHA256).Hash -ne $original -or
        !(Test-VHD -Path $copy)) { throw 'Post-boot disk check failed.' }
    $readTrial.Next = if ($Layout -ceq 'aligned') { 'shared' } else { 'done' }
    Write-Output "Read the entire 32 GiB $Layout reservation in Core and verified the unchanged Windows fixture."
}

function Test-ReservationVM($Guest, [string] $Root, [string] $Image) {
    if ($env:BLASTO_WINDOWS_CHECK -cne 'core-reservation' -or $env:GITHUB_JOB -cne 'probe' -or
        $env:RUNNER_ENVIRONMENT -cne 'github-hosted' -or $env:GITHUB_ACTIONS -cne 'true' -or
        $env:GITHUB_REPOSITORY -cne 'blastoinc/os' -or $env:GITHUB_REF -cne 'refs/heads/main' -or
        $env:GITHUB_EVENT_NAME -cne 'workflow_dispatch' -or $null -ne $env:BLASTO_TRIAL -or
        $env:BLASTO_LOCAL_FOLDER -cnotmatch '\Ablasto-local-[a-z0-9_]{8}\z' -or
        (Split-Path -Parent $Root) -ne $env:RUNNER_TEMP -or (Split-Path -Leaf $Root) -cnotmatch '\A[a-f0-9]{32}\z' -or
        $Image -ne (Join-Path $env:RUNNER_TEMP "$($env:BLASTO_LOCAL_FOLDER)\blasto-core-amd64.iso") -or
        $Guest.Name -cnotmatch '\Ablasto-core-[a-f0-9]{32}\z' -or $Guest.State -ne 'Off' -or
        (Get-VMHardDiskDrive -VM $Guest) -or (Get-VMDvdDrive -VM $Guest) -or (Get-VMNetworkAdapter -VM $Guest)) {
        throw 'Select a newly created offline reservation guest.'
    }
    $system = Join-Path $Root 'core.vhdx'
    $null = New-VHD -Path $system -Dynamic -SizeBytes 4GB -LogicalSectorSizeBytes 512
    Confirm-ReadFile $system 4GB
    Add-VMHardDiskDrive -VM $Guest -ControllerType SCSI -ControllerNumber 0 -ControllerLocation 0 -Path $system
    $disc = Add-VMDvdDrive -VM $Guest -Path $Image -Passthru
    Set-VMFirmware -VM $Guest -EnableSecureBoot Off -FirstBootDevice $disc
    Set-VMComPort -VMName $Guest.Name -Number 1 -Path "\\.\pipe\$($Guest.Name)"

    $options = [Diagnostics.ProcessStartInfo]::new()
    $options.FileName = (Get-Command python -CommandType Application | Select-Object -First 1).Source
    $options.UseShellExecute = $false
    $options.RedirectStandardInput = $true
    $options.RedirectStandardOutput = $true
    $options.ArgumentList.Add('-IB')
    $options.ArgumentList.Add((Join-Path (Split-Path -Parent $PSScriptRoot) 'hyperv_reservation.py'))
    $options.ArgumentList.Add($Guest.Name)
    $task = [Diagnostics.Process]::Start($options)
    try {
        $readTrial = [pscustomobject]@{
            Id = $Guest.Id; Name = $Guest.Name; Root = $Root; System = $system; Process = $task; Next = 'aligned'
        }
        Invoke-ReadBoot $readTrial 'install' '' '' $Image ''
        $disc | Remove-VMDvdDrive -Confirm:$false
        $vm = Confirm-ReadGuest $readTrial 'Off' '' ''
        Set-VMFirmware -VM $vm -FirstBootDevice (Get-VMHardDiskDrive -VM $vm)
        Write-Output 'Installed Core with both Windows fixtures absent.'
        [Console]::Error.WriteLine('BLASTO_RESERVATION setup fixture')
        & (Join-Path $PSScriptRoot 'test.ps1') -ExpectedCpu amd64 -ReadInGuest
        [Console]::Error.WriteLine('BLASTO_RESERVATION setup finish')
        $task.StandardInput.Close()
        if ($readTrial.Next -cne 'done' -or !$task.WaitForExit(15000) -or $task.ExitCode -ne 0 -or
            !$task.StandardOutput.EndOfStream -or !(Test-VHD -Path $system)) {
            throw 'Incomplete reservation checks.'
        }
        Write-Output 'Verified guest shutdown and the disposable Core disk after both reads.'
    } finally {
        if (!$task.HasExited) { $task.Kill($true) }
        $task.Dispose()
    }
}
