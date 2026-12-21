"""Use the running v2rayN WPF client's own system proxy selector."""
import re
from .language import tr


def proxy_mode(text):
    text = text.strip(" .!").casefold()
    for mode, pattern in (
        ("set", r"(?:set|enable) (?:system )?proxy|(?:پروکسی|پراکسی)(?: سیستم)?(?: رو| را)? (?:ست|تنظیم|روشن|فعال) کن"),
        ("clear", r"(?:clear|disable) (?:system )?proxy|(?:پروکسی|پراکسی)(?: سیستم)?(?: رو| را)? (?:پاک|غیرفعال|خاموش|کلیر) کن"),
    ):
        if re.fullmatch(pattern, text):
            return mode
    return ""


def proxy_label(mode):
    if mode == "set":
        return tr("Set system proxy with v2rayN", "تنظیم پروکسی سیستم با v2rayN")
    return tr("Clear system proxy with v2rayN", "پاک کردن پروکسی سیستم با v2rayN")


SCRIPT = r"""
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
function Reply($code) {
    [pscustomobject]@{code=$code} | ConvertTo-Json -Compress
    exit 0
}
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
$apps = @(Get-Process -Name v2rayN -ErrorAction SilentlyContinue | Where-Object MainWindowHandle -ne 0)
if ($apps.Count -ne 1) { Reply 'proxy-window' }
$root = [Windows.Automation.AutomationElement]::FromHandle($apps[0].MainWindowHandle)
$id = [Windows.Automation.AutomationElement]::AutomationIdProperty
$combo = $root.FindFirst([Windows.Automation.TreeScope]::Descendants, [Windows.Automation.PropertyCondition]::new($id, 'cmbSystemProxy'))
if (!$combo -or $combo.Current.ProcessId -ne $apps[0].Id) { Reply 'proxy-window' }
switch ($env:JARVIS_PROXY_MODE) {
    'set' { $labels = @('Set system proxy','تنظیم پراکسی سیستم') }
    'clear' { $labels = @('Clear system proxy','پاک کردن پروکسی سیستم') }
    default { Reply 'proxy-unsupported' }
}
$container = $combo.GetCurrentPattern([Windows.Automation.ItemContainerPattern]::Pattern)
$name = [Windows.Automation.AutomationElement]::NameProperty
$matches = @(foreach ($label in $labels) {
    $item = $container.FindItemByProperty($null, $name, $label)
    if ($item -and $item.Current.ProcessId -eq $apps[0].Id) { $item }
})
if ($matches.Count -ne 1) { Reply 'proxy-unsupported' }
$choice = $matches[0].GetCurrentPattern([Windows.Automation.SelectionItemPattern]::Pattern)
if ($env:JARVIS_PROXY_INSPECT -eq '1') { Reply 'available' }
if (!$choice.Current.IsSelected) { $choice.Select() }
if ($choice.Current.IsSelected) { Reply 'ok' }
Reply 'proxy-unsupported'
"""
