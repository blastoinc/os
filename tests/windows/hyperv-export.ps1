# Only disposable copies of this run's own private Core export can be attached.
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

function Confirm-Export {
    $item = Get-Item -LiteralPath $image -Force
    if ($item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -or
        $item.Length -lt 256MB -or $item.Length -gt 4GB -or $item.Length -ne $note.size -or
        (Get-FileHash -LiteralPath $image -Algorithm SHA256).Hash -ne $note.sha256) {
        throw 'The original export changed.'
    }
}

function Confirm-Copy([string] $Path) {
    $vhd = Get-VHD -Path $Path
    if (!$vhd -or $vhd.Path -ne $Path -or $vhd.Attached -or $vhd.ParentPath -or
        $vhd.VhdType -ne 'Dynamic' -or $vhd.VhdFormat -ne 'VHDX' -or
        $vhd.Size -ne 4GB -or $vhd.BlockSize -ne 2MB -or $vhd.LogicalSectorSize -ne 512 -or
        !(Test-VHD -Path $Path)) {
        throw 'Expected a standalone, detached copy.'
    }
}

function Start-ImportWorker {
    $options = [Diagnostics.ProcessStartInfo]::new()
    $options.FileName = (Get-Command python -CommandType Application | Select-Object -First 1).Source
    $options.UseShellExecute = $false
    $options.RedirectStandardInput = $true
    $options.RedirectStandardOutput = $true
    $options.ArgumentList.Add('-IB')
    $options.ArgumentList.Add((Join-Path (Split-Path -Parent $PSScriptRoot) 'hyperv_export_guest.py'))
    return [Diagnostics.Process]::Start($options)
}

function Confirm-Boot($Worker, [string] $Label, [string] $Phase, [string] $Name) {
    $Worker.StandardInput.WriteLine("$Label $Phase $Name")
    $Worker.StandardInput.Flush()
    $read = $Worker.StandardOutput.ReadLineAsync()
    if (!$read.Wait([timespan]::FromMinutes(8)) -or $read.Result -cne "verified $Label $Phase") {
        throw 'Missing boot confirmation.'
    }
}

function Test-Import($Worker, [string] $Label, [string] $Root) {
    $name = 'blasto-core-' + [guid]::NewGuid().ToString('N')
    $path = Join-Path $Root 'copy.vhdx'
    [IO.File]::Copy($image, $path, $false)
    Confirm-Copy $path
    if ((Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash -ne $note.sha256) {
        throw 'The new copy differs from the original.'
    }
    $created = $null
    try {
        $created = New-VM -Name $name -Generation 2 -NoVHD -Path $Root -MemoryStartupBytes 2560MB
        if (!$created.Id -or $created.Name -cne $name -or $created.Generation -ne 2 -or
            $created.State -ne 'Off') { throw 'Expected a new Generation 2 guest.' }
        Set-VM -VM $created -AutomaticCheckpointsEnabled $false -AutomaticStartAction Nothing -AutomaticStopAction TurnOff
        Set-VMProcessor -VM $created -Count 2
        Get-VMNetworkAdapter -VM $created | Remove-VMNetworkAdapter -Confirm:$false
        $initial = @(Get-VMDvdDrive -VM $created)
        if ($initial.Count -gt 1 -or ($initial.Count -and $initial[0].Path) -or (Get-VMHardDiskDrive -VM $created)) {
            throw 'Unexpected media on a new guest.'
        }
        if ($initial.Count) { $initial[0] | Remove-VMDvdDrive -Confirm:$false }
        Add-VMHardDiskDrive -VM $created -ControllerType SCSI -ControllerNumber 0 -ControllerLocation 0 -Path $path
        Set-VMComPort -VMName $name -Number 1 -Path "\\.\pipe\$name"
        Set-VMFirmware -VM $created -EnableSecureBoot Off
        foreach ($phase in @('installed', 'unchanged')) {
            $vm = Get-VM -Id $created.Id
            $drives = @(Get-VMHardDiskDrive -VM $vm)
            if ($vm.Id -ne $created.Id -or $vm.Name -cne $name -or $vm.State -ne 'Off' -or
                $vm.Generation -ne 2 -or $vm.AutomaticCheckpointsEnabled -or
                (Get-VMNetworkAdapter -VM $vm) -or (Get-VMDvdDrive -VM $vm) -or
                $drives.Count -ne 1 -or $drives[0].Path -ne $path -or $drives[0].ControllerType -ne 'SCSI' -or
                $drives[0].ControllerNumber -ne 0 -or $drives[0].ControllerLocation -ne 0) {
                throw 'Unexpected VM or disk between starts.'
            }
            if ($phase -eq 'installed') { Set-VMFirmware -VM $vm -FirstBootDevice $drives[0] }
            if ((Get-VMFirmware -VM $vm).SecureBoot -ne 'Off') { throw 'Unsigned guest only.' }
            Start-VM -VM $vm
            Confirm-Boot $Worker $Label $phase $name
            Stop-VM -VM $vm -Confirm:$false
            if ((Get-VM -Id $created.Id).State -ne 'Off') { throw 'Guest shutdown failed.' }
            Write-Output "Confirmed $Label $phase and guest shutdown."
        }
    } finally {
        if ($null -ne $created -and $created.Name -ceq $name -and $created.Id) {
            $target = Get-VM -Id $created.Id
            if ($target.Name -cne $name -or $target.Id -ne $created.Id) { throw 'Unexpected guest identity.' }
            if ($target.State -ne 'Off') { Stop-VM -VM $target -Force -TurnOff -Confirm:$false }
            Remove-VM -VM $target -Force -Confirm:$false
        }
    }
    Confirm-Copy $path
}

if ($env:GITHUB_ACTIONS -cne 'true' -or $env:RUNNER_ENVIRONMENT -cne 'github-hosted' -or
    $env:RUNNER_OS -cne 'Windows' -or $env:RUNNER_ARCH -cne 'X64' -or
    $env:GITHUB_EVENT_NAME -cne 'workflow_dispatch' -or $env:GITHUB_REPOSITORY -cne 'blastoinc/os' -or
    $env:GITHUB_REF -cne 'refs/heads/main' -or $env:GITHUB_JOB -cne 'probe' -or
    $env:GITHUB_REF_TYPE -cne 'branch' -or $null -ne $env:BLASTO_TRIAL -or
    $env:GITHUB_RUN_ID -cnotmatch '\A[1-9][0-9]{0,18}\z' -or
    $env:GITHUB_RUN_ATTEMPT -cnotmatch '\A[1-9][0-9]{0,18}\z' -or
    $env:GITHUB_SHA -cnotmatch '\A[a-f0-9]{40}\z' -or $env:BLASTO_WINDOWS_CHECK -cne 'core-import' -or
    $env:BLASTO_LOCAL_FOLDER -cnotmatch '\Ablasto-local-[a-z0-9_]{8}\z') {
    throw 'Select the private disk import on main.'
}
$stage = Join-Path $env:RUNNER_TEMP $env:BLASTO_LOCAL_FOLDER
$image = Join-Path $stage 'blasto-core-amd64.vhdx'
$note = Get-Content -LiteralPath (Join-Path $stage 'checks.json') -Raw | ConvertFrom-Json
if ($note.trial -cne 'core-import' -or $note.run -cne $env:GITHUB_RUN_ID -or
    $note.attempt -cne $env:GITHUB_RUN_ATTEMPT -or $note.commit -cne $env:GITHUB_SHA -or
    $note.virtual -ne 4GB -or $note.sha256 -cnotmatch '\A[a-f0-9]{64}\z') {
    throw 'The private report does not match this run.'
}
Confirm-Export
$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$confirmed = @(& (Join-Path $root 'scripts/check-vhdx.ps1') -Path $image -Sha256 $note.sha256 -VirtualBytes 4GB)
if ($confirmed.Count -ne 1 -or
    $confirmed[0] -cne 'Windows read the detached dynamic VHDX. SHA-256 verified. 4294967296 virtual bytes, 2 MiB blocks, 512-byte logical sectors.') {
    throw 'The Windows export check did not confirm the disk.'
}
Write-Output 'Verified the detached export with Windows.'
$null = Get-VMHost -ErrorAction Stop
$worker = Start-ImportWorker
try {
    foreach ($label in @('one', 'two')) {
        Confirm-Export
        $folder = Join-Path $env:RUNNER_TEMP ('blasto-import-' + [guid]::NewGuid().ToString('N'))
        $null = New-Item -ItemType Directory -Path $folder -ErrorAction Stop
        try {
            Test-Import $worker $label $folder
            Confirm-Export
        } finally {
            Remove-Item -LiteralPath $folder -Recurse -Force
        }
        if (Test-Path -LiteralPath $folder) { throw 'Copy cleanup failed.' }
        Write-Output "Removed guest $label and its copy."
    }
    $worker.StandardInput.Close()
    if (!$worker.WaitForExit(15000) -or $worker.ExitCode -ne 0 -or !$worker.StandardOutput.EndOfStream) {
        throw 'The serial test did not complete.'
    }
} finally {
    if (!$worker.HasExited) { $worker.Kill($true) }
    $worker.Dispose()
}
Confirm-Export
Write-Output 'Verified separate identities and the unchanged export.'
