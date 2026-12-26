# Create a new disposable local repository. Never modifies an existing project.
$ErrorActionPreference = 'Stop'
$repo = Join-Path ([IO.Path]::GetTempPath()) ("cloudpilot-demo-" + [Guid]::NewGuid().ToString("N"))
$pair = Join-Path $PSScriptRoot 'pair.ps1'
function Invoke-DemoGit {
    git -c core.autocrlf=false -C $repo -c user.name=CloudPilot -c user.email=demo@example.invalid @args
    if ($LASTEXITCODE -ne 0) { throw 'Fixture Git command failed.' }
}
New-Item -ItemType Directory -Path $repo | Out-Null
Write-Host "Demo repository: $repo"
Invoke-DemoGit init -b main
Set-Content -LiteralPath (Join-Path $repo 'index.html') -Value '<h1>College demo | original main</h1>' -Encoding ascii
Invoke-DemoGit add index.html
Invoke-DemoGit commit -m 'Original site'
Invoke-DemoGit switch -q -c develop
Set-Content -LiteralPath (Join-Path $repo 'package.json') -Value '{"name":"demo","version":"1.0.0","scripts":{"start":"node server.js"}}' -Encoding ascii
Set-Content -LiteralPath (Join-Path $repo 'package-lock.json') -Value '{"name":"demo","version":"1.0.0","lockfileVersion":3,"requires":true,"packages":{"":{"name":"demo","version":"1.0.0"}}}' -Encoding ascii
Set-Content -LiteralPath (Join-Path $repo 'server.js') -Encoding ascii -Value @'
const http = require("node:http");
http.createServer((req,res) => {
  res.setHeader("Content-Type","application/json");
  res.end(JSON.stringify({message:"College demo | new API",time:new Date().toISOString()}));
}).listen(3000,"0.0.0.0");
'@
Invoke-DemoGit add package.json package-lock.json server.js
Invoke-DemoGit commit -m 'Add a dynamic endpoint'
Invoke-DemoGit switch -q main
& $pair $repo init
Write-Host "Inspect the snapshot at http://127.0.0.1:3100/local"
Write-Host "After testing, use the printed develop SHA with promote --tested."
Write-Host "Cleanup: .\scripts\pair.ps1 '$repo' clean"
