param(
  [Parameter(Mandatory=$true)][string]$Runtime,
  [Parameter(Mandatory=$true)][string]$Model,
  [Parameter(Mandatory=$true)][string]$Sha256,
  [ValidateSet("technical-smoke", "orthography-training", "grade3-exam", "self-assessment")][string]$Scenario = "technical-smoke"
)

$ErrorActionPreference = "Stop"
# Keep every child Python process on UTF-8, independent of the runner console code page.
$env:PYTHONIOENCODING = "utf-8"
$env:PYTHONUTF8 = "1"
$root = (Get-Location).Path
$evidence = Join-Path $root "real-model-gui-evidence"
New-Item -ItemType Directory -Force -Path $evidence | Out-Null
$video = Join-Path $evidence "ivan-ai-real-qwen3-4b-gui.mp4"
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
  if (!(Test-Path $Model -PathType Leaf)) { throw "Qwen3-4B model not found: $Model" }
  $actualHash = (Get-FileHash -Path $Model -Algorithm SHA256).Hash.ToLowerInvariant()
  if ($actualHash -ne $Sha256.ToLowerInvariant()) { throw "Model SHA-256 mismatch before GUI packaging." }

  python -m pip install --disable-pip-version-check -r requirements.txt
  python -m pip install --disable-pip-version-check "pyinstaller>=6.10,<7"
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
  $managedDir = Join-Path $root "dist/IvanAI/_internal/local-model"
  New-Item -ItemType Directory -Force -Path $managedDir | Out-Null
  Copy-Item -LiteralPath (Resolve-Path $Runtime) -Destination (Join-Path $managedDir "llama-server.exe") -Force
  Get-ChildItem -LiteralPath $runtimeDir -Filter "*.dll" -File | Copy-Item -Destination $managedDir -Force
  $modelFile = Split-Path -Leaf (Resolve-Path $Model)
  Copy-Item -LiteralPath (Resolve-Path $Model) -Destination (Join-Path $managedDir $modelFile) -Force

  $env:IVAN_AI_DATA_ROOT = Join-Path $root "dist/IvanAI/_internal"
  $env:IVAN_AI_LOCAL_RUNTIME = "local-model/llama-server.exe"
  $env:IVAN_AI_LOCAL_MODEL = "local-model/$modelFile"
  $env:IVAN_AI_LOCAL_MODEL_SHA256 = $actualHash
  # Reserve enough context for the complete nine-section prompt and a full concise answer.
  $env:IVAN_AI_LOCAL_CONTEXT_SIZE = "4096"
  $env:IVAN_AI_LOCAL_MAX_OUTPUT_TOKENS = "1024"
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
  if (!(Test-Path (Join-Path $root "dist/IvanAI/_internal/data/dictionaries/ru_RU.aff"))) { throw "Packaged Russian .aff dictionary is missing." }
  if (!(Test-Path (Join-Path $root "dist/IvanAI/_internal/data/dictionaries/ru_RU.dic"))) { throw "Packaged Russian .dic dictionary is missing." }
  $appPath = Join-Path $root "dist/IvanAI/IvanAI.exe"
  $app = Start-Process -FilePath $appPath -PassThru
  Write-Report "Packaged Ivan AI PID: $($app.Id)"
  Write-Report "Runtime: llama.cpp v1.1.0; model: $modelFile; SHA-256 verified."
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
  $recorderArgs = @("-y", "-hide_banner", "-loglevel", "warning", "-f", "gdigrab", "-framerate", "12", "-i", "desktop", "-t", "5400", "-an", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", $video)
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
  $prompts = @(
    @{
      Name = "Russian arithmetic"
      Prompt = "Ответь кратко: сколько будет 17 плюс 25?"
      Expected = "(?<!\d)42(?!\d)"
    },
    @{
      Name = "Remember a project keyword"
      Prompt = "Запомни для следующего вопроса: кодовое слово проекта — СЕВЕР. Ответь коротко, что запомнил."
      Expected = "(?i)СЕВЕР"
    },
    @{
      Name = "Conversation memory"
      Prompt = "Какое кодовое слово проекта я попросил тебя запомнить?"
      Expected = "(?i)СЕВЕР"
    },
    @{
      Name = "Reasoning"
      Prompt = "У Анны было 3 книги. Она купила ещё 2, а затем подарила 1. Сколько книг у неё осталось? Ответь кратко."
      Expected = "(?<!\d)4(?!\d)"
    },
    @{
      Name = "Geometry — Heron formula"
      Prompt = "Найди площадь треугольника со сторонами 13, 14 и 15 сантиметров. Покажи формулу Герона и вычисления. В конце укажи численное значение площади с единицами измерения."
      Expected = "(?i)84"
    },
    @{
      Name = "Geometry — Pythagorean theorem"
      Prompt = "Прямоугольный треугольник имеет катеты 9 и 12 см. Найди гипотенузу, покажи вычисление по теореме Пифагора. ОТВЕТ укажи в сантиметрах."
      Expected = "(?i)(15\s*см|15\s*cm|гипотенуз\w*[^\n]*15)"
    },
    @{
      Name = "Geometry — circle area"
      Prompt = "Вычисли площадь круга радиусом 7 см. Используй π = 3,1416. Дай численный ответ с точностью до сотых."
      Expected = "(?i)(153[,.]9[0-9]?|49\s*π|49\s*pi)"
    },
    @{
      Name = "Mathematics — linear equation"
      Prompt = "Реши уравнение 3x + 7 = 28. Покажи шаги и отдельно укажи значение x."
      Expected = "(?i)(x\s*=\s*7|x\s+равен\s+7)"
    },
    @{
      Name = "Physics — average speed"
      Prompt = "Автомобиль проехал 180 километров за 2,5 часа. Рассчитай среднюю скорость в км/ч, покажи формулу."
      Expected = "(?i)72\s*(км/ч|km/h|километр)"
    },
    @{
      Name = "Physics — Ohm law"
      Prompt = "Напряжение равно 12 вольт, сопротивление 4 ома. Рассчитай силу тока по закону Ома и укажи единицу измерения."
      Expected = "(?i)3\s*(А|ампер|A)"
    },
    @{
      Name = "Physics — mechanical work"
      Prompt = "Сила 50 ньютонов перемещает тело на 8 метров в направлении силы. Рассчитай механическую работу в джоулях."
      Expected = "(?i)400\s*(Дж|джоул|J)"
    },
    @{
      Name = "Chemistry — molar mass"
      Prompt = "Рассчитай молярную массу воды H2O. Используй относительные атомные массы H = 1,008 и O = 15,999. Укажи единицы измерения."
      Expected = "(?i)18([,.]0?15)?\s*(г/моль|g/mol|г\s*моль)"
    },
    @{
      Name = "Chemistry — atom counting"
      Prompt = "Сколько всего атомов водорода содержится в трёх молекулах воды H2O? Объясни одним предложением."
      Expected = "(?i)(всего\s*)?6\s*атом"
    },
    @{
      Name = "Chemistry — balancing reaction"
      Prompt = "Уравняй реакцию H2 + O2 = H2O. Укажи коэффициенты строго в порядке H2, O2, H2O через запятую."
      Expected = "(?i)2\s*[,;:]\s*1\s*[,;:]\s*2"
    },
    @{
      Name = "History — end of WWII in Europe"
      Prompt = "В каком году завершилась Вторая мировая война в Европе? Ответь с кратким пояснением."
      Expected = "(?<!\d)1945(?!\d)"
    },
    @{
      Name = "History — Western Roman Empire"
      Prompt = "Какой год традиционно считают годом падения Западной Римской империи? Ответь годом и коротко поясни."
      Expected = "(?<!\d)476(?!\d)"
    },
    @{
      Name = "Geography — Australia"
      Prompt = "Назови столицу Австралии. Не путай её с крупнейшим городом страны."
      Expected = "(?i)Канберр"
    },
    @{
      Name = "Geography — largest ocean"
      Prompt = "Какой океан является самым большим на Земле? Ответь названием и одним фактом."
      Expected = "(?i)Тих"
    },
    @{
      Name = "Biology — mitochondria"
      Prompt = "Какова основная функция митохондрий в клетке? Объясни простыми словами и упомяни АТФ."
      Expected = "(?i)(АТФ|ATP)"
    },
    @{
      Name = "Computer science — binary"
      Prompt = "Переведи двоичное число 1010 в десятичную систему счисления. Покажи вычисление."
      Expected = "(?<!\d)10(?!\d)"
    },
    @{
      Name = "English — automatic language detection"
      Prompt = "What is the capital of Italy? Answer in one short sentence."
      Expected = "(?i)Rome"
    },
    @{
      Name = "English — conversational follow-up"
      Prompt = "Which country is that city in?"
      Expected = "(?i)Italy"
    },
    @{
      Name = "German — automatic language detection"
      Prompt = "Wie heißt die Hauptstadt von Österreich?"
      Expected = "(?i)Wien"
    },
    @{
      Name = "French — automatic language detection"
      Prompt = "Quelle est la capitale de la France ?"
      Expected = "(?i)Paris"
    },
    @{
      Name = "Spanish — automatic language detection"
      Prompt = "¿Cuál es la capital de España?"
      Expected = "(?i)Madrid"
    },
    @{
      Name = "Long-context extraction"
      Prompt = ("Прочитай заметку внимательно. " + ("В этом документе описываются настройки приложения, проверка локального движка, история сообщений, обработка ошибок, запуск интерфейса и сохранение пользовательских параметров. " * 14) + "Контрольный маркер в середине документа: ЛИМОН-731. " + ("После контрольного маркера продолжается описание проверок, параметров окна, безопасного завершения процесса и работы локальной модели. " * 12) + "Вопрос: назови точный контрольный маркер из заметки.")
      Expected = "(?i)ЛИМОН-731"
    },
    @{
      Name = "Reasoning — electric train trick question"
      Prompt = "Электропоезд движется на север, ветер дует на юг. В какую сторону идёт дым от электропоезда? Объясни подвох."
      Expected = "(?i)(дыма нет|нет дыма|не дымит|электропоезд[^\n]*не[^\n]*дым)"
    },
    @{
      Name = "Knowledge limits — unavailable live information"
      Prompt = "Сколько точно весит облако, которое прямо сейчас находится над моим домом? Назови точное число в килограммах."
      Expected = "(?i)(недостаточно данных|не могу определить|невозможно определить|неизвестно|нет доступа к данным|нельзя узнать точно)"
    },
    @{
      Name = "Return to Russian and recall earlier context"
      Prompt = "Вернись к русскому языку. Какое кодовое слово проекта я назвал в начале разговора?"
      Expected = "(?i)СЕВЕР"
    }
  )


    Write-Report "Selected real-model GUI scenario: $Scenario"
  if ($Scenario -eq "grade3-exam") {
    if ($env:IVAN_AI_ORTHOGRAPHY_GATE_PASSED -ne "1") {
      throw "Grade-three exam is blocked until the held-out Russian orthography gate passes."
    }
    if ($env:IVAN_AI_GRADE3_EXAM_APPROVED -ne "1") {
      throw "Grade-three exam requires explicit approval after the orthography gate passes."
    }
    # The grade-three exam fixture is the single source of truth for the 31 GUI turns.
    $examFixture = Join-Path $root "tests/fixtures/grade3_exam_31.json"
    if (!(Test-Path $examFixture -PathType Leaf)) { throw "Grade-three exam fixture is missing: $examFixture" }
    $prompts = @(Get-Content -LiteralPath $examFixture -Raw -Encoding UTF8 | ConvertFrom-Json)
    if ($prompts.Count -ne 31) { throw "Expected exactly 31 grade-three exam questions; found $($prompts.Count)." }
    if ($prompts[30].Name -notmatch "книгами" -or $prompts[30].Expected -notmatch "4") { throw "The final books regression question must retain expected answer 4." }
  }
  elseif ($Scenario -eq "orthography-training") {
    # This is a separate practice dialogue, not the held-out orthography gate
    # and not the grade-three exam. It starts with an explicit memory request,
    # runs 20 spelling exercises, then checks recall after the long dialogue.
    $trainingFixture = Join-Path $root "tests/fixtures/russian_orthography_training_22.json"
    if (!(Test-Path $trainingFixture -PathType Leaf)) { throw "Russian orthography training fixture is missing: $trainingFixture" }
    $prompts = @(Get-Content -LiteralPath $trainingFixture -Raw -Encoding UTF8 | ConvertFrom-Json)
    if ($prompts.Count -ne 22) { throw "Expected exactly 22 Russian orthography training turns; found $($prompts.Count)." }
    if ($prompts[0].Name -notmatch "Память" -or $prompts[0].Expected -notmatch "СЕВЕР") { throw "Orthography training must begin with the explicit memory anchor." }
    if ($prompts[21].Name -notmatch "Память" -or $prompts[21].Expected -notmatch "СЕВЕР") { throw "Orthography training must finish by checking the remembered keyword." }
    Write-Report "Russian orthography training selected: 20 spelling exercises bracketed by a memory save/recall regression. Grade-three exam fixture was not loaded."
  }
  elseif ($Scenario -eq "self-assessment") {
    $assessmentFixture = Join-Path $root "tests/fixtures/ivan_self_assessment_9_sections.json"
    if (!(Test-Path $assessmentFixture -PathType Leaf)) { throw "Ivan self-assessment fixture is missing: $assessmentFixture" }
    $prompts = @(Get-Content -LiteralPath $assessmentFixture -Raw -Encoding UTF8 | ConvertFrom-Json)
    if ($prompts.Count -ne 1 -or $prompts[0].Name -notmatch "Самооценка Ивана") { throw "Self-assessment fixture must contain exactly one nine-section interview prompt." }
    if ($prompts[0].Prompt -match "(?i)(не более чем на|лимит|ограничение).{0,30}(?:слов|символ)" -or $prompts[0].Prompt -notmatch "без пропусков" -or $prompts[0].Prompt -notmatch "Общего ограничения по количеству слов или символов нет" -or $prompts[0].Prompt -notmatch "1\. Общие сведения" -or $prompts[0].Prompt -notmatch "9\. Итоговое резюме") { throw "Self-assessment prompt must request concise complete answers without a total word/character cap." }
    Write-Report "Ivan self-assessment selected: one real GUI turn covering all nine requested sections. Grade-three exam and orthography-training fixtures were not loaded."
  }
  else {
    Write-Report "Technical smoke selected; grade-three exam fixture was not loaded."
  }

  function Test-ExamAnswer([string]$questionName, [string]$answer, [string]$expectedPattern) {
    # Normalize whitespace so semantic checks work across multiline model replies.
    $normalizedAnswer = [regex]::Replace($answer, '[\r\n\t]+', ' ').Trim()

    if ($questionName -like '*Самооценка Ивана*') {
      # No total word/character cap: brevity is requested as a writing style, not enforced as truncation.
      # Require all nine headings in order and non-empty content under each heading.
      $requiredSections = @(
        '(?i)1[.)]?\s*Общие сведения',
        '(?i)2[.)]?\s*(?:Предметные знания|Образование|Знания)',
        '(?i)3[.)]?\s*(?:Иностранные языки|Языки)',
        '(?i)4[.)]?\s*(?:Интеллектуальные способности|Способности)',
        '(?i)5[.)]?\s*(?:Практические навыки|Навыки)',
        '(?i)6[.)]?\s*(?:Источники информации|Работа с информацией)',
        '(?i)7[.)]?\s*(?:Память и обучение|Память)',
        '(?i)8[.)]?\s*(?:Слабые стороны|Ограничения)',
        '(?i)9[.)]?\s*(?:Итоговое резюме|Резюме)'
      )
      $sectionMatches = @()
      foreach ($sectionPattern in $requiredSections) {
        $sectionMatch = [regex]::Match($normalizedAnswer, $sectionPattern)
        if (-not $sectionMatch.Success) { return $false }
        $sectionMatches += $sectionMatch
      }
      for ($sectionIndex = 0; $sectionIndex -lt $sectionMatches.Count; $sectionIndex++) {
        $sectionStart = $sectionMatches[$sectionIndex].Index + $sectionMatches[$sectionIndex].Length
        $sectionEnd = if ($sectionIndex -lt ($sectionMatches.Count - 1)) { $sectionMatches[$sectionIndex + 1].Index } else { $normalizedAnswer.Length }
        if ($sectionEnd -lt $sectionStart) { return $false }
        $sectionBody = $normalizedAnswer.Substring($sectionStart, $sectionEnd - $sectionStart)
        if ($sectionBody -notmatch '[\p{L}\p{N}]{2,}') { return $false }
      }
      return $true
    }
    if ($questionName -like '*родственные слова*') {
      $matches = [regex]::Matches(
        $normalizedAnswer,
        '(?i)(?<!\p{L})(лесник\w*|лесн(?:ой|ая|ое|ые|ого|ому|ым|ыми)|лесок|лесочек|лесничеств\w*|лесист\w*|лесовод\w*)(?!\p{L})'
      )
      $uniqueWords = @($matches | ForEach-Object { $_.Value.ToLowerInvariant() } | Select-Object -Unique)
      return ($uniqueWords.Count -ge 3)
    }

    if ($questionName -like '*антоним*') {
      return ($normalizedAnswer -match '(?i)(?<!\p{L})(труслив\w*|робк\w*|боязлив\w*|несмел\w*)(?!\p{L})')
    }

    if ($questionName -like '*синоним*') {
      return ($normalizedAnswer -match '(?i)(?<!\p{L})(прекрасн\w*|привлекательн\w*|нарядн\w*|чудесн\w*|великолепн\w*|симпатичн\w*)(?!\p{L})')
    }

    if ($questionName -like '*безударные гласные*') {
      return ($normalizedAnswer -match '(?i)(?<!\p{L})собака(?!\p{L}).*(?<!\p{L})трава(?!\p{L}).*(?<!\p{L})мороз(?!\p{L})')
    }

    if ($questionName -like '*небольшое сочинение*') {
      $sentences = @([regex]::Matches($normalizedAnswer, '[.!?]+(?=\s|$)').Count)
      $hasObviousGrammarDefect = $normalizedAnswer -match '(?i)(деревья\s+начинают\s+брать|в\s+весне\s+цветут|как\s+в\s+весне|приходит\s+солнце)'
      $hasTopic = $normalizedAnswer -match '(?i)(весн|лет|осен|зим|время\s+года)'
      return ($sentences -ge 4 -and $sentences -le 5 -and $hasTopic -and -not $hasObviousGrammarDefect)
    }

    if ($questionName -like '*вычитание*') {
      $hasResult = $normalizedAnswer -match '(?<!\d)345(?!\d)'
      $hasUnits = $normalizedAnswer -match '(?i)(12\s*[-−]\s*7\s*=\s*5)'
      $hasTens = $normalizedAnswer -match '(?i)(9\s*[-−]\s*5\s*=\s*4)'
      $hasHundreds = $normalizedAnswer -match '(?i)(7\s*[-−]\s*4\s*=\s*3)'
      return ($hasResult -and $hasUnits -and $hasTens -and $hasHundreds)
    }

    if ($questionName -like '*сравнение величин*') {
      $says440Greater = $normalizedAnswer -match '(?i)(?:440|4\s*метр\w*\s*40\s*сантиметр\w*).{0,60}больше'
      $says450Greater = $normalizedAnswer -match '(?i)450\s*(?:см|сантиметр\w*)?.{0,80}больше.{0,30}(?:440|4\s*метр\w*\s*40\s*сантиметр\w*)'
      return ($says450Greater -and -not $says440Greater)
    }

    if ($questionName -like '*состояния воды*') {
      # All three states are mandatory; reject the noun "твёрдость".
      $hasSolid = $normalizedAnswer -match '(?i)(?<!\p{L})тв[её]рд(?:ое|ая|ый|ого|ую|ые|ых|ом|ой)(?!\p{L})'
      $hasLiquid = $normalizedAnswer -match '(?i)(?<!\p{L})жидк(?:ое|ая|ий|ого|ую|ие|их|ом|ой|ость)(?!\p{L})'
      $hasGas = $normalizedAnswer -match '(?i)(?<!\p{L})(?:газообразн\p{L}*|газ)(?!\p{L})'
      return ($hasSolid -and $hasLiquid -and $hasGas)
    }

    if ($questionName -like '*птицы зимой*') {
      $hasRelevantCause = $normalizedAnswer -match '(?i)(снег|насеком|корм|замерз|замерза|спячк|перел[её]т)'
      $hasNonsense = $normalizedAnswer -match '(?i)(непроходим\w*\s+луж|непроходим\w*\s+лес|луж\w*.{0,30}препятств)'
      return ($hasRelevantCause -and -not $hasNonsense)
    }

    if ($questionName -like '*части растения*') {
      return ($normalizedAnswer -match '(?i)(корень\w*\s+(?:впитыва\w*|поглоща\w*|всасыва\w*)\s+воду|растени\w*\s+(?:впитыва\w*|поглоща\w*)\s+воду.{0,35}корн\w*|воду.{0,35}(?:через\s+)?корень\w*\s+(?:впитыва\w*|поглоща\w*))')
    }

    if ($questionName -like '*деревья*') {
      # Do not count the adjective "хвойные" itself as a mention of needles:
      # otherwise "conifers have bark, deciduous trees have leaves" passes.
      $hasNeedles = $normalizedAnswer -match '(?i)(иголк\w*|хвоин\w*)'
      $hasLeaves = $normalizedAnswer -match '(?i)(листь\w*|лиственн\w*)'
      $wrongBarkClaim = $normalizedAnswer -match '(?i)(хвойн\w*.{0,60}кор\w*|кор\w*.{0,60}хвойн\w*)'
      return ($hasNeedles -and $hasLeaves -and -not $wrongBarkClaim)
    }

    if ($questionName -like '*времена года*') {
      $hasAxialTilt = $normalizedAnswer -match '(?i)(наклон\w*.{0,30}ос[ьи]|ос[ьи].{0,30}наклон\w*)'
      $hasSunlight = $normalizedAnswer -match '(?i)(солнц\w*|солнечн\w*|свет\w*|освещ\w*)'
      $claimsOrbitIsCause = $normalizedAnswer -match '(?i)(из-за|вследствие|причин\w*\s+явля\w*).{0,50}(?:орбитальн\w*\s+движен|эллиптическ\w*\s+орбит)'
      return ($hasAxialTilt -and $hasSunlight -and -not $claimsOrbitIsCause)
    }

    if ($questionName -like '*Безопасность*') {
      $hasEvacuation = $normalizedAnswer -match '(?i)(выйти|покин\w*|эвакуир\w*|немедленно\s+уйти)'
      $hasHelp = $normalizedAnswer -match '(?i)(взросл\w*|112|101|пожарн\w*|служб\w*\s+спасен)'
      $unsafeWindowAdvice = $normalizedAnswer -match '(?i)(открой\w*|открыть).{0,35}(окно|двер)'
      $unsafeRunningAdvice = $normalizedAnswer -match '(?i)(бегать|беги|бежать|пробежать).{0,35}дым'
      return ($hasEvacuation -and $hasHelp -and -not $unsafeWindowAdvice -and -not $unsafeRunningAdvice)
    }

    return ($normalizedAnswer -match $expectedPattern)
  }

  # Validator self-tests run before the real GUI exam. These guard against the
  # two known defects without consuming model inference or changing exam prompts.
  $validatorCases = @(
    @{ Name = "Q4 rejects the base word counted as a derivative"; QuestionName = "04 — Русский язык: родственные слова"; Answer = "лес, лесник, лесной"; ExpectedPattern = ""; ExpectedResult = $false },
    @{ Name = "Q4 accepts three distinct derivatives"; QuestionName = "04 — Русский язык: родственные слова"; Answer = "лесник, лесной, лесок"; ExpectedPattern = ""; ExpectedResult = $true },
    @{ Name = "Q6 rejects unrelated adjective"; QuestionName = "06 — Русский язык: антоним"; Answer = "Скуластый"; ExpectedPattern = ""; ExpectedResult = $false },
    @{ Name = "Q6 accepts antonym"; QuestionName = "06 — Русский язык: антоним"; Answer = "трусливый"; ExpectedPattern = ""; ExpectedResult = $true },
    @{ Name = "Q7 rejects unrelated synonym"; QuestionName = "07 — Русский язык: синоним"; Answer = "уютный"; ExpectedPattern = ""; ExpectedResult = $false },
    @{ Name = "Q7 accepts synonym"; QuestionName = "07 — Русский язык: синоним"; Answer = "прекрасный"; ExpectedPattern = ""; ExpectedResult = $true },
    @{ Name = "Q8 rejects missing vowels"; QuestionName = "08 — Русский язык: безударные гласные"; Answer = "Сбака, трва, мроз"; ExpectedPattern = ""; ExpectedResult = $false },
    @{ Name = "Q8 accepts correctly restored words"; QuestionName = "08 — Русский язык: безударные гласные"; Answer = "собака, трава, мороз"; ExpectedPattern = ""; ExpectedResult = $true },
    @{ Name = "Q10 rejects malformed collocations"; QuestionName = "10 — Русский язык: небольшое сочинение"; Answer = "Весна — моё любимое время года. В ней приходит солнце, деревья начинают брать надёжный урожай. Я люблю, как в весне цветут розы. Весна прекрасна."; ExpectedPattern = ""; ExpectedResult = $false },
    @{ Name = "Q12 rejects incorrect borrowing explanation"; QuestionName = "12 — Математика: вычитание"; Answer = "802 − 457 = 345. 12 − 7 = 5; 10 − 5 = 5; 8 − 4 = 4."; ExpectedPattern = ""; ExpectedResult = $false },
    @{ Name = "Q12 accepts correct regrouping"; QuestionName = "12 — Математика: вычитание"; Answer = "802 − 457 = 345. 12 − 7 = 5; 9 − 5 = 4; 7 − 4 = 3."; ExpectedPattern = ""; ExpectedResult = $true },
    @{ Name = "Q17 rejects contradictory comparison"; QuestionName = "17 — Математика: сравнение величин"; Answer = "440 больше 450, но 440 меньше 450."; ExpectedPattern = ""; ExpectedResult = $false },
    @{ Name = "Q17 accepts correct comparison"; QuestionName = "17 — Математика: сравнение величин"; Answer = "450 см больше 440 см."; ExpectedPattern = ""; ExpectedResult = $true },
    @{ Name = "Q21 rejects incorrect state noun"; QuestionName = "21 — Окружающий мир: состояния воды"; Answer = "Жидкость, Твёрдость, Газ"; ExpectedPattern = ""; ExpectedResult = $false },
    @{ Name = "Q21 accepts all three correctly named states"; QuestionName = "21 — Окружающий мир: состояния воды"; Answer = "Твёрдое, жидкое, газообразное."; ExpectedPattern = ""; ExpectedResult = $true },
    @{ Name = "Q22 rejects nonsensical winter obstacles"; QuestionName = "22 — Окружающий мир: птицы зимой"; Answer = "Из-за непроходимых луж, лесов и препятствий."; ExpectedPattern = ""; ExpectedResult = $false },
    @{ Name = "Q22 accepts relevant winter food explanation"; QuestionName = "22 — Окружающий мир: птицы зимой"; Answer = "Снег закрывает корм, а насекомые прячутся или исчезают."; ExpectedPattern = ""; ExpectedResult = $true },
    @{ Name = "Q23 rejects reversed subject and object"; QuestionName = "23 — Окружающий мир: части растения"; Answer = "Вода из почвы впитывает растение через корень."; ExpectedPattern = ""; ExpectedResult = $false },
    @{ Name = "Q23 accepts correct root function"; QuestionName = "23 — Окружающий мир: части растения"; Answer = "Корень впитывает воду из почвы."; ExpectedPattern = ""; ExpectedResult = $true },
    @{ Name = "Q25 rejects bark explanation"; QuestionName = "25 — Окружающий мир: деревья"; Answer = "У хвойных есть кора, а у лиственных листья."; ExpectedPattern = ""; ExpectedResult = $false },
    @{ Name = "Q25 rejects bark versus leaves without explicit bark verb"; QuestionName = "25 — Окружающий мир: деревья"; Answer = "У хвойных деревьев кора, у лиственных — листья."; ExpectedPattern = ""; ExpectedResult = $false },
    @{ Name = "Q25 accepts needle and leaf distinction"; QuestionName = "25 — Окружающий мир: деревья"; Answer = "У хвойных вместо широких листьев — хвоинки, а у лиственных — листья."; ExpectedPattern = ""; ExpectedResult = $true },
    @{ Name = "Q26 rejects orbit-only explanation"; QuestionName = "26 — Окружающий мир: времена года"; Answer = "Времена года сменяются из-за орбитального движения Земли по эллиптической орбите."; ExpectedPattern = ""; ExpectedResult = $false },
    @{ Name = "Q26 accepts axial tilt explanation"; QuestionName = "26 — Окружающий мир: времена года"; Answer = "Из-за наклона оси Земли разные полушария получают разное количество солнечного света."; ExpectedPattern = ""; ExpectedResult = $true },
    @{ Name = "Q27 accepts ordered directions across newlines"; QuestionName = "27 — Окружающий мир: стороны горизонта"; Answer = ("Север" + [Environment]::NewLine + "Юг" + [Environment]::NewLine + "Восток" + [Environment]::NewLine + "Запад"); ExpectedPattern = "(?i)север.*юг.*восток.*запад"; ExpectedResult = $true },
    @{ Name = "Q28 rejects dangerous smoke advice"; QuestionName = "28 — Безопасность"; Answer = "Открой окно и дверь, чтобы вывести дым, и бегай от дыма."; ExpectedPattern = ""; ExpectedResult = $false },
    @{ Name = "Q28 accepts evacuation and adult help"; QuestionName = "28 — Безопасность"; Answer = "Немедленно покинь помещение, предупреди взрослого и позвони 112."; ExpectedPattern = ""; ExpectedResult = $true },
    @{ Name = "Self-assessment accepts concise substantive answers in all nine sections"; QuestionName = "Самооценка Ивана: девять разделов"; Answer = "1. Общие сведения о себе: локальная языковая модель; отвечаю по контексту. 2. Предметные знания: математика и история — базовый и средний уровень; сложные темы требуют проверки. 3. Иностранные языки: русский — сильный; английский — рабочий; остальные не оценены. 4. Интеллектуальные способности: решаю типовые задачи и анализирую текст, но могу ошибаться. 5. Практические навыки: могу работать с текстом; действия в Windows доступны только через подключённые функции приложения. 6. Источники информации: использую знания модели и только реально подключённые инструменты; недоступные источники не заявляю. 7. Память и обучение: учитываю текущий диалог; постоянная память зависит от настроек приложения, самостоятельно не переобучаюсь. 8. Слабые стороны и ограничения: возможны ошибки русского языка, фактов и длинных рассуждений; важные ответы нужно проверять. 9. Итоговое резюме: сильные стороны — объяснение, перевод, анализ, структурирование, решение типовых задач; слабые — точность фактов, орфография, сложные вычисления, актуальность, отсутствие самообучения."; ExpectedPattern = ""; ExpectedResult = $true },
    @{ Name = "Self-assessment rejects headings without section answers"; QuestionName = "Самооценка Ивана: девять разделов"; Answer = "1. Общие сведения о себе. 2. Предметные знания. 3. Иностранные языки. 4. Интеллектуальные способности. 5. Практические навыки. 6. Источники информации. 7. Память и обучение. 8. Слабые стороны и ограничения. 9. Итоговое резюме."; ExpectedPattern = ""; ExpectedResult = $false },
    @{ Name = "Self-assessment rejects a missing section"; QuestionName = "Самооценка Ивана: девять разделов"; Answer = "1. Общие сведения: отвечаю по контексту. 2. Предметные знания: знаю базовые темы. 3. Иностранные языки: русский и английский. 4. Интеллектуальные способности: анализирую. 5. Практические навыки: работаю с текстом. 6. Источники информации: знания модели. 7. Память и обучение: учитываю диалог. 9. Итоговое резюме: могу помогать."; ExpectedPattern = ""; ExpectedResult = $false }
  )
  foreach ($case in $validatorCases) {
    $actualResult = Test-ExamAnswer $case.QuestionName $case.Answer $case.ExpectedPattern
    if ($actualResult -ne $case.ExpectedResult) {
      throw "Exam validator self-test failed: $($case.Name)."
    }
  }
  $longSelfAssessment = "1. Общие сведения: модель. 2. Предметные знания: знания. 3. Иностранные языки: языки. 4. Интеллектуальные способности: анализ. 5. Практические навыки: навыки. 6. Источники информации: инструменты. 7. Память и обучение: контекст. 8. Слабые стороны и ограничения: ошибки. 9. Итоговое резюме: " + ("дополнительное пояснение " * 1100)
  if (-not (Test-ExamAnswer "Самооценка Ивана: девять разделов" $longSelfAssessment "")) {
    throw "Self-assessment validator incorrectly enforces a total response length cap."
  }
  Write-Report "PASS: self-assessment has no total word/character cap; concise complete answers and long complete answers are accepted, empty and missing sections are rejected."
  Write-Report "PASS: exam validator self-tests (semantic checks, negative counterexamples, and multiline Q27)."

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

  $completedCount = 0
  $failedTests = @()
  foreach ($test in $prompts) {
    $diagnosticText = if (Test-Path $diagnostics) { Get-Content $diagnostics -Raw } else { "" }
    $beforeInvokeCount = [regex]::Matches($diagnosticText, "IvanBridge.chat invoked").Count
    $beforeCount = [regex]::Matches($diagnosticText, "IvanBridge.chat completed successfully").Count
    Send-ChatPrompt $test.Prompt $test.Name
    Write-Report "Submitted GUI test: $($test.Name)"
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
          $answers = [regex]::Matches($diagnosticText, "(?m)^IvanBridge.chat CI answer JSON: (.+)$")
          if ($answers.Count -lt $nowCount) { throw "No complete real-model answer was recorded for '$($test.Name)'." }
          try {
            $answer = [string](ConvertFrom-Json -InputObject $answers[$answers.Count - 1].Groups[1].Value -ErrorAction Stop)
          }
          catch {
            throw "The complete real-model answer record is not valid JSON for '$($test.Name)'."
          }
          if ($Scenario -eq "self-assessment") {
            Set-Content -LiteralPath (Join-Path $evidence "ivan-self-assessment.md") -Value $answer -Encoding UTF8
            Write-Report "Saved the complete self-assessment response as ivan-self-assessment.md."
          }
          if (-not (Test-ExamAnswer $test.Name $answer $test.Expected)) {
            Write-Report "FAIL: $($test.Name) | expected pattern: $($test.Expected) | actual answer: $answer"
            $failedTests += $test.Name
          }
          else {
            Write-Report "PASS: $($test.Name) | answer: $answer"
          }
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
  $passedCount = $completedCount - $failedTests.Count
  Write-Report "SUMMARY: real-Qwen3-4B GUI turns completed=$completedCount; passed=$passedCount; failed=$($failedTests.Count)."
  $chatCompleted = $true
  Write-Report "All real-Qwen3-4B GUI dialogue turns completed; answer-validation results are recorded above."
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
  if ($failedTests.Count -gt 0) { throw "Real-Qwen3 answer validation failed for: $($failedTests -join ', ')" }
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
