$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$pythonCommand = Get-Command python.exe -CommandType Application -ErrorAction Stop | Select-Object -First 1
$pythonExecutable = [string]$pythonCommand.Path
if ([string]::IsNullOrWhiteSpace($pythonExecutable) -or !(Test-Path -LiteralPath $pythonExecutable -PathType Leaf)) {
    throw "Could not resolve the Python executable path from the GitHub Actions setup."
}
$validatorPath = Join-Path $root "tools/self_assessment_validator.py"
$runnerPath = Join-Path $root "tools/SelfAssessmentValidatorRunner.psm1"
$validAnswerPath = Join-Path $PSScriptRoot "fixtures/self_assessment_validator_valid.md"
$invalidAnswerPath = Join-Path ([System.IO.Path]::GetTempPath()) ("ivan-self-assessment-invalid-" + [guid]::NewGuid().ToString("N") + ".md")

Import-Module -Name $runnerPath -Force -ErrorAction Stop | Out-Null
try {
    $validResult = Invoke-IvanSelfAssessmentValidator -PythonExecutable $pythonExecutable -ValidatorPath $validatorPath -AssessmentPath $validAnswerPath
    if ($validResult.ExitCode -ne 0) {
        throw "Valid self-assessment fixture must exit 0; actual exit code: $($validResult.ExitCode). Output: $($validResult.StandardOutput) $($validResult.StandardError)"
    }
    if ($validResult.StandardOutput -notmatch "(?m)^PASS:") {
        throw "Valid self-assessment fixture did not produce the expected PASS output."
    }

    $invalidAnswer = (Get-Content -LiteralPath $validAnswerPath -Raw -Encoding UTF8).Replace(
        "2. Предметные знания",
        "2. Пропущенный раздел"
    )
    Set-Content -LiteralPath $invalidAnswerPath -Value $invalidAnswer -Encoding utf8
    $invalidResult = Invoke-IvanSelfAssessmentValidator -PythonExecutable $pythonExecutable -ValidatorPath $validatorPath -AssessmentPath $invalidAnswerPath
    if ($invalidResult.ExitCode -ne 1) {
        throw "Invalid self-assessment fixture must exit 1; actual exit code: $($invalidResult.ExitCode). Output: $($invalidResult.StandardOutput) $($invalidResult.StandardError)"
    }
    if ($invalidResult.StandardOutput -notmatch "(?m)^FAIL:") {
        throw "Invalid self-assessment fixture did not produce the expected FAIL output."
    }

    Write-Output "PASS: validator process exit codes preserved (valid=0, invalid=1)."
}
finally {
    Remove-Item -LiteralPath $invalidAnswerPath -Force -ErrorAction SilentlyContinue
}
