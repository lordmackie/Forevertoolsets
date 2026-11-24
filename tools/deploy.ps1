# Link (or with -Copy, copy) the addon into the WoW Forever AddOns folder on Windows (tools/deploy.sh is the Mac version).
#   powershell -File tools\deploy.ps1           folder link (junction): edits show up after /reload
#   powershell -File tools\deploy.ps1 -Copy     plain copy, if the client ignores linked addons
# Override the game folder with -Game "D:\Games\World of Warcraft\_forever_" or $env:WOW_FOREVER_DIR.
# The default game folder is under Program Files, so run it from an administrator PowerShell if access is denied.
param(
  [switch]$Copy,
  [string]$Game = $(if ($env:WOW_FOREVER_DIR) { $env:WOW_FOREVER_DIR } else { 'C:\Program Files (x86)\World of Warcraft\_forever_' })
)
$ErrorActionPreference = 'Stop'
$Src = Join-Path (Split-Path -Parent $PSScriptRoot) 'addon\ForeverToolset'
$AddOns = Join-Path $Game 'Interface\AddOns'
$Dest = Join-Path $AddOns 'ForeverToolset'

if (-not (Test-Path $AddOns)) { Write-Error "AddOns folder not found: $AddOns" }

if (Test-Path $Dest) {
  $item = Get-Item $Dest -Force
  if ($item.LinkType) { $item.Delete() }                      # remove the link only, never the linked source
  else { Remove-Item $Dest -Recurse -Force }
}

if ($Copy) {
  Copy-Item $Src $Dest -Recurse
  Write-Output "Copied to $Dest"
} else {
  New-Item -ItemType Junction -Path $Dest -Target $Src | Out-Null
  Write-Output "Linked $Dest -> $Src"
}
Write-Output 'New or renamed .toc files need a full client restart; Lua edits only need /reload.'
