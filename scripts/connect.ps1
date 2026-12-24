# Connects the Voice Operator add-on to a page in Firefox, Chrome or Edge, installing it first if missing.
# No AI involved: the program runs this by itself when you speak to an AI page that is not connected yet.
# -Here: the page you are looking at. Otherwise -Url is opened in -Browser. Firefox forgets the add-on on restart.
param([string]$Url = 'https://chatgpt.com', [switch]$Here, [string]$Browser = 'firefox', [int]$ProcessId)
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes, System.Windows.Forms
Add-Type -Namespace VO -Name Win -MemberDefinition @'
[DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
[DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int c);
[DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
[DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
[DllImport("user32.dll")] public static extern void keybd_event(byte k, byte s, uint f, UIntPtr e);
[DllImport("user32.dll")] public static extern IntPtr GetDlgItem(IntPtr h, int id);
[DllImport("user32.dll")] public static extern IntPtr SendMessage(IntPtr h, uint msg, IntPtr w, IntPtr l);
[DllImport("user32.dll", CharSet=CharSet.Auto)] public static extern int GetClassName(IntPtr h, System.Text.StringBuilder s, int n);
'@
$folder = (Resolve-Path "$PSScriptRoot\..\web\extension").Path
function Get-FrontProcess {
    [uint32]$id = 0
    [void][VO.Win]::GetWindowThreadProcessId([VO.Win]::GetForegroundWindow(), [ref]$id)
    Get-Process -Id $id
}
if ($Here) { $Browser = (Get-FrontProcess).ProcessName }
if ($Browser -notin 'firefox', 'chrome', 'msedge') { throw "Not a supported browser: $Browser" }
$target = if ($ProcessId) { Get-Process -Id $ProcessId }
          elseif ($Here) { Get-FrontProcess }
          else { Get-Process $Browser -ErrorAction SilentlyContinue | Where-Object MainWindowHandle -ne 0 | Select-Object -First 1 }
if (-not $target) { throw "$Browser is not running" }

function Test-Front {
    $front = Get-FrontProcess
    if ($front.Id -eq $target.Id) { return $true }
    # Chromium opens its file dialog from a helper process of the same browser
    $class = New-Object System.Text.StringBuilder 64
    [void][VO.Win]::GetClassName([VO.Win]::GetForegroundWindow(), $class, 64)
    $front.ProcessName -eq $Browser -and "$class" -eq '#32770'
}
function Test-Connected {
    $alive = "$env:LOCALAPPDATA\VoiceOperator\run\web.alive.$Browser"
    (Test-Path $alive) -and ((Get-Date) - (Get-Item $alive).LastWriteTime).TotalSeconds -lt 4
}
function Send-Keys($keys) {
    if (-not (Test-Front)) { throw 'The browser lost focus: stopped, nothing typed elsewhere' }
    [System.Windows.Forms.SendKeys]::SendWait($keys)
    Start-Sleep -Milliseconds 400
}
function Find-Element($name, $type, $seconds = 15) {
    $root = [System.Windows.Automation.AutomationElement]::FromHandle([VO.Win]::GetForegroundWindow())
    $cond = New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ControlTypeProperty, $type)
    for ($i = 0; $i -lt $seconds * 2; $i++) {
        $hit = $root.FindAll('Descendants', $cond) | Where-Object { $_.Current.Name -match $name } | Select-Object -First 1
        if ($hit) { return $hit }
        Start-Sleep -Milliseconds 500
    }
}

[VO.Win]::keybd_event(0x12, 0, 0, [UIntPtr]::Zero)   # Alt tap: allows SetForegroundWindow
[VO.Win]::keybd_event(0x12, 0, 2, [UIntPtr]::Zero)
if (-not (Test-Front)) {
    [void][VO.Win]::ShowWindow($target.MainWindowHandle, 9)
    [void][VO.Win]::SetForegroundWindow($target.MainWindowHandle)
}
Start-Sleep -Milliseconds 600

function Open-Address($address) {
    Set-Clipboard $address
    Send-Keys '^l'
    Send-Keys '^v'
    Send-Keys '{ENTER}'
}
function Invoke-Element($element) {
    $element.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke()
}

function Install-Firefox {
    Send-Keys '^t'
    Open-Address 'about:debugging#/runtime/this-firefox'
    $load = Find-Element '^(Carica componente aggiuntivo|Load Temporary)' ([System.Windows.Automation.ControlType]::Button)
    if (-not $load) { throw 'Load button not found' }
    Invoke-Element $load
    Start-Sleep -Milliseconds 1500
    Set-Clipboard "$folder\manifest.json"
    Send-Keys '^v'          # the file dialog opens with the name box focused
    Send-Keys '{ENTER}'
    # "Reload" exists only for temporary add-ons
    if (-not (Find-Element '^(Ricarica|Reload)$' ([System.Windows.Automation.ControlType]::Button) 15)) { throw 'Add-on not listed after loading' }
}

function Install-Chromium {
    [void][VO.Win]::ShowWindow($target.MainWindowHandle, 3)   # in a narrow window the developer switch is hidden
    Send-Keys '^t'
    Open-Address $(if ($Browser -eq 'msedge') { 'edge://extensions' } else { 'chrome://extensions' })
    $dev = Find-Element '^(Modalit. sviluppatore|Developer mode)' ([System.Windows.Automation.ControlType]::Button)
    if (-not $dev) { throw 'Developer mode switch not found' }
    $toggle = $dev.GetCurrentPattern([System.Windows.Automation.TogglePattern]::Pattern)
    if ($toggle.Current.ToggleState -ne 'On') { $toggle.Toggle(); Start-Sleep 1 }   # needed to load a local extension
    $load = Find-Element '^(Carica estensione|Carica pacchetto|Carica decompress|Load unpacked)' ([System.Windows.Automation.ControlType]::Button)
    if (-not $load) { throw 'Load unpacked button not found' }
    Invoke-Element $load
    Start-Sleep -Milliseconds 1500
    Set-Clipboard $folder
    Send-Keys '^v'
    # press the dialog's own OK button (id 1); with a full path the first press may only open the folder
    for ($i = 0; $i -lt 3; $i++) {
        $dialog = [VO.Win]::GetForegroundWindow()
        $class = New-Object System.Text.StringBuilder 64
        [void][VO.Win]::GetClassName($dialog, $class, 64)
        if ("$class" -ne '#32770') { break }
        [void][VO.Win]::SendMessage([VO.Win]::GetDlgItem($dialog, 1), 0x00F5, [IntPtr]::Zero, [IntPtr]::Zero)   # BM_CLICK
        Start-Sleep 1
    }
    Start-Sleep 3
}

$old = Get-Clipboard -Raw
try {
    if (-not $Here) {
        Send-Keys '^t'
        Open-Address $Url
        Start-Sleep 6
    }
    Send-Keys '%+o'         # the add-on's shortcut: does nothing if it is not installed
    Start-Sleep 3
    if (-not (Test-Connected)) {
        Send-Keys '{ESC}'   # closes a menu, if the browser used those keys for one
        if ($Browser -eq 'firefox') { Install-Firefox } else { Install-Chromium }
        Send-Keys '^w'      # close the settings tab: back to your page
        Start-Sleep 1
        Send-Keys '%+o'
        Start-Sleep 3
    }
    if (-not (Test-Connected)) { throw 'Add-on installed, but it is not talking to the program' }
    "OK: $Browser connected"
}
finally { if ($old) { Set-Clipboard $old } }
