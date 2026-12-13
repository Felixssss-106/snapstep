param([string[]]$Pages, [string]$Size = "1280,800")
# 用无头 Chrome 把预览页截成 PNG：powershell -File shoot.ps1 a-home.html "a-home.html?state=rec"
$chrome = "C:\Program Files\Google\Chrome\Application\chrome.exe"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$out = Join-Path $root "shots"
New-Item -ItemType Directory -Force -Path $out | Out-Null
$profile = Join-Path $env:TEMP "snapstep-shot-profile"
foreach ($item in $Pages) {
  $p = $item; $name = [IO.Path]::GetFileNameWithoutExtension($p)
  if ($p -match '\?') { $parts = $p -split '\?', 2; $name = [IO.Path]::GetFileNameWithoutExtension($parts[0]) + "-" + ($parts[1] -replace '[^a-zA-Z0-9]+', '-'); $p = $parts[0] }
  elseif ($p -match '#') { $parts = $p -split '#', 2; $name = [IO.Path]::GetFileNameWithoutExtension($parts[0]) + "-" + ($parts[1] -replace '[^a-zA-Z0-9]+', '-'); $p = $parts[0] }
  $url = "file:///" + ((Join-Path $root $item) -replace '\\', '/')
  $png = (Join-Path $out "$name.png") -replace '\\', '/'
  & $chrome --headless=new --disable-gpu --hide-scrollbars --force-device-scale-factor=1 --window-size=$Size --virtual-time-budget=4000 --user-data-dir="$profile" --screenshot="$png" $url 2>&1 | Out-Null
  Start-Sleep -Milliseconds 300
  if (Test-Path $png) { $len = (Get-Item $png).Length; "$name => ok ($len bytes)" } else { "$name => FAILED" }
}
