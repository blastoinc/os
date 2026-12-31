# Installation requires the local Windows build job and an explicit choice.
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

function Test-LinuxVM([string] $Root, [string] $Image) {
    $name = 'blasto-core-' + [guid]::NewGuid().ToString('N')
    $created = $null
    try {
        $ram = if ($edition -ceq 'Desktop') { 4GB } else { 2560MB }
        $created = New-VM -Name $name -Generation 2 -NoVHD -Path $Root -MemoryStartupBytes $ram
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
        if ($choice -ceq 'core-reservation') {
            . (Join-Path $PSScriptRoot 'hyperv-reservation.ps1')
            Test-ReservationVM $created $Root $Image
            return
        }
        if ($installTest) {
            Test-LinuxInstall $created $Root $Image
            return
        }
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
        if ($choice -ceq 'desktop-input') {
            python -IB $console probe $name $created.Id
        } else {
            python -IB $console probe $name
        }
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
            Write-Output "Removed the temporary $edition VM."
        }
    }
}

if ($env:RUNNER_ENVIRONMENT -cne 'github-hosted' -or $env:RUNNER_OS -cne 'Windows' -or
    $env:RUNNER_ARCH -cne 'X64' -or $env:GITHUB_EVENT_NAME -cne 'workflow_dispatch' -or
    $env:GITHUB_REPOSITORY -cne 'blastoinc/os' -or $env:GITHUB_REF -cne 'refs/heads/main' -or
    $env:GITHUB_REF_TYPE -cne 'branch' -or $env:GITHUB_ACTIONS -cne 'true' -or
    $env:GITHUB_RUN_ID -cnotmatch '\A[1-9][0-9]{0,18}\z' -or
    $env:GITHUB_RUN_ATTEMPT -cnotmatch '\A[1-9][0-9]{0,18}\z' -or
    $env:GITHUB_SHA -cnotmatch '\A[a-f0-9]{40}\z') {
    throw 'Select the manual Linux test on main.'
}
$console = Join-Path (Split-Path -Parent $PSScriptRoot) 'hyperv_console.py'
if ($env:GITHUB_JOB -cne 'recipient') {
    if ($env:GITHUB_JOB -cne 'probe' -or $env:BLASTO_WINDOWS_CHECK -cnotin @('core-live', 'core-install', 'desktop-live', 'desktop-input', 'desktop-install', 'desktop-session', 'core-link', 'core-services', 'core-reservation', 'core-app') -or
        $null -ne $env:BLASTO_TRIAL -or
        $env:BLASTO_LOCAL_FOLDER -cnotmatch '\Ablasto-local-[a-z0-9_]{8}\z') {
        throw 'Select a local Linux boot on this runner.'
    }
    $choice = $env:BLASTO_WINDOWS_CHECK
    $stage = Join-Path $env:RUNNER_TEMP $env:BLASTO_LOCAL_FOLDER
    $report = Join-Path $stage 'checks.json'
} else {
    if ($env:BLASTO_TRIAL -cne 'core-live' -or $null -ne $env:BLASTO_LOCAL_FOLDER -or
        $null -ne $env:BLASTO_WINDOWS_CHECK) {
        throw 'Select the manual Core trial.'
    }
    $choice = 'core-live'
    $stage = Join-Path $env:RUNNER_TEMP 'hv-exchange'
    $report = Join-Path $stage 'sealed/checks.json'
}
$installTest = $choice -cin @('core-install', 'desktop-install', 'desktop-session', 'core-app')
$edition = if ($choice -cin @('desktop-live', 'desktop-input', 'desktop-install', 'desktop-session')) { 'Desktop' } else { 'Core' }
$iso = Join-Path $stage ("blasto-" + $edition.ToLowerInvariant() + "-amd64.iso")
$note = Get-Content -LiteralPath $report -Raw | ConvertFrom-Json
if ($note.trial -cne $choice -or $note.run -cne $env:GITHUB_RUN_ID -or
    $note.attempt -cne $env:GITHUB_RUN_ATTEMPT -or $note.commit -cne $env:GITHUB_SHA -or
    $note.sha256 -cnotmatch '\A[a-f0-9]{64}\z' -or
    (Get-Item -LiteralPath $iso).Length -ne $note.size -or
    (Get-FileHash -LiteralPath $iso -Algorithm SHA256).Hash -ne $note.sha256) {
    throw 'The Linux image does not match the selected run.'
}
function Confirm-AppDisc {
    $item = Get-Item -LiteralPath $appDisc -Force
    if ($item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -or
        $note.app_sha256 -cnotmatch '\A[a-f0-9]{64}\z' -or $item.Length -ne $note.app_bytes -or
        $item.Length -lt 9MB -or $item.Length -gt 21MB -or
        (Get-FileHash -LiteralPath $appDisc -Algorithm SHA256).Hash -ne $note.app_sha256) {
        throw 'Unexpected Debian test DVD.'
    }
}
if ($choice -ceq 'core-app') {
    $appDisc = Join-Path $stage 'apps.iso'
    Confirm-AppDisc
}
$null = Get-VMHost -ErrorAction Stop
if ($installTest) {
    . (Join-Path $PSScriptRoot 'hyperv-install.ps1')
}
$count = if ($installTest) { 2 } else { 1 }
foreach ($pass in 1..$count) {
    $folder = Join-Path $env:RUNNER_TEMP ([guid]::NewGuid().ToString('N'))
    $null = New-Item -ItemType Directory -Path $folder
    try {
        if ($choice -ceq 'core-link') {
            . (Join-Path $PSScriptRoot 'hyperv-link.ps1')
            Test-PrivatePair $folder $iso
        } elseif ($choice -ceq 'core-services') {
            . (Join-Path $PSScriptRoot 'hyperv-link.ps1')
            . (Join-Path $PSScriptRoot 'hyperv-network.ps1')
            Test-GuestServices $folder $iso
        } else {
            Test-LinuxVM $folder $iso
        }
        if ((Get-FileHash -LiteralPath $iso -Algorithm SHA256).Hash -ne $note.sha256) {
            throw 'The Linux image changed.'
        }
        Write-Output "Verified the unchanged $edition ISO."
        if ($choice -ceq 'core-app') {
            Confirm-AppDisc
            Write-Output 'Verified the unchanged Debian test DVD.'
        }
    } finally {
        Remove-Item -LiteralPath $folder -Recurse -Force
    }
    if (Test-Path -LiteralPath $folder) { throw 'Temporary guest cleanup failed.' }
    if ($installTest) { Write-Output "Removed the temporary files for guest $pass." }
}
