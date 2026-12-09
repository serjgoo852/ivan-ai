param(
  [Parameter(Mandatory=$true)][string]$Runtime,
  [Parameter(Mandatory=$true)][string]$Model,
  [Parameter(Mandatory=$true)][string]$Sha256,
  [ValidateSet("gemma-acceptance","gemma4-live-conversation","gemma4-math-diagnostic","gemma4-conditions-knowledge","gemma4-code-generation","gemma4-xlsx-analysis","phi4-mini-acceptance","gemma-q5-acceptance","vikhr-acceptance")][string]$Scenario = "gemma-acceptance",
  [string]$ModelDisplayName = "Gemma 3 4B IT Q4_K_M",
  [int]$ModelContextCapacity = 131072,
  [string]$FixturePath = "tests/fixtures/phi4_mini_acceptance_46.json",
  [string]$TranscriptFileName = "gemma-acceptance-results.json",
  [string]$VideoFileName = "ivan-ai-real-gemma3-4b-gui.mp4",
  [ValidateRange(0.0,2.0)][double]$Temperature = 0.35,
  [ValidateRange(0.0,1.0)][double]$MinP = 0.05,
  [string]$RuntimeDisplayName = "llama.cpp v1.1.0",
  [string]$SystemPromptFilePath = "",
  [ValidateRange(512,40960)][int]$ContextSize = 16384,
  [ValidateRange(1,40959)][int]$MaxOutputTokens = 4096,
  [ValidateRange(1,45)][int]$ResponseTimeoutMinutes = 8,
  [ValidateRange(1,512)][int]$TopK = 64,
  [ValidateRange(0.0,1.0)][double]$TopP = 0.95,
  [ValidateRange(0.0,10.0)][double]$RepeatPenalty = 1.0,
  [ValidateSet("auto","on","off")][string]$FlashAttention = "auto",
  [switch]$UsePhysicalCpuCores
)

$ErrorActionPreference = "Stop"
# Keep every child Python process on UTF-8, independent of the runner console code page.
$env:PYTHONIOENCODING = "utf-8"
$env:PYTHONUTF8 = "1"
$root = (Get-Location).Path
$evidence = Join-Path $root "real-model-gui-evidence"
New-Item -ItemType Directory -Force -Path $evidence | Out-Null
$video = Join-Path $evidence $VideoFileName
$diagnostics = Join-Path $evidence "ivan-real-model-diagnostics.txt"
$report = Join-Path $evidence "run-details.txt"
$app = $null
$recorder = $null
$childPid = $null

function Write-Report([string]$line) {
  $line | Tee-Object -FilePath $report -Append
}

try {
  if (!(Test-Path $Runtime -PathType Leaf)) { throw "llama-server runtime not found: $Runtime" }
  if (!(Test-Path $Model -PathType Leaf)) { throw "Selected local model file not found: $Model" }
  $actualHash = (Get-FileHash -Path $Model -Algorithm SHA256).Hash.ToLowerInvariant()
  if ($actualHash -ne $Sha256.ToLowerInvariant()) { throw "Model SHA-256 mismatch before GUI packaging." }

  python -m pip install --disable-pip-version-check -r requirements.txt
  if ($LASTEXITCODE -ne 0) { throw "Application runtime dependencies could not be installed for packaged GUI." }
  python -m pip install --disable-pip-version-check "pyinstaller>=6.10,<7"
  if ($LASTEXITCODE -ne 0) { throw "PyInstaller could not be installed for packaged GUI." }
  $dictionaryRevision = "79195b017e6d70151337856c59e7d13d311d6630"
  $dictionaryBase = "https://raw.githubusercontent.com/LibreOffice/dictionaries/$dictionaryRevision/ru_RU"
  $dictionaryDir = Join-Path $root "data/dictionaries"
  New-Item -ItemType Directory -Force -Path $dictionaryDir | Out-Null
  Invoke-WebRequest "$dictionaryBase/ru_RU.aff" -OutFile (Join-Path $dictionaryDir "ru_RU.aff")
  Invoke-WebRequest "$dictionaryBase/ru_RU.dic" -OutFile (Join-Path $dictionaryDir "ru_RU.dic")
  $affBlob = (git hash-object (Join-Path $dictionaryDir "ru_RU.aff")).Trim()
  $dicBlob = (git hash-object (Join-Path $dictionaryDir "ru_RU.dic")).Trim()
  if ($affBlob -ne "b6bef6d261914c579542b59c89dd03b83ae5927c") { throw "Russian .aff Git blob mismatch: $affBlob" }
  if ($dicBlob -ne "e5cfd3614c2303be12da481198b5d914e592da9c") { throw "Russian .dic Git blob mismatch: $dicBlob" }
  Invoke-WebRequest "$dictionaryBase/README_ru_RU.txt" -OutFile (Join-Path $dictionaryDir "README_ru_RU.txt")
  $spyllsLicenseUrl = "https://raw.githubusercontent.com/zverok/spylls/9a0d201c4c375ef02205164013c1650980f7dad1/LICENSE"
  $spyllsLicensePath = Join-Path $dictionaryDir "SPYLLS-MPL-2.0-LICENSE.txt"
  Invoke-WebRequest $spyllsLicenseUrl -OutFile $spyllsLicensePath
  $spyllsLicenseBlob = (git hash-object $spyllsLicensePath).Trim()
  if ($spyllsLicenseBlob -ne "a612ad9813b006ce81d1ee438dd784da99a54007") { throw "Spylls license blob mismatch: $spyllsLicenseBlob" }
  Write-Report "Pinned Russian Hunspell dictionary fetched and verified."
  python -X utf8 -c "from app.ivan_ai.russian_orthography import RussianOrthographyChecker; c=RussianOrthographyChecker('data/dictionaries'); d=c._load(); words=['вода','трава','солнце','сердце','лестница','семя','семья']; missing=[w for w in words if not d.lookup(w)]; print('Russian Hunspell parser coverage:', words); assert not missing, missing"
  if ($LASTEXITCODE -ne 0) { throw "Spylls failed to load or validate the pinned Russian dictionary." }
  pyinstaller --noconfirm --clean --windowed --name IvanAI --add-data "ui;ui" --add-data "data/dictionaries;data/dictionaries" --collect-all spylls --collect-all webview run_ivan_ai.py
  if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed with exit code $LASTEXITCODE" }

  $runtimeDir = Split-Path -Parent (Resolve-Path $Runtime)
  $dataRoot = Join-Path $root "dist/IvanAI/_internal"
  $managedDir = Join-Path $dataRoot "local-model"
  New-Item -ItemType Directory -Force -Path $managedDir | Out-Null
  Copy-Item -LiteralPath (Resolve-Path $Runtime) -Destination (Join-Path $managedDir "llama-server.exe") -Force
  Get-ChildItem -LiteralPath $runtimeDir -Filter "*.dll" -File | Copy-Item -Destination $managedDir -Force
  $modelFile = Split-Path -Leaf (Resolve-Path $Model)
  Copy-Item -LiteralPath (Resolve-Path $Model) -Destination (Join-Path $managedDir $modelFile) -Force

  $env:IVAN_AI_DATA_ROOT = $dataRoot
  $env:IVAN_AI_LOCAL_RUNTIME = "local-model/llama-server.exe"
  $env:IVAN_AI_LOCAL_MODEL = "local-model/$modelFile"
  $env:IVAN_AI_LOCAL_MODEL_SHA256 = $actualHash
  if ($MaxOutputTokens -gt $ContextSize) { throw "MaxOutputTokens must not exceed ContextSize." }
  # Defaults preserve the established cross-model acceptance profile; model-specific tests override them explicitly.
  $env:IVAN_AI_LOCAL_CONTEXT_SIZE = [string]$ContextSize
  $env:IVAN_AI_LOCAL_MAX_OUTPUT_TOKENS = [string]$MaxOutputTokens
  $temperatureText = $Temperature.ToString("0.00", [Globalization.CultureInfo]::InvariantCulture)
  $topKText = [string]$TopK
  $topPText = $TopP.ToString("0.00", [Globalization.CultureInfo]::InvariantCulture)
  $minPText = $MinP.ToString("0.00", [Globalization.CultureInfo]::InvariantCulture)
  $repeatPenaltyText = $RepeatPenalty.ToString("0.00", [Globalization.CultureInfo]::InvariantCulture)
  $env:IVAN_AI_LOCAL_TEMPERATURE = $temperatureText
  $env:IVAN_AI_LOCAL_TOP_K = $topKText
  $env:IVAN_AI_LOCAL_TOP_P = $topPText
  $env:IVAN_AI_LOCAL_MIN_P = $minPText
  $env:IVAN_AI_LOCAL_REPEAT_PENALTY = $repeatPenaltyText
  $env:IVAN_AI_LOCAL_SEED = "42"
  $physicalCoreCount = $null
  if ($UsePhysicalCpuCores) {
    $physicalCoreCount = [int](Get-CimInstance Win32_Processor | Measure-Object -Property NumberOfCores -Sum).Sum
    if ($physicalCoreCount -lt 1) { throw "Could not determine physical CPU core count for llama.cpp." }
    $env:LLAMA_ARG_THREADS = [string]$physicalCoreCount
  } else {
    Remove-Item Env:LLAMA_ARG_THREADS -ErrorAction SilentlyContinue
  }
  $env:LLAMA_ARG_FLASH_ATTN = $FlashAttention
  if (![string]::IsNullOrWhiteSpace($SystemPromptFilePath)) {
    $systemPromptPath = Join-Path $root $SystemPromptFilePath
    if (!(Test-Path -LiteralPath $systemPromptPath -PathType Leaf)) { throw "Test system prompt file is missing: $systemPromptPath" }
    $testSystemPrompt = Get-Content -LiteralPath $systemPromptPath -Raw -Encoding UTF8
    if ([string]::IsNullOrWhiteSpace($testSystemPrompt)) { throw "Test system prompt file is empty." }
    $env:IVAN_AI_CI_SYSTEM_PROMPT = $testSystemPrompt.Trim()
  } else {
    Remove-Item Env:IVAN_AI_CI_SYSTEM_PROMPT -ErrorAction SilentlyContinue
  }
  Write-Report "Generation budget: context=$ContextSize tokens, output=$MaxOutputTokens tokens; selected model context capacity is $ModelContextCapacity tokens."
  $threadProfile = if ($null -ne $physicalCoreCount) { [string]$physicalCoreCount } else { "llama.cpp default" }
  Write-Report "CPU profile: GPU offload=0; physical CPU threads=$threadProfile; Flash Attention=$FlashAttention."
  Write-Report "Acceptance sampling profile: temperature=$temperatureText; seed=42; top_k=$topKText; top_p=$topPText; min_p=$minPText; repeat_penalty=$repeatPenaltyText."
  $env:IVAN_AI_CI_EXPECTED_CHAT_ANSWER = ""
  $env:IVAN_AI_CI_VERBOSE_DIAGNOSTICS = "1"
  # Capture the child runtime output only in this hosted CI diagnostic run.
  $env:IVAN_AI_CI_CAPTURE_SERVER_OUTPUT = "1"
  $env:IVAN_AI_DIAGNOSTICS_FILE = $diagnostics
  Remove-Item $diagnostics -Force -ErrorAction SilentlyContinue

  Add-Type -AssemblyName System.Windows.Forms
  Add-Type @"
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Text;
public static class IvanRealModelWindow {
  public delegate bool EnumWindowsProc(IntPtr hWnd, IntPtr lParam);
  [DllImport("user32.dll")] public static extern bool EnumWindows(EnumWindowsProc callback, IntPtr lParam);
  [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint processId);
  [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr hWnd);
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr hWnd, int command);
  [DllImport("kernel32.dll")] public static extern IntPtr GetConsoleWindow();
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr hWnd, out RECT rect);
  [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
  [DllImport("user32.dll")] public static extern void mouse_event(uint flags, uint dx, uint dy, uint data, UIntPtr extra);
  [StructLayout(LayoutKind.Sequential)] public struct RECT { public int Left, Top, Right, Bottom; }
  public static IntPtr FindForPid(uint targetPid) {
    IntPtr found = IntPtr.Zero;
    EnumWindows((h, p) => {
      if (!IsWindowVisible(h)) return true;
      uint pid; GetWindowThreadProcessId(h, out pid);
      if (pid == targetPid) { found = h; return false; }
      return true;
    }, IntPtr.Zero);
    return found;
  }
}
"@

  $ffmpegCommand = Get-Command ffmpeg.exe -CommandType Application -ErrorAction Stop | Select-Object -First 1
  $ffmpeg = [string]$ffmpegCommand.Path
  if ([string]::IsNullOrWhiteSpace($ffmpeg) -or !(Test-Path -LiteralPath $ffmpeg -PathType Leaf)) { throw "Could not resolve the FFmpeg executable path." }
  $ffprobeCommand = Get-Command ffprobe.exe -CommandType Application -ErrorAction Stop | Select-Object -First 1
  $ffprobe = [string]$ffprobeCommand.Path
  if ([string]::IsNullOrWhiteSpace($ffprobe) -or !(Test-Path -LiteralPath $ffprobe -PathType Leaf)) { throw "Could not resolve the FFprobe executable path." }
  $console = [IvanRealModelWindow]::GetConsoleWindow()
  if ($console -ne [IntPtr]::Zero) { [void][IvanRealModelWindow]::ShowWindow($console, 0) }
  if (!(Test-Path (Join-Path $root "dist/IvanAI/_internal/data/dictionaries/ru_RU.aff"))) { throw "Packaged Russian .aff dictionary is missing." }
  if (!(Test-Path (Join-Path $root "dist/IvanAI/_internal/data/dictionaries/ru_RU.dic"))) { throw "Packaged Russian .dic dictionary is missing." }
  $appPath = Join-Path $root "dist/IvanAI/IvanAI.exe"
  $app = Start-Process -FilePath $appPath -PassThru
  Write-Report "Packaged Ivan AI PID: $($app.Id)"
  Write-Report "Runtime: $RuntimeDisplayName; model: $modelFile; SHA-256 verified."
  Write-Report "The runtime and model are test-only files under dist/IvanAI/_internal/local-model."

  $window = [IntPtr]::Zero
  for ($i = 0; $i -lt 30 -and $window -eq [IntPtr]::Zero; $i++) {
    Start-Sleep -Seconds 1
    $window = [IvanRealModelWindow]::FindForPid([uint32]$app.Id)
  }
  if ($window -eq [IntPtr]::Zero) { throw "Could not locate packaged Ivan AI window by PID." }
  [void][IvanRealModelWindow]::ShowWindow($window, 3)
  if (-not [IvanRealModelWindow]::SetForegroundWindow($window)) { throw "Could not focus Ivan AI window." }

  $uiReady = $false
  for ($i = 1; $i -le 30; $i++) {
    if (Test-Path $diagnostics) {
      $diagnosticText = Get-Content $diagnostics -Raw
      if ($diagnosticText -match "IvanBridge.app_status completed") { $uiReady = $true; break }
    }
    Start-Sleep -Seconds 1
  }
  if (-not $uiReady) { throw "Packaged UI did not complete app_status handshake." }

  # Start capture only after the packaged window is ready and foregrounded.
  # This avoids recording the runner console and the pre-launch desktop.
  Start-Sleep -Seconds 1
  $recorderArgs = @("-y", "-hide_banner", "-loglevel", "warning", "-f", "gdigrab", "-framerate", "12", "-i", "desktop", "-an", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", $video)
  $recorderInfo = [System.Diagnostics.ProcessStartInfo]::new()
  $recorderInfo.FileName = $ffmpeg
  $recorderInfo.UseShellExecute = $false
  $recorderInfo.CreateNoWindow = $true
  $recorderInfo.RedirectStandardInput = $true
  foreach ($argument in $recorderArgs) { [void]$recorderInfo.ArgumentList.Add([string]$argument) }
  $recorder = [System.Diagnostics.Process]::new()
  $recorder.StartInfo = $recorderInfo
  if (-not $recorder.Start()) { throw "Could not start FFmpeg desktop recorder." }
  Start-Sleep -Seconds 1

  Add-Type -AssemblyName System.Drawing
  $bounds = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
  $bitmap = New-Object System.Drawing.Bitmap($bounds.Width, $bounds.Height)
  $graphics = [System.Drawing.Graphics]::FromImage($bitmap)
  $graphics.CopyFromScreen($bounds.Location, [System.Drawing.Point]::Empty, $bounds.Size)
  $bitmap.Save((Join-Path $evidence "ivan-before-real-chat.png"), [System.Drawing.Imaging.ImageFormat]::Png)
  $graphics.Dispose()
  $bitmap.Dispose()

  $rect = New-Object IvanRealModelWindow+RECT
  if (-not [IvanRealModelWindow]::GetWindowRect($window, [ref]$rect)) { throw "Could not read Ivan AI window bounds." }
  Write-Report "Window bounds: left=$($rect.Left), top=$($rect.Top), right=$($rect.Right), bottom=$($rect.Bottom); message composer receives initial focus from the UI, and each send uses the Enter key."
  [void][IvanRealModelWindow]::SetForegroundWindow($window)
  Start-Sleep -Milliseconds 500
  $examFixture = Join-Path $root $FixturePath
  if (!(Test-Path $examFixture -PathType Leaf)) { throw "School exam fixture is missing: $examFixture" }
  $prompts = @(Get-Content -LiteralPath $examFixture -Raw -Encoding UTF8 | ConvertFrom-Json)
  $expectedTurnCount = switch ($FixturePath) {
    "tests/fixtures/gemma4_live_conversation_6_tasks.json" { 1 }
    "tests/fixtures/gemma4_math_diagnostic_4_tasks.json" { 4 }
    "tests/fixtures/gemma4_conditions_knowledge_10_checks.json" { 1 }
    "tests/fixtures/gemma4_code_generation_5_tasks.json" { 5 }
    "real-model-gui-evidence/gemma4_excel_prompt.json" { 4 }
    "tests/fixtures/gemma_acceptance_34.json" { 34 }
    "tests/fixtures/phi4_mini_acceptance_46.json" { 46 }
    default { throw "Unregistered acceptance fixture: $FixturePath" }
  }
  if ($prompts.Count -ne $expectedTurnCount) { throw "Expected exactly $expectedTurnCount acceptance turns; found $($prompts.Count)." }
  $expectedCategories = if ($FixturePath -eq "real-model-gui-evidence/gemma4_excel_prompt.json") {
    @{ "Excel: чтение и поиск" = 1; "Excel: расчёты" = 1; "Excel: исправление значения" = 1; "Excel: запись формулы" = 1 }
  } elseif ($FixturePath -eq "tests/fixtures/gemma4_code_generation_5_tasks.json") {
    @{ "Программирование: написание и отладка" = 5 }
  } elseif ($FixturePath -eq "tests/fixtures/gemma4_conditions_knowledge_10_checks.json") {
    @{ "Контрольный тест: достаточность условий и работа со знаниями" = 1 }
  } elseif ($expectedTurnCount -eq 1) {
    @{ "Комплексный тест" = 1 }
  } elseif ($FixturePath -eq "tests/fixtures/gemma4_math_diagnostic_4_tasks.json") {
    @{ "Математика: отдельная диагностика" = 4 }
  } elseif ($expectedTurnCount -eq 34) {
    @{
      "Логика и рассуждение" = 5
      "Живое общение и юмор" = 5
      "Знания и факты" = 5
      "Диалог и память контекста" = 5
      "Практические задачи" = 4
      "Следование инструкциям" = 5
      "Стресс-тесты" = 5
    }
  } else {
    @{
      "Логика и рассуждение" = 5
      "Живое общение и юмор" = 5
      "Знания и факты" = 5
      "Диалог и память контекста" = 5
      "Практические задачи" = 4
      "Следование инструкциям" = 5
      "Стресс-тесты" = 5
      "Русский язык" = 4
      "Английский язык" = 4
      "Переключение языков и понимание" = 4
    }
  }
  foreach ($category in $expectedCategories.Keys) {
    $actualCount = @($prompts | Where-Object { $_.Category -eq $category }).Count
    if ($actualCount -ne $expectedCategories[$category]) { throw "Category $category expected $($expectedCategories[$category]) turns; found $actualCount." }
  }
  foreach ($test in $prompts) {
    if ([string]::IsNullOrWhiteSpace($test.Prompt) -or [string]::IsNullOrWhiteSpace($test.ReviewFocus)) { throw "Every test turn must have a prompt and review focus." }
  }
  $names = @($prompts | Select-Object -ExpandProperty Name)
  if (($names | Select-Object -Unique).Count -ne $expectedTurnCount) { throw "Acceptance turn names must be unique." }
  Write-Report "Selected acceptance suite: exactly $expectedTurnCount user-provided turns; fixture-specific category contract verified."
  Write-Report "Selected real-model GUI scenario: $Scenario"
  Write-Report "Manual review rubric: speed (tokens/sec), coherence, human style, factual hallucinations, instruction/format compliance."

  function Save-ScreenEvidence([string]$name) {
    $screenBounds = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
    $capture = New-Object System.Drawing.Bitmap($screenBounds.Width, $screenBounds.Height)
    $captureGraphics = [System.Drawing.Graphics]::FromImage($capture)
    $captureGraphics.CopyFromScreen($screenBounds.Location, [System.Drawing.Point]::Empty, $screenBounds.Size)
    $capture.Save((Join-Path $evidence $name), [System.Drawing.Imaging.ImageFormat]::Png)
    $captureGraphics.Dispose()
    $capture.Dispose()
  }

  function Send-ChatPrompt([string]$prompt, [string]$testName) {
    [void][IvanRealModelWindow]::SetForegroundWindow($window)
    Start-Sleep -Milliseconds 120
    Set-Clipboard -Value $prompt
    [System.Windows.Forms.SendKeys]::SendWait("^a")
    [System.Windows.Forms.SendKeys]::SendWait("^v")
    Start-Sleep -Milliseconds 300
    if ($testName -eq "Geometry — Heron formula") {
      Save-ScreenEvidence "q5-after-paste.png"
      Write-Report "Captured Q5 composer state after clipboard paste."
    }
    # Enter submits through the normal form handler; Shift+Enter remains available for newlines.
    # The UI focuses the composer on startup and after each submission; no screen coordinates are used.
    if ($testName -eq "Russian arithmetic") {
      Save-ScreenEvidence "q1-before-submit.png"
      Write-Report "Captured Q1 composer after paste and before Ctrl+Enter submission."
    }
    [void][IvanRealModelWindow]::SetForegroundWindow($window)
    [System.Windows.Forms.SendKeys]::SendWait("{ENTER}")
    Start-Sleep -Milliseconds 500
    if ($testName -eq "Russian arithmetic") {
      Save-ScreenEvidence "q1-after-submit-click.png"
      Write-Report "Captured Q1 screen after Enter-key form submission."
    }
  }

  # Prefer stable HTML AutomationIds; fall back to locale-independent normalized accessible names.
  function Find-IvanAutomationElement($root, [string]$target) {
    # Query the provider directly by stable AutomationId first. A full-tree
    # enumeration previously reported newChat in diagnostics but failed to
    # return it during the same preflight on the hosted Windows runner.
    $automationId = if ($target -eq "newChat") { "newChat" } elseif ($target -eq "composer") { "messageInput" } else { "" }
    if ($automationId) {
      $idCondition = [System.Windows.Automation.PropertyCondition]::new(
        [System.Windows.Automation.AutomationElement]::AutomationIdProperty,
        $automationId
      )
      $identified = $root.FindFirst(
        [System.Windows.Automation.TreeScope]::Descendants,
        $idCondition
      )
      if ($null -ne $identified) {
        $identifiedType = $identified.Current.ControlType.ProgrammaticName
        $expectedType = if ($target -eq "newChat") { "ControlType.Button" } else { "ControlType.Edit" }
        if ($identifiedType -eq $expectedType) { return $identified }
      }
    }

    # Fall back to the accessible name, reading the UIA Current properties
    # directly so the selector and diagnostic use the same property surface.
    $elements = $root.FindAll(
      [System.Windows.Automation.TreeScope]::Descendants,
      [System.Windows.Automation.Condition]::TrueCondition
    )
    foreach ($candidate in $elements) {
      $name = [string]$candidate.Current.Name
      $candidateId = [string]$candidate.Current.AutomationId
      $controlTypeName = [string]$candidate.Current.ControlType.ProgrammaticName
      $normalizedName = ($name -replace '[^\p{L}\p{N}]', '').ToLowerInvariant()

      if ($target -eq "newChat" -and $controlTypeName -eq "ControlType.Button" -and
          ($normalizedName.Contains("новыйчат") -or $normalizedName.Contains("newchat"))) {
        return $candidate
      }
      if ($target -eq "composer" -and $controlTypeName -eq "ControlType.Edit" -and
          ($normalizedName -eq "сообщение" -or
           $normalizedName -eq "message" -or
           $normalizedName.Contains("напишитеиванусообщение") -or
           $normalizedName.Contains("writeamessagetoivan"))) {
        return $candidate
      }
    }
    return $null
  }

  function Get-IvanAutomationSummary($root) {
    $elements = $root.FindAll(
      [System.Windows.Automation.TreeScope]::Descendants,
      [System.Windows.Automation.Condition]::TrueCondition
    )
    $summary = [System.Collections.Generic.List[string]]::new()
    foreach ($candidate in $elements) {
      $controlTypeName = [string]$candidate.Current.ControlType.ProgrammaticName
      if ($controlTypeName -eq "ControlType.Button" -or $controlTypeName -eq "ControlType.Edit") {
        $name = [string]$candidate.Current.Name
        $automationId = [string]$candidate.Current.AutomationId
        $summary.Add("Name='$name'; AutomationId='$automationId'; Type='$controlTypeName'")
      }
    }
    if ($summary.Count -eq 0) { return "No Button/Edit descendants were exposed by Windows UI Automation." }
    return ($summary -join " || ")
  }

  if ($FixturePath -eq "real-model-gui-evidence/gemma4_excel_prompt.json") {
    # Fail before the first long inference unless the actual UI action and composer are discoverable.
    Add-Type -AssemblyName UIAutomationClient
    Add-Type -AssemblyName UIAutomationTypes
    $preflightRoot = [System.Windows.Automation.AutomationElement]::FromHandle($window)
    $preflightButton = Find-IvanAutomationElement $preflightRoot "newChat"
    if ($null -eq $preflightButton) {
      Write-Report "UI Automation controls before failure: $(Get-IvanAutomationSummary $preflightRoot)"
      throw "Excel isolation preflight failed: the visible New Chat button was not exposed with a recognized accessible name or AutomationId. No model prompts were sent."
    }
    try {
      $null = $preflightButton.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern)
    } catch {
      Write-Report "UI Automation controls before failure: $(Get-IvanAutomationSummary $preflightRoot)"
      throw "Excel isolation preflight failed: New Chat button has no Invoke pattern. No model prompts were sent."
    }
    $preflightComposer = Find-IvanAutomationElement $preflightRoot "composer"
    if ($null -eq $preflightComposer) {
      Write-Report "UI Automation controls before failure: $(Get-IvanAutomationSummary $preflightRoot)"
      throw "Excel isolation preflight failed: accessible message composer was not found. No model prompts were sent."
    }
    $buttonName = [string]$preflightButton.GetCurrentPropertyValue([System.Windows.Automation.AutomationElement]::NameProperty)
    $buttonId = [string]$preflightButton.GetCurrentPropertyValue([System.Windows.Automation.AutomationElement]::AutomationIdProperty)
    Write-Report "PASS: UI Automation can locate the real New Chat button (Name='$buttonName'; AutomationId='$buttonId'); message composer located before model inference."
  }

  function Start-NewChatForIsolatedExcelTurn {
    # Use Ivan's real UI control; never clear or rewrite persisted chat data directly.
    $windowElement = [System.Windows.Automation.AutomationElement]::FromHandle($window)
    $newChatButton = Find-IvanAutomationElement $windowElement "newChat"
    if ($null -eq $newChatButton) {
      Write-Report "UI Automation controls while starting a clean chat: $(Get-IvanAutomationSummary $windowElement)"
      throw "Could not locate Ivan's accessible New Chat button; refusing to send the next Excel task into the previous conversation."
    }
    $invoke = $newChatButton.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern)
    $invoke.Invoke()
    $composerFocused = $false
    for ($focusAttempt = 0; $focusAttempt -lt 20; $focusAttempt++) {
      Start-Sleep -Milliseconds 250
      $composer = Find-IvanAutomationElement $windowElement "composer"
      if ($null -ne $composer) {
        $composer.SetFocus()
        Start-Sleep -Milliseconds 100
        if ([bool]$composer.GetCurrentPropertyValue([System.Windows.Automation.AutomationElement]::HasKeyboardFocusProperty)) {
          $composerFocused = $true
          break
        }
      }
    }
    if (-not $composerFocused) {
      Write-Report "UI Automation controls after New Chat invocation: $(Get-IvanAutomationSummary $windowElement)"
      throw "New chat was requested, but the message composer did not regain focus within 5 seconds; stopping before submitting the next Excel task."
    }
    Write-Report "Created a separate empty GUI conversation through Ivan's real New Chat button."
  }

  $completedCount = 0
  $results = [System.Collections.Generic.List[object]]::new()
  foreach ($test in $prompts) {
    if ($FixturePath -eq "real-model-gui-evidence/gemma4_excel_prompt.json" -and $completedCount -gt 0) {
      Start-NewChatForIsolatedExcelTurn
    }
    $diagnosticText = if (Test-Path $diagnostics) { Get-Content $diagnostics -Raw } else { "" }
    $beforeInvokeCount = [regex]::Matches($diagnosticText, "IvanBridge.chat invoked").Count
    $beforeCount = [regex]::Matches($diagnosticText, "IvanBridge.chat completed successfully").Count
    $beforeRoleCount = [regex]::Matches($diagnosticText, "(?m)^IvanBridge.chat CI role sequence: ").Count
    $turnTimer = [System.Diagnostics.Stopwatch]::StartNew()
    Send-ChatPrompt $test.Prompt $test.Name
    Write-Report "Submitted GUI test [$($test.Category)]: $($test.Name)"
    # Verify the keyboard-triggered form submission reached the Python bridge before
    # waiting for inference. This distinguishes a missed submit from a slow model.
    $invokeDeadline = [DateTime]::UtcNow.AddSeconds(30)
    $chatInvoked = $false
    while ([DateTime]::UtcNow -lt $invokeDeadline) {
      if (Test-Path $diagnostics) {
        $diagnosticText = Get-Content $diagnostics -Raw
        if ($diagnosticText -match "IvanBridge.chat provider error|IvanBridge.chat unexpected error") {
          throw "Local model chat failed immediately after '$($test.Name)' was submitted; inspect diagnostics artifact."
        }
        $invokeCount = [regex]::Matches($diagnosticText, "IvanBridge.chat invoked").Count
        if ($invokeCount -gt $beforeInvokeCount) { $chatInvoked = $true; break }
      }
      Start-Sleep -Seconds 1
    }
    if (-not $chatInvoked) { throw "GUI send action did not invoke IvanBridge.chat for '$($test.Name)'; inspect recorded button coordinates and UI state." }
    Write-Report "GUI submission confirmed by IvanBridge.chat invoked."
    # The six-task Gemma prompt is one long generation. Match the local provider's 45-minute HTTP timeout;
    # shorter suites retain the 8-minute default unless their workflow opts in to a longer wait.
    Write-Report "Per-turn response timeout: $ResponseTimeoutMinutes minutes."
    $deadline = [DateTime]::UtcNow.AddMinutes($ResponseTimeoutMinutes)
    $turnCompleted = $false
    while ([DateTime]::UtcNow -lt $deadline) {
      $app.Refresh()
      if ($app.HasExited) { throw "Ivan AI exited during '$($test.Name)' (code $($app.ExitCode))." }
      if (Test-Path $diagnostics) {
        $diagnosticText = Get-Content $diagnostics -Raw
        if ($diagnosticText -match "IvanBridge.chat provider error|IvanBridge.chat unexpected error") {
          throw "Local model chat failed during '$($test.Name)'; inspect diagnostics artifact."
        }
        $nowCount = [regex]::Matches($diagnosticText, "IvanBridge.chat completed successfully").Count
        if ($nowCount -gt $beforeCount) {
          $answers = [regex]::Matches($diagnosticText, "(?m)^IvanBridge.chat CI answer JSON: (.+)$")
          if ($answers.Count -lt $nowCount) { throw "No complete real-model answer was recorded for '$($test.Name)'." }
          try {
            $answer = [string](ConvertFrom-Json -InputObject $answers[$answers.Count - 1].Groups[1].Value -ErrorAction Stop)
          }
          catch {
            throw "The complete real-model answer record is not valid JSON for '$($test.Name)'."
          }
          if ($FixturePath -eq "real-model-gui-evidence/gemma4_excel_prompt.json") {
            $roleMatches = [regex]::Matches($diagnosticText, "(?m)^IvanBridge.chat CI role sequence: (.+)$")
            if ($roleMatches.Count -le $beforeRoleCount -or $roleMatches[$roleMatches.Count - 1].Groups[1].Value.Trim() -ne "system,user") {
              throw "Excel turn '$($test.Name)' did not use an isolated clean conversation (expected role sequence system,user)."
            }
            Write-Report "PASS: isolated model input confirmed by bridge role sequence system,user."
          }
          $turnTimer.Stop()
          $elapsedSeconds = [math]::Round($turnTimer.Elapsed.TotalSeconds, 3)
          $metadataMatches = [regex]::Matches($diagnosticText, "(?m)^IvanBridge.chat CI response metadata JSON: (.+)$")
          $usage = $null
          if ($metadataMatches.Count -gt 0) {
            try { $metadata = ConvertFrom-Json -InputObject $metadataMatches[$metadataMatches.Count - 1].Groups[1].Value -ErrorAction Stop; $usage = $metadata.usage } catch { $usage = $null }
          }
          $completionTokens = $null
          $tokensPerSecond = $null
          $speedSource = "unavailable"
          if ($usage -and $null -ne $usage.completion_tokens) { $completionTokens = [int]$usage.completion_tokens }
          if ($metadata -and $metadata.timings -and $metadata.timings.predicted_per_second) {
            $tokensPerSecond = [math]::Round([double]$metadata.timings.predicted_per_second, 2)
            $speedSource = "llama.cpp predicted_per_second"
          } elseif ($completionTokens -and $elapsedSeconds -gt 0) {
            $tokensPerSecond = [math]::Round($completionTokens / $elapsedSeconds, 2)
            $speedSource = "completion_tokens / end-to-end turn time (approximate)"
          }
          $results.Add([pscustomobject]@{
            Number = $completedCount + 1
            Category = $test.Category
            Name = $test.Name
            Prompt = $test.Prompt
            ReviewFocus = $test.ReviewFocus
            Answer = $answer
            ElapsedSeconds = $elapsedSeconds
            CompletionTokens = $completionTokens
            TokensPerSecond = $tokensPerSecond
            SpeedSource = $speedSource
            ManualReview = [ordered]@{ coherence = $null; human_style = $null; hallucinations = $null; instruction_compliance = $null; speed_comfort = $null }
          })
          Write-Report "RECORDED: [$($test.Category)] $($test.Name) | elapsed=${elapsedSeconds}s | completion_tokens=$completionTokens | tokens_per_sec=$tokensPerSecond ($speedSource)"
          Write-Report "Review focus: $($test.ReviewFocus)"
          Write-Report "Answer: $answer"
          $turnCompleted = $true
          $completedCount++
          break
        }
      }
      Start-Sleep -Seconds 2
    }
    if (-not $turnCompleted) { throw "Real-model response timed out during '$($test.Name)'." }
    Start-Sleep -Seconds 1
  }
  if ($completedCount -ne $prompts.Count) { throw "Only $completedCount of $($prompts.Count) GUI dialogue checks completed." }
  $transcriptPath = Join-Path $evidence $TranscriptFileName
  $transcriptDocument = [ordered]@{
    Model = $ModelDisplayName
    Runtime = $RuntimeDisplayName
    Sampling = [ordered]@{ temperature = $Temperature; seed = 42; top_k = [int]$topKText; top_p = [double]$topPText; min_p = $MinP; repeat_penalty = [double]$repeatPenaltyText }
    RuntimeProfile = [ordered]@{ context_size = $ContextSize; max_output_tokens = $MaxOutputTokens; gpu_offload_layers = 0; cpu_physical_threads = $physicalCoreCount; flash_attention = $FlashAttention }
    ReviewRubric = [ordered]@{ speed = "tokens/sec; note whether response speed feels comfortable"; coherence = "thought is connected and complete"; style = "natural human-like tone rather than reference-book style"; hallucinations = "facts are not invented"; instruction_compliance = "requested format and constraints are followed" }
    Turns = @($results)
  }
  $transcriptDocument | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath $transcriptPath -Encoding UTF8
  Write-Report "SUMMARY: $ModelDisplayName GUI turns completed=$completedCount; answer transcript and per-turn timing/token metrics saved to $TranscriptFileName."
  $chatCompleted = $true
  Write-Report "All $expectedTurnCount user-provided acceptance turns completed; manual review is required for qualitative criteria."
  Start-Sleep -Seconds 3

  $serverProcesses = @(Get-CimInstance Win32_Process -Filter "Name = 'llama-server.exe'" | Where-Object { $_.ExecutablePath -like "$managedDir*" })
  if ($serverProcesses.Count -ne 1) { throw "Expected one packaged llama-server process; found $($serverProcesses.Count)." }
  $childPid = [int]$serverProcesses[0].ProcessId
  Write-Report "Real $ModelDisplayName response returned successfully by LocalLlamaServerProvider; child PID $childPid is running."

  # The bridge completion is logged before pywebview finishes updating the DOM.
  # Move focus into the conversation and scroll to its latest message before
  # capturing the post-answer screenshot and final MP4 frames.
  $conversationX = [int](($rect.Left + $rect.Right) / 2)
  $conversationY = [int]($rect.Bottom - 150)
  [void][IvanRealModelWindow]::SetCursorPos($conversationX, $conversationY)
  [IvanRealModelWindow]::mouse_event(0x0002, 0, 0, 0, [UIntPtr]::Zero)
  [IvanRealModelWindow]::mouse_event(0x0004, 0, 0, 0, [UIntPtr]::Zero)
  Start-Sleep -Milliseconds 250
  [System.Windows.Forms.SendKeys]::SendWait("^{END}")
  Start-Sleep -Seconds 3
  Write-Report "Scrolled the conversation to the latest message before post-answer evidence capture."

  $bitmap = New-Object System.Drawing.Bitmap($bounds.Width, $bounds.Height)
  $graphics = [System.Drawing.Graphics]::FromImage($bitmap)
  $graphics.CopyFromScreen($bounds.Location, [System.Drawing.Point]::Empty, $bounds.Size)
  $bitmap.Save((Join-Path $evidence "ivan-after-real-chat.png"), [System.Drawing.Imaging.ImageFormat]::Png)
  $graphics.Dispose()
  $bitmap.Dispose()

  # Stop while the answer is still visible; close the app only after MP4 is finalized.
  Start-Sleep -Seconds 1
  if (-not $recorder.HasExited) {
    $recorder.StandardInput.WriteLine("q")
    $recorder.StandardInput.Flush()
    if (-not $recorder.WaitForExit(30000)) { throw "MP4 recorder did not finalize after the desktop test." }
  }
  if ($recorder.ExitCode -ne 0) { throw "FFmpeg recorder exited with code $($recorder.ExitCode)." }
  if (!(Test-Path $video)) { throw "MP4 recording was not created." }
  if (-not [IvanRealModelWindow]::SetForegroundWindow($window)) { throw "Could not focus Ivan AI window for close request." }
  [System.Windows.Forms.SendKeys]::SendWait("%{F4}")
  for ($i = 1; $i -le 30; $i++) {
    Start-Sleep -Seconds 1
    $app.Refresh()
    if ($app.HasExited) { break }
  }
  if (-not $app.HasExited) { throw "Ivan AI did not exit after Alt+F4." }
  if ($app.ExitCode -ne 0) { throw "Ivan AI exited with code $($app.ExitCode)." }

  $remaining = Get-Process -Id $childPid -ErrorAction SilentlyContinue
  if ($remaining) { throw "llama-server child PID $childPid remained after window close." }
  Write-Report "PASS: packaged Ivan AI closed with exit code 0; llama-server child PID $childPid exited."
  if (Test-Path $diagnostics) { Get-Content $diagnostics | Add-Content $report }

  $probe = & $ffprobe -v error -show_entries format=duration:stream=codec_name,width,height -of default=noprint_wrappers=1 $video
  if ($LASTEXITCODE -ne 0) { throw "ffprobe could not validate the real-model GUI MP4." }
  $probe | Tee-Object -FilePath (Join-Path $evidence "video-probe.txt")
  if ((Get-Item $video).Length -lt 100000) { throw "Real-model GUI MP4 is unexpectedly small." }
  Write-Report "PASS: real-model GUI video validated; size $((Get-Item $video).Length) bytes."
}
catch {
  Write-Report "FAIL: $($_.Exception.Message)"
  if (Test-Path $diagnostics) { Get-Content $diagnostics | Add-Content $report }
  throw
}
finally {
  if ($app) {
    $app.Refresh()
    if (-not $app.HasExited) { Stop-Process -Id $app.Id -Force -ErrorAction SilentlyContinue }
  }
  if ($childPid) {
    $remaining = Get-Process -Id $childPid -ErrorAction SilentlyContinue
    if ($remaining) { Stop-Process -Id $childPid -Force -ErrorAction SilentlyContinue }
  }
  # On a failed first turn childPid has not yet been assigned. Find only the
  # llama-server instance launched from this test's private managed directory.
  if ($managedDir -and (Test-Path $managedDir -PathType Container)) {
    $ownedServers = @(Get-CimInstance Win32_Process -Filter "Name = 'llama-server.exe'" |
      Where-Object { $_.ExecutablePath -like "$managedDir*" })
    foreach ($ownedServer in $ownedServers) {
      Stop-Process -Id ([int]$ownedServer.ProcessId) -Force -ErrorAction SilentlyContinue
    }
  }
  # Preserve the actual llama-server diagnostics from the packaged GUI run,
  # including when the chat request fails and the child must be terminated.
  if ($managedDir) {
    foreach ($logName in @("local-server-stdout.log", "local-server-stderr.log")) {
      # The provider writes logs to managed_root ($dataRoot), not the nested asset directory.
      $sourceLog = Join-Path $dataRoot $logName
      if (Test-Path $sourceLog -PathType Leaf) {
        Copy-Item -LiteralPath $sourceLog -Destination (Join-Path $evidence $logName) -Force
      }
    }
  }
  if ($recorder) {
    try {
      if (-not $recorder.HasExited) {
        $recorder.StandardInput.WriteLine("q")
        $recorder.StandardInput.Flush()
        if (-not $recorder.WaitForExit(30000)) {
          Stop-Process -Id $recorder.Id -Force -ErrorAction SilentlyContinue
          Write-Report "WARNING: FFmpeg recorder required forced cleanup; inspect MP4 validity."
        }
      }
    }
    catch {
      Write-Report "WARNING: FFmpeg recorder cleanup reported: $($_.Exception.Message)"
    }
    $recorder.Dispose()
  }
}
