# Run only on a disposable Windows x64 account. Abort if personal data or a setup exists.
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$root = Split-Path $PSScriptRoot -Parent
$version = (Get-Content -LiteralPath "$root\VERSION" -Raw).Trim()
$dist = "$root\dist"
$setup = "$dist\JarvisSetup-$version-x64.exe"
$install = "$env:LOCALAPPDATA\Programs\JarvisDesktop\$version"
$profileDir = "$env:LOCALAPPDATA\JarvisDesktop"
$key = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\JarvisDesktop-$version"
$link = [IO.Path]::Combine([Environment]::GetFolderPath('Programs'), "Jarvis $version.lnk")
$startup = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run"
if ((Test-Path $profileDir) -or (Test-Path (Split-Path $install)) -or (Test-Path $key) -or
    (Test-Path $link) -or (Get-ItemProperty -Path $startup -Name JarvisDesktop -ErrorAction SilentlyContinue)) {
    throw 'Use a fresh disposable account with no Jarvis data or installations.'
}
function Invoke-JarvisTestProcess([string]$file, [string]$arguments, [int]$expected = 0) {
    $child = Start-Process -FilePath $file -ArgumentList $arguments -PassThru
    if (!$child.WaitForExit(120000)) { throw "Timeout running $file" }
    if ($child.ExitCode -ne $expected) { throw "$file exited with $($child.ExitCode), expected $expected" }
}
function Assert-JarvisFile([string]$file, [string]$contents) {
    if (!(Test-Path $file) -or (Get-Content -LiteralPath $file -Raw).Trim() -ne $contents) {
        throw "Unexpected file contents at $file"
    }
}
foreach ($line in Get-Content "$dist\Jarvis-$version-SHA256SUMS.txt") {
    $digest, $name = $line -split '  ', 2
    if ((Get-FileHash "$dist\$name" -Algorithm SHA256).Hash -ne $digest) { throw "Hash mismatch for $name" }
}
$work = Join-Path $env:TEMP ("Jarvis package test " + [guid]::NewGuid().ToString())
Expand-Archive -LiteralPath "$dist\Jarvis-$version-win-x64.zip" -DestinationPath $work
$portable = "$work\Jarvis-$version-win-x64"
$env:Path = "$env:SystemRoot\System32;$env:SystemRoot"
$env:PYTHONHOME = "$work\missing"
$env:PYTHONPATH = "$work\missing"
$env:QT_QPA_PLATFORM = "windows"
Invoke-JarvisTestProcess "$portable\Jarvis.exe" "--self-test"
Invoke-JarvisTestProcess "$portable\Jarvis.exe" "--unsupported" 64
Invoke-JarvisTestProcess $setup "/S"
Assert-JarvisFile "$install\app\VERSION" $version
if (!(Test-Path $link) -or (Get-ItemProperty $key).InstallLocation -ne $install) {
    throw 'Start menu or uninstall entry missing.'
}
Invoke-JarvisTestProcess "$install\Jarvis.exe" "--self-test"
Invoke-JarvisTestProcess $setup "/S" 80
# Exercise the optional worker bootstrap offline, without pip downloads or opening a device.
Invoke-JarvisTestProcess "$install\runtime\python.exe" "-I -m venv ""$work\temporary worker"""
Invoke-JarvisTestProcess "$work\temporary worker\Scripts\python.exe" "-I -m pip --version"
New-Item "$profileDir\voice-models" -ItemType Directory -Force | Out-Null
Set-Content "$profileDir\voice-models\preserve.txt" 'sample-model'
Set-Content "$install\local-file.txt" 'user-file'
$older = Join-Path (Split-Path $install) 'older-test'
New-Item $older -ItemType Directory | Out-Null
Set-Content "$older\VERSION" 'older-build'
if (!(Test-Path $startup)) { New-Item $startup -Force | Out-Null }
Set-ItemProperty $startup JarvisDesktop ('"' + $portable + '\Jarvis.exe"')
Invoke-JarvisTestProcess "$install\Uninstall.exe" "/S"
for ($i = 0; $i -lt 90 -and ((Test-Path $key) -or (Test-Path "$install\Uninstall.exe")); $i++) {
    Start-Sleep -Seconds 1
}
if ((Test-Path $key) -or (Test-Path $link) -or (Test-Path "$install\app") -or
    (Test-Path "$install\runtime") -or (Test-Path "$install\Jarvis.exe") -or (Test-Path "$install\Uninstall.exe")) {
    throw 'Uninstall left registered components or payload files.'
}
Assert-JarvisFile "$install\local-file.txt" 'user-file'
Assert-JarvisFile "$older\VERSION" 'older-build'
Assert-JarvisFile "$profileDir\voice-models\preserve.txt" 'sample-model'
if ((Get-ItemProperty $startup).JarvisDesktop -ne ('"' + $portable + '\Jarvis.exe"')) {
    throw 'Uninstall changed the sign-in target of another copy.'
}
Remove-ItemProperty $startup JarvisDesktop
Remove-Item -LiteralPath "$install\local-file.txt"
[IO.Directory]::Delete($install)
Invoke-JarvisTestProcess $setup "/S"
Invoke-JarvisTestProcess "$install\Jarvis.exe" "--self-test"
Set-ItemProperty $startup JarvisDesktop ('"' + $install + '\Jarvis.exe"')
Invoke-JarvisTestProcess "$install\Uninstall.exe" "/S"
for ($i = 0; $i -lt 90 -and (Test-Path $install); $i++) { Start-Sleep -Seconds 1 }
if ((Test-Path $install) -or (Test-Path $key) -or (Test-Path $link) -or
    (Get-ItemProperty -Path $startup -Name JarvisDesktop -ErrorAction SilentlyContinue)) {
    throw 'Second uninstall did not clean its own files or sign-in entry.'
}
Assert-JarvisFile "$older\VERSION" 'older-build'
Assert-JarvisFile "$profileDir\voice-models\preserve.txt" 'sample-model'
Invoke-JarvisTestProcess "$portable\Jarvis.exe" "--self-test"
Write-Host 'Windows package checks passed. Dispose of the test account.'
