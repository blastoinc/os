# Run with pwsh -NoProfile -File tests/windows/hyperv-switch-test.ps1.
# The only function exercised is Remove-PrivatePairSwitch. No Hyper-V module needed.
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$peer = [pscustomobject]@{ Id = [guid]::NewGuid(); Name = 'temporary-peer' }
$original = [pscustomobject]@{
    Id = [guid]::NewGuid()
    Name = 'blasto-pair-' + [guid]::NewGuid().ToString('N')
    SwitchType = 'Private'
}

function Start-Sleep($Milliseconds) {
    if ($Milliseconds -ne 500 -or ++$script:waits -gt 20) { throw 'Unexpected delay.' }
}
function Get-VM($ErrorAction) {
    if ($ErrorAction -ne 'Stop') { throw 'Unchecked VM list.' }
    switch ($case) {
        'vm-query' { throw 'VM query failed.' }
        'vm-id' { return [pscustomobject]@{ Id = $peer.Id; Name = 'other' } }
        'vm-name' { return [pscustomobject]@{ Id = [guid]::NewGuid(); Name = $peer.Name } }
        'vm-delay' { if ($script:waits -lt 2) { return $peer } }
    }
    [pscustomobject]@{ Id = [guid]::NewGuid(); Name = 'other' }
}
function Get-VMNetworkAdapter([switch] $All, $ErrorAction) {
    if (!$All -or $ErrorAction -ne 'Stop') { throw 'Incomplete inventory.' }
    if ($case -eq 'port-query') { throw 'Adapter query failed.' }
    if ($case -eq 'port' -or ($case -eq 'port-delay' -and $script:waits -lt 2)) {
        [pscustomobject]@{ SwitchId = $original.Id }
    }
    [pscustomobject]@{ SwitchId = [guid]::NewGuid() }
}
function Get-VMSwitch($Id, $ErrorAction) {
    if ($ErrorAction -ne 'Stop') { throw 'Unchecked switch list.' }
    if ($Id) {
        if ($Id -ne $original.Id -or $script:removed) { throw 'Bad lookup.' }
        $found = $original.PSObject.Copy()
        switch ($case) {
            'lookup' { throw 'Lookup failed.' }
            'changed-id' { $found.Id = [guid]::NewGuid() }
            'changed-name' { $found.Name = 'different' }
            'changed-kind' { $found.SwitchType = 'External' }
        }
        return $found
    }
    if (!$script:removed) { throw 'Too soon.' }
    $script:verified = $true
    switch ($case) {
        'check' { throw 'Switch query failed.' }
        'switch-id' { return [pscustomobject]@{ Id = $original.Id; Name = 'other' } }
        'switch-name' { return [pscustomobject]@{ Id = [guid]::NewGuid(); Name = $original.Name } }
        'switch-delay' { if ($script:waits -lt 2) { return $original } }
    }
    [pscustomobject]@{ Id = [guid]::NewGuid(); Name = 'other' }
}
function Remove-VMSwitch($VMSwitch, [switch] $Force, [switch] $Confirm, $ErrorAction) {
    $script:removed++
    if (!$Force -or $Confirm -or !$PSBoundParameters.ContainsKey('Confirm') -or $ErrorAction -ne 'Stop' -or
        $VMSwitch.Id -ne $original.Id -or $VMSwitch.Name -cne $original.Name -or
        $VMSwitch.SwitchType -ne 'Private') { throw 'Unsafe removal.' }
    if ($case -eq 'remove') { throw 'Removal failed.' }
}

. (Join-Path $PSScriptRoot 'hyperv-link.ps1')

function Check-Removal([string] $Case, [int] $Calls, [int] $Polls, [string] $Expected = '') {
    $script:removed = 0
    $script:waits = 0
    $script:verified = $false
    $reason = ''
    $copy = $original.PSObject.Copy()
    if ($Case -eq 'empty') { $copy.Id = [guid]::Empty }
    if ($Case -eq 'unowned') { $copy.Name = 'other' }
    try {
        $null = Remove-PrivatePairSwitch $copy $original.Name @($peer)
    } catch { $reason = $_.Exception.Message }
    if ($reason -cne $Expected -or $script:removed -ne $Calls -or $script:waits -ne $Polls -or
        $script:verified -ne ($Calls -eq 1 -and $Case -ne 'remove')) {
        throw "Unexpected result in $Case ($reason)."
    }
}

foreach ($item in 'clean','vm-delay','port-delay','switch-delay') {
    Check-Removal $item 1 (2 * [int]($item -ne 'clean'))
}
foreach ($item in 'empty','unowned') { Check-Removal $item 0 0 'Missing private switch identity.' }
Check-Removal 'vm-query' 0 0 'VM query failed.'
foreach ($item in 'vm-name','vm-id') { Check-Removal $item 0 20 'A temporary guest is still registered.' }
Check-Removal 'port-query' 0 0 'Adapter query failed.'
Check-Removal 'port' 0 20 'Private switch still has an adapter.'
Check-Removal 'lookup' 0 0 'Lookup failed.'
foreach ($item in 'changed-id','changed-name','changed-kind') { Check-Removal $item 0 0 'Switch identity changed.' }
Check-Removal 'remove' 1 0 'Removal failed.'
Check-Removal 'check' 1 0 'Switch query failed.'
foreach ($item in 'switch-name','switch-id') { Check-Removal $item 1 20 'Private switch is still registered.' }
Write-Output 'Passed 19 simulated switch cleanup cases.'
