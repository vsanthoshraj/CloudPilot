[CmdletBinding()]
param(
  [Parameter(Mandatory)][ValidatePattern('^[A-Za-z0-9-]+/[A-Za-z0-9_-][A-Za-z0-9_.-]*$')][string]$Repository,
  [Parameter(Mandatory)][ValidatePattern('^[a-f0-9]{40}$')][string]$Commit
)
$ErrorActionPreference = 'Stop'
# Only the generated static recipe is built. No supplied Dockerfiles or build commands.
$context = docker context show
if ($LASTEXITCODE -ne 0 -or $context -notin @('default','desktop-linux') -or $env:DOCKER_HOST -or $env:BUILDKIT_HOST) {
    throw 'Select a local Docker Desktop context.'
}
$endpoint = docker context inspect $context --format '{{.Endpoints.docker.Host}}'
if ($LASTEXITCODE -ne 0 -or $endpoint -notmatch '^(npipe:|unix:)') { throw 'A local Docker endpoint is required.' }
$dest = Join-Path ([IO.Path]::GetTempPath()) ('cp-static-' + [guid]::NewGuid().ToString('N'))
Push-Location (Join-Path $PSScriptRoot '../apps/api')
try {
    uv run --locked python -m cloudpilot.static_export $Repository $Commit $dest
    if ($LASTEXITCODE -ne 0) { throw 'Unable to prepare static files.' }
    $image = 'cloudpilot-static:' + [guid]::NewGuid().ToString('N')
    $public = Join-Path $dest 'public'
    docker buildx build --builder $context --network none --no-cache --load --tag $image --file (Join-Path $dest 'Dockerfile') $public
    if ($LASTEXITCODE -ne 0) { throw 'Static image build failed.' }
    try {
        $container = docker run --rm -d --cap-drop ALL --security-opt no-new-privileges --memory 128m --cpus 0.5 --pids-limit 60 --read-only --tmpfs /tmp -p 127.0.0.1::8080 $image
        if ($LASTEXITCODE -ne 0 -or $container -notmatch '^[a-f0-9]{64}$') { throw 'Failed to start test container.' }
        try {
            $address = docker port $container 8080/tcp
            if ($address -notmatch '^127\.0\.0\.1:\d+$') { throw 'Unexpected port mapping.' }
            $client = [Net.WebClient]::new()
            $client.Proxy = $null
            try {
                for ($attempt=0; $attempt -lt 20; $attempt++) {
                    try { $null = $client.DownloadData("http://$address/"); break }
                    catch { Start-Sleep -Milliseconds 300 }
                }
                $count = 0
                foreach ($file in Get-ChildItem -LiteralPath $public -File -Recurse) {
                    $relative = $file.FullName.Substring($public.Length + 1).Replace('\','/')
                    $url = "http://$address/" + (($relative.Split('/') | ForEach-Object { [Uri]::EscapeDataString($_) }) -join '/')
                    $bytes = $client.DownloadData($url)
                    $stream = [IO.MemoryStream]::new($bytes)
                    try {
                        if ((Get-FileHash -InputStream $stream).Hash -ne (Get-FileHash -LiteralPath $file.FullName).Hash) {
                            throw "Content mismatch for $relative"
                        }
                    } finally { $stream.Dispose() }
                    $count++
                }
                Write-Output "Verified $count files. Static export retained in $dest"
            } finally { $client.Dispose() }
        } finally { docker stop -t 2 $container | Out-Null }
    } finally { docker image rm $image | Out-Null }
} finally { Pop-Location }
