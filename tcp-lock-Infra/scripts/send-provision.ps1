[CmdletBinding(DefaultParameterSetName='File')]
param(
    [Parameter(Mandatory, ParameterSetName='File')][string] $FrameFile,
    [Parameter(Mandatory, ParameterSetName='Memory')][string] $FrameJson,
    [ValidatePattern('^COM[1-9][0-9]*$')][string] $Port = 'COM3',
    [switch] $Send,
    [switch] $Reset,
    [switch] $AllowPlaintextStorage
)
$ErrorActionPreference = 'Stop'
if ($PSCmdlet.ParameterSetName -eq 'File') {
    $file = Get-Item -LiteralPath $FrameFile
    $repo = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
    foreach ($root in @($repo, $env:OneDrive, $env:OneDriveConsumer, $env:OneDriveCommercial, (Join-Path $env:USERPROFILE 'OneDrive'))) {
        if ($root -and $file.FullName.StartsWith($root.TrimEnd('\') + '\', [StringComparison]::OrdinalIgnoreCase)) {
            throw 'Use a local configuration file outside Git and OneDrive.'
        }
    }
    if ($file.Length -gt 8192) { throw 'Frame file exceeds 8192 bytes.' }
    $FrameJson = Get-Content -Raw -Encoding UTF8 -LiteralPath $file.FullName
}
try {
    $config = $FrameJson | ConvertFrom-Json -ErrorAction Stop
    if ($config.ca_pem -is [string]) {
        $config.ca_pem = $config.ca_pem.Replace("`r", '').Trim() + "`n"
    }
    $frame = $config | ConvertTo-Json -Compress
} catch { throw 'Invalid provisioning JSON.' }
if ([Text.Encoding]::UTF8.GetByteCount($frame) -gt 8192) { throw 'Frame exceeds 8192 bytes.' }
if ($config.persist -eq $true -and -not $AllowPlaintextStorage) {
    throw 'Persistent provisioning requires separate approval and -AllowPlaintextStorage.'
}
if (-not $Send) {
    Write-Output 'Dry run: configuration checked; serial port was not opened.'
    return
}
$serial = [IO.Ports.SerialPort]::new($Port, 115200)
$serial.Encoding = [Text.UTF8Encoding]::new($false)
$serial.ReadTimeout = 500
try {
    $serial.Open()
    if ($Reset) {
        $serial.DtrEnable = $false
        $serial.RtsEnable = $true
        Start-Sleep -Milliseconds 150
        $serial.RtsEnable = $false
    }
    $end = [DateTime]::UtcNow.AddSeconds(130)
    $sent = $false
    while ([DateTime]::UtcNow -lt $end) {
        try { $line = $serial.ReadLine().Trim() } catch [TimeoutException] { continue }
        if ($line -eq 'USB_OVERRIDE_WINDOW') { $serial.WriteLine('BEGIN_PROVISION') }
        if ($line -eq 'USB_PROVISIONING_WINDOW' -and -not $sent) {
            # Send one UTF-8 line, in chunks small enough for the board UART receive buffer.
            $payload = [Text.Encoding]::UTF8.GetBytes($frame + "`n")
            for ($offset = 0; $offset -lt $payload.Length; $offset += 96) {
                $serial.Write($payload, $offset, [Math]::Min(96, $payload.Length - $offset))
                Start-Sleep -Milliseconds 15
            }
            $sent = $true
        }
        if ($line -in @('PROVISION_RAM','PROVISION_SAVED')) { Write-Output $line; return }
        if ($line -in @('PROVISION_INVALID','PROVISION_PERSIST_FAILED')) { throw $line }
    }
    throw 'Provisioning did not confirm; inspect filtered boot diagnostics.'
} finally { $serial.Dispose() }
