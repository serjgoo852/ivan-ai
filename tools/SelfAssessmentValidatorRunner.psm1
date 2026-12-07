function Invoke-IvanSelfAssessmentValidator {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)][string]$PythonExecutable,
        [Parameter(Mandatory = $true)][string]$ValidatorPath,
        [Parameter(Mandatory = $true)][string]$AssessmentPath
    )

    foreach ($path in @($PythonExecutable, $ValidatorPath, $AssessmentPath)) {
        if (!(Test-Path -LiteralPath $path -PathType Leaf)) {
            throw "Self-assessment validator input does not exist: $path"
        }
    }

    $startInfo = [System.Diagnostics.ProcessStartInfo]::new()
    $startInfo.FileName = $PythonExecutable
    $startInfo.UseShellExecute = $false
    $startInfo.CreateNoWindow = $true
    $startInfo.RedirectStandardOutput = $true
    $startInfo.RedirectStandardError = $true
    $startInfo.ArgumentList.Add("-X")
    $startInfo.ArgumentList.Add("utf8")
    $startInfo.ArgumentList.Add($ValidatorPath)
    $startInfo.ArgumentList.Add($AssessmentPath)

    $process = [System.Diagnostics.Process]::new()
    $process.StartInfo = $startInfo
    try {
        if (-not $process.Start()) {
            throw "Could not start the Python self-assessment validator process."
        }

        $stdoutTask = $process.StandardOutput.ReadToEndAsync()
        $stderrTask = $process.StandardError.ReadToEndAsync()
        $process.WaitForExit()
        $stdout = $stdoutTask.GetAwaiter().GetResult()
        $stderr = $stderrTask.GetAwaiter().GetResult()

        return [pscustomobject]@{
            ExitCode = [int]$process.ExitCode
            StandardOutput = [string]$stdout
            StandardError = [string]$stderr
        }
    }
    finally {
        $process.Dispose()
    }
}

Export-ModuleMember -Function Invoke-IvanSelfAssessmentValidator
