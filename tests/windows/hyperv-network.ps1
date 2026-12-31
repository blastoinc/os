# The caller creates a fresh guest directory, verifies the ISO and checks its hash again afterwards.
function Add-ServiceDVD($VM, [string] $Image) {
    # Automatic placement can consume the server disk slot at 0:0.
    $dvd = Add-VMDvdDrive -VM $VM -ControllerNumber 0 -ControllerLocation 1 -Path $Image -Passthru
    if (!$dvd -or $dvd.Path -ne $Image -or $dvd.ControllerType -ne 'SCSI' -or
        $dvd.ControllerNumber -ne 0 -or $dvd.ControllerLocation -ne 1) {
        throw 'The checked installer DVD must occupy SCSI 0:1.'
    }
    return $dvd
}

function Confirm-ServiceServer($Identity, [string] $Disk, [string] $State, [string] $Image, $Switch) {
    $vm = Get-VM -Id $Identity.Id
    $storage = @(Get-VMHardDiskDrive -VM $vm)
    $optical = @(Get-VMDvdDrive -VM $vm)
    $adapters = @(Get-VMNetworkAdapter -VM $vm)
    if ($vm.Id -ne $Identity.Id -or $vm.Name -cne $Identity.Name -or $vm.Generation -ne 2 -or
        $vm.State -ne $State -or $vm.AutomaticCheckpointsEnabled -or
        (Get-VMFirmware -VM $vm).SecureBoot -ne 'Off' -or
        $storage.Count -ne 1 -or $storage[0].Path -ne $Disk -or $storage[0].ControllerType -ne 'SCSI' -or
        $storage[0].ControllerNumber -ne 0 -or $storage[0].ControllerLocation -ne 0) {
        throw 'Expected this new server and only its disposable disk.'
    }
    if ($null -eq $Switch) {
        if ($adapters.Count -or !$Image -or $optical.Count -ne 1 -or $optical[0].Path -ne $Image -or
            $optical[0].ControllerType -ne 'SCSI' -or $optical[0].ControllerNumber -ne 0 -or
            $optical[0].ControllerLocation -ne 1) {
            throw 'Install offline from the checked DVD.'
        }
    } else {
        $wire = Get-VMSwitch -Id $Switch.Id
        if ($Image -or $optical.Count -or $wire.Id -ne $Switch.Id -or $wire.Name -cne $Switch.Name -or
            $wire.SwitchType -ne 'Private' -or $adapters.Count -ne 1 -or
            $adapters[0].VMId -ne $Identity.Id -or $adapters[0].IsLegacy -or
            $adapters[0].SwitchId -ne $wire.Id) {
            throw 'Only the installed guest on this private switch may start services.'
        }
    }
    return $vm
}

function Confirm-ServiceStage($Process, [string] $Stage) {
    $Process.StandardInput.WriteLine($Stage)
    $Process.StandardInput.Flush()
    $read = $Process.StandardOutput.ReadLineAsync()
    if (!$read.Wait([timespan]::FromMinutes(8)) -or $read.Result -cne "verified $Stage") {
        throw "No confirmation for service check $Stage."
    }
}

function Test-GuestServices([string] $Root, [string] $Image) {
    if ($env:BLASTO_WINDOWS_CHECK -cne 'core-services' -or $env:GITHUB_JOB -cne 'probe' -or
        $env:RUNNER_ENVIRONMENT -cne 'github-hosted' -or $env:GITHUB_ACTIONS -cne 'true' -or
        $env:GITHUB_REPOSITORY -cne 'blastoinc/os' -or $env:GITHUB_REF -cne 'refs/heads/main' -or
        $env:GITHUB_EVENT_NAME -cne 'workflow_dispatch' -or $null -ne $env:BLASTO_TRIAL -or
        $env:BLASTO_LOCAL_FOLDER -cnotmatch '\Ablasto-local-[a-z0-9_]{8}\z' -or
        $Image -ne (Join-Path $env:RUNNER_TEMP $env:BLASTO_LOCAL_FOLDER 'blasto-core-amd64.iso') -or
        (Split-Path -Parent $Root) -ne $env:RUNNER_TEMP -or
        (Split-Path -Leaf $Root) -cnotmatch '\A[0-9a-f]{32}\z' -or (Get-ChildItem -LiteralPath $Root -Force)) {
        throw 'Select the private services check in a new temporary folder.'
    }
    $step = 'create'
    $disk = Join-Path $Root 'service.vhdx'
    $tag = 'blasto-pair-' + [guid]::NewGuid().ToString('N')
    $first = 'blasto-core-' + [guid]::NewGuid().ToString('N')
    $second = 'blasto-core-' + [guid]::NewGuid().ToString('N')
    $known = @()
    $worker = $null
    $link = $null
    try {
        foreach ($name in $first, $second) {
            $step = 'create'
            $guest = New-VM -Name $name -Generation 2 -NoVHD -Path $Root -MemoryStartupBytes 2560MB
            if (!$guest.Id -or $guest.Name -cne $name -or ($known.Count -and $guest.Id -eq $known[0].Id)) {
                throw 'Expected independent VM identities.'
            }
            $known += [pscustomobject]@{Id=$guest.Id; Name=$name}
            if ($guest.Generation -ne 2 -or $guest.State -ne 'Off' -or (Get-VMHardDiskDrive -VM $guest)) {
                throw 'Unexpected guest or existing storage.'
            }
            Set-VM -VM $guest -AutomaticCheckpointsEnabled $false -AutomaticStartAction Nothing -AutomaticStopAction TurnOff
            Set-VMProcessor -VM $guest -Count 2
            Get-VMNetworkAdapter -VM $guest | Remove-VMNetworkAdapter -Confirm:$false
            $step = 'dvd'
            $initial = @(Get-VMDvdDrive -VM $guest)
            if ($initial.Count -gt 1 -or ($initial.Count -and $initial[0].Path)) { throw 'Unexpected media.' }
            if ($initial.Count) { $initial[0] | Remove-VMDvdDrive -Confirm:$false }
            $dvd = Add-ServiceDVD $guest $Image
            Set-VMFirmware -VM $guest -EnableSecureBoot Off -FirstBootDevice $dvd
            Set-VMComPort -VMName $name -Number 1 -Path "\\.\pipe\$name"
        }
        $server, $client = $known
        $step = 'volume'
        if (Test-Path -LiteralPath $disk) { throw 'Do not reuse a disk.' }
        $volume = New-VHD -Path $disk -Dynamic -SizeBytes 4GB -LogicalSectorSizeBytes 512
        if ($volume.Path -ne $disk -or $volume.Size -ne 4GB -or $volume.LogicalSectorSize -ne 512 -or
            $volume.VhdType -ne 'Dynamic' -or $volume.VhdFormat -ne 'VHDX' -or $volume.Attached -or $volume.ParentPath) {
            throw 'Expected a new 4 GiB VHDX.'
        }
        $vm = Get-VM -Id $server.Id
        if ($vm.Id -ne $server.Id -or $vm.Name -cne $first -or $vm.State -ne 'Off') { throw 'Changed server.' }
        $step = 'attach'
        Add-VMHardDiskDrive -VM $vm -ControllerType SCSI -ControllerNumber 0 -ControllerLocation 0 -Path $disk
        $step = 'layout'
        $vm = Confirm-ServiceServer $server $disk 'Off' $Image $null
        Write-Output 'Verified the server disk at SCSI 0:0 and the installer DVD at SCSI 0:1.'
        $installer = Get-VMDvdDrive -VM $vm
        Set-VMFirmware -VM $vm -FirstBootDevice $installer

        $step = 'worker'
        $options = [Diagnostics.ProcessStartInfo]::new()
        $options.FileName = (Get-Command python -CommandType Application | Select-Object -First 1).Source
        $options.UseShellExecute = $false
        $options.RedirectStandardInput = $true
        $options.RedirectStandardOutput = $true
        $options.ArgumentList.Add('-IB')
        $options.ArgumentList.Add((Join-Path (Split-Path -Parent $PSScriptRoot) 'hyperv_network.py'))
        $options.ArgumentList.Add($first)
        $options.ArgumentList.Add($second)
        $worker = [Diagnostics.Process]::Start($options)
        $step = 'start'
        Start-VM -VM $vm
        $vm = Confirm-ServiceServer $server $disk 'Running' $Image $null
        $step = 'install'
        Confirm-ServiceStage $worker 'install'
        $step = 'detach'
        Stop-VM -VM $vm -Confirm:$false
        $vm = Confirm-ServiceServer $server $disk 'Off' $Image $null
        Get-VMDvdDrive -VM $vm | Remove-VMDvdDrive -Confirm:$false
        Set-VMFirmware -VM $vm -FirstBootDevice (Get-VMHardDiskDrive -VM $vm)
        Write-Output 'Installed Core offline on a new service disk.'

        $step = 'switch'
        $new = New-VMSwitch -Name $tag -SwitchType Private
        if (!$new.Id -or $new.Name -cne $tag -or $new.SwitchType -ne 'Private') {
            throw 'Expected a new private switch.'
        }
        $link = [pscustomobject]@{Id=$new.Id; Name=$tag}
        foreach ($entry in $known) {
            $vm = Get-VM -Id $entry.Id
            if ($vm.Id -ne $entry.Id -or $vm.Name -cne $entry.Name -or $vm.State -ne 'Off' -or
                (Get-VMNetworkAdapter -VM $vm)) { throw 'Expected disconnected guests.' }
            Add-VMNetworkAdapter -VM $vm -SwitchName $tag
        }
        $step = 'server'
        $vm = Confirm-ServiceServer $server $disk 'Off' '' $link
        $null = Confirm-PrivatePeer $client $link $Image 'Off'
        Start-VM -VM $vm
        $null = Confirm-ServiceServer $server $disk 'Running' '' $link
        Confirm-ServiceStage $worker 'server'
        Write-Output 'Started the temporary server on a private Hyper-V switch.'
        $step = 'client'
        $vm = Confirm-PrivatePeer $client $link $Image 'Off'
        Start-VM -VM $vm
        $null = Confirm-PrivatePeer $client $link $Image 'Running'
        Confirm-ServiceStage $worker 'client'
        $worker.StandardInput.Close()
        if (!$worker.WaitForExit(15000) -or $worker.ExitCode -ne 0 -or !$worker.StandardOutput.EndOfStream) {
            throw 'The service test did not complete.'
        }
        Write-Output 'Checked DHCP, system DNS, certificate refusal and HTTPS on the live client.'
        $step = 'shutdown'
        $vm = Confirm-PrivatePeer $client $link $Image 'Running'
        Stop-VM -VM $vm -Confirm:$false
        $null = Confirm-PrivatePeer $client $link $Image 'Off'
        $vm = Confirm-ServiceServer $server $disk 'Running' '' $link
        Stop-VM -VM $vm -Confirm:$false
        $null = Confirm-ServiceServer $server $disk 'Off' '' $link
        if (!(Test-VHD -Path $disk)) { throw 'Bad service disk.' }
        Write-Output 'Verified shutdown of both Core guests and the service disk.'
    } catch {
        [Console]::Error.WriteLine("BLASTO_SERVICE $step")
        throw
    } finally {
        $failed = $false
        if ($null -ne $worker) {
            try {
                if (!$worker.HasExited) { $worker.Kill($true) }
                $worker.Dispose()
            } catch { $failed = $true }
        }
        foreach ($entry in $known) {
            try {
                $target = Get-VM -Id $entry.Id
                if ($target.Id -ne $entry.Id -or $target.Name -cne $entry.Name) { throw 'VM identity changed.' }
                if ($target.State -ne 'Off') { Stop-VM -VM $target -TurnOff -Force -Confirm:$false }
                Remove-VM -VM $target -Force -Confirm:$false
            } catch { $failed = $true }
        }
        if ($null -ne $link) {
            try { $null = Remove-PrivatePairSwitch $link $tag $known }
            catch { $failed = $true }
        }
        if ($failed) {
            [Console]::Error.WriteLine('BLASTO_SERVICE cleanup')
            throw 'Incomplete temporary guest cleanup.'
        }
    }
    Write-Output 'Removed the private service guests and their temporary switch.'
}
