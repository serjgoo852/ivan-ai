/* Ivan AI shell: local chat history and honest capability states. */
(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const form = $("chatForm"), input = $("messageInput"), conversation = $("conversation");
  const sendButton = form.querySelector('button[type="submit"]');
  let bridgeReady = false;
  let chatRequestInFlight = false;
  let modelRefreshTimer = null;
  const historyList = $("chatHistory"), titleNode = $("topTitle");
  const STORAGE_KEY = "ivan-ai.chat-state.v1";
  const PANEL_STATE_KEY = "ivan-ai.panel-state.v1";
  const leftSidebar = $("leftSidebar"), characterPanel = $("characterPanel");
  const leftToggle = $("toggleLeftSidebar"), rightToggle = $("toggleRightSidebar");
  function readPanelState() {
    try {
      const saved = JSON.parse(localStorage.getItem(PANEL_STATE_KEY) || "{}");
      return { leftCollapsed: saved.leftCollapsed === true, rightCollapsed: saved.rightCollapsed !== false };
    } catch (_) { return { leftCollapsed: false, rightCollapsed: true }; }
  }
  let panelState = readPanelState();
  function applyPanelState() {
    leftSidebar?.classList.toggle("is-collapsed", panelState.leftCollapsed);
    characterPanel?.classList.toggle("is-collapsed", panelState.rightCollapsed);
    characterPanel?.setAttribute("aria-hidden", String(panelState.rightCollapsed));
    if (leftToggle) {
      leftToggle.setAttribute("aria-expanded", String(!panelState.leftCollapsed));
      leftToggle.setAttribute("aria-label", panelState.leftCollapsed ? "Показать левую панель" : "Свернуть левую панель");
      leftToggle.title = panelState.leftCollapsed ? "Развернуть левую панель" : "Свернуть левую панель";
    }
    if (rightToggle) {
      rightToggle.setAttribute("aria-expanded", String(!panelState.rightCollapsed));
      rightToggle.setAttribute("aria-label", panelState.rightCollapsed ? "Показать Ивана" : "Скрыть Ивана");
      rightToggle.title = panelState.rightCollapsed ? "Показать Ивана" : "Скрыть Ивана";
    }
  }
  function savePanelState() {
    try { localStorage.setItem(PANEL_STATE_KEY, JSON.stringify(panelState)); } catch (_) {}
    applyPanelState();
  }
  function dismissStartupSplash() {
    const splash = $("startupSplash");
    if (splash) {
      splash.classList.add("is-hidden");
      window.setTimeout(() => splash.remove(), 500);
    }
  }
  leftToggle?.addEventListener("click", () => { panelState.leftCollapsed = !panelState.leftCollapsed; savePanelState(); });
  rightToggle?.addEventListener("click", () => { panelState.rightCollapsed = !panelState.rightCollapsed; savePanelState(); });
  // Keep the new SQLite adapter dormant until all platform and GUI gates pass.
  const SQLITE_HISTORY_ENABLED = false;
  const TRANSLATIONS = {
    "Личный помощник":"Personal assistant","＋ Новый чат":"＋ New chat","РАБОТА":"WORKSPACE",
    "История чатов":"Chat history","Плагины":"Plugins","Инструменты":"Tools","Настройки":"Settings",
    "Локальное приложение":"Local application","Новый диалог":"New chat","Локальная основа":"Local runtime","ГБ":"GB","МБ":"MB","Подключение к Ивану…":"Connecting to Ivan…","Ошибка связи":"Connection error","Запрос не был завершён. Отправьте сообщение повторно.":"The request was interrupted. Please send your message again.",
    "Я Иван.":"I'm Ivan.","Пока я только начинаю. Будем постепенно добавлять мне новые способности.":"I'm just getting started. We'll add new capabilities step by step.",
    "Сначала научимся общаться и выполнять простые действия. Остальное появится вместе с плагинами.":"First, we'll learn to communicate and perform simple tasks. More capabilities will arrive with plugins.",
    "Напишите Ивану сообщение...":"Write a message to Ivan...","Сообщение":"Message","Прикрепить файл":"Attach file",
    "Загрузка файлов пока не подключена":"File uploads are not available yet","Отправить":"Send",
    "Иван будет работать локально и сможет выходить в интернет, когда он доступен.":"Ivan runs locally and can access the internet when available.",
    "Настройки оболочки":"Application settings","История диалогов сохраняется локально. Подключение ИИ определяется текущей конфигурацией и показывается в строке состояния. Голосовой ввод и озвучивание пока не подключены.":"Chat history is stored locally. AI connectivity depends on the current configuration and is shown in the status bar. Voice input and speech output are not available yet.",
    "Плагины пока не подключены.":"Plugins are not connected yet.","Каталог плагинов":"Plugin catalog","Просмотр доступных модулей и подключение новых возможностей.":"Browse available modules and connect new capabilities.","Открыть каталог":"Open catalog","Разрешения":"Permissions","Управление доступом модулей к данным и действиям.":"Manage module access to data and actions.","Настроить разрешения":"Configure permissions","Подключённые модули":"Connected modules","Список подключённых расширений и их состояния.":"List connected extensions and their status.","Посмотреть модули":"View modules","Файлы и папки":"Files and folders","Демонстрация безопасной работы с выбранными папками.":"A demo of safe work with selected folders.","Открыть раздел":"Open section","Приложения Windows":"Windows applications","Демонстрация запуска и управления приложениями.":"A demo of launching and managing applications.","Посмотреть действия":"View actions","Интернет-действия":"Internet actions","Демонстрация поиска и работы с веб-ресурсами.":"A demo of searching and working with web resources.","Открыть инструменты":"Open tools","Прикрепление файлов":"File attachments","Визуальный прототип показывает расположение и поведение кнопки. Реальная загрузка и обработка файлов будут подключены на следующем этапе.":"The visual prototype shows the button placement and interaction. Real file upload and processing will be added later.","Демонстрационный режим — реальные действия пока не подключены.":"Demo mode — real actions are not connected yet.","Понятно":"Got it","Здесь появится каталог, установка, разрешения и управление модулями. Устанавливать неизвестные плагины автоматически Иван не будет.":"A catalog, installation, permissions and module management will appear here. Ivan will not automatically install unknown plugins.",
    "Базовые инструменты ещё разрабатываются.":"Core tools are still in development.","В будущих этапах появятся безопасное открытие выбранных папок и приложений, а также интернет-действия. Сейчас системные команды не выполняются.":"Future releases will add safe access to selected folders and apps, as well as web actions. System commands are not executed yet.",
    "Характеристики компьютера":"Computer specifications","Получение локальных данных…":"Loading local information…","Локальные модели":"Local models",
    "Загрузка начинается только после вашего подтверждения. Размер и лицензия показаны до скачивания; файл проверяется по SHA-256.":"Downloads start only after your confirmation. Size and licence are shown before downloading; files are verified with SHA-256.",
    "Ожидаю подключения к настольной версии.":"Waiting for the desktop app connection.","Компактный вид сообщений":"Compact message layout",
    "Выберите язык интерфейса":"Interface language",
    "Голос и речь":"Voice and speech","Движок речи не подключён. Озвучивание пока недоступно.":"No speech engine is connected. Speech output is not available yet.","Автоматически выбирать язык озвучивания по языку ответа Ивана":"Automatically match speech language to Ivan’s reply language","Настройка сохранена. Будет применена после подключения движка речи.":"Preference saved. It will take effect when a speech engine is connected.","Не удалось сохранить настройку языка озвучивания.":"Could not save the speech language preference.","Подключённый движок: ":"Connected engine: ","Проверяю возможности движка речи…":"Checking speech engine capabilities…","Автоматический выбор языка включён.":"Automatic language selection is enabled.","Автоматический выбор языка выключен.":"Automatic language selection is disabled.","Русский":"Russian","Английский":"English",
    "Удалить диалог":"Delete chat","Голосовой ввод появится на отдельном этапе":"Voice input will be added in a later phase",
    "Ожидаю подключения к Ивану":"Waiting for Ivan to connect","Иван думает…":"Ivan is thinking…","Обрабатываю запрос…":"Processing your request…",
    "Связь с приложением недоступна.":"The application connection is unavailable.","Не удалось получить ответ от ИИ-сервера.":"Could not get a response from the AI server.",
    "Не удалось связаться с Иваном.":"Could not connect to Ivan.","Ошибка связи":"Connection error","Ошибка запроса":"Request error","Ошибка подключения":"Connection error",
    "История только в текущем сеансе":"History is available for this session only","Управление моделями доступно в настольной версии.":"Model management is available in the desktop app.",
    "Файл найден · проверка SHA-256 при выборе":"File found · SHA-256 verified when selected","Не установлена":"Not installed","Выбрана":"Selected",
    "Загрузить":"Download","Загрузить ":"Download ","?\\nРазмер: ":"?\\nSize: ","\\nЛицензия: ":"\\nLicense: ","\\nИсточник: ":"\\nSource: ","\\n\\nФайл будет сохранён в пользовательской папке Иван AI и проверен по SHA-256.":"\\n\\nThe file will be saved in the Ivan AI user folder and verified with SHA-256.","Удалить файл модели ":"Delete model file ","Отключить":"Disable","Выбрать":"Select","Удалить":"Remove","Остановить загрузку":"Cancel download",
    "Останавливаю загрузку…":"Stopping download…","Загрузки нет.":"No active download.","Не удалось получить состояние локальных моделей.":"Could not retrieve local model status.",
    "Не удалось запустить загрузку модели.":"Could not start the model download.",
    "Не удалось изменить выбранную модель.":"Could not change the selected model.",
    "Не удалось удалить файл модели.":"Could not remove the model file.",
    "Не удалось остановить загрузку.":"Could not stop the model download.",
    "Загрузка запущена.":"Download started.","Выбор сохранён. Перезапустите Ивана, чтобы применить модель.":"Selection saved. Restart Ivan to apply the model.",
    "Файл модели удалён.":"Model file removed.","Сведения о компьютере пока недоступны.":"Computer information is not available yet.",
    "Детектор оборудования доступен только в настольной версии.":"Hardware detection is available only in the desktop app.",
    "ОС: ":"OS: ","Архитектура: ":"Architecture: ","Логических процессоров: ":"Logical processors: ",
    "ОЗУ: ":"RAM: "," (доступно ":" (available ","Свободно на диске: ":"Free disk space: ",
    "Видеокарта: ":"Graphics card: ","пока не определена":"not detected yet","Видеопамять: ":"Video memory: ",
    "Графические адаптеры: ":"Graphics adapters: ","локальный budget не определён":"local budget unavailable",
    "локальный budget ":"local budget "," использование приложением ":" used by applications ",
    " (программный)":" (software)","не обнаружены":"none detected",
    "детектор недоступен или не включён в сборку":"detector unavailable or not included in this build",
    "Инструкции CPU: ":"CPU instructions: ","пока не определены":"not detected yet",
    "Состояние ИИ: ":"AI status: ","не выбрана":"not selected","Модель: ":"Model: ","Раздел готовится.":"This section is being prepared.","Иван":"Ivan","Удалить диалог":"Delete chat",
    "Автоматическая загрузка модели и самопроизвольное переключение режима не выполняются.":"Models are never downloaded automatically and the mode is never switched without user action.",
    "Не удалось получить сведения о компьютере.":"Could not retrieve computer information.",
    "не определено":"unknown","Локальная модель готова":"Local model ready","Локальная модель не найдена":"Local model not found",
    "Готов к локальному диалогу":"Ready for a local chat","Проверьте наличие локального runtime и файла модели в каталоге приложения.":"Check that the local runtime and model file are present in the application folder.",
    "ИИ подключён":"AI connected","Ожидает настройки ИИ":"Waiting for AI configuration","Готов к диалогу":"Ready to chat",
    "Укажите настройки совместимого ИИ-сервера в окружении Windows.":"Configure a compatible AI server in the Windows environment.",
    "Загрузка не запускалась.":"No download has been started.",
    "Неизвестная модель.":"Unknown model.",
    "Другая загрузка уже выполняется.":"Another download is already in progress.",
    "Подготовка загрузки…":"Preparing download…",
    "Загрузка модели…":"Downloading model…",
    "Модель загружена и проверена SHA-256.":"Model downloaded and SHA-256 verified.",
    "Загрузка остановлена. Частичный файл сохранён для продолжения.":"Download stopped. The partial file was kept so it can be resumed.",
    "Неожиданная ошибка загрузки. Подробности не содержат секретов.":"Unexpected download error. Details contain no secrets.",
    "Активной загрузки нет.":"There is no active download.",
    "Модель не установлена или не прошла проверку SHA-256.":"The model is not installed or did not pass SHA-256 verification.",
    "Сначала отключите выбранную модель, затем удалите её.":"Deselect the model before removing it.",
    "Отказ: файл модели является символической ссылкой.":"Blocked: the model file is a symbolic link."
  };
  let uiLocale = "ru";
  const t = value => uiLocale === "en" ? (TRANSLATIONS[value] || value) : value;
  function applyLocale(locale) {
    uiLocale = locale === "en" ? "en" : "ru";
    document.documentElement.lang = uiLocale;
    document.title = uiLocale === "en" ? "Ivan" : "Иван";
    const set = (selector, value) => { const node = document.querySelector(selector); if (node) node.textContent = t(value); };
    set(".brand span","Личный помощник"); set(".new-chat","＋ Новый чат"); set(".nav-caption","РАБОТА"); set(".offline-indicator span","Локальное приложение"); set(".status-pill span","Локальная основа");
    document.querySelectorAll(".nav-item[data-panel]").forEach(node => {
      const value = ({chats:"История чатов",plugins:"Плагины",tools:"Инструменты",settings:"Настройки"})[node.dataset.panel];
      const icon = node.querySelector("span");
      if (value) node.replaceChildren(...(icon ? [icon.cloneNode(true),document.createTextNode(" "+t(value))] : [document.createTextNode(t(value))]));
    });
    const field = $("messageInput"); if (field) { field.placeholder=t("Напишите Ивану сообщение..."); field.setAttribute("aria-label",t("Сообщение")); }
    const attach=$("attachButton"); if(attach){attach.setAttribute("aria-label",t("Прикрепить файл"));attach.title=t("Загрузка файлов пока не подключена");}
    const send=form.querySelector('button[type="submit"]'); if(send)send.setAttribute("aria-label",t("Отправить"));
    const hint=document.querySelector(".composer-hint"); if(hint)hint.textContent=t("Иван будет работать локально и сможет выходить в интернет, когда он доступен.");
    if (!historyReady) return;
    renderHistory();
    if(document.querySelector('.nav-item[data-panel="settings"].active')) activatePanel("settings");
    else if(document.querySelector('.nav-item[data-panel="plugins"].active')) activatePanel("plugins");
    else if(document.querySelector('.nav-item[data-panel="tools"].active')) activatePanel("tools");
    else renderChat();
  }
  async function loadLocale(){try{const api=window.pywebview?.api;applyLocale(api?.get_ui_locale?await api.get_ui_locale():"ru");}catch(_){applyLocale("ru");}}

  const welcomeMarkup = () => '<div class="welcome" id="welcome"><div class="welcome-mark">И</div><h1>'+t("Я Иван.")+'</h1><p>'+t("Пока я только начинаю. Будем постепенно добавлять мне новые способности.")+'</p><div class="starter-note"><span class="spark">✳</span><span>'+t("Сначала научимся общаться и выполнять простые действия. Остальное появится вместе с плагинами.")+'</span></div></div>';
  const makeId = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 7);
  const initial = () => ({ chats: [], activeId: null, compact: false });
  let state = initial();
  let historyReady = false;
  let historyInitializing = false;
  let historyFailed = false;
  let recoveredPendingMessages = false;
  let historySaveQueue = Promise.resolve();
  function persist() {
    if (!historyReady || historyFailed) return;
    if (!SQLITE_HISTORY_ENABLED) {
      try { localStorage.setItem(STORAGE_KEY, JSON.stringify(state)); }
      catch (_) { setStatus("История только в текущем сеансе"); }
      return;
    }
    let snapshot;
    try { snapshot = JSON.parse(JSON.stringify(state)); }
    catch (_) { setStatus("Не удалось сохранить историю."); return; }
    const write = historySaveQueue.then(async () => {
      const api = window.pywebview?.api;
      if (!api?.save_chat_state) throw new Error("Связь с хранилищем истории недоступна.");
      const result = await api.save_chat_state(snapshot);
      if (!result?.ok) throw new Error(result?.error || "Не удалось сохранить историю.");
    });
    historySaveQueue = write.catch(() => {
      setStatus("Не удалось сохранить историю. Данные текущего сеанса сохранены в памяти.");
    });
  }
  function showHistoryError(message) {
    historyFailed = true;
    if (sendButton) sendButton.disabled = true;
    const panel = document.createElement("div");
    panel.className = "feature-panel";
    const heading = document.createElement("h1");
    heading.textContent = "История диалогов недоступна";
    const detail = document.createElement("p");
    detail.textContent = message || "Не удалось безопасно загрузить сохранённую историю. Данные не были заменены пустой историей.";
    panel.append(heading, detail);
    conversation.replaceChildren(panel);
    setStatus("Ошибка загрузки истории");
  }
  function initializeLegacyHistory() {
    try {
      const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) || "null");
      if (saved && Array.isArray(saved.chats)) state = { ...initial(), ...saved };
    } catch (_) { /* Preserve the previous session-only fallback when storage is unavailable. */ }
    state.chats.forEach(chat => {
      if (!Array.isArray(chat.messages)) return;
      chat.messages.forEach(message => {
        if (message.pending) {
          message.pending = false;
          message.text = "Запрос не был завершён. Отправьте сообщение повторно.";
          recoveredPendingMessages = true;
        }
      });
    });
    if (state.activeId && !state.chats.some(chat => chat.id === state.activeId)) state.activeId = null;
    if (!state.activeId && state.chats.length) state.activeId = state.chats[state.chats.length - 1].id;
    historyReady = true;
    document.body.classList.toggle("compact-messages", !!state.compact);
    if ($("newChat")) $("newChat").disabled = false;
    if (sendButton) sendButton.disabled = !bridgeReady;
    renderHistory();
    renderChat();
    if (recoveredPendingMessages) persist();
  }
  async function initializeHistory() {
    if (!SQLITE_HISTORY_ENABLED || historyInitializing || historyReady || historyFailed) return;
    historyInitializing = true;
    try {
      const api = window.pywebview?.api;
      if (!api?.initialize_chat_state_json || !api?.save_chat_state) {
        throw new Error("Подключение к безопасному хранилищу истории недоступно.");
      }
      let source = localStorage.getItem(STORAGE_KEY);
      if (source === null) source = JSON.stringify(initial());
      const result = await api.initialize_chat_state_json(source);
      if (!result?.ok || !result.state || !Array.isArray(result.state.chats)) {
        throw new Error(result?.error || "Не удалось проверить сохранённую историю.");
      }
      state = result.state;
      state.chats.forEach(chat => {
        if (!Array.isArray(chat.messages)) return;
        chat.messages.forEach(message => {
          if (message.pending) {
            message.pending = false;
            message.text = "Запрос не был завершён. Отправьте сообщение повторно.";
            recoveredPendingMessages = true;
          }
        });
      });
      if (state.activeId && !state.chats.some(chat => chat.id === state.activeId)) state.activeId = null;
      if (!state.activeId && state.chats.length) state.activeId = state.chats[state.chats.length - 1].id;
      historyReady = true;
      document.body.classList.toggle("compact-messages", !!state.compact);
      if ($("newChat")) $("newChat").disabled = false;
      if (sendButton) sendButton.disabled = !bridgeReady;
      renderHistory();
      renderChat();
      if (recoveredPendingMessages) persist();
    } catch (error) {
      showHistoryError(error?.message || "Не удалось безопасно загрузить сохранённую историю.");
    } finally {
      historyInitializing = false;
    }
  }
  function activeChat() { return state.chats.find(chat => chat.id === state.activeId); }
  function setStatus(message) { const node = $("connectionLabel"); if (node) node.textContent = t(message); }
  function refreshBridgeStatus() {
    if (!window.pywebview?.api?.app_status) return;
    window.pywebview.api.app_status().then(status => setStatus(status.mode)).catch(() => setStatus("Ошибка связи"));
  }
  function markBridgeReady() {
    bridgeReady = Boolean(window.pywebview?.api?.chat);
    if (sendButton) sendButton.disabled = !bridgeReady || !historyReady;
    if (bridgeReady) {
      refreshBridgeStatus();
      loadLocale();
      if (SQLITE_HISTORY_ENABLED) initializeHistory();
    }
  }
  if (sendButton) sendButton.disabled = true;
  if ($("newChat")) $("newChat").disabled = true;
  window.addEventListener("pywebviewready", markBridgeReady);
  if (window.pywebview?.api?.chat) markBridgeReady();
  function safeText(node, value) { node.textContent = String(value ?? ""); }
  function renderHistory() {
    if (!historyReady) return;
    historyList.replaceChildren();
    state.chats.slice().reverse().forEach(chat => {
      const row = document.createElement("div"); row.className = "history-row" + (chat.id === state.activeId ? " selected" : "");
      const open = document.createElement("button"); open.type = "button"; open.className = "history-open"; open.textContent = t(chat.title || "Новый диалог"); open.title = open.textContent;
      open.addEventListener("click", () => { state.activeId = chat.id; persist(); renderChat(); renderHistory(); activatePanel("chats"); });
      const remove = document.createElement("button"); remove.type = "button"; remove.className = "history-delete"; remove.textContent = "×"; remove.setAttribute("aria-label", t("Удалить диалог"));
      remove.addEventListener("click", () => { state.chats = state.chats.filter(item => item.id !== chat.id); if (state.activeId === chat.id) state.activeId = (state.chats.length ? state.chats[state.chats.length - 1].id : null); persist(); renderHistory(); if (document.querySelector('.nav-item[data-panel="chats"].active')) renderChat(); });
      row.append(open, remove); historyList.append(row);
    });
  }
  function renderChat() {
    if (!historyReady) return;
    conversation.replaceChildren();
    const chat = activeChat();
    titleNode.textContent = chat?.title || "Новый диалог";
    if (!chat || !chat.messages.length) return;
    chat.messages.forEach(message => addMessage(message.text, message.role, false));
    conversation.scrollTop = conversation.scrollHeight;
  }
  function addMessage(text, role, scroll = true) {
    const row = document.createElement("div"); row.className = "message-row" + (role === "assistant" ? " assistant-row" : "");
    const bubble = document.createElement("div"); bubble.className = "message-bubble"; safeText(bubble, text);
    row.appendChild(bubble); conversation.appendChild(row);
    if (scroll) conversation.scrollTop = conversation.scrollHeight;
  }
  function createChat() {
    if (!historyReady || historyFailed) return;
    const chat = { id: makeId(), title: "Новый диалог", messages: [] };
    state.chats.push(chat); state.activeId = chat.id; persist(); renderHistory(); renderChat(); activatePanel("chats"); input.value = ""; input.focus();
  }
  function showDemoDialog(titleText, bodyText) {
    const existing = document.getElementById("demoDialog");
    existing?.remove();
    const dialog = document.createElement("dialog");
    dialog.id = "demoDialog";
    dialog.className = "demo-dialog";
    const heading = document.createElement("h2"); heading.textContent = t(titleText);
    const body = document.createElement("p"); body.textContent = t(bodyText);
    const note = document.createElement("p"); note.className = "demo-dialog-note"; note.textContent = t("Демонстрационный режим — реальные действия пока не подключены.");
    const close = document.createElement("button"); close.type = "button"; close.className = "demo-action"; close.textContent = t("Понятно");
    close.addEventListener("click", () => dialog.close());
    dialog.append(heading, body, note, close);
    dialog.addEventListener("close", () => dialog.remove(), { once: true });
    document.body.appendChild(dialog);
    dialog.showModal();
  }
  function activatePanel(name) {
    if (modelRefreshTimer !== null) { window.clearInterval(modelRefreshTimer); modelRefreshTimer = null; }
    document.querySelectorAll(".nav-item[data-panel]").forEach(item => item.classList.toggle("active", item.dataset.panel === name));
    historyList.hidden = name !== "chats";
    titleNode.textContent = ({chats:t("История чатов"), plugins:t("Плагины"), tools:t("Инструменты"), settings:t("Настройки")})[name] || "Иван";
    if (name === "chats") { renderChat(); return; }
    conversation.replaceChildren();
    const panel = document.createElement("div"); panel.className = "feature-panel" + (name === "settings" ? " settings-panel" : "");
    const heading = document.createElement("h1"); heading.textContent = titleNode.textContent; panel.appendChild(heading);
    const description = document.createElement("p");
    const sections = {
      plugins: [t("Плагины пока не подключены."), t("Здесь появится каталог, установка, разрешения и управление модулями. Устанавливать неизвестные плагины автоматически Иван не будет.")],
      tools: [t("Базовые инструменты ещё разрабатываются."), t("В будущих этапах появятся безопасное открытие выбранных папок и приложений, а также интернет-действия.")],
      settings: [t("Настройки оболочки"), t("История диалогов сохраняется локально. Подключение ИИ определяется текущей конфигурацией и показывается в строке состояния. Голосовой ввод и озвучивание пока не подключены.")]
    };
    (sections[name] || ["Раздел готовится.", ""]) .forEach((text, index) => { if (!index) heading.textContent = text; else description.textContent = text; });
    panel.appendChild(description);
    if (name === "settings") {
      const localeLabel=document.createElement("label"); localeLabel.className="setting-row"; localeLabel.htmlFor="uiLocaleSelect"; localeLabel.textContent=t("Выберите язык интерфейса");
      const localeSelect=document.createElement("select"); localeSelect.id="uiLocaleSelect"; localeSelect.className="locale-select"; localeSelect.setAttribute("aria-label",t("Выберите язык интерфейса"));
      [["ru","Русский"],["en","Английский"]].forEach(([value,label])=>{const option=document.createElement("option");option.value=value;option.textContent=t(label);localeSelect.appendChild(option);});
      localeSelect.value=uiLocale; localeSelect.addEventListener("change",async()=>{const next=localeSelect.value;try{const result=await window.pywebview?.api?.set_ui_locale?.(next);if(result&&result.ok===false)throw new Error("save failed");applyLocale(next);}catch(_){localeSelect.value=uiLocale;}}); panel.append(localeLabel,localeSelect);
      const voiceCard = document.createElement("section");
      voiceCard.className = "hardware-card voice-settings";
      const voiceHeading = document.createElement("h2"); voiceHeading.textContent = t("Голос и речь");
      const voiceStatus = document.createElement("p"); voiceStatus.setAttribute("role", "status"); voiceStatus.setAttribute("aria-live", "polite"); voiceStatus.textContent = t("Проверяю возможности движка речи…");
      const autoLanguageLabel = document.createElement("label"); autoLanguageLabel.className = "setting-row voice-auto-language";
      const autoLanguage = document.createElement("input"); autoLanguage.type = "checkbox"; autoLanguage.disabled = true;
      autoLanguageLabel.append(autoLanguage, document.createTextNode(" " + t("Автоматически выбирать язык озвучивания по языку ответа Ивана")));
      voiceCard.append(voiceHeading, voiceStatus, autoLanguageLabel);
      panel.appendChild(voiceCard);
      async function loadVoiceSettings() {
        const api = window.pywebview?.api;
        if (!api?.get_speech_capabilities || !api?.get_voice_settings || !api?.set_voice_settings) {
          voiceStatus.textContent = t("Движок речи не подключён. Озвучивание пока недоступно.");
          return;
        }
        try {
          const [capabilities, settingsResult] = await Promise.all([api.get_speech_capabilities(), api.get_voice_settings()]);
          const settings = settingsResult?.settings || settingsResult;
          voiceStatus.textContent = capabilities?.available && capabilities?.engine?.display_name
            ? t("Подключённый движок: ") + capabilities.engine.display_name
            : t("Движок речи не подключён. Озвучивание пока недоступно.");
          if (!settings || typeof settings.auto_language !== "boolean") return;
          autoLanguage.checked = settings.auto_language;
          autoLanguage.disabled = false;
          autoLanguage.addEventListener("change", async () => {
            autoLanguage.disabled = true;
            const updated = { ...settings, auto_language: autoLanguage.checked };
            try {
              const result = await api.set_voice_settings(updated);
              if (!result?.ok) throw new Error("save failed");
              settings.auto_language = autoLanguage.checked;
              voiceStatus.textContent = t("Настройка сохранена. Будет применена после подключения движка речи.");
            } catch (_) {
              autoLanguage.checked = settings.auto_language;
              voiceStatus.textContent = t("Не удалось сохранить настройку языка озвучивания.");
            } finally { autoLanguage.disabled = false; }
          });
        } catch (_) {
          voiceStatus.textContent = t("Движок речи не подключён. Озвучивание пока недоступно.");
        }
      }
      loadVoiceSettings();
      const hardwareCard = document.createElement("section");
      hardwareCard.className = "hardware-card";
      const hardwareTitle = document.createElement("h2");
      hardwareTitle.textContent = t("Характеристики компьютера");
      const hardwareDetails = document.createElement("p");
      hardwareDetails.textContent = t("Получение локальных данных…");
      hardwareCard.append(hardwareTitle, hardwareDetails);
      panel.appendChild(hardwareCard);
      const modelCard = document.createElement("section");
      modelCard.className = "hardware-card model-manager";
      const modelHeading = document.createElement("h2"); modelHeading.textContent = t("Локальные модели");
      const modelIntro = document.createElement("p"); modelIntro.textContent = t("Загрузка начинается только после вашего подтверждения. Размер и лицензия показаны до скачивания; файл проверяется по SHA-256.");
      const modelList = document.createElement("div"); modelList.className = "model-list";
      const modelStatus = document.createElement("p"); modelStatus.className = "model-status"; modelStatus.setAttribute("role", "status"); modelStatus.setAttribute("aria-live", "polite"); modelStatus.textContent = t("Ожидаю подключения к настольной версии.");
      const modelProgress = document.createElement("progress"); modelProgress.max = 100; modelProgress.value = 0; modelProgress.setAttribute("aria-label", t("Загрузка модели…")); modelProgress.hidden = true;
      modelCard.append(modelHeading, modelIntro, modelList, modelProgress, modelStatus);
      panel.appendChild(modelCard);
      let modelActionMessage = "";
      let lastDownloadState = null;
      async function refreshModels() {
        const api = window.pywebview?.api;
        if (!api?.model_catalog) { modelStatus.textContent = "Управление моделями доступно в настольной версии."; return; }
        try {
          const catalog = await api.model_catalog();
          modelList.replaceChildren();
          catalog.models.forEach(model => {
            const row = document.createElement("div"); row.className = "model-row";
            const details = document.createElement("div"); details.className = "model-details";
            const name = document.createElement("strong"); name.textContent = model.name;
            const meta = document.createElement("span"); meta.textContent = (model.size_bytes / (1024 ** 3)).toFixed(2) + " " + t("ГБ") + " · " + model.license + " · " + (model.installed ? t("Файл найден · проверка SHA-256 при выборе") : t("Не установлена")) + (model.selected ? " · " + t("Выбрана") : "");
            details.append(name, meta); row.appendChild(details);
            const actions = document.createElement("div"); actions.className = "model-actions";
            if (!model.installed) {
              const download = document.createElement("button"); download.type = "button"; download.textContent = t("Загрузить");
              download.addEventListener("click", async () => {
                const size = (model.size_bytes / (1024 ** 3)).toFixed(2);
                const accepted = window.confirm(t("Загрузить ") + model.name + t("?\nРазмер: ") + size + " " + t("ГБ") + t("\nЛицензия: ") + model.license + t("\nИсточник: ") + model.source + t("\n\nФайл будет сохранён в пользовательской папке Иван AI и проверен по SHA-256."));
                if (!accepted) return;
                try {
                  const result = await api.start_model_download(model.id);
                  modelActionMessage = result?.ok ? t("Загрузка запущена.") : t(result?.error || "Не удалось запустить загрузку модели.");
                  modelStatus.textContent = modelActionMessage;
                  await refreshModels();
                } catch (_) {
                  modelActionMessage = t("Не удалось запустить загрузку модели.");
                  modelStatus.textContent = modelActionMessage;
                }
              }); actions.appendChild(download);
            } else {
              const choose = document.createElement("button"); choose.type = "button"; choose.textContent = model.selected ? t("Отключить") : t("Выбрать");
              choose.addEventListener("click", async () => {
                try {
                  const result = await api.select_model(model.selected ? null : model.id);
                  modelActionMessage = result?.ok ? t("Выбор сохранён. Перезапустите Ивана, чтобы применить модель.") : t(result?.error || "Не удалось изменить выбранную модель.");
                  modelStatus.textContent = modelActionMessage;
                  await refreshModels();
                } catch (_) {
                  modelActionMessage = t("Не удалось изменить выбранную модель.");
                  modelStatus.textContent = modelActionMessage;
                }
              }); actions.appendChild(choose);
              const remove = document.createElement("button"); remove.type = "button"; remove.textContent = t("Удалить");
              remove.disabled = model.selected;
              remove.addEventListener("click", async () => {
                if (!window.confirm(t("Удалить файл модели ") + model.name + t("?"))) return;
                try {
                  const result = await api.remove_model(model.id);
                  modelActionMessage = result?.ok ? t("Файл модели удалён.") : t(result?.error || "Не удалось удалить файл модели.");
                  modelStatus.textContent = modelActionMessage;
                  await refreshModels();
                } catch (_) {
                  modelActionMessage = t("Не удалось удалить файл модели.");
                  modelStatus.textContent = modelActionMessage;
                }
              }); actions.appendChild(remove);
            }
            row.appendChild(actions); modelList.appendChild(row);
          });
          const download = catalog.download || {};
          if (download.state !== lastDownloadState) {
            lastDownloadState = download.state;
            modelActionMessage = "";
          }
          if (download.state === "downloading") {
            modelProgress.hidden = false;
            modelProgress.value = download.total ? (download.downloaded / download.total) * 100 : 0;
            const progressText = t(download.message) + " " + (download.downloaded / (1024 ** 2)).toFixed(0) + " / " + (download.total / (1024 ** 2)).toFixed(0) + " " + t("МБ");
            modelStatus.textContent = modelActionMessage ? modelActionMessage + " " + progressText : progressText;
            const cancel = document.createElement("button"); cancel.type = "button"; cancel.textContent = t("Остановить загрузку");
            cancel.addEventListener("click", async () => {
              try {
                const result = await api.cancel_model_download();
                modelActionMessage = result?.ok ? t("Останавливаю загрузку…") : t(result?.error || "Не удалось остановить загрузку.");
                await refreshModels();
              } catch (_) {
                modelActionMessage = t("Не удалось остановить загрузку.");
                modelStatus.textContent = modelActionMessage;
              }
            });
            modelStatus.appendChild(cancel);
          } else {
            modelProgress.hidden = true;
            modelStatus.textContent = modelActionMessage || t(download.message || "Загрузки нет.");
          }
        } catch (_) {
          modelActionMessage = "";
          modelStatus.textContent = t("Не удалось получить состояние локальных моделей.");
        }
      }
      refreshModels();
      modelRefreshTimer = window.setInterval(() => {
        if (document.body.contains(modelCard) && !modelCard.closest("[hidden]")) refreshModels();
      }, 1200);
      if (window.pywebview?.api?.app_status) {
        window.pywebview.api.app_status().then(status => {
          const h = status?.hardware;
          if (!h) { hardwareDetails.textContent = "Сведения о компьютере пока недоступны."; return; }
          const mb = value => value == null ? "не определено" : (Math.round(value / 1024) + " ГБ");
          const gbFromBytes = value => value == null ? "не определено" : ((value / (1024 ** 3)).toFixed(1) + " ГБ");
          hardwareDetails.textContent = [
            t("ОС: ") + (h.os_name || t("не определено")) + " " + (h.os_version || ""),
            t("Архитектура: ") + (h.architecture || t("не определено")),
            t("Логических процессоров: ") + (h.cpu_cores ?? t("не определено")),
            t("ОЗУ: ") + mb(h.ram_total_mb) + t(" (доступно ") + mb(h.ram_available_mb) + ")",
            t("Свободно на диске: ") + mb(h.disk_free_mb),
            t("Видеокарта: ") + (h.gpu_name || t("пока не определена")),
            t("Видеопамять: ") + mb(h.gpu_vram_mb),
            t("Графические адаптеры: ") + (Array.isArray(h.gpu_adapters)
              ? (h.gpu_adapters.length
                ? h.gpu_adapters.map(adapter => {
                    const budget = adapter.local_memory_budget_bytes == null
                      ? t("локальный budget не определён")
                      : t("локальный budget ") + gbFromBytes(adapter.local_memory_budget_bytes)
                        + t(", использование приложением ") + gbFromBytes(adapter.local_memory_usage_bytes);
                    return adapter.name + (adapter.software ? t(" (программный)") : "")
                      + " — " + budget;
                  }).join("; ")
                : t("не обнаружены"))
              : t("детектор недоступен или не включён в сборку")),
            t("Инструкции CPU: ") + (h.cpu_features ? Array.from(h.cpu_features).join(", ") : t("пока не определены")),
            t("Состояние ИИ: ") + t(status?.mode || "не определено"),
            t("Модель: ") + (status?.model || t("не выбрана")),
            t("Автоматическая загрузка модели и самопроизвольное переключение режима не выполняются.")
          ].join("\n");
        }).catch(() => { hardwareDetails.textContent = t("Не удалось получить сведения о компьютере."); });
      } else {
        hardwareDetails.textContent = t("Детектор оборудования доступен только в настольной версии.");
      }
      const label = document.createElement("label"); label.className = "setting-row";
      const check = document.createElement("input"); check.type = "checkbox"; check.checked = !!state.compact;
      check.addEventListener("change", () => { state.compact = check.checked; document.body.classList.toggle("compact-messages", state.compact); persist(); });
      label.append(check, document.createTextNode(" "+t("Компактный вид сообщений"))); panel.appendChild(label);
      document.body.classList.toggle("compact-messages", !!state.compact);
    }
    if (name === "plugins" || name === "tools") {
      const cards = name === "plugins" ? [
        ["Каталог плагинов", "Просмотр доступных модулей и подключение новых возможностей.", "Открыть каталог", "Каталог плагинов"],
        ["Разрешения", "Управление доступом модулей к данным и действиям.", "Настроить разрешения", "Разрешения плагинов"],
        ["Подключённые модули", "Список подключённых расширений и их состояния.", "Посмотреть модули", "Подключённые плагины"]
      ] : [
        ["Файлы и папки", "Демонстрация безопасной работы с выбранными папками.", "Открыть раздел", "Файлы и папки"],
        ["Приложения Windows", "Демонстрация запуска и управления приложениями.", "Посмотреть действия", "Приложения Windows"],
        ["Интернет-действия", "Демонстрация поиска и работы с веб-ресурсами.", "Открыть инструменты", "Интернет-действия"]
      ];
      const grid = document.createElement("div"); grid.className = "demo-card-grid";
      cards.forEach(([title, detail, action, dialogTitle]) => {
        const card = document.createElement("section"); card.className = "demo-feature-card";
        const cardTitle = document.createElement("h2"); cardTitle.textContent = t(title);
        const cardDetail = document.createElement("p"); cardDetail.textContent = t(detail);
        const button = document.createElement("button"); button.type = "button"; button.className = "demo-action"; button.textContent = t(action);
        button.addEventListener("click", () => showDemoDialog(dialogTitle, detail));
        card.append(cardTitle, cardDetail, button); grid.appendChild(card);
      });
      panel.appendChild(grid);
    }
    conversation.appendChild(panel);
  }
  // Enter submits; Shift+Enter inserts a newline. Ignore IME composition keystrokes.
  input.addEventListener("keydown", event => {
    if (event.key !== "Enter" || event.shiftKey || event.isComposing) return;
    event.preventDefault();
    if (!sendButton?.disabled) form.requestSubmit(sendButton);
  });

  form.addEventListener("submit", async event => {
    event.preventDefault();
    if (!historyReady || historyFailed) {
      setStatus("История диалогов ещё не загружена.");
      return;
    }
    if (!bridgeReady || !window.pywebview?.api?.chat) {
      setStatus("Ожидаю подключения к Ивану");
      return;
    }
    if (chatRequestInFlight) return;
    const text = input.value.trim(); if (!text) return;
    chatRequestInFlight = true;
    if (sendButton) sendButton.disabled = true;
    if (!activeChat()) { state.chats.push({id:makeId(),title:"Новый диалог",messages:[]}); state.activeId=state.chats[state.chats.length - 1].id; }
    const chat = activeChat();
    chat.messages.push({role:"user",text});
    if (chat.title === "Новый диалог") chat.title = text.length > 34 ? text.slice(0,34) + "…" : text;
    const pending = {role:"assistant",text:t("Иван думает…"),pending:true};
    chat.messages.push(pending);
    persist(); renderChat(); renderHistory(); activatePanel("chats");
    input.value = ""; input.style.height = "auto"; input.focus(); setStatus("Обрабатываю запрос…");
    try {
      if (!window.pywebview?.api?.chat) throw new Error("Связь с приложением недоступна.");
      const messages = chat.messages.filter(item => !item.pending).map(item => ({role:item.role,content:item.text}));
      const result = await window.pywebview.api.chat(messages);
      const index = chat.messages.indexOf(pending);
      if (index >= 0) {
        chat.messages[index] = result?.ok
          ? {role:"assistant",text:String(result.answer)}
          : {role:"assistant",text:String(result?.error || "Не удалось получить ответ от ИИ-сервера.")};
      }
      if (result?.ok) refreshBridgeStatus();
      else setStatus("Ошибка запроса");
    } catch (error) {
      const index = chat.messages.indexOf(pending);
      if (index >= 0) chat.messages[index] = {role:"assistant",text:error?.message || "Не удалось связаться с Иваном."};
      setStatus("Ошибка подключения");
    } finally {
      chatRequestInFlight = false;
      if (sendButton) sendButton.disabled = !bridgeReady;
    }
    persist(); renderHistory();
    if (document.querySelector('.nav-item[data-panel="chats"].active')) renderChat();
  });
  input.addEventListener("input", () => { input.style.height = "auto"; input.style.height = Math.min(input.scrollHeight,150) + "px"; });
  $("attachButton")?.addEventListener("click", () => showDemoDialog("Прикрепление файлов", "Визуальный прототип показывает расположение и поведение кнопки. Реальная загрузка и обработка файлов будут подключены на следующем этапе."));
  const micButton = $("micButton"), soundButton = $("soundButton");
  const SpeechRecognitionAPI = window.SpeechRecognition || window.webkitSpeechRecognition;
  let recognition = null;
  if (micButton) {
    if (SpeechRecognitionAPI) {
      recognition = new SpeechRecognitionAPI();
      recognition.lang = "ru-RU";
      recognition.interimResults = true;
      recognition.continuous = false;
      recognition.addEventListener("result", event => {
        const transcript = Array.from(event.results).map(result => result[0]?.transcript || "").join("");
        if (transcript) input.value = transcript;
        input.dispatchEvent(new Event("input", { bubbles: true }));
      });
      recognition.addEventListener("start", () => { micButton.classList.add("is-active"); micButton.title = "Слушаю…"; });
      recognition.addEventListener("end", () => { micButton.classList.remove("is-active"); micButton.title = "Голосовой ввод"; input.focus(); });
      recognition.addEventListener("error", event => { setStatus(event.error === "not-allowed" ? "Нет разрешения на микрофон." : "Голосовой ввод недоступен."); });
      micButton.addEventListener("click", () => {
        try { if (micButton.classList.contains("is-active")) recognition.stop(); else recognition.start(); }
        catch (_) { setStatus("Не удалось запустить микрофон."); }
      });
    } else {
      micButton.addEventListener("click", () => setStatus("Голосовой ввод не поддерживается этим встроенным браузером."));
    }
  }
  // Standalone UI preview: browser speech only; no model/brain integration.
  soundButton?.addEventListener("click", () => {
    const chat = activeChat();
    const lastAnswer = chat?.messages?.slice().reverse().find(message => message.role === "assistant" && !message.pending)?.text;
    if (!lastAnswer) { setStatus("Пока нечего озвучивать."); return; }
    if (!window.speechSynthesis || !window.SpeechSynthesisUtterance) { setStatus("Озвучивание не поддерживается этим встроенным браузером."); return; }
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(lastAnswer);
    utterance.lang = uiLocale === "ru" ? "ru-RU" : "en-US";
    utterance.rate = 1;
    const characterStage = document.querySelector(".character-stage");
    utterance.onstart = () => characterStage?.classList.add("is-speaking");
    utterance.onend = utterance.onerror = () => characterStage?.classList.remove("is-speaking");
    window.speechSynthesis.speak(utterance);
  });
  $("newChat").addEventListener("click", createChat);
  document.querySelectorAll(".nav-item[data-panel]").forEach(item => item.addEventListener("click", () => activatePanel(item.dataset.panel)));
  applyLocale("ru");
  applyPanelState();
  window.setTimeout(dismissStartupSplash, 1150);
  setStatus("Подключение к Ивану…");
  if (SQLITE_HISTORY_ENABLED) {
    if (bridgeReady) initializeHistory();
  } else {
    initializeLegacyHistory();
  }
  // Give the first message field focus so keyboard-only interaction works immediately.
  input.focus();
})();