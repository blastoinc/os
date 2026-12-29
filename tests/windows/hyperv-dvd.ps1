# For the explicitly selected GitHub-hosted Windows job only.
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

function Check-GuestOutput([IO.Stream] $Stream, [string] $Token) {
    $limit = [Diagnostics.Stopwatch]::StartNew()
    $buffer = [byte[]]::new(4096)
    $text = [Text.StringBuilder]::new()
    while ($limit.Elapsed.TotalSeconds -lt 100) {
        $pending = $Stream.ReadAsync($buffer, 0, $buffer.Length)
        if (!$pending.Wait([Math]::Max(1, 100000 - [int]$limit.ElapsedMilliseconds))) {
            throw 'Timed out waiting for the guest serial port.'
        }
        $n = $pending.Result
        if (!$n) { break }
        $null = $text.Append([Text.Encoding]::ASCII.GetString($buffer, 0, $n))
        if ($text.Length -gt 128KB) { throw 'Unexpected serial output size.' }
    }
    # Pass only the transcript to the checker. Never print the console or pipe path.
    $text.ToString() | python -IB $media verify $Token
    if ($LASTEXITCODE) { throw 'The guest did not confirm the Hyper-V DVD.' }
}

function Start-DvdTest([string] $Folder, [string] $Image, [string] $Nonce) {
    $name = 'blasto-dvd-' + [guid]::NewGuid().ToString('N')
    $created = $null
    try {
        $created = New-VM -Name $name -Generation 2 -NoVHD -Path $Folder -MemoryStartupBytes 1GB
        if ($created.Generation -ne 2 -or $created.State -ne 'Off' -or
            $created.Name -cne $name -or !$created.Id) { throw 'Expected a fresh Generation 2 VM.' }
        Set-VM -VM $created -AutomaticCheckpointsEnabled $false -AutomaticStartAction Nothing -AutomaticStopAction TurnOff
        Get-VMNetworkAdapter -VM $created | Remove-VMNetworkAdapter -Confirm:$false
        $empty = @(Get-VMDvdDrive -VM $created)
        if ($empty.Count -gt 1 -or ($empty.Count -and $empty[0].Path)) {
            throw 'Unexpected optical media on a new guest.'
        }
        if ($empty.Count) { $empty[0] | Remove-VMDvdDrive -Confirm:$false }
        $dvd = Add-VMDvdDrive -VM $created -Path $Image -Passthru
        # This unsigned test affects only the new disposable guest. The host is unchanged.
        Set-VMFirmware -VM $created -EnableSecureBoot Off -FirstBootDevice $dvd
        Set-VMComPort -VMName $name -Number 1 -Path "\\.\pipe\$name"
        $drives = @(Get-VMDvdDrive -VM $created)
        if ((Get-VMHardDiskDrive -VM $created) -or (Get-VMNetworkAdapter -VM $created) -or
            $drives.Count -ne 1 -or $drives[0].Path -ne $Image -or
            (Get-VMFirmware -VM $created).SecureBoot -ne 'Off') {
            throw 'Expected only one test DVD, no hard drives and no network adapters.'
        }
        $port = [IO.Pipes.NamedPipeClientStream]::new('.', $name,
            [IO.Pipes.PipeDirection]::InOut, [IO.Pipes.PipeOptions]::Asynchronous)
        try {
            Start-VM -VM $created
            $port.Connect(25000)
            Check-GuestOutput $port $Nonce
        } finally { $port.Dispose() }
        $limit = [Diagnostics.Stopwatch]::StartNew()
        while ((Get-VM -Id $created.Id).State -ne 'Off') {
            if ($limit.Elapsed.TotalSeconds -gt 25) { throw 'The guest did not shut down.' }
            Start-Sleep -Milliseconds 250
        }
        Write-Output 'Generation 2 guest shut down on its own.'
    } finally {
        if ($null -ne $created -and $created.Name -ceq $name -and $created.Id) {
            $target = Get-VM -Id $created.Id
            if ($target.Name -cne $name) { throw 'Unexpected VM identity.' }
            if ($target.State -ne 'Off') { Stop-VM -VM $target -Force -TurnOff -Confirm:$false }
            Remove-VM -VM $target -Force -Confirm:$false
            Write-Output 'Removed the disposable test VM.'
        }
    }
}

if ($env:BLASTO_HOSTED -cne 'github-hosted' -or $env:RUNNER_OS -cne 'Windows' -or
    $env:GITHUB_EVENT_NAME -cne 'workflow_dispatch' -or $env:GITHUB_REF_TYPE -cne 'branch' -or
    $env:DVD_MODE -cnotin @('prepare', 'boot') -or
    ($env:DVD_MODE -ceq 'boot' -and $env:GITHUB_REF -cne 'refs/heads/main')) {
    throw 'Choose the manual Windows runner. Guest startup requires main.'
}
$media = Join-Path (Split-Path -Parent $PSScriptRoot) 'hyperv_media.py'
$folder = Join-Path $env:RUNNER_TEMP ([guid]::NewGuid().ToString('N'))
$null = New-Item -ItemType Directory -Path $folder
try {
    $token = [guid]::NewGuid().ToString('N')
    $iso = Join-Path $folder 'probe.iso'
    $sha = python -IB $media build $iso $token
    if ($LASTEXITCODE -or !$sha -or $sha -cnotmatch '\A[a-f0-9]{64}\z' -or
        (Get-FileHash -LiteralPath $iso -Algorithm SHA256).Hash -ne $sha) {
        throw 'Cannot verify the temporary DVD.'
    }
    $null = Get-VMHost -ErrorAction Stop
    Write-Output 'Checked the optical test image and local Hyper-V service.'
    if ($env:DVD_MODE -ceq 'boot') {
        Start-DvdTest $folder $iso $token
        if ((Get-FileHash -LiteralPath $iso -Algorithm SHA256).Hash -ne $sha) {
            throw 'The test DVD changed.'
        }
        Write-Output 'Verified the unchanged test DVD.'
    } else {
        Write-Output 'Preparation only. No VM was created or started.'
    }
} finally {
    Remove-Item -LiteralPath $folder -Recurse -Force
}
