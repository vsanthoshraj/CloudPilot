# Local operator only. Paths resolve relative to the caller.
if ($args.Count -lt 2) { throw 'Usage: .\scripts\pair.ps1 REPOSITORY ACTION [BRANCH] [OPTIONS]' }
$repo = (Resolve-Path -LiteralPath $args[0] -ErrorAction Stop).Path
$arguments = $args[1..($args.Count-1)]
$api = Join-Path $PSScriptRoot '../apps/api'
uv run --locked --directory $api python ../builder/pair.py $repo @arguments
if ($LASTEXITCODE -ne 0) { throw "Local pair action failed ($LASTEXITCODE)" }
