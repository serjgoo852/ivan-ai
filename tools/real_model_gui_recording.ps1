param(
  [Parameter(Mandatory=$true)][string]$Runtime,
  [Parameter(Mandatory=$true)][string]$Model,
  [Parameter(Mandatory=$true)][string]$Sha256
)

$ErrorActionPreference = "Stop"
$root = (Get-Location).Path
$evidence = Join-Path $root "real-model-gui-evidence"
New-Item -ItemType Directory -Force -Path $evidence | Out-Null
$video = Join-Path $evidence "ivan-ai-real-qwen3-gui.mp4"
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
  if (!(Test-Path $Model -PathType Leaf)) { throw "Qwen3 model not found: $Model" }
  $actualHash = (Get-FileHash -Path $Model -Algorithm SHA256).Hash.ToLowerInvariant()
  if ($actualHash -ne $Sha256.ToLowerInvariant()) { throw "Model SHA-256 mismatch before GUI packaging." }

  python -m pip install --disable-pip-version-check -r requirements.txt
  python -m pip install --disable-pip-version-check "pyinstaller>=6.10,<7"
  pyinstaller --noconfirm --clean --windowed --name IvanAI --add-data "ui;ui" --collect-all webview run_ivan_ai.py
  if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed with exit code $LASTEXITCODE" }

  $runtimeDir = Split-Path -Parent (Resolve-Path $Runtime)
  $managedDir = Join-Path $root "dist/IvanAI/_internal/local-model"
  New-Item -ItemType Directory -Force -Path $managedDir | Out-Null
  Copy-Item -LiteralPath (Resolve-Path $Runtime) -Destination (Join-Path $managedDir "llama-server.exe") -Force
  Get-ChildItem -LiteralPath $runtimeDir -Filter "*.dll" -File | Copy-Item -Destination $managedDir -Force
  Copy-Item -LiteralPath (Resolve-Path $Model) -Destination (Join-Path $managedDir "Qwen3-1.7B-Q4_K_M.gguf") -Force

  $env:IVAN_AI_DATA_ROOT = Join-Path $root "dist/IvanAI/_internal"
  $env:IVAN_AI_LOCAL_RUNTIME = "local-model/llama-server.exe"
  $env:IVAN_AI_LOCAL_MODEL = "local-model/Qwen3-1.7B-Q4_K_M.gguf"
  $env:IVAN_AI_LOCAL_MODEL_SHA256 = $actualHash
  $env:IVAN_AI_LOCAL_CONTEXT_SIZE = "2048"
  $env:IVAN_AI_CI_EXPECTED_CHAT_ANSWER = ""
  $env:IVAN_AI_CI_VERBOSE_DIAGNOSTICS = "1"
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

  $ffmpeg = (Get-Command ffmpeg.exe -ErrorAction Stop).Source
  $ffprobe = (Get-Command ffprobe.exe -ErrorAction Stop).Source
  $console = [IvanRealModelWindow]::GetConsoleWindow()
  if ($console -ne [IntPtr]::Zero) { [void][IvanRealModelWindow]::ShowWindow($console, 0) }
  $appPath = Join-Path $root "dist/IvanAI/IvanAI.exe"
  $app = Start-Process -FilePath $appPath -PassThru
  Write-Report "Packaged Ivan AI PID: $($app.Id)"
  Write-Report "Runtime: llama.cpp v1.1.0; model: Qwen3-1.7B Q4_K_M; SHA-256 verified."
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
  $recorderArgs = @("-y", "-hide_banner", "-loglevel", "warning", "-f", "gdigrab", "-framerate", "12", "-i", "desktop", "-t", "900", "-an", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", $video)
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
  $x = [int](($rect.Right - $rect.Left) * 0.55)
  $y = [int](($rect.Bottom - $rect.Top) * 0.84)
  [void][IvanRealModelWindow]::SetCursorPos($rect.Left + $x, $rect.Top + $y)
  [IvanRealModelWindow]::mouse_event(0x0002, 0, 0, 0, [UIntPtr]::Zero)
  Start-Sleep -Milliseconds 150
  [IvanRealModelWindow]::mouse_event(0x0004, 0, 0, 0, [UIntPtr]::Zero)
  Start-Sleep -Milliseconds 250
  [void][IvanRealModelWindow]::SetForegroundWindow($window)
  $prompts = @(
    @{
      Name = "Russian arithmetic"
      Prompt = "Ответь кратко: сколько будет 17 плюс 25?"
      Expected = "(?i)42"
    },
    @{
      Name = "Remember a project keyword"
      Prompt = "Запомни для следующего вопроса: кодовое слово проекта — СЕВЕР. Ответь коротко, что запомнил."
      Expected = "(?i)запомнил"
    },
    @{
      Name = "Conversation memory"
      Prompt = "Какое кодовое слово проекта я попросил тебя запомнить?"
      Expected = "(?i)СЕВЕР"
    },
    @{
      Name = "Reasoning"
      Prompt = "У Анны было 3 книги. Она купила ещё 2, а затем подарила 1. Сколько книг у неё осталось? Ответь кратко."
      Expected = "(?i)4"
    },
    @{
      Name = "Russian factual knowledge"
      Prompt = "Назови столицу Японии. Ответь кратко."
      Expected = "(?i)Токио"
    },
    @{
      Name = "English language switch"
      Prompt = "Now answer only in English. What is the capital of Italy?"
      Expected = "(?i)Rome"
    },
    @{
      Name = "English follow-up context"
      Prompt = "Which country is that city in?"
      Expected = "(?i)Italy"
    },
    @{
      Name = "Long-context extraction"
      Prompt = ("Прочитай заметку внимательно. " + ("В этом документе описываются настройки приложения, проверка локального движка, история сообщений, обработка ошибок, запуск интерфейса и сохранение пользовательских параметров. " * 14) + "Контрольный маркер в середине документа: ЛИМОН-731. " + ("После контрольного маркера продолжается описание проверок, параметров окна, безопасного завершения процесса и работы локальной модели. " * 12) + "Вопрос: назови точный контрольный маркер из заметки.")
      Expected = "(?i)ЛИМОН-731"
    },
    @{
      Name = "Return to Russian and recall earlier context"
      Prompt = "Вернись к русскому языку. Какое кодовое слово проекта я назвал в начале разговора?"
      Expected = "(?i)СЕВЕР"
    }
  )

  function Send-ChatPrompt([string]$prompt) {
    [void][IvanRealModelWindow]::SetForegroundWindow($window)
    [void][IvanRealModelWindow]::SetCursorPos($rect.Left + [int](($rect.Right - $rect.Left) * 0.55), $rect.Top + [int](($rect.Bottom - $rect.Top) * 0.84))
    [IvanRealModelWindow]::mouse_event(0x0002, 0, 0, 0, [UIntPtr]::Zero)
    Start-Sleep -Milliseconds 120
    [IvanRealModelWindow]::mouse_event(0x0004, 0, 0, 0, [UIntPtr]::Zero)
    Set-Clipboard -Value $prompt
    [System.Windows.Forms.SendKeys]::SendWait("^a")
    [System.Windows.Forms.SendKeys]::SendWait("^v")
    Start-Sleep -Milliseconds 250
    [void][IvanRealModelWindow]::SetCursorPos($rect.Left + [int](($rect.Right - $rect.Left) * 0.95), $rect.Top + [int](($rect.Bottom - $rect.Top) * 0.90))
    [IvanRealModelWindow]::mouse_event(0x0002, 0, 0, 0, [UIntPtr]::Zero)
    Start-Sleep -Milliseconds 120
    [IvanRealModelWindow]::mouse_event(0x0004, 0, 0, 0, [UIntPtr]::Zero)
  }

  $completedCount = 0
  foreach ($test in $prompts) {
    $diagnosticText = if (Test-Path $diagnostics) { Get-Content $diagnostics -Raw } else { "" }
    $beforeCount = [regex]::Matches($diagnosticText, "IvanBridge.chat completed successfully").Count
    Send-ChatPrompt $test.Prompt
    Write-Report "Submitted GUI test: $($test.Name)"
    $deadline = [DateTime]::UtcNow.AddMinutes(4)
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
          $answers = [regex]::Matches($diagnosticText, "(?m)^IvanBridge.chat CI answer: (.*)$")
          if ($answers.Count -lt $nowCount) { throw "No real-model answer was recorded for '$($test.Name)'." }
          $answer = $answers[$answers.Count - 1].Groups[1].Value
          if ($answer -notmatch $test.Expected) {
            throw "Answer check failed for '$($test.Name)'. Actual answer: $answer"
          }
          Write-Report "PASS: $($test.Name) | answer: $answer"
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
  $chatCompleted = $true
  Write-Report "PASS: all $completedCount real-Qwen3 multi-turn GUI dialogue checks passed."
  Start-Sleep -Seconds 3

  $serverProcesses = @(Get-CimInstance Win32_Process -Filter "Name = 'llama-server.exe'" | Where-Object { $_.ExecutablePath -like "$managedDir*" })
  if ($serverProcesses.Count -ne 1) { throw "Expected one packaged llama-server process; found $($serverProcesses.Count)." }
  $childPid = [int]$serverProcesses[0].ProcessId
  Write-Report "Real Qwen3 response returned successfully by LocalLlamaServerProvider; child PID $childPid is running."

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
