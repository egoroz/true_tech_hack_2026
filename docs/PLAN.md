# План разработки LocalScript

**Команда:** 2 человека
**Сроки:** 11–14 апреля 2026 (4 дня)
**Дедлайн:** 14 апреля, конец дня

---

### Прогресс

| Блок | Статус | Детали |
|------|--------|--------|
| 1.1 Инфраструктура | ✅ готово | A: структура, pyproject. B: Ollama + модель |
| 1.2 Ядро (API+LLM) | 🔨 в работе (A) | config ✅, llm/client 🔨, main.py 🔨 |
| 1.3 Coder Agent | ✅ готово (B) | system prompt, постобработка, fix_truncated, OWASP ✅ |
| 1.4 RAG | ✅ готово (B) | 15 примеров, BM25 retriever, 15/15 точность |
| 2.1 Валидация | ✅ security + sandbox готовы (B) | 28 regex, hardened lupa, OWASP ✅. syntax.py — следующий |
| 2.2 Агенты | ⬜ не начато | analyst, qa_planner, reviewer |
| 2.3 Pipeline | ⬜ не начато | LangGraph граф |
| 3.x Docker/тесты | ⬜ не начато | — |
| 4.x Артефакты | ⬜ не начато | README, C4, видео, презентация |

**Следующие задачи (приоритет):**
1. `validation/syntax.py` — luacheck wrapper (B, 1ч)
2. `agents/analyst.py` — уточняющие вопросы (B, 2ч)
3. `agents/reviewer.py` — retry-логика (B, 1ч)
4. `pipeline/state.py` + `pipeline/graph.py` — LangGraph (A+B, 3ч)
5. Ждём ядро от A (llm/client + main.py) для интеграции

---

Условные обозначения:

- `[ ]` — не начато
- `[~]` — в работе
- `[x]` — готово
- `[-]` — отменено/скипнуто

## День 1 (11 апреля) — Фундамент

> Цель дня: рабочий скелет — промпт уходит в Ollama, Lua-код возвращается через API.

### 1.1 Инфраструктура и настройка

- [X] **Инициализация проекта** — A (30 мин)

  - Создать структуру директорий (`src/`, `tests/`, `docs/`)
  - `pyproject.toml` / `requirements.txt` (fastapi, uvicorn, httpx, lupa, rank-bm25, langgraph)
  - `.gitignore`
  - Первый коммит в GitLab
- [X] **Настройка Ollama локально** — B (30 мин)

  - Установить Ollama (если не стоит)
  - `ollama pull qwen2.5-coder:7b-instruct`
  - Проверить: `curl http://localhost:11434/api/generate -d '{"model":"qwen2.5-coder:7b-instruct","prompt":"print hello"}'`
  - Замерить VRAM через `nvidia-smi` (записать для презентации)

### 1.2 Ядро системы

- [X] **config.py** — A (15 мин)

  - OLLAMA_URL, MODEL_NAME, NUM_CTX, NUM_PREDICT, TEMPERATURE
  - MAX_RETRIES=3, SANDBOX_TIMEOUT=5s
- [~] **llm/client.py** — Ollama HTTP клиент — A (1 ч)

  - `async def generate(system_prompt, user_prompt) -> str`
  - POST к `{OLLAMA_URL}/api/chat`
  - Параметры: `num_ctx=4096, num_predict=256, batch=1, temperature=0.1`
  - Обработка таймаутов, ретраи
  - Парсинг ответа: извлечение чистого текста
- [~] **main.py** — FastAPI приложение — B (1 ч)

  - `POST /generate` — принимает `{"prompt": str}`, возвращает `{"code": str}`
  - `GET /health` — статус системы
  - `GET /docs` — Swagger UI (автоматически)
  - Pydantic-модели `GenerateRequest`, `GenerateResponse`
  - CORS middleware (на всякий случай)
- [~] **Первая интеграция** — A+B (30 мин)

  - main.py вызывает llm/client.py с простым system prompt
  - Проверить через Swagger: prompt → Lua-код
  - **Чекпоинт:** `curl -X POST localhost:8080/generate -d '{"prompt":"factorial function"}' | jq`

### 1.3 Coder Agent (базовый)

- [ ] **pipeline/state.py** — AgentState — A (15 мин)

  - TypedDict со всеми полями: user_prompt, technical_task, rag_context, generated_code, errors, iterations_count и т.д.
- [x] **agents/coder.py** — Coder Agent — B (1.5 ч) ✅ OWASP-аудит пройден

  - System prompt с правилами Octapi (wf.vars, _utils.array, запрет os/io)
  - Формирование промпта: system + ТЗ + RAG-контекст + ошибки предыдущей итерации
  - Пост-обработка: удаление markdown-обёрток (\`\`\`lua ... \`\`\`), trim
  - `fix_truncated_lua()` — дописать недостающие `end` при обрыве
  - Input length validation (4000 chars max)

### 1.4 RAG (база знаний)

- [x] **rag/examples.json** — примеры для few-shot — B (2 ч) ✅ 15 примеров

  - 8 примеров из публичной выборки (PDF):
    - [x] #1: Последний элемент массива
    - [x] #2: Счётчик попыток
    - [x] #3: Очистка полей в объектах
    - [x] #4: Конвертация YYYYMMDD+HHMMSS → ISO 8601
    - [x] #5: Приведение items к массиву (ensureArray)
    - [x] #6: Фильтрация по Discount/Markdown
    - [x] #7: Дополнение кода (квадрат числа)
    - [x] #8: Конвертация ISO 8601 → Unix timestamp
  - 7 синтетических примеров (по словам жюри + дополнительные):
    - [x] #9: Маппинг XML-полей в JSON-структуру
    - [x] #10: Валидация обязательных полей
    - [x] #11: Регулярное выражение (email)
    - [x] #12: Сумма значений в массиве
    - [x] #13: Валидация телефона (+7)
    - [x] #14: Массив → словарь по ключу
    - [x] #15: Объединение двух массивов
  - Формат: `{id, description, context_json, expected_code, tags}`
- [x] **rag/retriever.py** — BM25 поиск — B (1 ч) ✅ 15/15 точность

  - Загрузка examples.json при старте
  - Индексация описаний через `rank_bm25`
  - `def find_similar(query, top_k=2) -> list[Example]`
  - Формирование контекста: "Here is a similar example: ..."

### Итог дня 1

- [ ] **Smoke test** — A+B (30 мин)
  - Через Swagger отправить все 8 примеров из PDF
  - Записать процент "работающих" ответов (baseline)
  - Коммит: "Day 1: MVP — API + Coder + RAG"

---

## День 2 (12 апреля) — Агентность и валидация

> Цель дня: multi-agent pipeline с валидацией, retry-циклом и sandbox.

### 2.1 Валидация (три уровня)

- [x] **validation/security.py** — Security Linter — B (30 мин) ✅ 28 паттернов, OWASP-аудит пройден

  - 28 прекомпилированных regex (включая evasion: _G[], getfenv, loadstring, coroutine, bracket-access)
  - `def check_security(code) -> (bool, list[str])` — ok/blocked + список нарушений
- [~] **validation/syntax.py** — Luacheck wrapper — B (1 ч)

  - Сохранение кода во временный файл
  - `subprocess.run(["luacheck", "temp.lua", "--globals", "wf", "_utils", "--no-color"])`
  - Парсинг вывода: ошибки, предупреждения
  - `def check_syntax(code) -> (bool, list[str])` — ok + список ошибок
  - Fallback: если luacheck не установлен — `luac -p` (только синтаксис)
- [x] **validation/sandbox.py** — Lupa sandbox — B (2 ч) ✅ Hardened, OWASP-аудит пройден

  - LuaRuntime с attribute_filter + lockdown (nil os/io/debug/load/package/coroutine)
  - Instruction limit (500K) через debug.sethook
  - Инициализация mock-среды: `wf = {vars = {...}, initVariables = {...}}`
  - Стаб `_utils.array.new()` и `_utils.array.markAsArray()`
  - Безопасное экранирование dict keys (защита от Lua injection)
  - `def execute_in_sandbox(code, mock_vars, expected_output) -> SandboxResult`
  - Таймаут через SIGALRM + сравнение с expected_output

### 2.2 Агенты

- [ ] **agents/analyst.py** — Analyst Agent — B (2 ч)

  - System prompt: "Ты бизнес-аналитик MWS Octapi. Оцени, достаточно ли данных..."
  - Вход: user_prompt
  - Выход: JSON `{clarification_needed, question?, technical_task?}`
  - Логика уточнений: если `clarification_needed=true` → возврат Lua-комментария
  - Парсинг JSON из ответа LLM (с обработкой ошибок парсинга)
- [ ] **agents/qa_planner.py** — QA Planner Agent — B (2 ч)

  - System prompt: "Ты QA-инженер. По ТЗ сгенерируй тестовые данные..."
  - Вход: technical_task
  - Выход: JSON `{input_mock: {...}, expected_output: ...}`
  - Парсинг JSON из ответа LLM
  - Fallback: если LLM не выдал валидный JSON → sandbox без expected_output
- [ ] **agents/reviewer.py** — Reviewer (детерминистический) — A (1 ч)

  - Без LLM! Чистая логика на Python:
  - Проверить security → syntax → sandbox
  - Если ошибка + iterations < MAX_RETRIES → RETRY с описанием ошибки
  - Если iterations >= MAX_RETRIES → RETURN_BEST (с warning-комментарием)
  - Если всё ок → RETURN_SUCCESS

### 2.3 LangGraph Pipeline

- [ ] **pipeline/graph.py** — State Machine — A+B (3 ч)

  - Определить граф:
    ```
    START → cache_check → analyst → rag_retrieve → qa_plan 
    → coder → security_check → syntax_check → sandbox_execute 
    → reviewer → (retry → coder | success → cache_store → END)
    ```
  - Условные переходы (conditional edges):
    - cache_check: hit → END, miss → analyst
    - analyst: clarification → END, clear → rag
    - reviewer: retry → coder, success → END
  - Подключить все агенты как nodes
  - Передача state между узлами
- [ ] **Интеграция в main.py** — B (30 мин)

  - Заменить прямой вызов LLM на вызов LangGraph pipeline
  - `POST /generate` → `graph.invoke({"user_prompt": prompt})`

### Итог дня 2

- [ ] **Полный прогон** — A+B (1 ч)
  - Все 8 примеров из PDF через Swagger
  - Проверить что retry-цикл работает (в логах видно)
  - Проверить уточняющий вопрос (отправить неполный промпт)
  - Записать метрики: % успешных, среднее время, кол-во итераций
  - Коммит: "Day 2: Multi-agent pipeline + validation"

---

## День 3 (13 апреля) — Docker, тесты, полировка

> Цель дня: всё работает в Docker, тесты проходят, система стабильна.

### 3.1 Docker

- [ ] **Dockerfile** — A (1 ч)

  - Base image: `python:3.11-slim`
  - Установка luacheck: `apt-get install lua-check` или `luarocks install luacheck`
  - Копирование src/, requirements.txt
  - `CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8080"]`
- [ ] **docker-compose.yml** — A (1 ч)

  - Сервис `ollama`: image ollama/ollama, GPU passthrough, volume для модели
  - Сервис `api`: наш Dockerfile, порт 8080, зависимость от ollama
  - Сеть `internal: true` (нет доступа в интернет — доказательство для жюри)
  - Healthcheck для обоих сервисов
- [ ] **run.sh** — A (30 мин)

  - `docker-compose up -d`
  - Ожидание Ollama (curl retry loop)
  - `docker-compose exec ollama ollama pull qwen2.5-coder:7b-instruct`
  - Вывод: "API ready at localhost:8080/docs"
  - `chmod +x run.sh`
- [ ] **Тест Docker** — A (1 ч)

  - Полный прогон: `./run.sh` с нуля
  - Проверить Swagger
  - Проверить nvidia-smi (VRAM < 8 GB)
  - Проверить что интернет недоступен из контейнера api

### 3.2 Тесты

- [ ] **tests/test_security.py** — B (30 мин)

  - Тест: `os.execute("rm -rf /")` → blocked
  - Тест: `io.open("/etc/passwd")` → blocked
  - Тест: `return wf.vars.x + 1` → ok
- [ ] **tests/test_sandbox.py** — B (30 мин)

  - Тест: валидный код + mock → success
  - Тест: код с runtime error → error + traceback
  - Тест: бесконечный цикл → timeout
- [ ] **tests/test_rag.py** — B (30 мин)

  - Тест: "получи последний email" → находит пример #1
  - Тест: "фильтрация массива" → находит пример #6
  - Тест: "конвертация времени" → находит пример #4 или #8
- [ ] **tests/test_examples.py** — B (1 ч)

  - Прогон всех 8 публичных примеров через полный pipeline
  - Проверка: код синтаксически валиден (luacheck)
  - Проверка: код исполняется в sandbox без ошибок
  - Запись результатов для отчёта

### 3.3 Полировка

- [ ] **cache/semantic_cache.py** — B (1 ч)

  - In-memory dict `{prompt_hash: code}`
  - BM25 similarity check для похожих промптов
  - Порог: score > 0.9 → отдать из кеша
  - Интеграция в pipeline/graph.py
- [ ] **Логирование** — A (30 мин)

  - Structured logging (json-формат) для каждого узла pipeline
  - Пример: `[Analyst] Task understood, searching RAG...`
  - `[Coder] Generated 45-line script, iteration 1`
  - `[Sandbox] ERROR: attempt to index nil value`
  - `[Reviewer] Sending back to Coder, iteration 2`
  - Эти логи будут видны в демо-видео!
- [ ] **Обработка edge cases** — A (30 мин)

  - Пустой промпт → уточнение
  - Ollama недоступна → 503 + понятная ошибка
  - Код обрезался (нет `end`) → fix_truncated_lua

### Итог дня 3

- [ ] **Финальный прогон в Docker** — A+B (1 ч)
  - `./run.sh` → Swagger → все 8 примеров
  - `pytest tests/` — все тесты зелёные
  - nvidia-smi — VRAM ок
  - Коммит: "Day 3: Docker + tests + polish"

---

## День 4 (14 апреля) — Артефакты и сдача

> Цель дня: все deliverables готовы и загружены.

### 4.1 README для жюри

- [ ] **README.md** — A (1 ч)
  - Название проекта, краткое описание
  - Quick Start: `./run.sh` (одна команда)
  - Требования: Docker, nvidia-container-toolkit, GPU 8GB+
  - Модель: `ollama pull qwen2.5-coder:7b-instruct` + параметры
  - Примеры использования (curl + ожидаемый вывод)
  - Архитектура (ссылка на C4)
  - Структура проекта

### 4.2 C4-архитектура

- [ ] **C4 диаграмма** — B (1.5 ч)
  - Нарисовать в draw.io или PlantUML:
    - Level 1 (Context): User → LocalScript System (no internet)
    - Level 2 (Container): API, Ollama, внутренняя сеть
    - Level 3 (Component): граф агентов с retry-циклом
  - Экспорт в PNG
  - Сохранить в `docs/c4-architecture.png`

### 4.3 Демо-видео

- [ ] **Написать сценарий видео** — A (30 мин)

  - 0:00–0:30 — Запуск: `./run.sh`, `nvidia-smi`, показать VRAM
  - 0:30–1:00 — Открыть Swagger, показать эндпоинты
  - 1:00–2:30 — Типовой запрос → генерация → логи агентов
  - 2:30–3:30 — Показать retry-цикл (ошибка → исправление → успех)
  - 3:30–4:30 — Уточняющий вопрос (неполный промпт)
  - 4:30–5:00 — Итог: безопасность, VRAM, архитектура
- [ ] **Запись видео** — A+B (1.5 ч)

  - OBS / QuickTime
  - Голосовой комментарий
  - Разрешение ≥ 720p
  - Формат mp4, до 100 MB

### 4.4 Презентация

- [ ] **Презентация (PDF, ≤15 слайдов)** — B (2 ч)
  - Слайд 1: Титулка (команда, трек)
  - Слайд 2: Проблема (внешние API, дорогие GPU, утечка данных)
  - Слайд 3: Решение (multi-agent, локально, 8GB)
  - Слайд 4: Архитектура C4
  - Слайд 5: Стек (Qwen2.5-Coder, LangGraph, BM25, lupa)
  - Слайд 6: VRAM-бюджет (5.5 / 8.0 GB, математика)
  - Слайд 7: Agent Workflow (граф с retry)
  - Слайд 8: RAG — few-shot примеры, BM25
  - Слайд 9: Валидация (3 уровня: security → syntax → E2E sandbox)
  - Слайд 10: Специфика Octapi (wf.vars, _utils.array)
  - Слайд 11: Борьба с num_predict=256 (strict prompt, fix_truncated)
  - Слайд 12: Безопасность (docker internal network, 0 байт наружу)
  - Слайд 13: Демо-результаты (% успешных, время, примеры)
  - Слайд 14: Бизнес-ценность (ускорение интеграторов, on-premise)
  - Слайд 15: Контакты

### 4.5 Загрузка и финальная проверка

- [ ] **Пуш в GitLab** — A (15 мин)

  - Проверить что `main` ветка актуальна
  - Все файлы на месте: docker-compose, run.sh, README, src/, tests/
- [ ] **Загрузка артефактов на платформу** — B (30 мин)

  - Задача 2: ссылка на репозиторий (GitLab)
  - Задача 3: c4-architecture.png
  - Задача 4: demo.mp4
  - Задача 5: presentation.pdf
- [ ] **Финальная проверка** — A+B (30 мин)

  - [ ] Клонировать репо в чистую папку
  - [ ] `./run.sh` с нуля — всё стартует?
  - [ ] Swagger работает?
  - [ ] Все 8 примеров из PDF проходят?
  - [ ] VRAM ≤ 8.0 GB?
  - [ ] Нет вызовов к внешним API в коде? (`grep -r "openai\|anthropic\|claude" src/`)
  - [ ] pytest проходит?

---

## Распределение по дням (сводка)

| День            | Фокус                        | Ключевой результат                                             |
| ------------------- | --------------------------------- | ------------------------------------------------------------------------------- |
| **11 апр** | Фундамент                | API работает, Coder генерирует код, RAG подключен |
| **12 апр** | Агентность              | Multi-agent pipeline, валидация, retry-цикл                        |
| **13 апр** | Docker + стабильность | Всё в контейнерах, тесты зелёные, edge cases         |
| **14 апр** | Артефакты + сдача   | README, C4, видео, презентация, загрузка                |

## Оценка трудозатрат

| Категория                                                  | Часы         |
| ------------------------------------------------------------------- | ---------------- |
| Инфраструктура (Docker, Ollama, FastAPI)              | ~5 ч            |
| LLM Client + Agents                                                 | ~9 ч            |
| RAG (примеры + retriever)                                    | ~3 ч            |
| Валидация (security + syntax + sandbox)                    | ~4 ч            |
| LangGraph Pipeline                                                  | ~3.5 ч          |
| Тесты                                                          | ~3 ч            |
| Артефакты (README, C4, видео, презентация) | ~7 ч            |
| Полировка (кеш, логи, edge cases)                   | ~2.5 ч          |
| **Итого**                                                | **~37 ч** |

На двоих: ~18.5 ч/чел за 4 дня = ~4.5 ч/день. Реалистично с запасом.
