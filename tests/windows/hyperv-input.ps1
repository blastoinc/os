# Local Hyper-V input only. The test never uses the host desktop or clipboard.
param(
    [Parameter(Mandatory)][string] $GuestName,
    [Parameter(Mandatory)][guid] $GuestId,
    [Parameter(Mandatory)][ValidateSet('click', 'type')][string] $Action,
    [int] $X = 0,
    [int] $Y = 0
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
if ($env:GITHUB_ACTIONS -cne 'true' -or $env:RUNNER_ENVIRONMENT -cne 'github-hosted' -or
    $env:RUNNER_OS -cne 'Windows' -or $env:RUNNER_ARCH -cne 'X64' -or
    $env:GITHUB_EVENT_NAME -cne 'workflow_dispatch' -or $env:GITHUB_REPOSITORY -cne 'blastoinc/os' -or
    $env:GITHUB_REF -cne 'refs/heads/main' -or $env:GITHUB_JOB -cne 'probe' -or
    $env:GITHUB_REF_TYPE -cne 'branch' -or $null -ne $env:BLASTO_TRIAL -or
    $env:BLASTO_LOCAL_FOLDER -cnotmatch '\Ablasto-local-[a-z0-9_]{8}\z' -or
    $env:BLASTO_WINDOWS_CHECK -cne 'desktop-input' -or $GuestName -cnotmatch '\Ablasto-core-[0-9a-f]{32}\z' -or
    $GuestId -eq [guid]::Empty) {
    throw 'Use only the manual diskless Desktop test.'
}

$vm = Get-VM -Id $GuestId
$dvd = @(Get-VMDvdDrive -VM $vm)
$iso = Join-Path (Join-Path $env:RUNNER_TEMP $env:BLASTO_LOCAL_FOLDER) 'blasto-desktop-amd64.iso'
if ($vm.Id -ne $GuestId -or $vm.Name -cne $GuestName -or $vm.State -ne 'Running' -or
    $vm.Generation -ne 2 -or $vm.AutomaticCheckpointsEnabled -or
    (Get-VMNetworkAdapter -VM $vm) -or (Get-VMHardDiskDrive -VM $vm) -or $dvd.Count -ne 1 -or
    $dvd[0].Path -ne $iso) {
    throw 'Unexpected VM for the input check.'
}

# SystemName on both CIM devices is the VM ID, independent of the displayed name.
$kind = if ($Action -ceq 'click') { 'Msvm_SyntheticMouse' } else { 'Msvm_Keyboard' }
$devices = @(Get-CimInstance -Namespace 'root/virtualization/v2' -ClassName $kind -Filter "SystemName='$GuestId'")
if ($devices.Count -ne 1 -or $devices[0].SystemName -ne $GuestId.ToString()) {
    throw 'Missing or ambiguous virtual input device.'
}
function Send-GuestEvent([string] $Method, [hashtable] $Data) {
    $reply = Invoke-CimMethod -InputObject $devices[0] -MethodName $Method -Arguments $Data
    if ($null -eq $reply.ReturnValue -or $reply.ReturnValue -ne 0) { throw 'Hyper-V input failed.' }
    Start-Sleep -Milliseconds 135
}
if ($Action -ceq 'click' -and $X -gt 0 -and $X -lt 4096 -and $Y -gt 0 -and $Y -lt 2160) {
    Send-GuestEvent 'SetAbsolutePosition' @{ horizontalPosition=$X; verticalPosition=$Y }
    try {
        Send-GuestEvent 'SetButtonState' @{ buttonIndex=[uint32]1; isDown=$true }
    } finally {
        Send-GuestEvent 'SetButtonState' @{ buttonIndex=[uint32]1; isDown=$false }
    }
} elseif ($Action -ceq 'type' -and !$X -and !$Y) {
    # Fixed test word and Return. Never accept keystrokes from a guest.
    foreach ($key in 66, 76, 65, 83, 84, 79, 13) {
        Send-GuestEvent 'TypeKey' @{ keyCode=[uint32]$key }
    }
} else {
    throw 'Unexpected test action or coordinates.'
}
