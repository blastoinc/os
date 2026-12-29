# Only the manually selected, diskless trial on the hosted Windows runner.
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

function Test-CoreLive([string] $Root, [string] $Image) {
    $name = 'blasto-core-' + [guid]::NewGuid().ToString('N')
    $created = $null
    try {
        $created = New-VM -Name $name -Generation 2 -NoVHD -Path $Root -MemoryStartupBytes 2560MB
        if (!$created.Id -or $created.Name -cne $name -or $created.Generation -ne 2 -or
            $created.State -ne 'Off') { throw 'Expected a new Generation 2 guest.' }
        Set-VM -VM $created -AutomaticCheckpointsEnabled $false -AutomaticStartAction Nothing -AutomaticStopAction TurnOff
        Set-VMProcessor -VM $created -Count 2
        Get-VMNetworkAdapter -VM $created | Remove-VMNetworkAdapter -Confirm:$false
        $initial = @(Get-VMDvdDrive -VM $created)
        if ($initial.Count -gt 1 -or ($initial.Count -and $initial[0].Path)) {
            throw 'Unexpected optical device on a new guest.'
        }
        if ($initial.Count) { $initial[0] | Remove-VMDvdDrive -Confirm:$false }
        $dvd = Add-VMDvdDrive -VM $created -Path $Image -Passthru
        # Only this temporary guest uses unsigned development media.
        Set-VMFirmware -VM $created -EnableSecureBoot Off -FirstBootDevice $dvd
        Set-VMComPort -VMName $name -Number 1 -Path "\\.\pipe\$name"
        $drives = @(Get-VMDvdDrive -VM $created)
        if ((Get-VMHardDiskDrive -VM $created) -or (Get-VMNetworkAdapter -VM $created) -or
            $drives.Count -ne 1 -or $drives[0].Path -ne $Image -or
            (Get-VMFirmware -VM $created).SecureBoot -ne 'Off') {
            throw 'Expected one DVD and no disk or network adapter.'
        }
        Start-VM -VM $created
        python -IB $console probe $name
        if ($LASTEXITCODE) { throw 'The live guest did not confirm its checks.' }
        # Normal guest shutdown through the integration service. A forced cleanup
        # on the failure path cannot produce a successful result.
        Stop-VM -VM $created -Confirm:$false
        if ((Get-VM -Id $created.Id).State -ne 'Off') { throw 'Expected the guest to shut down.' }
        Write-Output 'Hyper-V completed the requested guest shutdown.'
    } finally {
        if ($null -ne $created -and $created.Name -ceq $name -and $created.Id) {
            $target = Get-VM -Id $created.Id
            if ($target.Name -cne $name) { throw 'Unexpected guest identity.' }
            if ($target.State -ne 'Off') { Stop-VM -VM $target -Force -TurnOff -Confirm:$false }
            Remove-VM -VM $target -Force -Confirm:$false
            Write-Output 'Removed the temporary Core VM.'
        }
    }
}

if ($env:RUNNER_ENVIRONMENT -cne 'github-hosted' -or $env:RUNNER_OS -cne 'Windows' -or
    $env:RUNNER_ARCH -cne 'X64' -or $env:GITHUB_EVENT_NAME -cne 'workflow_dispatch' -or
    $env:GITHUB_REPOSITORY -cne 'blastoinc/os' -or $env:GITHUB_REF -cne 'refs/heads/main' -or
    $env:GITHUB_JOB -cne 'recipient' -or $env:BLASTO_TRIAL -cne 'core-live') {
    throw 'Select the manual Core test on main.'
}
$console = Join-Path (Split-Path -Parent $PSScriptRoot) 'hyperv_console.py'
$stage = Join-Path $env:RUNNER_TEMP 'hv-exchange'
$iso = Join-Path $stage 'blasto-core-amd64.iso'
$note = Get-Content -LiteralPath (Join-Path $stage 'sealed/checks.json') -Raw | ConvertFrom-Json
if ($note.trial -cne $env:BLASTO_TRIAL -or $note.run -cne $env:GITHUB_RUN_ID -or
    $note.attempt -cne $env:GITHUB_RUN_ATTEMPT -or $note.commit -cne $env:GITHUB_SHA -or
    $note.sha256 -cnotmatch '\A[a-f0-9]{64}\z' -or
    (Get-Item -LiteralPath $iso).Length -ne $note.size -or
    (Get-FileHash -LiteralPath $iso -Algorithm SHA256).Hash -ne $note.sha256) {
    throw 'The Core image does not match the selected run.'
}
$null = Get-VMHost -ErrorAction Stop
$folder = Join-Path $env:RUNNER_TEMP ([guid]::NewGuid().ToString('N'))
$null = New-Item -ItemType Directory -Path $folder
try {
    Test-CoreLive $folder $iso
    if ((Get-FileHash -LiteralPath $iso -Algorithm SHA256).Hash -ne $note.sha256) {
        throw 'The Core image changed.'
    }
    Write-Output 'Verified the unchanged Core ISO.'
} finally {
    Remove-Item -LiteralPath $folder -Recurse -Force
}
