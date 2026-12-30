# Loaded only for the local, diskless Core pair. Do not use a host NIC, NAT or an existing switch.
function Confirm-PrivatePeer($Identity, $Link, [string] $Image, [string] $State) {
    $vm = Get-VM -Id $Identity.Id
    $wire = Get-VMSwitch -Id $Link.Id
    $cards = @(Get-VMNetworkAdapter -VM $vm)
    $drives = @(Get-VMDvdDrive -VM $vm)
    if ($vm.Id -ne $Identity.Id -or $vm.Name -cne $Identity.Name -or $vm.Generation -ne 2 -or
        $vm.AutomaticCheckpointsEnabled -or $vm.State -ne $State -or (Get-VMHardDiskDrive -VM $vm) -or
        $drives.Count -ne 1 -or $drives[0].Path -ne $Image -or
        (Get-VMFirmware -VM $vm).SecureBoot -ne 'Off' -or
        $wire.Id -ne $Link.Id -or $wire.Name -cne $Link.Name -or $wire.SwitchType -ne 'Private' -or
        $cards.Count -ne 1 -or $cards[0].VMId -ne $Identity.Id -or $cards[0].IsLegacy -or
        $cards[0].SwitchId -ne $Link.Id) {
        throw 'Expected a single private adapter on this diskless guest.'
    }
    return $vm
}

function Test-PrivatePair([string] $Root, [string] $Image) {
    if ($env:BLASTO_WINDOWS_CHECK -cne 'core-link' -or $env:GITHUB_JOB -cne 'probe' -or
        $env:RUNNER_ENVIRONMENT -cne 'github-hosted' -or $env:GITHUB_ACTIONS -cne 'true' -or
        $env:GITHUB_REPOSITORY -cne 'blastoinc/os' -or $env:GITHUB_REF -cne 'refs/heads/main' -or
        $env:GITHUB_EVENT_NAME -cne 'workflow_dispatch' -or $null -ne $env:BLASTO_TRIAL -or
        $env:BLASTO_LOCAL_FOLDER -cnotmatch '\Ablasto-local-[a-z0-9_]{8}\z' -or
        $Image -ne (Join-Path $env:RUNNER_TEMP $env:BLASTO_LOCAL_FOLDER 'blasto-core-amd64.iso')) {
        throw 'Use the manual private link check on the build host.'
    }
    $worker = Join-Path (Split-Path -Parent $PSScriptRoot) 'hyperv_link.py'
    $tag = 'blasto-pair-' + [guid]::NewGuid().ToString('N')
    $link = $null
    $known = @()
    try {
        $new = New-VMSwitch -Name $tag -SwitchType Private
        if (!$new.Id -or $new.Name -cne $tag -or $new.SwitchType -ne 'Private') {
            throw 'Expected a new private switch.'
        }
        $link = [pscustomobject]@{Name=$tag; Id=$new.Id}
        foreach ($i in 1,2) {
            $name = 'blasto-core-' + [guid]::NewGuid().ToString('N')
            $guest = New-VM -Name $name -Generation 2 -NoVHD -Path $Root -SwitchName $tag -MemoryStartupBytes 2560MB
            if (!$guest.Id -or $guest.Name -cne $name -or ($known.Count -and $guest.Id -eq $known[0].Id)) {
                throw 'Expected a second, independent VM identity.'
            }
            $known += [pscustomobject]@{Id=$guest.Id; Name=$name}
            if ($guest.Generation -ne 2 -or $guest.State -ne 'Off') { throw 'Unexpected guest.' }
            Set-VM -VM $guest -AutomaticCheckpointsEnabled $false -AutomaticStartAction Nothing -AutomaticStopAction TurnOff
            Set-VMProcessor -VM $guest -Count 2
            $empty = @(Get-VMDvdDrive -VM $guest)
            if ($empty.Count -gt 1 -or ($empty.Count -and $empty[0].Path)) { throw 'Unexpected DVD.' }
            if ($empty.Count) { $empty[0] | Remove-VMDvdDrive -Confirm:$false }
            $dvd = Add-VMDvdDrive -VM $guest -Path $Image -Passthru
            Set-VMFirmware -VM $guest -EnableSecureBoot Off -FirstBootDevice $dvd
            Set-VMComPort -VMName $name -Number 1 -Path "\\.\pipe\$name"
        }
        foreach ($entry in $known) {
            $target = Confirm-PrivatePeer $entry $link $Image 'Off'
            Start-VM -VM $target
        }
        foreach ($entry in $known) { $null = Confirm-PrivatePeer $entry $link $Image 'Running' }
        Write-Output 'Prepared two diskless Core guests on one private Hyper-V switch.'
        python -IB $worker probe $known[0].Name $known[1].Name
        if ($LASTEXITCODE) { throw 'The private guests did not confirm both exchanges.' }
        foreach ($entry in $known) {
            $target = Confirm-PrivatePeer $entry $link $Image 'Running'
            Stop-VM -VM $target -Confirm:$false
            $null = Confirm-PrivatePeer $entry $link $Image 'Off'
        }
        Write-Output 'Both private guests shut down normally.'
    } finally {
        $failed = $false
        foreach ($entry in $known) {
            try {
                $target = Get-VM -Id $entry.Id
                if ($target.Id -ne $entry.Id -or $target.Name -cne $entry.Name) { throw 'VM identity changed.' }
                if ($target.State -ne 'Off') { Stop-VM -VM $target -TurnOff -Force -Confirm:$false }
                Remove-VM -VM $target -Force -Confirm:$false
            } catch { $failed = $true }
        }
        if ($failed) { throw 'Failed to remove both new guests.' }
        if ($null -ne $link) {
            Remove-PrivatePairSwitch $link $tag $known
        }
    }
    Write-Output 'Removed both private guests and their temporary virtual switch.'
}

function Remove-PrivatePairSwitch($Link, [string] $Tag, $Known) {
    if (!$Link.Id -or [guid]$Link.Id -eq [guid]::Empty -or $Tag -cnotmatch '\Ablasto-pair-[0-9a-f]{32}\z' -or
        $Link.Name -cne $Tag) { throw 'Missing private switch identity.' }

    # Hyper-V can keep reporting network ports briefly after Remove-VM.
    # Wait for registration to clear. Never detach another VM or host NIC.
    if ($Known.Count) {
        for ($i = 0; $i -lt 20; $i++) {
            $remaining = @(Get-VM -ErrorAction Stop | Where-Object {
                $_.Id -in $Known.Id -or $_.Name -in $Known.Name
            })
            if (!$remaining.Count) { break }
            Start-Sleep -Milliseconds 500
        }
        if ($remaining.Count) { throw 'A temporary guest is still registered.' }
    }
    Write-Output 'Confirmed the private VMs were removed.'
    for ($i = 0; $i -lt 20; $i++) {
        $ports = @(Get-VMNetworkAdapter -All -ErrorAction Stop | Where-Object { $_.SwitchId -eq $Link.Id })
        if (!$ports.Count) { break }
        Start-Sleep -Milliseconds 500
    }
    if ($ports.Count) { throw 'Private switch still has an adapter.' }

    $wire = Get-VMSwitch -Id $Link.Id -ErrorAction Stop
    if ($wire.Id -ne $Link.Id -or $wire.Name -cne $Tag -or $wire.SwitchType -ne 'Private') {
        throw 'Switch identity changed.'
    }
    Write-Output 'Verified the private switch has no attached adapters.'
    # Suppress the extra interactive question only for our now unused switch.
    Remove-VMSwitch -VMSwitch $wire -Force -Confirm:$false -ErrorAction Stop
    Write-Output 'Requested removal of the private switch.'
    for ($i = 0; $i -lt 20; $i++) {
        $left = @(Get-VMSwitch -ErrorAction Stop | Where-Object { $_.Id -eq $Link.Id -or $_.Name -eq $Tag })
        if (!$left.Count) { return }
        Start-Sleep -Milliseconds 500
    }
    throw 'Private switch is still registered.'
}
