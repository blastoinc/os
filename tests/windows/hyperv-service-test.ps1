# Run with pwsh -NoProfile -File tests/windows/hyperv-service-test.ps1.
# The lightest possible controller model. No Hyper-V features or storage are used.
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
. (Join-Path $PSScriptRoot 'hyperv-network.ps1')

function Add-VMDvdDrive($VM, $Path, [switch] $Passthru, [int] $ControllerNumber = 0, [int] $ControllerLocation = 0) {
    if (!$Passthru -or $VM -ne $script:guest -or $Path -cne 'setup.iso') { throw 'Unexpected DVD request.' }
    # Automatic allocation on an empty controller would occupy the first disk slot.
    $d = [pscustomobject]@{Path=$Path; ControllerType='SCSI'; ControllerNumber=$ControllerNumber; ControllerLocation=$ControllerLocation}
    switch ($script:scenario) {
        'none' { return }
        'channel' { $d.ControllerNumber = 1 }
        'bus' { $d.ControllerType = 'IDE' }
        'slot' { $d.ControllerLocation = 0 }
        'media' { $d.Path = 'other.iso' }
    }
    return $d
}

function Get-VM($Id) {
    if ($Id -ne $script:guest.Id) { throw 'Unknown test VM.' }
    return $script:guest
}
function Get-VMFirmware($VM) { return [pscustomobject]@{SecureBoot='Off'} }
function Get-VMNetworkAdapter($VM) {}
function Get-VMHardDiskDrive($VM) { return $script:disk }
function Get-VMDvdDrive($VM) { return $script:dvd }

$guest = [pscustomobject]@{Id=[guid]::NewGuid(); Name='server'; Generation=2; State='Off'; AutomaticCheckpointsEnabled=$false}
$disk = [pscustomobject]@{Path='service.vhdx'; ControllerType='SCSI'; ControllerNumber=0; ControllerLocation=0}
$checks = 0
foreach ($scenario in 'none','channel','bus','slot','media','clean') {
    try {
        $dvd = Add-ServiceDVD $guest 'setup.iso'
        if ($scenario -ne 'clean' -or $dvd.ControllerLocation -ne 1 -or $dvd.ControllerNumber -ne 0) {
            throw 'Unexpected attachment.'
        }
    } catch {
        if ($scenario -eq 'clean' -or $_.Exception.Message -cne 'The checked installer DVD must occupy SCSI 0:1.') { throw }
    }
    $checks++
}
$original = $dvd
foreach ($state in 'Off','Running') {
    $guest.State = $state
    foreach ($scenario in 'clean','duplicate','channel','bus','collision','moved','media','disk') {
        $disk.ControllerLocation = 0
        $dvd = $original.psobject.Copy()
        switch ($scenario) {
            'duplicate' { $dvd = @($dvd, $dvd) }
            'channel' { $dvd.ControllerNumber = 1 }
            'bus' { $dvd.ControllerType = 'IDE' }
            'collision' { $dvd.ControllerLocation = 0 }
            'moved' { $dvd.ControllerLocation = 2 }
            'media' { $dvd.Path = 'other.iso' }
            'disk' { $disk.ControllerLocation = 1 }
        }
        try {
            $found = Confirm-ServiceServer $guest 'service.vhdx' $state 'setup.iso' $null
            if ($found -ne $guest -or $scenario -ne 'clean') { throw 'Unexpected readback.' }
        } catch {
            $expected = if ($scenario -eq 'disk') { 'Expected this new server and only its disposable disk.' }
                        else { 'Install offline from the checked DVD.' }
            if ($scenario -eq 'clean' -or $_.Exception.Message -cne $expected) { throw }
        }
        $checks++
    }
}
if ($checks -ne 22) { throw 'Incomplete controller checks.' }
Write-Output 'Verified 22 isolated service DVD and disk cases.'
