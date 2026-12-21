"""Native Windows media transport. Arguments are enumerated locally before launch."""
from .windows import WIN

POWERSHELL = WIN / "System32/WindowsPowerShell/v1.0/powershell.exe"
OPERATIONS = {"pause", "play", "next", "previous", "title"}
TARGETS = {"active", "soundcloud"}

SELECT_PLAYER = r"""
function Select-Player($current, $sessions) {
    if ($sessions.Count -eq 0) { return $current }
    if ($sessions.Count -eq 1) { return $sessions[0] }
    $playing = @($sessions | Where-Object { Is-Playing $_ })
    if ($playing.Count -eq 1) { return $playing[0] }
    if ($current -and (Is-Playing $current)) { return $current }
    if ($playing.Count -gt 1) { Reply 'choose-player' }
    if ($current -and (Has-Track $current)) { return $current }
    $queued = @($sessions | Where-Object { Has-Track $_ })
    if ($queued.Count -eq 1) { return $queued[0] }
    if ($queued.Count -gt 1) { Reply 'choose-player' }
    return $current
}
"""

SCRIPT = r"""
$ProgressPreference = 'SilentlyContinue'
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$managerType = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager,Windows.Media.Control,ContentType=WindowsRuntime]
$asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.IsGenericMethod -and $_.GetGenericArguments().Count -eq 1 -and
    $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
} | Select-Object -First 1
function Await-Operation($operation, $type) {
    $task = $asTask.MakeGenericMethod($type).Invoke($null, @($operation))
    if (-not $task.Wait(3500)) { throw 'Timeout' }
    return $task.Result
}
$manager = Await-Operation ($managerType::RequestAsync()) $managerType
function Reply($code, $title = '') {
    [pscustomobject]@{code=$code; title=$title} | ConvertTo-Json -Compress
    exit 0
}
function Is-Playing($player) {
    try { return $player.GetPlaybackInfo().PlaybackStatus.ToString() -eq 'Playing' }
    catch { return $false }
}
function Has-Track($player) {
    try {
        $type = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionMediaProperties,Windows.Media.Control,ContentType=WindowsRuntime]
        $props = Await-Operation ($player.TryGetMediaPropertiesAsync()) $type
        return [bool]$props.Title
    } catch { return $false }
}
""" + SELECT_PLAYER + r"""
if ($env:JARVIS_MEDIA_TARGET -eq 'soundcloud') {
    $ids = @(Get-StartApps | Where-Object { $_.Name -eq 'SoundCloud' } | ForEach-Object AppID)
    $matches = @($manager.GetSessions() | Where-Object { $ids -contains $_.SourceAppUserModelId })
    if ($matches.Count -gt 1) { Reply 'ambiguous' }
    $session = $matches | Select-Object -First 1
} else {
    $session = Select-Player ($manager.GetCurrentSession()) @($manager.GetSessions())
}
if (!$session) { Reply 'missing' }
$status = $session.GetPlaybackInfo().PlaybackStatus.ToString()
switch ($env:JARVIS_MEDIA_OP) {
    'pause' {
        if ($status -eq 'Paused') { Reply 'ok' }
        $op = $session.TryPauseAsync()
    }
    'play' {
        if ($status -eq 'Playing') { Reply 'ok' }
        $op = $session.TryPlayAsync()
    }
    'next' { $op = $session.TrySkipNextAsync() }
    'previous' { $op = $session.TrySkipPreviousAsync() }
    'title' {
        $type = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionMediaProperties,Windows.Media.Control,ContentType=WindowsRuntime]
        $props = Await-Operation ($session.TryGetMediaPropertiesAsync()) $type
        if (!$props.Title) { Reply 'no-title' }
        Reply 'ok' $props.Title
    }
    default { Reply 'unsupported' }
}
if (Await-Operation $op ([bool])) { Reply 'ok' }
Reply 'unsupported'
"""


def arguments(target, operation):
    if target not in TARGETS or operation not in OPERATIONS:
        raise ValueError("Unknown media operation")
    return ["-NoLogo", "-NoProfile", "-NonInteractive", "-Command", SCRIPT]
