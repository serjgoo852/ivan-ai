/* Ivan AI shell: local chat history and honest capability states. */
(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const form = $("chatForm"), input = $("messageInput"), conversation = $("conversation");
  const sendButton = form.querySelector('button[type="submit"]');
  let bridgeReady = false;
  let modelRefreshTimer = null;
  const historyList = $("chatHistory"), titleNode = $("topTitle");
  const STORAGE_KEY = "ivan-ai.chat-state.v1";
  const WELCOME = '<div class="welcome" id="welcome"><div class="welcome-mark">И</div><h1>Я Иван.</h1><p>Пока я только начинаю. Будем постепенно добавлять мне новые способности.</p><div class="starter-note"><span class="spark">✳</span><span>Сначала научимся общаться и выполнять простые действия. Остальное появится вместе с плагинами.</span></div></div>';
  const makeId = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 7);
  const initial = () => ({ chats: [], activeId: null, compact: false });
  let state = initial();
  try {
    const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) || "null");
    if (saved && Array.isArray(saved.chats)) state = { ...initial(), ...saved };
  } catch (_) { /* Storage may be disabled; the current session still works. */ }
  function persist() {
    try { localStorage.setItem(STORAGE_KEY, JSON.stringify(state)); }
    catch (_) { setStatus("История только в текущем сеансе"); }
  }
  function activeChat() { return state.chats.find(chat => chat.id === state.activeId); }
  function setStatus(message) { const node = $("connectionLabel"); if (node) node.textContent = message; }
  function refreshBridgeStatus() {
    if (!window.pywebview?.api?.app_status) return;
    window.pywebview.api.app_status().then(status => setStatus(status.mode)).catch(() => setStatus("Ошибка связи"));
  }
  function markBridgeReady() {
    bridgeReady = Boolean(window.pywebview?.api?.chat);
    if (sendButton) sendButton.disabled = !bridgeReady;
    if (bridgeReady) refreshBridgeStatus();
  }
  if (sendButton) sendButton.disabled = true;
  window.addEventListener("pywebviewready", markBridgeReady);
  if (window.pywebview?.api?.chat) markBridgeReady();
  function safeText(node, value) { node.textContent = String(value ?? ""); }
  function renderHistory() {
    historyList.replaceChildren();
    state.chats.slice().reverse().forEach(chat => {
      const row = document.createElement("div"); row.className = "history-row" + (chat.id === state.activeId ? " selected" : "");
      const open = document.createElement("button"); open.type = "button"; open.className = "history-open"; open.textContent = chat.title || "Новый диалог"; open.title = open.textContent;
      open.addEventListener("click", () => { state.activeId = chat.id; persist(); renderChat(); renderHistory(); activatePanel("chats"); });
      const remove = document.createElement("button"); remove.type = "button"; remove.className = "history-delete"; remove.textContent = "×"; remove.setAttribute("aria-label", "Удалить диалог");
      remove.addEventListener("click", () => { state.chats = state.chats.filter(item => item.id !== chat.id); if (state.activeId === chat.id) state.activeId = (state.chats.length ? state.chats[state.chats.length - 1].id : null); persist(); renderChat(); renderHistory(); });
      row.append(open, remove); historyList.append(row);
    });
  }
  function renderChat() {
    conversation.replaceChildren();
    const chat = activeChat();
    titleNode.textContent = chat?.title || "Новый диалог";
    if (!chat || !chat.messages.length) { conversation.innerHTML = WELCOME; return; }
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
    const chat = { id: makeId(), title: "Новый диалог", messages: [] };
    state.chats.push(chat); state.activeId = chat.id; persist(); renderHistory(); renderChat(); activatePanel("chats"); input.value = ""; input.focus();
  }
  function activatePanel(name) {
    if (modelRefreshTimer !== null) { window.clearInterval(modelRefreshTimer); modelRefreshTimer = null; }
    document.querySelectorAll(".nav-item[data-panel]").forEach(item => item.classList.toggle("active", item.dataset.panel === name));
    historyList.hidden = name !== "chats";
    titleNode.textContent = ({chats:"История чатов", plugins:"Плагины", tools:"Инструменты", settings:"Настройки"})[name] || "Иван";
    if (name === "chats") { renderChat(); return; }
    conversation.replaceChildren();
    const panel = document.createElement("div"); panel.className = "feature-panel";
    const heading = document.createElement("h1"); heading.textContent = titleNode.textContent; panel.appendChild(heading);
    const description = document.createElement("p");
    const sections = {
      plugins: ["Плагины пока не подключены.", "Здесь появится каталог, установка, разрешения и управление модулями. Устанавливать неизвестные плагины автоматически Иван не будет."],
      tools: ["Базовые инструменты ещё разрабатываются.", "В будущих этапах появятся безопасное открытие выбранных папок и приложений, а также интернет-действия. Сейчас системные команды не выполняются."],
      settings: ["Настройки оболочки", "История диалогов сохраняется локально. Подключение ИИ определяется текущей конфигурацией и показывается в строке состояния. Голосовой ввод и озвучивание пока не подключены."]
    };
    (sections[name] || ["Раздел готовится.", ""]) .forEach((text, index) => { if (!index) heading.textContent = text; else description.textContent = text; });
    panel.appendChild(description);
    if (name === "settings") {
      const hardwareCard = document.createElement("section");
      hardwareCard.className = "hardware-card";
      const hardwareTitle = document.createElement("h2");
      hardwareTitle.textContent = "Характеристики компьютера";
      const hardwareDetails = document.createElement("p");
      hardwareDetails.textContent = "Получение локальных данных…";
      hardwareCard.append(hardwareTitle, hardwareDetails);
      panel.appendChild(hardwareCard);
      const modelCard = document.createElement("section");
      modelCard.className = "hardware-card model-manager";
      const modelHeading = document.createElement("h2"); modelHeading.textContent = "Локальные модели";
      const modelIntro = document.createElement("p"); modelIntro.textContent = "Загрузка начинается только после вашего подтверждения. Размер и лицензия показаны до скачивания; файл проверяется по SHA-256.";
      const modelList = document.createElement("div"); modelList.className = "model-list";
      const modelStatus = document.createElement("p"); modelStatus.className = "model-status"; modelStatus.textContent = "Ожидаю подключения к настольной версии.";
      const modelProgress = document.createElement("progress"); modelProgress.max = 100; modelProgress.value = 0; modelProgress.hidden = true;
      modelCard.append(modelHeading, modelIntro, modelList, modelProgress, modelStatus);
      panel.appendChild(modelCard);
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
            const meta = document.createElement("span"); meta.textContent = (model.size_bytes / (1024 ** 3)).toFixed(2) + " ГБ · " + model.license + " · " + (model.installed ? "Файл найден · проверка SHA-256 при выборе" : "Не установлена") + (model.selected ? " · Выбрана" : "");
            details.append(name, meta); row.appendChild(details);
            const actions = document.createElement("div"); actions.className = "model-actions";
            if (!model.installed) {
              const download = document.createElement("button"); download.type = "button"; download.textContent = "Загрузить";
              download.addEventListener("click", async () => {
                const size = (model.size_bytes / (1024 ** 3)).toFixed(2);
                const accepted = window.confirm("Загрузить " + model.name + "?\nРазмер: " + size + " ГБ\nЛицензия: " + model.license + "\nИсточник: " + model.source + "\n\nФайл будет сохранён в пользовательской папке Иван AI и проверен по SHA-256.");
                if (!accepted) return;
                const result = await api.start_model_download(model.id);
                modelStatus.textContent = result.ok ? "Загрузка запущена." : result.error;
                refreshModels();
              }); actions.appendChild(download);
            } else {
              const choose = document.createElement("button"); choose.type = "button"; choose.textContent = model.selected ? "Отключить" : "Выбрать";
              choose.addEventListener("click", async () => {
                const result = await api.select_model(model.selected ? null : model.id);
                modelStatus.textContent = result.ok ? "Выбор сохранён. Перезапустите Ивана, чтобы применить модель." : result.error;
                refreshModels();
              }); actions.appendChild(choose);
              const remove = document.createElement("button"); remove.type = "button"; remove.textContent = "Удалить";
              remove.disabled = model.selected;
              remove.addEventListener("click", async () => {
                if (!window.confirm("Удалить файл модели " + model.name + "?")) return;
                const result = await api.remove_model(model.id);
                modelStatus.textContent = result.ok ? "Файл модели удалён." : result.error;
                refreshModels();
              }); actions.appendChild(remove);
            }
            row.appendChild(actions); modelList.appendChild(row);
          });
          const download = catalog.download || {};
          if (download.state === "downloading") {
            modelProgress.hidden = false;
            modelProgress.value = download.total ? (download.downloaded / download.total) * 100 : 0;
            modelStatus.textContent = download.message + " " + (download.downloaded / (1024 ** 2)).toFixed(0) + " / " + (download.total / (1024 ** 2)).toFixed(0) + " МБ";
            const cancel = document.createElement("button"); cancel.type = "button"; cancel.textContent = "Остановить загрузку";
            cancel.addEventListener("click", async () => { await api.cancel_model_download(); modelStatus.textContent = "Останавливаю загрузку…"; });
            modelStatus.appendChild(cancel);
          } else {
            modelProgress.hidden = true;
            modelStatus.textContent = download.message || "Загрузки нет.";
          }
        } catch (_) { modelStatus.textContent = "Не удалось получить состояние локальных моделей."; }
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
            "ОС: " + (h.os_name || "не определено") + " " + (h.os_version || ""),
            "Архитектура: " + (h.architecture || "не определено"),
            "Логических процессоров: " + (h.cpu_cores ?? "не определено"),
            "ОЗУ: " + mb(h.ram_total_mb) + " (доступно " + mb(h.ram_available_mb) + ")",
            "Свободно на диске: " + mb(h.disk_free_mb),
            "Видеокарта: " + (h.gpu_name || "пока не определена"),
            "Видеопамять: " + mb(h.gpu_vram_mb),
            "Графические адаптеры: " + (Array.isArray(h.gpu_adapters)
              ? (h.gpu_adapters.length
                ? h.gpu_adapters.map(adapter => {
                    const budget = adapter.local_memory_budget_bytes == null
                      ? "локальный budget не определён"
                      : "локальный budget " + gbFromBytes(adapter.local_memory_budget_bytes)
                        + ", использование приложением " + gbFromBytes(adapter.local_memory_usage_bytes);
                    return adapter.name + (adapter.software ? " (программный)" : "")
                      + " — " + budget;
                  }).join("; ")
                : "не обнаружены")
              : "детектор недоступен или не включён в сборку"),
            "Инструкции CPU: " + (h.cpu_features ? Array.from(h.cpu_features).join(", ") : "пока не определены"),
            "Состояние ИИ: " + (status?.mode || "не определено"),
            "Модель: " + (status?.model || "не выбрана"),
            "Автоматическая загрузка модели и самопроизвольное переключение режима не выполняются."
          ].join("\n");
        }).catch(() => { hardwareDetails.textContent = "Не удалось получить сведения о компьютере."; });
      } else {
        hardwareDetails.textContent = "Детектор оборудования доступен только в настольной версии.";
      }
      const label = document.createElement("label"); label.className = "setting-row";
      const check = document.createElement("input"); check.type = "checkbox"; check.checked = !!state.compact;
      check.addEventListener("change", () => { state.compact = check.checked; document.body.classList.toggle("compact-messages", state.compact); persist(); });
      label.append(check, document.createTextNode(" Компактный вид сообщений")); panel.appendChild(label);
      document.body.classList.toggle("compact-messages", !!state.compact);
    }
    conversation.appendChild(panel);
  }
  form.addEventListener("submit", async event => {
    event.preventDefault();
    if (!bridgeReady || !window.pywebview?.api?.chat) {
      setStatus("Ожидаю подключения к Ивану");
      return;
    }
    const text = input.value.trim(); if (!text) return;
    if (!activeChat()) { state.chats.push({id:makeId(),title:"Новый диалог",messages:[]}); state.activeId=state.chats[state.chats.length - 1].id; }
    const chat = activeChat();
    chat.messages.push({role:"user",text});
    if (chat.title === "Новый диалог") chat.title = text.length > 34 ? text.slice(0,34) + "…" : text;
    const pending = {role:"assistant",text:"Иван думает…",pending:true};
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
    }
    persist(); renderChat(); renderHistory();
  });
  input.addEventListener("input", () => { input.style.height = "auto"; input.style.height = Math.min(input.scrollHeight,150) + "px"; });
  $("newChat").addEventListener("click", createChat);
  document.querySelectorAll(".nav-item[data-panel]").forEach(item => item.addEventListener("click", () => activatePanel(item.dataset.panel)));
  $("micButton").addEventListener("click", () => setStatus("Голосовой ввод появится на отдельном этапе"));
  if (state.activeId && !activeChat()) state.activeId = null;
  if (!state.activeId && state.chats.length) state.activeId = state.chats[state.chats.length - 1].id;
  renderHistory(); renderChat(); setStatus("Подключение к Ивану…");
})();