#Requires -RunAsAdministrator
<#
.SYNOPSIS
  Windows Firewall rules for the Hëna dev server (TCP 5173): private networks and
  Tailscale only, never public networks.

.DESCRIPTION
  Creates (or recreates) two inbound allow rules in the group "Hena dev server":
    * "Hena dev 5173 (private LAN)": Private profile only, remote address = local subnet.
    * "Hena dev 5173 (Tailscale)":   only on the Tailscale adapter, from 100.64.0.0/10.
  No rule is created for the Public profile, so Windows' default inbound block
  applies there (the script verifies it). The rule is not bound to a program, so it
  covers Docker Desktop's port forwarder as well as `npm run dev`.

  Re-run after installing Tailscale to add the Tailscale rule. Safe to run repeatedly.

.PARAMETER MakePrivate
  Interface alias (e.g. "Ethernet" or "Wi-Fi") to mark as a Private network. Only do
  this for a network you trust, such as your home LAN.

.PARAMETER Remove
  Delete the Hëna rules and exit.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\windows\firewall-5173.ps1 -MakePrivate Ethernet
#>
param(
  [string]$MakePrivate,
  [switch]$Remove
)
$ErrorActionPreference = "Stop"
$Group = "Hena dev server"
$Port = 5173

Get-NetFirewallRule -Group $Group -ErrorAction SilentlyContinue | Remove-NetFirewallRule
if ($Remove) { Write-Host "Removed all '$Group' firewall rules."; exit 0 }

if ($MakePrivate) {
  Set-NetConnectionProfile -InterfaceAlias $MakePrivate -NetworkCategory Private
  Write-Host "Network '$MakePrivate' is now Private."
}

New-NetFirewallRule -Group $Group -DisplayName "Hena dev $Port (private LAN)" `
  -Description "Hena dev server for teammates on the local network. Private profile only." `
  -Direction Inbound -Action Allow -Protocol TCP -LocalPort $Port `
  -Profile Private -RemoteAddress LocalSubnet | Out-Null
Write-Host "[ OK ] Rule: TCP $Port from the local subnet, Private networks only."

$ts = Get-NetAdapter -ErrorAction SilentlyContinue |
  Where-Object { $_.InterfaceDescription -like "*Tailscale*" -or $_.Name -like "Tailscale*" } |
  Select-Object -First 1
if ($ts) {
  New-NetFirewallRule -Group $Group -DisplayName "Hena dev $Port (Tailscale)" `
    -Description "Hena dev server for teammates on the tailnet. Tailscale adapter only." `
    -Direction Inbound -Action Allow -Protocol TCP -LocalPort $Port `
    -Profile Any -InterfaceAlias $ts.Name -RemoteAddress 100.64.0.0/10 | Out-Null
  Write-Host "[ OK ] Rule: TCP $Port from 100.64.0.0/10 on adapter '$($ts.Name)' only."
  $tsProfile = (Get-NetConnectionProfile -InterfaceAlias $ts.Name -ErrorAction SilentlyContinue).NetworkCategory
  if ($tsProfile -eq "Public") {
    Write-Warning "The Tailscale network is categorized Public, so the public block rule below would stop it. Run: Set-NetConnectionProfile -InterfaceAlias '$($ts.Name)' -NetworkCategory Private"
  }
} else {
  Write-Warning "Tailscale adapter not found. Install Tailscale, sign in, then re-run this script."
}

# Explicit block on Public networks. In Windows Firewall a block rule overrides every
# allow rule, including broad ones such as Docker Desktop's "com.docker.backend.exe"
# (all ports, Public) that Windows creates when Docker is first allowed through.
New-NetFirewallRule -Group $Group -DisplayName "Hena dev $Port (block public)" `
  -Description "Never expose the Hena dev server on public networks." `
  -Direction Inbound -Action Block -Protocol TCP -LocalPort $Port -Profile Public | Out-Null
Write-Host "[ OK ] Rule: TCP $Port blocked on Public networks (overrides any allow rule)."

# --- Checks -----------------------------------------------------------------
$public = Get-NetFirewallProfile -Name Public
if ($public.Enabled -and $public.DefaultInboundAction -in @("Block", "NotConfigured")) {
  Write-Host "[ OK ] Public profile blocks inbound connections by default."
} else {
  Write-Warning "Public profile does not block inbound by default (Enabled=$($public.Enabled), DefaultInboundAction=$($public.DefaultInboundAction))."
}

$open = Get-NetFirewallRule -Direction Inbound -Enabled True -Action Allow |
  Where-Object { $_.Group -ne $Group -and ($_.Profile -match "Public|Any") } |
  Where-Object {
    $pf = $_ | Get-NetFirewallPortFilter
    ($pf.Protocol -in @("TCP", "Any")) -and (($pf.LocalPort -contains "$Port") -or ($pf.LocalPort -contains "Any"))
  } |
  Where-Object {
    $af = $_ | Get-NetFirewallApplicationFilter
    -not $af.Package -and ($af.Program -eq "Any" -or $af.Program -match "docker|wsl|vpnkit")
  }
if ($open) {
  Write-Host "[info] Broad allow rules on Public networks exist; the block rule above overrides them for port ${Port}:"
  $open | ForEach-Object { Write-Host ("         - " + $_.DisplayName + " (profile " + $_.Profile + ")") }
} else {
  Write-Host "[ OK ] No other rule opens port $Port to Public networks."
}

Get-NetConnectionProfile | ForEach-Object {
  if ($_.NetworkCategory -eq "Public") {
    Write-Warning ("Network '" + $_.InterfaceAlias + "' is Public, so LAN teammates cannot connect through it. " +
      "If it is your trusted home/office network, re-run with -MakePrivate '" + $_.InterfaceAlias + "'.")
  }
}

Get-NetFirewallRule -Group $Group | Format-Table DisplayName, Profile, Enabled, Action -AutoSize
