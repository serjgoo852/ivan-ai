param(
    [Parameter(Mandatory = $true)][string]$BuildBin,
    [Parameter(Mandatory = $true)][string]$OutputDir,
    [Parameter(Mandatory = $true)][string]$SourceCommit,
    [Parameter(Mandatory = $true)][string]$OpenSslBin,
    [Parameter(Mandatory = $true)][string]$OpenSslLicense
)

$ErrorActionPreference = "Stop"
$server = Join-Path $BuildBin "llama-server.exe"
if (!(Test-Path $server -PathType Leaf)) {
    throw "llama-server.exe not found: $server"
}

$runtimeDir = Join-Path $OutputDir "runtime"
if (Test-Path $OutputDir) {
    Remove-Item -Recurse -Force $OutputDir
}
New-Item -ItemType Directory -Force -Path $runtimeDir | Out-Null

Copy-Item -LiteralPath $server -Destination $runtimeDir
foreach ($dll in @("libssl-3-x64.dll", "libcrypto-3-x64.dll")) {
    $dependency = Join-Path $OpenSslBin $dll
    if (!(Test-Path $dependency -PathType Leaf)) { throw "Required OpenSSL runtime dependency is missing: $dependency" }
    Copy-Item -LiteralPath $dependency -Destination $runtimeDir
}
Get-ChildItem -LiteralPath $BuildBin -Filter "*.dll" -File | ForEach-Object {
    Copy-Item -LiteralPath $_.FullName -Destination $runtimeDir
}

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\llama.cpp")).Path
$licenseDir = Join-Path $runtimeDir "licenses"
New-Item -ItemType Directory -Force -Path $licenseDir | Out-Null
$rootLicense = Join-Path $repoRoot "LICENSE"
if (!(Test-Path $rootLicense -PathType Leaf)) { throw "llama.cpp/ggml LICENSE is missing" }
Copy-Item -LiteralPath $rootLicense -Destination (Join-Path $licenseDir "llama.cpp-and-ggml-MIT.txt")
if (!(Test-Path $OpenSslLicense -PathType Leaf)) { throw "OpenSSL license file is missing: $OpenSslLicense" }
Copy-Item -LiteralPath $OpenSslLicense -Destination (Join-Path $licenseDir "OpenSSL-LICENSE.txt")

$oldPath = $env:PATH
try {
    $env:PATH = "$env:SystemRoot\System32;$env:SystemRoot"
    $runtimeServer = Join-Path $runtimeDir "llama-server.exe"
    $help = & $runtimeServer --help 2>&1 | Out-String
    $helpExitCode = $LASTEXITCODE
    if ($helpExitCode -ne 0) {
        Write-Output "CLEAN_PATH_HELP_EXIT_CODE=$helpExitCode"
        Write-Output "CLEAN_PATH_HELP_OUTPUT_BEGIN"
        Write-Output $help
        Write-Output "CLEAN_PATH_HELP_OUTPUT_END"
        Write-Output "RUNTIME_DIRECTORY_CONTENTS:"
        Get-ChildItem -LiteralPath $runtimeDir -File | Select-Object Name, Length | Format-Table | Out-String | Write-Output
        throw "llama-server --help failed in a clean PATH"
    }
    foreach ($flag in @("--host", "--port", "--api-key", "--ctx-size")) {
        if ($help -notmatch [regex]::Escape($flag)) {
            throw "Bundled runtime does not expose required flag $flag"
        }
    }
}
finally {
    $env:PATH = $oldPath
}

$files = @(Get-ChildItem -LiteralPath $runtimeDir -Recurse -File | Sort-Object FullName)
$fileRecords = foreach ($file in $files) {
    $relative = $file.FullName.Substring($runtimeDir.Length).TrimStart("\", "/").Replace("\", "/")
    [ordered]@{
        path = $relative
        size_bytes = [int64]$file.Length
        sha256 = (Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
    }
}
$manifest = [ordered]@{
    schema_version = 1
    runtime_id = "llama.cpp-v1.1.0-windows-x64-cpu"
    version = "1.1.0"
    source_repository = "https://github.com/ggml-org/llama.cpp"
    source_commit = $SourceCommit
    target = "windows-x64"
    backend = "CPU"
    build_options = @(
        "GGML_NATIVE=OFF",
        "GGML_OPENMP=OFF",
        "BUILD_SHARED_LIBS=OFF",
        "CMAKE_MSVC_RUNTIME_LIBRARY=MultiThreaded"
    )
    license_files = @("licenses/llama.cpp-and-ggml-MIT.txt", "licenses/OpenSSL-LICENSE.txt")
    files = @($fileRecords)
}
$manifestPath = Join-Path $runtimeDir "runtime-manifest.json"
$manifest | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $manifestPath -Encoding utf8

$zipPath = Join-Path $OutputDir "ivan-llama-server-win-x64-cpu-v1.1.0.zip"
Compress-Archive -Path (Join-Path $runtimeDir "*") -DestinationPath $zipPath -CompressionLevel Optimal
$zipHash = (Get-FileHash -LiteralPath $zipPath -Algorithm SHA256).Hash.ToLowerInvariant()
$zipSize = (Get-Item -LiteralPath $zipPath).Length
Write-Output "RUNTIME_ZIP=$zipPath"
Write-Output "RUNTIME_SIZE_BYTES=$zipSize"
Write-Output "RUNTIME_SHA256=$zipHash"
Write-Output "RUNTIME_FILES=$($files.Count)"
