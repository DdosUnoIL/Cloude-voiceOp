# Clicks, by its visible name, a control of the window in front (Windows UI Automation). No AI involved.
# Prints OK, NOTFOUND or REFUSED. -Deny: names never clicked. -Generic: confirmation buttons, refused in
# editor windows (permission prompts) and when the window text matches -Deny.
param([Parameter(Mandatory)][string]$Name, [Parameter(Mandatory)][string]$Deny, [Parameter(Mandatory)][string]$Generic)
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
Add-Type -Namespace VO -Name Win -MemberDefinition @'
[DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
[DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
[DllImport("user32.dll")] public static extern void mouse_event(uint f, uint dx, uint dy, uint d, UIntPtr e);
[DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
'@
[void][VO.Win]::SetProcessDPIAware()
$auto = [System.Windows.Automation.AutomationElement]
$root = $auto::FromHandle([VO.Win]::GetForegroundWindow())
$types = 'Button', 'SplitButton', 'Hyperlink', 'MenuItem', 'TabItem', 'CheckBox', 'RadioButton', 'ListItem', 'TreeItem'
$conds = $types | ForEach-Object { New-Object System.Windows.Automation.PropertyCondition($auto::ControlTypeProperty, [System.Windows.Automation.ControlType]::$_) }
# classic desktop buttons reach this client as panes of class "...BUTTON..."
$conds += New-Object System.Windows.Automation.PropertyCondition($auto::ControlTypeProperty, [System.Windows.Automation.ControlType]::Pane)
$items = $root.FindAll('Descendants', (New-Object System.Windows.Automation.OrCondition([System.Windows.Automation.Condition[]]$conds))) |
    Where-Object { ($_.Current.ControlType -ne [System.Windows.Automation.ControlType]::Pane -or $_.Current.ClassName -match 'button') -and -not $_.Current.IsOffscreen -and $_.Current.IsEnabled -and $_.Current.Name }
$want = $Name.ToLower()
$clean = { param($e) ($e.Current.Name -replace '&', '' -replace '\s*\(.*\)$', '').Trim().ToLower() }   # "Salva (Ctrl+S)" -> "salva"
$hit = $items | Where-Object { (& $clean $_) -eq $want } | Select-Object -First 1
if (-not $hit -and $want.Length -ge 3) { $hit = $items | Where-Object { (& $clean $_).StartsWith($want) } | Sort-Object { $_.Current.Name.Length } | Select-Object -First 1 }
if (-not $hit -and $want.Length -ge 4) { $hit = $items | Where-Object { (& $clean $_).Contains($want) } | Sort-Object { $_.Current.Name.Length } | Select-Object -First 1 }
if (-not $hit) { 'NOTFOUND'; return }
$found = & $clean $hit
if ($found -match $Deny) { 'REFUSED'; return }
if ($found -match $Generic) {
    if ($root.Current.Name -match 'Visual Studio Code|Claude') { 'REFUSED'; return }
    $texts = $root.FindAll('Descendants', [System.Windows.Automation.Condition]::TrueCondition) | Where-Object {
        $_.Current.ControlType -eq [System.Windows.Automation.ControlType]::Text -or $_.Current.ClassName -match 'static' }
    if ($texts | Where-Object { $_.Current.Name -match $Deny }) { 'REFUSED'; return }
}
$pattern = $null
if ($hit.TryGetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern, [ref]$pattern)) { $pattern.Invoke() }
elseif ($hit.TryGetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern, [ref]$pattern)) { $pattern.Select() }
elseif ($hit.TryGetCurrentPattern([System.Windows.Automation.TogglePattern]::Pattern, [ref]$pattern)) { $pattern.Toggle() }
else {
    $r = $hit.Current.BoundingRectangle
    [void][VO.Win]::SetCursorPos([int]($r.X + $r.Width / 2), [int]($r.Y + $r.Height / 2))
    [VO.Win]::mouse_event(2, 0, 0, 0, [UIntPtr]::Zero)
    [VO.Win]::mouse_event(4, 0, 0, 0, [UIntPtr]::Zero)
}
'OK'
