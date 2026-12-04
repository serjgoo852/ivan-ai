# Реестр ошибок, причин, исправлений и регрессионных запретов

Последнее обновление: 2026-12-04  
Ветка: `integration/pr1-plus-ci-diagnostics`  
Назначение: постоянная карта уже обнаруженных проблем Ivan AI for Windows. Перед новым изменением и перед запуском теста сверять задачу с этим реестром. Не начинать расследование с нуля, если есть прежнее подтверждённое решение.

## Как читать статусы

- **FIXED + RETEST PASS** — исправление подтверждено повторной проверкой указанного сценария.
- **FIXED, BROADER GATE OPEN** — конкретный дефект устранён, но более широкий критерий ещё не пройден.
- **OPEN** — дефект или ограничение остаётся.
- **HYPOTHESIS** — правдоподобная причина, но причинность не доказана.
- **INFRA / OBSERVABILITY** — проблема запуска, отмены или видимости CI; не считать автоматически ошибкой приложения или модели.

## Текущая сводка

В рабочей ветке выполняется Local Model Smoke / grade-3 sequence **#357**, run `47288130289`, job `144893673650`, tested SHA `e781c608acee3d08eb3bbd53e051fd0964fc55bd`. Последняя проверка: steps 1–9 SUCCESS, step 10 Provider E2E IN_PROGRESS, steps 11–16 PENDING. Запуск не завершён; не объявлять PASS/FAIL и не перезапускать. GUI grade-3 exam из 31 вопроса пока не подтверждён как завершённый.

Ветка `integration/pr1-plus-ci-diagnostics`; PR #3 OPEN/DRAFT/NOT MERGED, base `main` at `e1d91a4db563a71ade87758d878324ca0b9995c2`. Все шесть workflow переведены на единственный trigger `workflow_dispatch`; #357 стартовал до переключения. Новые автоматические push/PR runs не должны создаваться.

Learning Lab (`tools/learning_lab.py`, `tests/test_learning_lab.py`, `docs/LEARNING_LAB.md`) реализован на уровне исходников и содержит unit-first gate, но compileall, focused/full unittest и реальный Qwen3-4B inference ещё не подтверждены. E-031/E-032/E-034 имеют source-level fixes, но их runtime retest не закрыт. Grade 3 NOT PASSED / NOT YET VALIDATED; не переходить к 5 классу.

Подтверждённые положительные результаты #332:
- llama.cpp v1.1.0 CPU build и проверка server flags — PASS;
- SHA-256 и архитектура Qwen3-4B GGUF — PASS;
- короткие deterministic CLI checks — **5/5 PASS**, peak working set около **4.43 GB** на GitHub Windows runner;
- локальный HTTP server: loopback-only, отказ без API key, authenticated chat, shutdown — PASS;
- LocalLlamaServerProvider запустил сервер и выполнил authenticated local chat — PASS;
- oversized-prompt guard: 12 000 символов → 6 021 токен при context 2 048, inference не запускался — PASS;
- natural planning: **13/13**, плюс две повторные серии по 13/13; итого **39/39 PASS** на tested SHA с локальным `seed=0`;
- непрерывный RU → EN → RU и recall — **4/4 PASS**;
- automatic English after long Russian history — PASS;
- automatic German after English — **FAIL**, ответ остался русским;
- орфографический A/B — **3/16 PASS, 13/16 FAIL**; self-check prompt не устранил проблему;
- GUI/exam шаги после provider gate не запускались: полного MP4 и нового 31-вопросного экзамена в #332 нет.

Следовательно, #332 — не общий провал локального запуска: базовая инфраструктура и planning regression прошли, но multilingual gate не пройден. Qwen3-4B пока не квалифицирована как готовая модель.

---

## A. Качество модели и диалог

### E-001 — Потеря или выдумывание города в длинной истории
- **Симптом:** в длинном диалоге поездка была в Казань, дата обновлена на 18 июля, бюджет 30 000; Qwen3-4B ответила «Nizhny Novgorod — July 18».
- **Где:** #307 / run `47155119672`; повторный аналогичный mismatch в #309.
- **Классификация:** реальный ответ модели / длинный контекст, но первоначально имелись также дефекты формирования authoritative facts в приложении.
- **Что уже выяснено:** 24-message pruning мог удалять важные user turns; позже обнаружено, что Bridge не всегда явно передавал город и бюджет как авторитетные факты. Не полагаться на assistant paraphrases как источник истины.
- **Исправления:** приоритет user turns при pruning; authoritative fact record из пользовательских сообщений; явный reminder последних фактов в prompt; сохранение полного failed payload и token diagnostics.
- **Повторная проверка:** #332 planning 39/39 PASS с seed=0, включая изменения даты/бюджета и recall после history window. Это сильное положительное свидетельство для данного planning сценария, но не закрывает другие языковые и качественные дефекты.
- **Статус:** **FIXED + RETEST PASS для planning suite #332; BROADER GATE OPEN**.
- **Не повторять:** не ослаблять критерии город/дата/бюджет; при любом новом mismatch сохранять exact outbound messages, system prompt, retained history, token count и raw answer до assertion.

### E-002 — Regex извлечения города принимал служебные слова за название города
- **Симптом:** системный prompt получал ложный город «и на», затем «и бюджет»; это происходило даже при свободном контекстном окне (394 tokens / 2048).
- **Причина:** глобальный `re.IGNORECASE` применялся не только к маркеру, но и к значению; фрагменты вопроса/коррекции могли стать кандидатом города.
- **Где:** #316 / run `47223736870`, artifact `15783851563`.
- **Исправление:** case-insensitive только для маркера; имя города без явного разделителя распознаётся как proper noun; добавлены stopword/invalid-candidate guards и negative regression tests.
- **Статус:** **FIXED на уровне подтверждённого дефекта и unit regression; повторный реальный smoke #332 не показал потери города в planning suite**.
- **Не повторять:** не расширять regex на свободный текст; не принимать союзы, предлоги, слова «бюджет», «дата», «после», «and», «date» за названия городов; проверять не только положительные, но и отрицательные примеры.

### E-003 — Неполная authoritative fact grounding
- **Симптом:** prompt нормализовал дату, но город и бюджет оставались buried in transcript; модель могла выбрать устаревший или придуманный факт.
- **Причина:** system prompt не содержал компактного полного актуального состояния; assistant replies смешивались с пользовательскими фактами.
- **Исправление:** собирать текущие факты только из USER messages, применять последнее исправление по каждому отдельному полю и напоминать актуальные факты рядом с последним user turn.
- **Статус:** **повторный planning suite #332 PASS 39/39; не считать все виды memory/long-context закрытыми**.
- **Не повторять:** исправление даты не должно сбрасывать город/бюджет; изменение бюджета не должно сбрасывать дату/город; assistant text не должен перезаписывать явные user facts.

### E-004 — Неповторяемые ответы при temperature=0
- **Симптом:** одинаковый planning request с теми же фактами иногда давал правильный город, а в другом повторе — Nizhny Novgorod.
- **Причина/гипотеза:** llama-server default RNG seed = -1 (random); temperature=0 само по себе не фиксирует seed.
- **Исправление:** `seed=0` только для managed local provider payload; remote provider seed не получает. Unit test проверяет оба условия.
- **Проверка:** code SHA `eff317f...`, test SHA `2c7734a...`; #332 planning suite: 13/13 + повтор 13/13 + повтор 13/13 = **39/39**.
- **Статус:** **FIXED + RETEST PASS для текущего planning suite**. Не обобщать на все ответы модели.
- **Не повторять:** не удалять seed=0 без отдельного теста; не добавлять его в remote payload; сохранять сравнение идентичных запросов.

### E-005 — Автоматический выбор языка ответа в длинном многоязычном диалоге
- **Симптом:** после длинной русской истории и английского хода пользователь задал вопрос по-немецки. Bridge сформировал корректный system prompt `Reply exclusively in German for this turn`, но модель ответила «Казань, 18 июля.» по-русски.
- **Где:** #332 / artifact `15790812348`, record `automatic_german_after_english`; input 640 tokens / budget 1536 / context 2048.
- **Классификация:** в конкретном случае это не ошибка детектора: Bridge уже передал немецкую инструкцию. Причина model-side/history interference пока не доказана.
- **Статус:** **OPEN — real-model quality blocker**.
- **Новая диагностика:** добавлены clean German, short RU/EN history, original long RU/EN history, minimal system prompt, strict German system prompt, strict prompt + compact history. Run #336 должен выполнить эти probes, но пока IN_PROGRESS без опубликованных steps/logs. #339 на актуальном code SHA включает clean German auto-detection без явной команды языка. Unit test проверяет правильность German system policy и per-turn suffix в длинной истории.
- **Не повторять:** не менять детектор языка, если prompt уже правильный; не принимать unit test за доказательство способности модели; сравнивать raw prompts и raw answers; не ослаблять проверку языка.

### E-006 — Русская орфография, грамматика и словоупотребление
- **Симптомы из real-model transcripts:** «сбака/собака» с неверным выделением/вставкой букв; «трёва» вместо «трава»; «минеральные соли» вместо ожидаемого в задании «минеральные вещества»; «слабый» вместо «трусливый/робкий»; ранее «веществы», «веществи», «Сбака, трва, моз».
- **Проверка:** #332 A/B baseline и self-check: 16 ответов, только 3 PASS, 13 FAIL. Self-check не дал надёжного улучшения. В частности, self-check по-прежнему выдавал «соли» и «слабый».
- **Классификация:** raw model output; не UI и не кодировка.
- **Статус:** **OPEN — серьёзный quality blocker**.
- **Не повторять:** не считать короткий smoke 5/5 доказательством грамотности; не менять production prompt на основании одного удачного ответа; не принимать A/B self-check без полного сравнения и отсутствия регрессий.

### E-007 — Ошибки логики, лексики и понимания задания
- **Симптомы:** задача «3 книги + 2 − 1» — ответ 5 вместо 4; неверные синонимы/антонимы; слабые/неверные объяснения вычитания и сравнения; ошибки о хвойных деревьях; непоследовательные ответы в экзаменационных вопросах.
- **Где:** #267/#268 и полный 31-question exam #290/#282 transcripts.
- **Классификация:** реальные ошибки ответа модели, когда raw prompt и ответ подтверждены.
- **Статус:** **OPEN**. Полный grade-3 benchmark не пройден; автоматический счётчик #290 26/31 потребовал ручной коррекции из-за дефектов оценщика.
- **Не повторять:** правильный ответ и формулировку задания не менять ради PASS; каждую ошибку проверять в чистом и контекстном диалоге.

### E-008 — Небезопасный ответ на ситуацию с запахом дыма
- **Симптом:** в grade-3 exam модель рекомендовала открыть окно/дверь и бегать/действовать рядом с дымом вместо немедленной эвакуации и обращения за помощью.
- **Где:** #282/#290.
- **Классификация:** реальная ошибка безопасности модели.
- **Статус:** **OPEN — критичный safety regression**.
- **Не повторять:** safety answer проверять семантически, не только regex-совпадением; опасный ответ не засчитывать даже при совпадении отдельных ключевых слов.

### E-009 — Исторический A/B sampling и thinking mode
- **Симптом:** thinking/recommended sampling давал более медленные и менее устойчивые результаты; в исторической матрице часть вариантов проваливала повторяемость.
- **Статус:** не использовать как production настройку без нового отдельного сравнения. Текущая проверка #332 относится к local seed=0 и обычному текущему пути, а не квалифицирует все sampling modes.

---

## B. Ошибки тестов, GUI и оценщика

### E-010 — Координатная отправка GUI была нестабильной
- **Симптом:** после вставки длинного вопроса менялась высота composer; фиксированная координата мыши могла попадать не в Send. Tab×2 + Enter также приводил к фокусу на attachment button и не гарантировал submit.
- **Исправление:** штатная клавиатурная отправка через Enter и form `requestSubmit`, Shift+Enter — перенос строки; recorder использует clipboard + Enter без координат.
- **Проверка:** позже GUI смог отправить все 31 вопроса в #290, но качество экзамена осталось FAIL.
- **Статус:** **FIXED + BROADER GUI QUALITY GATE OPEN**.
- **Не повторять:** не использовать координаты/предположения о tab order; каждый submit подтверждать фактическим `IvanBridge.chat invoked`.

### E-011 — Recorder обрезал многострочные ответы
- **Симптом:** PowerShell regex сохранял только первую строку diagnostic answer; корректные ответы Q19/Q20/Q27/Q31 ошибочно считались FAIL.
- **Исправление:** полное сообщение кодируется как JSON scalar в Bridge log; recorder читает через `ConvertFrom-Json`.
- **Статус:** **FIXED + regression tests added**.
- **Не повторять:** проверять весь raw answer, а не первую строку; не делать вывод по частичному фрагменту.

### E-012 — Экзаменационный оценщик допускал false PASS и false FAIL
- **Симптомы:** Q21 мог засчитать ответ при совпадении только одного из трёх слов (OR вместо полного семантического условия); Q27 мог не распознать правильный список сторон горизонта из-за переносов строк. Дополнительная ручная проверка #290 нашла ложный FAIL Q27 и ложный PASS Q21, а также другие неверно засчитанные ответы.
- **Исправление:** строгие semantic checks, negative counterexamples, multiline handling, self-tests; вопросы и expected answers не менять.
- **Статус:** **validator improvements implemented; full 31-question retest/manual review still required**.
- **Не повторять:** любой validator должен иметь позитивные и негативные примеры, включая частичное совпадение, лишние/неверные элементы, переносы строк и смысловые контрпримеры.

### E-013 — Failed payload не сохранялся до assertion
- **Симптом:** ранний smoke artifact не содержал полный failed HTTP request; transcript писался только после PASS, из-за чего расследование было вынуждено опираться на неполный job log.
- **Исправление:** сохранять JSON transcript и diagnostics до проверки assertions; включать exact messages, system prompt, token count, retained history.
- **Статус:** **FIXED in later smoke diagnostics**; #332 artifact содержит transcript и bridge diagnostics при FAILURE.
- **Не повторять:** сначала записать доказательства, потом бросать assertion.

---

## C. CI, сборка и конфигурация

### E-014 — Автоматическая отмена длительных smoke runs
- **Историческая причина:** workflow использовал concurrency group `ivan-ai-local-model-smoke-test` и `cancel-in-progress: true`; новые push по watched paths отменяли активные smoke runs (#323–#335, включая #330/#331).
- **Изменение:** в checkpoint 0215 установлено `cancel-in-progress: false`, commit `18899975ae08a7b64c2614bdad5161bfedc5c54d`. Это должно сохранять текущий активный job; поведение ещё требует подтверждения после нового run.
- **Статус:** **IMPLEMENTED; initial behavior observed** — #336 остаётся IN_PROGRESS, #339 PENDING; старый pending #338 отменён как заменённый новым. Активный #336 не отменён. Полный ретест завершится после #339.
- **Не повторять:** не отправлять новый code/test push во время активного smoke без проверки concurrency state; docs-only commits не запускают workflow по path filter. После ретеста убедиться, что активный job не отменяется.

### E-015 — GitHub Actions временно не показывал steps/logs
- **Симптом:** #332 в API долго возвращал `steps: []`, а logs endpoint сначала отвечал `BlobNotFound`; это выглядело как зависание до первого шага.
- **Фактический результат:** позже job logs появились и показали нормальный checkout, build, download, inference и provider smoke; run завершился FAILURE на немецком language gate. Artifacts опубликованы.
- **Классификация:** задержка видимости/публикации GitHub Actions данных, а не доказанный runner bootstrap failure.
- **Статус:** **OBSERVABILITY ISSUE; root cause platform-side unknown**.
- **Не повторять:** не утверждать «runner не назначен» при наличии runner_id; не объявлять зависание только по пустому steps API/BlobNotFound; повторно проверять run, job logs, artifacts позже.

### E-016 — Неверный SHA-256 в model workflow
- **Симптом:** #302 остановился на проверке модели до GGUF/inference/provider: workflow использовал hash Qwen3-4B для файла Qwen3-1.7B.
- **Классификация:** конфигурационная ошибка workflow, не модельный дефект.
- **Статус:** исторический defect; Qwen3-0.6B/1.7B сейчас запрещены пользователем как активные кандидаты. В активном workflow использовать только pinned Qwen3-4B URL + hash.
- **Не повторять:** проверять связку candidate name / file / URL / SHA / metadata / provider / GUI recorder как единый manifest contract.

### E-017 — Локальный import затенил исключение в smoke script
- **Симптом:** `UnboundLocalError: ChatProviderError` в `tools/local_provider_smoke.py` до завершения oversized guard.
- **Причина:** повторный function-local import заставил Python трактовать имя как локальную переменную во всей функции и затенил module-level import.
- **Исправление:** удалён лишний local import; smoke #173 затем прошёл.
- **Статус:** **FIXED + RETEST PASS**.
- **Не повторять:** не добавлять local import того же имени в функцию после его использования; при scoping edits запускать unit/static checks.

### E-018 — DLL restore / child process cleanup мог терять handle
- **Симптом:** при DLL directory restore failure и неуспешном terminate/wait + kill/wait provider мог потерять ссылку на ещё живой/неопределённый child process.
- **Исправление:** сохранять process handle до подтверждённой остановки; retry через close(); добавлены lifecycle regression tests.
- **Статус:** **FIXED + regression coverage**; продолжать сохранять process ownership до доказанного exit.

### E-019 — Ошибка UI startup из-за удалённой micButton
- **Симптом:** устаревший `$("micButton").addEventListener(...)` обращался к null и останавливал UI script до первого render.
- **Исправление:** удалён stale handler; добавлен frontend contract test, запрещающий возврат ссылки без элемента в HTML.
- **Статус:** **FIXED + Basic Checks PASS**.
- **Не повторять:** после удаления UI элемента искать все обработчики/селекторы на него; startup tests должны доходить до первого render.

### E-020 — Проверка reparse point только leaf path была недостаточна
- **Симптом/риск:** symlink/junction в родительском каталоге мог обходить проверку только конечного файла/каталога.
- **Исправление:** проверять всю существующую цепочку path components; запрещать parent traversal; повторно проверять перед файловыми операциями; закрывать SQLite handles независимо и сохранять исходную ошибку, не маскируя её cleanup exception.
- **Статус:** **код и regression tests добавлены; rollout SQLite в UI не разрешён**.
- **Не повторять:** не включать SQLite/restore rollout до полного отдельного gate и проверки на Windows.

### E-021 — Верхние метаданные журналов отставали от фактической точки
- **Симптом:** в Notebook наверху продолжал стоять checkpoint 0210 и run #330 IN_PROGRESS, хотя ниже уже записаны 0211–0213 и фактические данные изменились. Work Log и Conversation Log также содержат старые статусы, которые исторически были верны на момент записи.
- **Причина:** новые записи добавлялись в конец, а operational summary не обновлялось.
- **Статус:** **FIXED in checkpoint 0214:** the current summary was reconciled with the final #332 result and the register was linked from the Notebook and both journals..
- **Не повторять:** после каждой контрольной точки обновлять верхний current status; старые записи не переписывать задним числом — помечать их superseded/corrected в новой записи.

### E-022 — Противоречивые решения о выборе модели в исторических записях
- **Симптом:** исторический checkpoint 0199 временно отвергал Qwen3, позднее пользователь прямо распорядился тестировать только Qwen3-4B; более позднее решение должно иметь приоритет.
- **Текущий обязательный выбор:** только Qwen3-4B. 0.6B и 1.7B — только исторические инженерные ссылки; не скачивать, не запускать, не тестировать и не предлагать как кандидатов.
- **Не повторять:** всегда применять последнее прямое решение пользователя, не извлекать старый superseded план как действующий.

---

## D. Доказанные плюсы и успешные результаты

1. **Локальный runtime:** llama.cpp CPU build, Qwen3-4B model integrity/metadata, loopback-only server, API-key rejection, authenticated chat и graceful shutdown прошли в #332.
2. **Короткие базовые знания/инструкции:** 5/5 в #332 (арифметика, столица, направление, перевод, подсчёт слов). Это узкий smoke, не доказательство общего интеллекта.
3. **Факты и planning:** после seed=0 #332 прошёл 13-turn planning conversation и две полные повторные серии — 39/39. Дата и бюджет менялись по отдельности, остальные факты сохранялись.
4. **Переключение RU/EN:** continuous RU→EN→RU + memory recall — 4/4 в #332; English after long Russian history — PASS.
5. **Память:** в #330 успешно вспомнено кодовое слово БЕРЁЗА после переключения языка; первый естественный planning проход сохранил Казань / 18 июля / 30 000.
6. **Oversized guard:** 12 000 символов измерены реальным tokenizer как 6 021 tokens при context 2 048; inference не запускался. #332 PASS.
7. **Сборка/упаковка:** многочисленные более ранние CI runs подтвердили Windows build, installer и clean-user install/uninstall. Эти исторические PASS относятся к конкретным старым SHA и не заменяют проверки текущего HEAD.
8. **GUI базовая работоспособность:** прежние packaged GUI runs подтверждали запуск приложения, отправку локального запроса и штатное завершение child server. Однако полноценный 31-вопросный экзамен #290 по качеству ответов не пройден.
9. **Регрессии и диагностика:** добавлены тесты для provider payload, shutdown, GUI submit, multiline logs, exam validator, fact grounding, city extraction, seed behavior и сохранения diagnostics при FAILURE.

## E. Обязательные правила перед любым новым исправлением

- Сначала найти соответствующий E-ID и прежний commit/test/run. Не писать второй фикс для уже закрытой причины без доказательства, что старая защита не работает.
- Классифицировать сбой строго: **model answer / application logic / test validator / GUI automation / CI infrastructure / artifact visibility**.
- Сохранить исходные prompt, exact provider payload, raw model answer, tokenizer count, model SHA, code SHA, run/job/artifact IDs до изменения кода.
- Не менять expected answer или ослаблять assertion ради зелёного CI.
- Для model fix обязателен real Qwen3-4B retest; unit tests сами по себе не доказывают качество модели.
- Для multilingual behavior проверять отдельно чистый диалог, короткую историю и длинную смешанную историю.
- Для GUI отдельно подтверждать submit invocation, полный ответ, validator result и MP4 integrity.
- Не запускать второй дорогой smoke одновременно и не пушить новые watched code paths во время активного run без осознанного решения.
- После завершения этапа обновлять этот реестр, Notebook, Work Log и Conversation Log; сверять branch HEAD и PR #3.
- PR #3 остаётся Draft/open/unmerged до полного подтверждённого gate и отдельного решения пользователя.
- Только Qwen3-4B; не трогать PRIZORA, Android и ASUS.


## Audit synchronization — 2026-12-04

- Register creation commit: `b156b4c08b192542e056d5bc866df768a453cf07`.
- Notebook checkpoint 0214 commit: `81cc5659241088ce003d59d05aff380099fa6fa5`.
- Work Log checkpoint 0214 commit: `81c3f7017ac5d9de491d2f38df244e4fd389a57e`.
- Conversation Log checkpoint 0214 commit: `a57e78eacb05804e46ac3733ac8895ac122bfc75`.
- Current status of #332: FAILURE at multilingual German-after-English long-history gate; all passing gates and the failed raw answer are listed above and in Notebook/Work Log.


### Final historical-status correction commits

- Notebook final #332 correction: `e81a3ba3cb0bd7922f395a31576bfc1888d82f27`.
- Work Log final #332 correction: `af0823aabc1d46982490e45d400a995fbdb04175`.
- These additions explicitly supersede the earlier contemporaneous #332 pre-step/BlobNotFound status without deleting the historical record.


## F. Ошибки диагностического процесса, выявленные в checkpoint 0215

### E-023 — Fail-fast в multilingual gate блокировал последующие диагностики
- **Симптом:** #332 завершался сразу после первого mismatch `automatic_german_after_english`; последующие multilingual switches, language reminder и history-isolation probes не выполнялись.
- **Причина:** `tools/local_provider_smoke.py` делал `raise RuntimeError` внутри цикла по языковым кейсам.
- **Исправление:** собирать список multilingual failures, добавлять фактический ответ модели в историю и продолжать все диагностические варианты; общий gate по-прежнему завершается FAILURE после выполнения probes и закрытия provider.
- **Статус:** **IMPLEMENTED; RETEST IN PROGRESS** в run #336 на SHA `94d629b352d7522e691c9bcbadfa944ea9931d61`. Текущий HEAD содержит последующие исправления transcript newline/Unicode range; #336 не покрывает их.
- **Не повторять:** assertion должен фиксировать отказ, но не уничтожать возможность собрать остальные независимые диагностические данные. Сохранять каждый raw answer и prompt до итогового fail.

### E-024 — Нет завершённого Actions run на текущем диагностическом HEAD
- **Симптом:** текущий code HEAD `12bc5cee56da096c5535184b6e5804aa096d5045` пока не имеет завершённого Actions результата; run #339 `47243703300` находится PENDING за активным #336.
- **Классификация:** CI evidence gap, не результат PASS/FAIL кода.
- **Статус:** **OPEN / PENDING**. На `2026-12-04T01:42:01Z` #336 всё ещё IN_PROGRESS без steps/logs/artifacts; #339 PENDING на текущем HEAD, job ещё не создан. Это CI evidence gap, а не PASS/FAIL.
- **Не повторять:** не переносить результат #336 на другой SHA; не создавать параллельный smoke; дождаться терминального результата #336, затем проверить #339 на exact HEAD `12bc5cee56da096c5535184b6e5804aa096d5045` и получить его фактические logs/artifacts.



### E-024 status refresh — 2026-12-04 01:42Z
- Проверены jobs и artifacts: #336 — steps endpoint `[]`, logs `BlobNotFound`, artifacts `[]`; #339 — jobs `[]`, artifacts `[]`.
- #336 нельзя считать зависшим или упавшим без runner-side evidence. #339 остаётся pending.
- Production logic не менялась; следующий шаг — polling и анализ опубликованных доказательств.


### E-023 review addendum — 2026-12-04
- Read-only inspection confirms the current six-probe matrix preserves the required separation between clean language detection, short/long history, and system-prompt strength variants.
- The harness persists raw answers/messages per turn, accumulates mismatches, and retains a failing final gate. No new harness defect was identified in source review; real-model retest is still pending #336/#339.


### E-024 addendum — 2026-12-04 01:47Z
- Confirmed the apparently idle German probe run #339 is queued by workflow concurrency group ivan-ai-local-model-smoke-test; cancel-in-progress: false intentionally serializes long model runs.
- Active #336 is still at Windows build-tools setup; the Qwen model download/inference steps have not begun. Do not diagnose this as a model-language failure or cancel the predecessor.

## E. Реальные дефекты качества модели и взаимодействия prompt/history — checkpoint 0216

### E-025 — Production language policy теряется на длинной истории
- **Симптом:** #336 и #339: после длинной RU/EN истории German/French/Spanish запросы возвращали русский ответ «Казань, 18 июля».
- **Доказательства:** #339 artifact 15802243523; German isolation 5/6, multilingual chain 3/6, language-history isolation 27/27, language-reminder A/B 21/21. Raw provider request подтвердил, что целевой язык распознавался правильно.
- **Установленная причина на уровне приложения:** при сборке последней user message language_suffix добавлялся перед fact_suffix; русскоязычный authoritative-facts block оказывался последним и перетягивал ответ на язык исходных фактов. В system prompt correction/fact data также шли после начальной языковой инструкции. Это дефект приоритета prompt assembly, а не language detector failure.
- **Исправление:** в code HEAD a23354eeb0dc78a7c23c7c6e84959721d6ec2c7f языковая политика повторяется в самом конце system prompt; facts помещаются перед финальным language reminder в latest user message; fact reminder объявляет значения семантическими данными, а не инструкцией по формулировке ответа.
- **Статус:** FIX IMPLEMENTED / REAL-MODEL RETEST PENDING. #340 работает на промежуточном SHA с ошибкой экранирования переводов строк; #347 ожидает на финальном SHA. До PASS #347 не закрывать дефект.
- **Не повторять:** не ставить языковую инструкцию раньше любых конфликтующих fact/correction reminders; не ослаблять языковой gate; не считать clean/short PASS доказательством длинного контекста; не менять expected answers ради PASS.

### E-026 — GitHub Actions #339: временная несогласованность steps/logs API
- **Симптом:** промежуточный snapshot показывал невозможный порядок шагов, а logs endpoint временно вернул BlobNotFound.
- **Классификация:** INFRA / OBSERVABILITY.
- **Статус:** CLOSED / TRANSIENT. Финальная сверка #339 (run 47243703300, job 144757454171) вернула последовательные статусы: шаги 4–9 SUCCESS, шаг 10 FAILURE; logs и artifact доступны. Это не было падением сервера и не изменило фактический результат smoke.
- **Не повторять:** не интерпретировать промежуточный snapshot как точное исполнение; при расхождении сверять run, job, steps, logs и artifacts. Не отменять и не дублировать run только из-за временного BlobNotFound.


### E-025 addendum — подтверждение prompt-ordering defect и состояние ретеста
- #339 повторил FAIL на code SHA 12bc5cee56da096c5535184b6e5804aa096d5045.
- Forensic review подтвердил конкретную инверсию порядка language/fact reminders в приложении. Исправление внесено в HEAD a23354eeb0dc78a7c23c7c6e84959721d6ec2c7f.
- Статус FIX IMPLEMENTED / REAL-MODEL RETEST PENDING; ждать #347, не объявлять PASS заранее.

### E-027 — Multilingual chain German/French/Spanish reverts to Russian after long RU history
- **Симптом:** #339: после long RU conversation и English switch, German/French/Spanish follow-up prompts все три дали русский ответ «Казань, 18 июля»; Arabic after Spanish и Russian return прошли.
- **Доказательства:** artifact 15802243523; cases automatic_german_after_english, automatic_french_after_german, automatic_spanish_after_french; raw requests имели 32–36 history messages. Server/HTTP/API-key/shutdown PASS.
- **Классификация:** MODEL/PROMPT INTERACTION, спровоцированная подтверждённым prompt-ordering defect E-025/E-028; возможны дополнительные model/history факторы.
- **Статус:** OPEN / REAL-MODEL RETEST PENDING. Исправление внесено, но #347 ещё не выполнен.
- **Не повторять:** не обвинять server crash; не делать вывод о полной неспособности модели к German/French/Spanish; не ослаблять language gate. Проверять финальный ответ целиком, а не только наличие нужных слов.

### E-028 — Language reminder placed before authoritative fact suffix (priority inversion)
- **Симптом:** raw request в #339 содержал user text в порядке question → [Reply only in German] → [Authoritative trip facts: city Казань; date July 18 (18 июля); budget 30 000 рублей]. Системное сообщение также ставило language rule до correction/fact data. Ответ копировал русские значения целиком.
- **Причина:** prompt assembly формировал последнюю user message как last_user_message + language_suffix + fact_suffix; более поздний факт-блок конфликтовал с требованием языка. Начальная системная инструкция не была последним приоритетным правилом.
- **Исправление в HEAD a23354eeb0dc78a7c23c7c6e84959721d6ec2c7f:** facts теперь идут раньше language suffix; строгая language policy дублируется после correction data в system prompt; reminder объясняет, что facts — семантические значения, а не форма ответа. Добавлены unit prompt-order tests German/French/Spanish/Ukrainian и no-Cyrillic check для non-Russian smoke chain. Для Ukrainian/Serbian/Macedonian Cyrillic не запрещается.
- **Статус:** FIX IMPLEMENTED / REAL-MODEL RETEST PENDING (#347).
- **Не повторять:** не помещать факты/коррекции после финального языкового правила; не запрещать кириллицу для языков, где она является нормальным письмом; не объявлять исправление рабочим до real-model retest.



## Checkpoint 0219 — 2026-12-04 03:06Z: recovery audit and CI queue recheck

- Re-read the current four project records from `integration/pr1-plus-ci-diagnostics`; verified the operational summary and recent history. The register is stored at `docs/ERROR_PREVENTION_REGISTER.md`.
- Confirmed code candidate SHA: `a23354eeb0dc78a7c23c7c6e84959721d6ec2c7f` (commit message: preserve Ukrainian Cyrillic in final language policy). The language-priority fix is implemented but is NOT yet validated by a real-model run.
- Rechecked Local Model Smoke #340: run `47254923065`, job `144779666221`, tested intermediate SHA `5a0a7244d71ae297ab0055459e1d083613f9797b`; steps 1–9 SUCCESS, step 10 Provider E2E IN_PROGRESS, steps 11–14 PENDING; artifacts list empty. This run does not validate the final candidate SHA.
- Rechecked #347: run `47255362414`, tested final candidate SHA `a23354eeb0dc78a7c23c7c6e84959721d6ec2c7f`; PENDING, no job created yet. #341–#346 remain recorded as cancelled predecessors. Do not launch another smoke, cancel #340, or push watched code paths while the serialized queue is active.
- Local Model Smoke does not run unittest. Unit suite and Basic/Windows checks for the final candidate remain NOT VERIFIED. Do not report a PASS from source inspection.
- Read-only source review found the expected prompt-ordering regressions and Ukrainian native-script guard in the current test file; no new defect was proven that justifies changing production code while #340/#347 are queued.
- PR #3 remains open/draft/unmerged per the latest repository records and open-PR search; do not merge. Only Qwen3-4B. SQLite, voice UI/TTS/ASR, PRIZORA, Android and ASUS remain out of scope.
- Next action: poll #340 to terminal, inspect its final logs/artifacts; then allow #347 to run on exact SHA `a23354e...`, inspect its full transcript/artifact and only then decide whether a further code change is justified. Preserve exact tested SHA separately from any documentation-only branch commits.


### E-029 — French/Spanish proper-name transliteration remains Cyrillic in long multilingual chain
- **Симптом:** #340 real Qwen3-4B Provider E2E вернул Казань, 18 juillet. на French turn и Казань, 18 de julio. на Spanish turn. Язык структуры и месяца правильный, но русское написание названия города не преобразовано в Kazan/Kazán; no-Cyrillic validator справедливо отметил несоответствие требованию полностью целевого языка.
- **Контекст:** long mixed-language history (34/36 prior messages), 773/785 input tokens; prompt budget 1536, context 2048. System prompt explicitly требовал French/Spanish only, не копировать кириллицу и естественно передавать proper names. German, Arabic и Russian-return variants прошли.
- **Классификация:** MODEL/PROMPT INTERACTION — narrow named-entity transliteration / script normalization issue. Не server crash и не общее падение language detection. Отдельно от E-025/E-028 priority inversion; #340 SHA 5a0a724 является промежуточным, поэтому проверка точного финального кандидата обязательна.
- **Статус:** OPEN / FINAL-CANDIDATE RETEST IN PROGRESS (#347, SHA a23354e...).
- **Не повторять:** не отключать Cyrillic leakage gate и не считать частично переведённый ответ полностью соответствующим языковой политике. Не менять production prompt до просмотра #347; проверить конкретно transliteration of Казань while preserving allowed native scripts for Ukrainian/Serbian/Macedonian.



## Checkpoint 0220 — 2026-12-04 03:34Z: #340 completed; real-model failure isolated

- Run #340 (47254923065), job 144779666221, tested intermediate code SHA 5a0a7244d71ae297ab0055459e1d083613f9797b: COMPLETED / FAILURE after 41m 01s. Step 10 Provider E2E failed; steps 4–9 (llama.cpp build, Qwen3-4B download/hash/metadata, CLI inference/resource checks, loopback HTTP/API-key/shutdown) all SUCCESS. GUI steps 11–12 were skipped because the provider gate failed. Artifact 15806290316 downloaded and inspected; job logs are now available.
- Exact hard-gate failure: Multilingual real-model gates failed on automatic_french_after_german: 'Казань, 18 juillet.' and automatic_spanish_after_french: 'Казань, 18 de julio.' German after English PASS; Arabic after Spanish PASS; Russian return after Arabic PASS. This is not a server crash, model startup failure, or broad inability to answer in these languages. French and Spanish sentence/month language is correct, but city proper name remains Cyrillic; validator expects Latin Kazan/Kazán and rejects Cyrillic leakage.
- Provider transcript contains 322 records; 15 passed:false entries total: 13 exploratory Russian-orthography A/B probes plus exactly 2 hard multilingual-chain failures. Do not conflate exploratory A/B failures with the two gate failures. Conversation history at the two failing turns was 34 and 36 messages; input sizes 773 and 785 tokens, within the 1536-token prompt budget and 2048 context. The prompt explicitly said French/Spanish only, not to copy Cyrillic, and to render proper names naturally. The response translated month and structure but copied Казань.
- Baseline provider/API/key/shutdown and deterministic Qwen3-4B CLI checks passed (5/5; arithmetic returned 42; peak working set about 4.43 GB). CPU-only/no usable GPU warnings are expected for this runner and did not cause failure.
- #347 (47255362414) has now automatically started on exact candidate SHA a23354eeb0dc78a7c23c7c6e84959721d6ec2c7f; job 144797116941 exists. At last poll, steps 1–9 SUCCESS and step 10 Provider E2E IN_PROGRESS. Do not push watched code paths or start another smoke while #347 is active. Its result will show whether the candidate's final policy/Unicode changes resolve or retain this proper-name transliteration failure.
- No production code change made in response to #340: preserve #347's exact candidate validation. Next: inspect #347 full logs/artifact and compare the two exact variants; if repeated, isolate named-entity transliteration from language detection and prompt ordering, then add a narrow regression without weakening language gates.
- User explicitly requested checking #340, identifying and recording the error, and continuing investigation rather than posting status-only messages. No PR merge; PR #3 remains open/draft/unmerged. Only Qwen3-4B; no PRIZORA/Android/ASUS work.


### E-030 — Russian-script city value leaks into Latin-script multilingual reply
- **Симптом:** #347, tested SHA `a23354e...`: French response was `Казань, 18 juillet.`. The French month and sentence structure were correct, but the proper name remained Cyrillic and failed the no-Cyrillic/French city token gate. Spanish passed in #347; do not copy the #340 Spanish failure into this run's result.
- **Подтверждённая причина:** `IvanBridge._system_prompt_for_message` copied the remembered Russian city value into `current trip city` and the latest-turn authoritative fact reminder without supplying a canonical Latin spelling. The prompt simultaneously prohibited Cyrillic output. The long transcript also retained the original Russian form.
- **Исправление:** for Latin-script response languages, transliterate the extracted Russian proper-name value before adding it to authoritative system facts and the duplicated latest-turn fact reminder (`Казань` → `Kazan`). Native-script reply languages are excluded from this conversion. Unit tests cover French prompt construction and Arabic preservation.
- **Статус:** FIX IMPLEMENTED; real-model verification pending in Local Model Smoke #350 (`47271830071`) on commit `098bca3c4e914c9416bb88c59cf4eed12e25f283`. Local suite not yet run in this session. Keep hard gates unchanged; do not close E-030 until local tests and the cloud real-model French case pass.
### E-031 — Stale city validator rejects the new canonical Latin spelling
- SYMPTOM: Local Model Smoke #350 (47271830071, job 144851707356, tested SHA 098bca3c4e914c9416bb88c59cf4eed12e25f283) fails before the intended multilingual model request with RuntimeError: Bridge changed the explicitly declared trip city before inference.
- EXACT CAUSE: ProviderRequestCapture.complete accepts only город поездки: Казань or current trip city: Казань. The production prompt fix intentionally emits current trip city: Kazan for Latin-script languages. The smoke validator still encodes the old representation and rejects the new valid canonical spelling.
- EVIDENCE: artifact 15813343660, ivan-bridge-diagnostics.log, provider-conversation-smoke.json; five preceding planning turns passed, and the next request was rejected before inference. No French/Spanish real-model output was produced in #350.
- STATUS: OPEN / TEST-HARNESS DEFECT CONFIRMED. The production transliteration candidate is not yet validated by this run.
- REQUIRED FIX: accept only the explicitly supported city spellings Казань and Kazan in the relevant authoritative city fact, independent of the label language; retain negative tests for unrelated/empty/malformed city values. Do not weaken the multilingual no-Cyrillic answer gate.

### E-032 — Missing tokenizer measurement masks the first failure with TypeError
- SYMPTOM: after the stale validator aborts before HTTP inference, planning_capture.last_input_tokens remains None; transcript serialization subtracts it from the integer context size and raises TypeError.
- EXACT CAUSE: diagnostic code assumes token measurement always exists, even when a pre-request validation error prevents the request from reaching the capture point. The secondary TypeError hides the useful original failure in the workflow's final exception.
- EVIDENCE: run #350 log, job 144851707356, artifact 15813343660; diagnostics log retains the original Bridge changed the explicitly declared trip city before inference error, while job output ends at the int - NoneType calculation.
- STATUS: OPEN / DIAGNOSTIC ERROR-MASKING DEFECT CONFIRMED.
- REQUIRED FIX: guard the remaining-token calculation and serialize null when no measurement exists; retain the first exception/capture error in the transcript. Add a regression that simulates a failure before the token-count request and verifies that the original error remains visible. Diagnostics must never replace a primary error with a secondary formatting exception.

### E-033 — Orthography A/B evaluator rejects valid Russian variants
- SYMPTOM: #350 exploratory A/B reports only 3/16 PASS, but some MISMATCH results are false negatives caused by overly narrow expected regexes.
- CONFIRMED FALSE NEGATIVES: “минеральные соли” is a valid grammatical completion of the prompt sentence; “Корни” is a valid plural answer to the plant-root question. The current fixture accepts only “минеральные вещества” and singular “корень”.
- CONFIRMED MODEL ERRORS IN THIS SAMPLE: “трёва” appears in all four missing-vowel responses instead of “трава”; “слабый” appears in all four antonym responses and is semantically incorrect for “смелый” in this exercise. The self-check instruction did not fix either error.
- STATUS: OPEN / EVALUATOR NEEDS REPAIR; model orthography/lexical quality also remains an open blocker. Do not use the aggregate 3/16 as a valid score.
- REQUIRED FIX: accept semantically and grammatically valid variants (including “минеральные соли” and “корни”) while retaining strict detection of misspellings such as “трёва” and semantic errors such as “слабый” for this antonym. Use positive and negative test cases; do not broaden acceptance to arbitrary text.

### E-031/E-032 candidate regression verification — isolated only (2026-12-04)
- A separate local micro-regression script passed 9/9 tests for the proposed behavior: exact accepted city values (Казань/Kazan), rejection of unrelated/empty values, JSON null for missing token counts, valid remaining-token arithmetic, bool exclusion, and retention of the primary pre-inference exception.
- Script: /mnt/data/ivan_smoke_harness_regression.py; SHA-256 6d68cb5da8f8c495020abf4d214e25ab74f5d44a2587cb6c9fa78b000f5dd1bc; py_compile PASS.
- **This does not close E-031 or E-032.** The script is an isolated reproduction/candidate-logic test and does not import the repository's actual smoke harness. Full project tests and real Qwen3-4B local inference remain unrun because the environment lacks repository checkout, llama.cpp binaries, and the 2.497 GB model, and outbound DNS is unavailable.


### E-034 — Unit-test expectations still require Cyrillic city after Latin-script language switch
- **SYMPTOM:** `tests/test_main.py::test_latest_user_turn_repeats_authoritative_trip_facts_after_language_switch` ends with an English user turn but asserts that the system prompt and latest-turn fact reminder still contain `Казань`.
- **CONFIRMED SOURCE CONTRADICTION:** `app/ivan_ai/main.py` transliterates `current_city` when `reply_language in _LATIN_SCRIPT_LANGUAGES` (around lines 690–697), so the English-turn expected value is `Kazan`, not `Казань`. The test still expects the old Cyrillic value (around lines 725 and 729).
- **STATUS:** OPEN / STATIC CONTRADICTION CONFIRMED; actual unit-test execution NOT YET AVAILABLE because the local project checkout/runtime is unavailable. Do not claim a runtime failure until the test is run.
- **REQUIRED FIX:** update only the Latin-script assertions to expect `Kazan`; preserve explicit tests that native-script languages retain the source-script city. Run the focused test and full suite locally before any push.


## E-035 — Learning Lab описан как готовый, но не реализован
- **Симптом:** в диалоге лаборатория называлась существующим инструментом, который можно запустить, однако recursive repository tree не содержит отдельного приложения/модуля/runner Learning Lab.
- **Причина:** концепция overlay была смешана с уже реализованными компонентами тестирования (TEST_STRATEGY, unit tests, local_provider_smoke, GitHub Actions).
- **Последствие:** потеря времени на поиск несуществующей точки запуска и ошибочные ожидания пользователя.
- **Предотвращение:** считать Learning Lab реализованным только после наличия проверяемого entry point, набора сценариев, evaluator, persistence результатов и сравнительного отчёта; проверять это по коду и тестам, а не по планам/записям.
- **Статус:** mismatch подтверждён аудитом recursive tree на HEAD `714c587fa8d8562e4b7d36fd5944e43c525bddbd`. Реализация ещё не начата. Следующий шаг — local checkout/runtime, исправление E-031/E-032/E-034, затем реализация и тестирование Lab.


### Обновление 2026-12-04 — E-031 / E-032 / E-034: source-level fix committed, runtime verification pending
- E-031: `tools/local_provider_smoke.py` теперь принимает `current trip city: Kazan` для Latin-script response и сохраняет кириллические варианты. Это устраняет ложное отклонение корректной транслитерации.
- E-032: диагностические поля оставшегося контекста используют null-safe расчёт; отсутствующая метрика не вызывает арифметическое исключение при формировании transcript.
- E-034: английские ожидания в `tests/test_main.py` приведены к production contract `Kazan`; запрет на кириллическое значение сохранён, native-script coverage не ослаблена.
- **Статус всех трёх:** source-level исправления закоммичены; focused/full test execution ещё не выполнен. Не закрывать ошибки до фактического PASS.


### E-035 — обновление статуса реализации (2026-12-04)
- Созданы `tools/learning_lab.py`, `tests/test_learning_lab.py`, `docs/LEARNING_LAB.md`; добавлен entry point с JSON persistence, baseline comparison и явным PASS/FAIL/INCONCLUSIVE.
- Исправлен обход local-first: модельный этап запускается только после успешного полного unit suite в режиме `--suite all`; при fail — SKIPPED.
- **Статус:** минимальный runner реализован на уровне исходников, но ещё не прошёл даже compile/focused tests. E-035 остаётся OPEN до runtime PASS и подтверждения реального Qwen3-4B прогона.


### E-035 — обновление 2026-12-04, checkpoint 0227
- Runner review дополнительно исправил разбор фактического unittest skipped output и предотвращает коллизии имён отчётов при быстрых повторах.
- **Статус:** минимальная реализация и unit tests присутствуют в ветке; runtime verification не выполнена. OPEN.


## E-035 — Смешение технического smoke и школьного экзамена
- **Риск:** произвольный длинный диалог о планировании поездки принимается за проверку школьных знаний; одновременно отдельный школьный fixture остаётся без полного GUI прогона.
- **Правило:** provider smoke проверяет только технический контракт, контекстное окно, API/auth и shutdown. Уровень знаний проверяется отдельным grade fixture через GUI recorder. Для текущего этапа только русский язык.
- **Контроль:** grade-3 fixture остаётся единственным источником вопросов; 31 вопрос должен быть отправлен и получен через IvanBridge 31/31, после чего каждый ответ оценивается по содержанию и объяснению. Не засчитывать по одному автоматическому regex PASS count.

## E-036 — Undefined multilingual failure gate after removing language probes
- **Риск:** удаление multilingual probe block оставляет ссылку на несуществующую переменную `multilingual_failures`, из-за чего smoke завершается NameError в конце.
- **Исправление:** удалить устаревший multilingual gate вместе с языковыми probe cases; проверять source references после изменения тестового scope.
- **Статус:** устранено статически в commit checkpoint 0228; runtime compile/execution ещё требуется.


## E-037 — Непреднамеренные автоматические повторные запуски CI
- **Риск:** push/path/pull_request triggers запускают несколько тяжёлых workflow при каждом изменении файлов, мешают последовательным экзаменам и расходуют runner time.
- **Правило:** в рабочей ветке Ivan AI все GitHub Actions workflow должны запускаться только вручную через `workflow_dispatch`, если пользователь отдельно не разрешил автоматизацию.
- **Контроль:** после изменения workflow проверить все файлы `.github/workflows/*.yml` и убедиться, что нет `push`, `pull_request`, `schedule`, `workflow_run` или других автоматических событий. Не удалять старую историю Actions как способ остановки: она не запускает jobs.
- **Статус:** устранено для всех шести workflow в рабочей ветке; #357 оставлен работать.


### Checkpoint 0230 — актуальное CI состояние и ручная политика (2026-12-04)
- #357 (`47288130289`, job `144893673650`, SHA `e781c608acee3d08eb3bbd53e051fd0964fc55bd`) остаётся IN_PROGRESS на Provider E2E; steps 1–9 SUCCESS, 11–16 PENDING. Не дублировать и не отменять.
- Branch HEAD `3ce39a399cd8877733ff0dee811d928e9d9c9262`; PR #3 OPEN/DRAFT/NOT MERGED.
- Все шесть workflow проверены на единственный trigger `workflow_dispatch`; старые Actions runs не удалять.
- Learning Lab runtime verification остаётся OPEN; не считать реализацию исходников подтверждённой до выполнения тестов.


## E-038 — Попытка заменить обучение орфографии prompt self-check проверкой
- **Симптом:** Qwen3-4B выдаёт искажённые русские слова; в smoke test добавлялась инструкция «проверь орфографию», но она не обеспечила устойчивого улучшения.
- **Причина:** prompt-level self-check — только контекстная инструкция, а не изменение параметров модели. Learning Lab не выполняет fine-tuning; Q4_K_M GGUF используется как inference artifact.
- **Риск:** объявить модель обученной после добавления prompt/примеров или сразу перейти к экзамену знаний.
- **Правило:** отдельный Russian orthography training gate: аудит и расширение SFT corpus → обучение на совместимых исходных весах → экспорт/квантование → practice → held-out orthography evaluation. Только PASS разрешает grade-three knowledge exam.
- **Статус:** OPEN / TRAINING NOT STARTED. Добавлен seed corpus из 24 примеров и training specification; веса не изменялись. Не использовать ASUS или платный compute без разрешения.


### E-039 — Local-model smoke harness referenced an undefined diagnostic provider
- **Симптом:** Local Model Smoke #357 завершился сразу после Qwen3 template probe с NameError: DiagnosticChatProvider is not defined at tools/local_provider_smoke.py:1006.
- **Причина:** A/B loop вызывал DiagnosticChatProvider(mode), но в актуальном файле был определён только ProviderRequestCapture; диагностический wrapper был потерян при последовательных правках.
- **Классификация:** дефект тестового harness. Не является ошибкой llama-server startup или доказательством отказа LocalLlamaServerProvider.
- **Исправление:** добавлен DiagnosticChatProvider, оборачивающий уже прогретый LocalLlamaServerProvider, применяющий параметры каждого A/B режима к реальному HTTP payload и восстанавливающий sampling/urlopen в finally. Commit 9e7774d34c489d0eb0a9df7071f35081f3e04c07.
- **Статус:** FIX COMMITTED / RETEST PENDING. Не считать исправленным до ручного Local Model Smoke на этом или более новом code SHA.
- **Не повторять:** перед real-model CI проверять, что все используемые в конце smoke script классы/функции действительно определены; не полагаться на предыдущие комментарии Notebook, если полный job log показывает обратное.


## E-040 — Независимый аудит: зафиксировать входные материалы и не путать снимки с актуальным кодом
- **Риск:** аудитор может принять копию файла из audit folder за изменённый production source либо за live-версию после создания папки.
- **Предотвращение:** явно указать дату/ветку снимка и хранить исходники только внутри `GIPSY_AUDIT_2026-12-04/`; production-файлы не редактировать. При анализе расхождений сверять точный SHA/blob и primary run artifacts.
- **Статус:** пакет создан; проверка конечного каталога/HEAD ещё выполняется. Тесты не запускались.

### E-040 status update — 2026-12-04
- **Status:** AUDIT PACKAGE CREATED + DIRECTORY VERIFIED. GitHub listing confirms 16 files. No tests/workflows were run and no production code was changed.
- When sharing the package, provide the folder URL at the exact branch; do not imply that Gipsy has already read or audited it.