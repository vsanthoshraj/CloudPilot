$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    if (!(Test-Path -LiteralPath '.env') -and !$env:CAMPUS_DB_PASSWORD) {
        $bytes = New-Object byte[] 32
        $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
        try { $rng.GetBytes($bytes) } finally { $rng.Dispose() }
        $password = [Convert]::ToBase64String($bytes)
        Set-Content -LiteralPath '.env' -Encoding ascii -Value "CAMPUS_DB_PASSWORD=$password"
    }
    docker compose up --build -d --wait
    if ($LASTEXITCODE) { throw 'Campus Seats did not start.' }
    docker compose port web 8080
} finally { Pop-Location }
