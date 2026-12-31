# Send only the disposable test owner's sign-in to the new, offline Hyper-V guest.
param(
    [Parameter(Mandatory)][string] $GuestName,
    [Parameter(Mandatory)][guid] $GuestId,
    [Parameter(Mandatory)][ValidatePattern('\A[a-f0-9]{32}\z')][string] $Folder
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
if ($env:GITHUB_ACTIONS -cne 'true' -or $env:RUNNER_ENVIRONMENT -cne 'github-hosted' -or
    $env:RUNNER_OS -cne 'Windows' -or $env:RUNNER_ARCH -cne 'X64' -or
    $env:GITHUB_EVENT_NAME -cne 'workflow_dispatch' -or $env:GITHUB_REPOSITORY -cne 'blastoinc/os' -or
    $env:GITHUB_REF -cne 'refs/heads/main' -or $env:GITHUB_JOB -cne 'probe' -or
    $env:GITHUB_REF_TYPE -cne 'branch' -or $null -ne $env:BLASTO_TRIAL -or
    $env:BLASTO_LOCAL_FOLDER -cnotmatch '\Ablasto-local-[a-z0-9_]{8}\z' -or
    $env:BLASTO_WINDOWS_CHECK -cne 'desktop-session' -or $GuestName -cnotmatch '\Ablasto-core-[0-9a-f]{32}\z' -or
    $GuestId -eq [guid]::Empty) {
    throw 'Use only the manual installed Desktop session test.'
}

if (![Console]::IsInputRedirected) { throw 'Use the session worker.' }
$value = [Console]::ReadLine()
if ($value -cne 'blasto' -and $value -cnotmatch '\A[a-f0-9]{48}\z') { throw 'Unexpected input.' }
if ($null -ne [Console]::ReadLine()) { throw 'Expected one line.' }

$expected = Join-Path $env:RUNNER_TEMP $Folder 'empty.vhdx'
$vm = Get-VM -Id $GuestId
$disks = @(Get-VMHardDiskDrive -VM $vm)
if ($vm.Id -ne $GuestId -or $vm.Name -cne $GuestName -or $vm.State -ne 'Running' -or
    $vm.Generation -ne 2 -or $vm.AutomaticCheckpointsEnabled -or
    (Get-VMNetworkAdapter -VM $vm) -or (Get-VMDvdDrive -VM $vm) -or
    $disks.Count -ne 1 -or $disks[0].Path -ne $expected -or
    $disks[0].ControllerType -ne 'SCSI' -or $disks[0].ControllerNumber -ne 0 -or
    $disks[0].ControllerLocation -ne 0) {
    throw 'Expected the isolated test guest and its new disk.'
}
$devices = @(Get-CimInstance -Namespace 'root/virtualization/v2' -ClassName 'Msvm_Keyboard' -Filter "SystemName='$GuestId'")
if ($devices.Count -ne 1 -or $devices[0].SystemName -ne $GuestId.ToString()) {
    throw 'Missing or ambiguous virtual keyboard.'
}
foreach ($key in ($value.ToUpperInvariant().ToCharArray() + [char]13)) {
    $reply = Invoke-CimMethod -InputObject $devices[0] -MethodName 'TypeKey' -Arguments @{ keyCode=[uint32]$key }
    if ($null -eq $reply.ReturnValue -or $reply.ReturnValue -ne 0) { throw 'Guest keyboard input failed.' }
    Start-Sleep -Milliseconds 135
}
