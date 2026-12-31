# The serial worker generates one random guest password in its own memory.
# Only fixed phase names and acknowledgements cross these two pipes.
# The desktop-session worker separately uses the virtual keyboard of this temporary VM.
function Start-SessionWorker([string] $Name, [guid] $Id, [string] $Root) {
    $options = [Diagnostics.ProcessStartInfo]::new()
    $options.FileName = (Get-Command python -CommandType Application | Select-Object -First 1).Source
    $options.UseShellExecute = $false
    $options.RedirectStandardInput = $true
    $options.RedirectStandardOutput = $true
    $options.ArgumentList.Add('-IB')
    $options.ArgumentList.Add((Join-Path (Split-Path -Parent $PSScriptRoot) 'hyperv_install.py'))
    $options.ArgumentList.Add($Name)
    if ($choice -ceq 'desktop-session') {
        $options.ArgumentList.Add($Id.ToString())
        $options.ArgumentList.Add((Split-Path -Leaf $Root))
    }
    return [Diagnostics.Process]::Start($options)
}

function Confirm-Session($Worker, [string] $Phase) {
    $Worker.StandardInput.WriteLine($Phase)
    $Worker.StandardInput.Flush()
    $read = $Worker.StandardOutput.ReadLineAsync()
    $wait = if ($edition -ceq 'Desktop' -and $Phase -ceq 'install') { 16 } else { 8 }
    $login = $choice -ceq 'desktop-session' -and $Phase -in @('installed', 'unchanged', 'restored')
    $app = $choice -ceq 'core-app' -and $Phase -in @('installed', 'unchanged', 'restored')
    $expected = if ($login) { "desktop $Phase" } elseif ($app) { "app $Phase" } else { "verified $Phase" }
    if ($login -or $app) { $wait = 13 }
    if (!$read.Wait([timespan]::FromMinutes($wait)) -or $read.Result -cne $expected) {
        throw "Missing confirmation for $Phase."
    }
    if ($login) { Write-Output 'Verified the installed Desktop session and retained Firefox shortcut.' }
    if ($app) { Write-Output 'Verified the installed app state.' }
}

function Test-LinuxInstall($Guest, [string] $Root, [string] $Image) {
    if ($Guest.State -ne 'Off' -or (Get-VMNetworkAdapter -VM $Guest) -or
        (Get-VMHardDiskDrive -VM $Guest) -or (Get-VMDvdDrive -VM $Guest)) {
        throw 'Start only with an empty guest.'
    }
    $path = Join-Path $Root 'empty.vhdx'
    if (Test-Path -LiteralPath $path) { throw 'Refusing to reuse a disk.' }
    $size = if ($edition -ceq 'Desktop') { 24GB } else { 4GB }
    $disk = New-VHD -Path $path -Dynamic -SizeBytes $size -LogicalSectorSizeBytes 512
    if ($disk.Path -ne $path -or $disk.Size -ne $size -or $disk.VhdType -ne 'Dynamic' -or
        $disk.VhdFormat -ne 'VHDX' -or $disk.ParentPath -or $disk.LogicalSectorSize -ne 512 -or $disk.Attached) {
        throw 'Expected one new VHDX of the selected size.'
    }
    Add-VMHardDiskDrive -VM $Guest -ControllerType SCSI -ControllerNumber 0 -ControllerLocation 0 -Path $path
    Set-VMFirmware -VM $Guest -EnableSecureBoot Off
    Set-VMComPort -VMName $Guest.Name -Number 1 -Path "\\.\pipe\$($Guest.Name)"
    $worker = Start-SessionWorker $Guest.Name $Guest.Id $Root
    try {
        foreach ($phase in @('install', 'installed', 'unchanged', 'recover', 'restored')) {
            $timer = [Diagnostics.Stopwatch]::StartNew()
            $live = $phase -in @('install', 'recover')
            $vm = Get-VM -Id $Guest.Id
            if ($vm.Name -cne $Guest.Name -or $vm.State -ne 'Off' -or $vm.AutomaticCheckpointsEnabled -or
                (Get-VMNetworkAdapter -VM $vm) -or (Get-VMDvdDrive -VM $vm)) {
                throw 'Unexpected VM state between boots.'
            }
            $drives = @(Get-VMHardDiskDrive -VM $vm)
            if ($drives.Count -ne 1 -or $drives[0].Path -ne $path -or $drives[0].ControllerType -ne 'SCSI' -or
                $drives[0].ControllerNumber -ne 0 -or $drives[0].ControllerLocation -ne 0) {
                throw 'Unexpected virtual disk.'
            }
            $first = $drives[0]
            $checkApp = $choice -ceq 'core-app' -and $phase -ceq 'installed'
            if ($live -or $checkApp) {
                if ($checkApp) { Confirm-AppDisc }
                $media = if ($live) { $Image } else { $appDisc }
                $dvd = Add-VMDvdDrive -VM $vm -Path $media -Passthru
                $dvds = @(Get-VMDvdDrive -VM $vm)
                if ($dvds.Count -ne 1 -or $dvds[0].Path -ne $media) { throw 'Unexpected DVD.' }
                if ($live) { $first = $dvd }
            }
            Set-VMFirmware -VM $vm -FirstBootDevice $first
            if ((Get-VMFirmware -VM $vm).SecureBoot -ne 'Off') { throw 'Unsigned guest only.' }
            Start-VM -VM $vm
            Confirm-Session $worker $phase
            Stop-VM -VM $vm -Confirm:$false
            if ((Get-VM -Id $Guest.Id).State -ne 'Off') { throw 'Guest shutdown failed.' }
            if ($live -or $checkApp) { $dvd | Remove-VMDvdDrive -Confirm:$false }
            $ms = $timer.ElapsedMilliseconds
            Write-Output "Verified $edition $phase and guest shutdown in $ms ms."
        }
        $worker.StandardInput.Close()
        if (!$worker.WaitForExit(15000) -or $worker.ExitCode -ne 0 -or !$worker.StandardOutput.EndOfStream) {
            throw 'The serial test did not complete.'
        }
        if (!(Test-VHD -Path $path)) { throw 'The resulting VHDX failed validation.' }
        Write-Output 'Verified the disposable VHDX after recovery.'
    } finally {
        if (!$worker.HasExited) { $worker.Kill($true) }
        $worker.Dispose()
    }
}
