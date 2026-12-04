$ErrorActionPreference = 'Stop'
$shiyeRoot = $PSScriptRoot
if (-not (Test-Path -LiteralPath (Join-Path $shiyeRoot 'dist/index.html'))) {
    throw '缺少 dist 构建，请先在项目目录执行 npm run build。'
}
$shiyePython = (Get-Command python -ErrorAction Stop).Source
$shiyePort = 18767
while ($shiyePort -lt 18777) {
    $shiyeUrl = "http://127.0.0.1:$shiyePort"
    try {
        $shiyeExisting = Invoke-WebRequest -Uri $shiyeUrl -UseBasicParsing -TimeoutSec 1
        if ($shiyeExisting.Content -match 'shiye-merged') {
            Start-Process $shiyeUrl
            exit
        }
    } catch {
        $shiyeSocket = New-Object System.Net.Sockets.TcpListener([System.Net.IPAddress]::Loopback, $shiyePort)
        try { $shiyeSocket.Start(); $shiyeSocket.Stop(); break }
        catch { $shiyeSocket.Stop() }
    }
    $shiyePort++
}
if ($shiyePort -ge 18777) { throw '预览端口已占用，请关闭先前预览后重试。' }
$shiyeDist = Join-Path $shiyeRoot 'dist'
$shiyeArguments = "-u -m http.server $shiyePort --bind 127.0.0.1 --directory `"$shiyeDist`""
Start-Process -FilePath $shiyePython -ArgumentList $shiyeArguments -WindowStyle Hidden -RedirectStandardOutput (Join-Path $shiyeRoot 'preview.log') -RedirectStandardError (Join-Path $shiyeRoot 'preview-error.log')
Start-Sleep -Seconds 2
$shiyeResponse = Invoke-WebRequest -Uri $shiyeUrl -UseBasicParsing -TimeoutSec 10
if ($shiyeResponse.StatusCode -eq 200) { Start-Process $shiyeUrl }
