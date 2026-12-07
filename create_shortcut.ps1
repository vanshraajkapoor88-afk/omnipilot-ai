$desktop = [Environment]::GetFolderPath('Desktop')
$wsh = New-Object -ComObject WScript.Shell
$shortcutPath = Join-Path $desktop "OmniPilot AI.lnk"
$shortcut = $wsh.CreateShortcut($shortcutPath)
$shortcut.TargetPath = Join-Path $PSScriptRoot "Start-AI.bat"
$shortcut.WorkingDirectory = $PSScriptRoot
$shortcut.Description = "OmniPilot AI - Windows System & Wi-Fi Controller"
$shortcut.IconLocation = "$env:SystemRoot\System32\shell32.dll,14"
$shortcut.Save()

Write-Output "Successfully updated shortcut to launch Start-AI.bat at: $shortcutPath"
