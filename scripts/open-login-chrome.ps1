# Launch a clean, isolated Google Chrome window for Google Maps / Uber Eats / DoorDash login.
# Uses data/raw/.browser_profile (gitignored) so it never touches your personal Chrome profile.
# After signing in / completing verification, simply close this Chrome window.

$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
$ProfileDir = Join-Path $RepoRoot "data\raw\.browser_profile"
New-Item -ItemType Directory -Path $ProfileDir -Force | Out-Null

$ChromeCandidates = @(
    "C:\Program Files\Google\Chrome\Application\chrome.exe",
    "C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe"
)
$ChromeExe = $ChromeCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $ChromeExe) {
    Write-Error "Google Chrome not found."
    exit 1
}

Write-Host "Opening isolated Chrome profile: $ProfileDir"
Write-Host "1. Tab 1 (Google Maps): Sign in to Google to unlock Menu tab, Menu photos & full reviews."
Write-Host "2. Tab 2 (Uber Eats AU): Complete verification & set delivery address to Kingsford NSW 2032."
Write-Host "3. Tab 3 (DoorDash AU): Open a store & complete verification if prompted."
Write-Host "Close this Chrome window when done, then tell Antigravity."

& $ChromeExe `
    "--user-data-dir=$ProfileDir" `
    "--no-first-run" `
    "--no-default-browser-check" `
    "https://www.google.com/maps/search/restaurants+in+Kingsford+NSW+2032/@-33.9226,151.2269,15z?hl=en" `
    "https://www.ubereats.com/au" `
    "https://www.doordash.com/en-AU/food-delivery/kingsford-nsw-restaurants/"
