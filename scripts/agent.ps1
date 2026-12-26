# Start only for a trusted, local clone selected by the operator.
$ErrorActionPreference = 'Stop'
if (!$args.Count) {
    Add-Type -AssemblyName System.Windows.Forms
    $folder = New-Object System.Windows.Forms.FolderBrowserDialog
    $folder.Description = 'Select a trusted local Git repository for CloudPilot'
    try {
        if ($folder.ShowDialog() -ne [System.Windows.Forms.DialogResult]::OK) { return }
        $repo = $folder.SelectedPath
    } finally {
        $folder.Dispose()
    }
} else {
    $repo = (Resolve-Path -LiteralPath $args[0] -ErrorAction Stop).Path
}
$options = @()
if ($args.Count -gt 1) { $options = $args[1..($args.Count-1)] }
$api = Join-Path $PSScriptRoot '../apps/api'
uv run --locked --directory $api python ../builder/agent.py $repo @options
if ($LASTEXITCODE -ne 0) { throw 'Local agent exited. Check the connection and local project.' }
