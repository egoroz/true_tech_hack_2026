# TS — Техническая спецификация LocalScript

## 1. Обзор системы

LocalScript — multi-agent система на Python, которая принимает задачу на естественном языке через REST API и возвращает валидный Lua-код для платформы MWS Octapi. Все вычисления выполняются локально. Модель запускается через Ollama на GPU 8 GB VRAM.

```
[User] --curl/Swagger--> [FastAPI :8080] --> [Agent Pipeline] --> [Ollama :11434] --> GPU
                                                  |
                                           [RAG / Lupa Sandbox / Luacheck]
```

## 2. Стек технологий

| Компонент | Технология | Обоснование |
|-----------|------------|-------------|
| LLM | qwen2.5-coder:7b-instruct-q4_K_M | Code-специализированная, ~5.9 GB VRAM, отличный русский |
| LLM Runtime | Ollama | Стандарт по условию задачи |
| API | FastAPI + Uvicorn | Swagger из коробки, async, OpenAPI-совместим |
| Agent Orchestration | LangGraph | Граф состояний, циклы, условные переходы — идеально для multi-agent |
| RAG | rank_bm25 (BM25) | 0 VRAM, мгновенный поиск, работает на CPU |
| Lua Sandbox | lupa (LuaJIT из Python) | Исполнение Lua в изолированной среде, E2E тесты |
| Lua Linter | luacheck (CLI) | Статический анализ, ловит необъявленные переменные |
| Контейнеризация | Docker + docker-compose | Требование организаторов |

## 3. Архитектура (C4)

### 3.1 Context (Уровень 1)

```
┌─────────────┐         ┌──────────────────────────────────┐
│  Developer / │  HTTP   │       LocalScript System         │
│  Analyst     │ ──────> │  (всё внутри Docker, internal)   │
│  (User)      │ <────── │                                  │
└─────────────┘  JSON   └──────────────────────────────────┘
                                    ╳ NO INTERNET
```

### 3.2 Container (Уровень 2)

```
┌─────────────────────────────────────────────────────┐
│  docker-compose (network: internal)                  │
│                                                      │
│  ┌──────────────────┐    ┌────────────────────────┐ │
│  │  api (Python)     │    │  ollama (GPU)           │ │
│  │  FastAPI :8080    │───>│  :11434                 │ │
│  │  LangGraph agents │    │  qwen2.5-coder:7b-q4km │ │
│  │  BM25 RAG         │    └────────────────────────┘ │
│  │  Lupa sandbox     │                               │
│  │  Luacheck         │                               │
│  └──────────────────┘                                │
└─────────────────────────────────────────────────────┘
```

### 3.3 Component (Уровень 3 — Agent Pipeline)

```
                    ┌─────────┐
                    │  /gen   │  POST {prompt}
                    │  erate  │
                    └────┬────┘
                         │
                    ┌────▼────┐
                    │  Cache  │── hit ──> Response
                    │  Check  │
                    └────┬────┘
                         │ miss
                    ┌────▼────┐
                    │ Analyst │── unclear ──> Response (уточнение)
                    │  Agent  │
                    └────┬────┘
                         │ clear
                    ┌────▼────┐
                    │   RAG   │  BM25 поиск примеров
                    │Retriever│
                    └────┬────┘
                         │
                    ┌────▼────┐
                    │   QA    │  Генерация mock wf.vars
                    │ Planner │  + expected output
                    └────┬────┘
                         │
              ┌──────────▼──────────┐
              │                     │
              │   ┌────────────┐    │
              │   │   Coder    │◄───┤ (retry loop, max 3)
              │   │   Agent    │    │
              │   └─────┬──────┘    │
              │         │           │
              │   ┌─────▼──────┐   │
              │   │  Security  │   │
              │   │   Linter   │───┤ blocked → retry
              │   └─────┬──────┘   │
              │         │           │
              │   ┌─────▼──────┐   │
              │   │  Sandbox   │   │
              │   │  (lupa)    │───┤ error → retry
              │   └─────┬──────┘   │
              │         │           │
              │   ┌─────▼──────┐   │
              │   │  Reviewer  │───┘ fail → retry с ошибкой
              │   │   Agent    │
              │   └─────┬──────┘
              │         │ pass
              └─────────┘
                        │
                   ┌────▼────┐
                   │  Cache  │  Сохранить для будущих запросов
                   │  Store  │
                   └────┬────┘
                        │
                   Response {code}
```

## 4. Описание агентов

### 4.1 Analyst Agent
**Роль:** Понять задачу, решить — достаточно ли данных для генерации.

**System Prompt (ядро):**
```
You are a Business Analyst for MWS Octapi LowCode platform.
Your job: analyze the user request and produce a clear Technical Task for the Coder.
If the request is too vague (missing: what data to process, what field to filter by, 
what format to output), return a JSON with "clarification_needed": true and a question.
Otherwise return "clarification_needed": false and a detailed technical task in English.
```

**Вход:** user prompt (строка на русском/английском)  
**Выход:** `{clarification_needed: bool, question?: str, technical_task?: str}`

**Логика уточнений:** Если `clarification_needed=true`, система возвращает ответ:
```lua
-- [SYSTEM CLARIFICATION]
-- Я понимаю задачу частично. Уточните:
-- {question}
return nil
```
Это валидный Lua — автотесты жюри не упадут, а ручная проверка покажет агентность.

### 4.2 RAG Retriever
**Роль:** Найти релевантные примеры кода Octapi для few-shot prompting.

**Реализация:**
- При старте загружает `few_shot_examples.json` (11+ примеров)
- Индексирует описания через BM25 (`rank_bm25`)
- По запросу возвращает top-1 или top-2 наиболее похожих примера
- 0 VRAM, ~10ms на запрос

**Формат примера:**
```json
{
  "id": 1,
  "description": "Из полученного списка email получи последний",
  "context_json": {"wf": {"vars": {"emails": ["a@a.com", "b@b.com"]}}},
  "expected_code": "return wf.vars.emails[#wf.vars.emails]"
}
```

**Источники примеров:**
- 8 примеров из публичной выборки (PDF)
- 3+ синтетических (xml→json, валидация yml, регулярки — по словам жюри)

### 4.3 QA Planner Agent
**Роль:** Сгенерировать тестовые данные и ожидаемый результат ДО написания кода.

**System Prompt:**
```
You are a QA Engineer. Given a technical task for Lua code on MWS Octapi,
generate a test case: a mock "wf.vars" JSON input and the expected output.
Output ONLY valid JSON: {"input_mock": {...}, "expected_output": ...}
```

**Вход:** technical_task от Analyst  
**Выход:** `{input_mock: dict, expected_output: any}`

### 4.4 Coder Agent
**Роль:** Написать Lua-скрипт по ТЗ аналитика, с учётом RAG-контекста и тестовых данных.

**System Prompt (ядро):**
```
You are an expert Lua 5.5 developer for MWS Octapi LowCode platform.

STRICT RULES:
1. ALL workflow variables are in "wf.vars" table. Access them directly: wf.vars.fieldName
2. Init variables are in "wf.initVariables" table.
3. NEVER use JsonPath syntax.
4. To create new arrays: _utils.array.new()
5. To mark existing table as array: _utils.array.markAsArray(arr)
6. NEVER use: os, io, require, dofile, loadfile, load, package
7. Allowed constructs: if/then/else, while/do/end, for/do/end, repeat/until
8. Allowed functions: string.*, math.*, table.*, tonumber, tostring, type, pairs, ipairs, #

OUTPUT ONLY RAW LUA CODE. No markdown. No backticks. No explanations. No comments.
Start immediately with code.
```

**Вход:** technical_task + rag_context + test_data + previous_errors (если retry)  
**Выход:** raw Lua code (string)

**Стратегия борьбы с num_predict=256:**
- System prompt запрещает любой "мусор" (markdown, комментарии, приветствия)
- Если код обрезался (нет финального `end`), Python-обёртка добавляет недостающие `end`
- Для сложных задач — возможен второй вызов LLM: "Continue from: {last_line}"

### 4.5 Security Linter
**Роль:** Детерминистическая проверка кода на запрещённые вызовы.

**Реализация (Python, без LLM):**
```python
BLOCKED_PATTERNS = [
    r'\bos\s*\.', r'\bio\s*\.', r'\brequire\s*\(',
    r'\bdofile\s*\(', r'\bloadfile\s*\(', r'\bload\s*\(',
    r'\bpackage\s*\.'
]
```
Если найдено — возврат к Coder с ошибкой: "Security violation: {pattern} is forbidden".

### 4.6 Sandbox Executor (lupa)
**Роль:** Исполнить Lua-код в изолированной среде с mock-данными.

**Реализация:**
```python
from lupa import LuaRuntime

def execute_in_sandbox(lua_code: str, mock_vars: dict) -> (bool, any, str):
    lua = LuaRuntime(unpack_returned_tuples=True)
    # Инициализация wf.vars из mock
    lua.execute("wf = {}; wf.vars = {}; wf.initVariables = {}")
    # Inject mock data
    inject_mock(lua, mock_vars)
    # Inject _utils stub
    lua.execute("_utils = {array = {new = function() return {} end, markAsArray = function(a) return a end}}")
    try:
        result = lua.execute(lua_code)
        return True, result, ""
    except Exception as e:
        return False, None, str(e)
```

**Проверки:**
1. Код не падает с runtime error
2. Результат совпадает с `expected_output` от QA Planner (если есть)
3. Таймаут: 5 секунд на исполнение

### 4.7 Reviewer Agent
**Роль:** Принять решение — отдать код пользователю или отправить на доработку.

**Логика (детерминистическая, без LLM):**
```python
if security_check_failed:
    return RETRY, "Security: " + error
if sandbox_crashed:
    return RETRY, "Runtime: " + traceback
if expected_output and actual != expected:
    return RETRY, f"Logic: expected {expected}, got {actual}"
if iterations >= 3:
    return RETURN_BEST_EFFORT  # отдаём лучший вариант
return RETURN_SUCCESS
```

### 4.8 Semantic Cache
**Роль:** Кешировать успешные генерации для ускорения повторных запросов.

**Реализация:**
- In-memory dict: `{prompt_hash: code}`
- При новом запросе: BM25 similarity с кешированными промптами
- Если score > 0.9 → отдаём из кеша за ~10ms
- Сброс при рестарте (не персистентный, достаточно для демо)

## 5. Структура проекта

```
task-repo/
├── docker-compose.yml
├── Dockerfile
├── run.sh                      # однострочный запуск
├── README.md                   # инструкция для жюри
├── docs/
│   ├── PRD.md
│   ├── TS.md
│   └── c4-architecture.png
├── src/
│   ├── main.py                 # FastAPI app, /generate endpoint
│   ├── agents/
│   │   ├── __init__.py
│   │   ├── analyst.py          # Analyst Agent
│   │   ├── coder.py            # Coder Agent
│   │   ├── qa_planner.py       # QA Planner Agent
│   │   └── reviewer.py         # Reviewer (deterministic)
│   ├── pipeline/
│   │   ├── __init__.py
│   │   ├── graph.py            # LangGraph state machine
│   │   └── state.py            # AgentState TypedDict
│   ├── rag/
│   │   ├── __init__.py
│   │   ├── retriever.py        # BM25 retriever
│   │   └── examples.json       # few-shot примеры
│   ├── validation/
│   │   ├── __init__.py
│   │   ├── sandbox.py          # lupa executor
│   │   ├── security.py         # regex security linter
│   │   └── syntax.py           # luacheck wrapper
│   ├── llm/
│   │   ├── __init__.py
│   │   └── client.py           # Ollama HTTP client
│   ├── cache/
│   │   ├── __init__.py
│   │   └── semantic_cache.py   # BM25-based cache
│   └── config.py               # настройки (URL Ollama, модель, лимиты)
├── tests/
│   ├── test_pipeline.py        # интеграционные тесты пайплайна
│   ├── test_sandbox.py         # тесты песочницы
│   └── test_examples.py        # прогон публичной выборки
└── Modelfile                   # Ollama Modelfile (если нужен кастом)
```

## 6. API спецификация

### POST /generate

**Request:**
```json
{
  "prompt": "Из полученного списка email получи последний"
}
```

**Response (success):**
```json
{
  "code": "return wf.vars.emails[#wf.vars.emails]"
}
```

**Response (уточнение):**
```json
{
  "code": "-- [SYSTEM CLARIFICATION]\n-- Задача понятна частично. Уточните:\n-- По какому полю фильтровать массив?\nreturn nil"
}
```

### GET /docs
Swagger UI (автоматически от FastAPI).

### GET /health
```json
{"status": "ok", "model": "qwen2.5-coder:7b-instruct-q4_K_M", "vram_mb": 5900}
```

## 7. Docker-конфигурация

### docker-compose.yml (концепт)
```yaml
version: "3.8"

services:
  ollama:
    image: ollama/ollama
    deploy:
      resources:
        reservations:
          devices:
            - driver: nvidia
              count: 1
              capabilities: [gpu]
    volumes:
      - ollama_data:/root/.ollama
    networks:
      - internal

  api:
    build: .
    ports:
      - "8080:8080"
    environment:
      - OLLAMA_URL=http://ollama:11434
      - MODEL_NAME=qwen2.5-coder:7b-instruct-q4_K_M
    depends_on:
      - ollama
    networks:
      - internal

networks:
  internal:
    internal: true  # НЕТ доступа в интернет

volumes:
  ollama_data:
```

**Ключевое:** `internal: true` — физическое доказательство для жюри, что трафик не уходит в интернет.

### run.sh
```bash
#!/bin/bash
set -e
echo "Starting LocalScript..."
docker-compose up -d
echo "Waiting for Ollama..."
sleep 10
docker-compose exec ollama ollama pull qwen2.5-coder:7b-instruct-q4_K_M
echo "Model loaded. API ready at http://localhost:8080"
echo "Swagger UI: http://localhost:8080/docs"
```

## 8. LLM-взаимодействие

### Параметры вызова Ollama
```python
{
    "model": "qwen2.5-coder:7b-instruct-q4_K_M",
    "messages": [...],
    "options": {
        "num_ctx": 4096,
        "num_predict": 256,
        "temperature": 0.1,  # низкая для детерминизма
        "top_p": 0.9,
        "repeat_penalty": 1.1
    },
    "stream": false
}
```

### Стратегия промптирования
- Каждый агент вызывает LLM с ОТДЕЛЬНЫМ system prompt (нет общей истории чата)
- Это экономит context window (4096 токенов — мало)
- Промпт для Coder включает: system + ТЗ + RAG-пример + тестовые данные + ошибки предыдущей итерации
- Формат ответа жёстко задаётся: "Output ONLY valid JSON" или "Output ONLY raw Lua code"

### Обработка обрезанного вывода (num_predict=256)
```python
def fix_truncated_lua(code: str) -> str:
    """Добавить недостающие end если код обрезался"""
    open_blocks = 0
    for line in code.split('\n'):
        stripped = line.strip()
        if any(stripped.startswith(kw) for kw in ['if ', 'for ', 'while ', 'function ', 'repeat']):
            if not stripped.endswith('end'):
                open_blocks += 1
        if stripped == 'end':
            open_blocks -= 1
    if open_blocks > 0:
        code += '\n' + 'end\n' * open_blocks
    return code
```

## 9. RAG: база знаний

### Состав few_shot_examples.json

**Из публичной выборки (8 шт):**
1. Последний элемент массива — `wf.vars.emails[#wf.vars.emails]`
2. Счётчик попыток — `wf.vars.try_count_n + 1`
3. Очистка полей в массиве объектов — цикл pairs + nil
4. Конвертация YYYYMMDD + HHMMSS → ISO 8601
5. Приведение items к массиву (ensureArray)
6. Фильтрация по полям Discount/Markdown
7. Дополнение кода (квадрат числа)
8. Конвертация ISO 8601 → Unix timestamp

**Синтетические (3+ шт, по словам жюри):**
9. Маппинг XML-строки в JSON-объект
10. Валидация структуры (проверка наличия обязательных полей)
11. Регулярное выражение для проверки email/телефона

### Формат хранения в RAG
Каждый пример содержит:
- `description` — текстовое описание задачи (для BM25 поиска)
- `context_json` — пример wf.vars (для few-shot)
- `expected_code` — эталонный Lua-код (для few-shot)
- `tags` — ключевые слова: ["filter", "array", "time", "regex", "map"]

## 10. Валидация: три уровня

| Уровень | Инструмент | Что ловит | Блокирует? |
|---------|-----------|-----------|------------|
| 1. Security | Python regex | `os.*`, `io.*`, `require` | Да, retry |
| 2. Syntax | luacheck --globals wf _utils | Синтаксические ошибки, необъявленные переменные | Да, retry |
| 3. E2E | lupa sandbox | Runtime errors, неверная логика | Да, retry |

## 11. Обработка ошибок и edge cases

| Ситуация | Поведение |
|----------|-----------|
| Пустой prompt | Возврат уточняющего вопроса |
| Prompt не про Lua/Octapi | Analyst возвращает "Эта система генерирует только Lua-код для Octapi" |
| Модель не загружена | /health возвращает 503, /generate возвращает 503 |
| Timeout LLM (>60s) | Retry 1 раз, затем возврат 504 |
| Все 3 итерации провалены | Возврат лучшего варианта с комментарием "-- [WARNING] Код может содержать ошибки" |
| Код > 256 токенов | Попытка continuation, затем fix_truncated_lua |

## 12. Тестирование

### Автотесты (pytest)
```
tests/
├── test_pipeline.py      # Полный прогон pipeline на примерах из PDF
├── test_sandbox.py       # Unit-тесты lupa sandbox
├── test_security.py      # Проверка блокировки os/io
├── test_rag.py           # BM25 находит релевантные примеры
└── test_examples.py      # Прогон всех 8 публичных примеров
```

### Ручное тестирование (для демо-видео)
1. Swagger UI → POST /generate с типовым запросом
2. Показать логи агентов: Analyst → RAG → QA → Coder → Validator → Reviewer
3. Показать retry-цикл (намеренно дать сложную задачу)
4. nvidia-smi → VRAM ≤ 8.0 GB

## 13. VRAM-бюджет

| Компонент | VRAM |
|-----------|------|
| Qwen 2.5 Coder 7B Q4_K_M (веса) | ~4.7 GB |
| KV-cache (ctx=4096, batch=1) | ~1.0 GB |
| CUDA overhead | ~0.2 GB |
| **Итого пик** | **~5.9 GB** |
| **Запас до лимита 8.0 GB** | **~2.1 GB** |

BM25, lupa, luacheck, FastAPI — всё работает на CPU/RAM, не затрагивает VRAM.

## 14. План реализации

| # | Задача | Приоритет | Оценка |
|---|--------|-----------|--------|
| 1 | Скелет FastAPI + /generate + /health + Swagger | P0 | 1ч |
| 2 | Ollama client (HTTP) + system prompt | P0 | 1ч |
| 3 | few_shot_examples.json (11 примеров) | P0 | 2ч |
| 4 | BM25 RAG retriever | P0 | 1ч |
| 5 | Coder Agent (system prompt + Ollama call) | P0 | 2ч |
| 6 | Security Linter (regex) | P0 | 30мин |
| 7 | Sandbox (lupa) | P0 | 2ч |
| 8 | LangGraph pipeline (graph.py) | P0 | 3ч |
| 9 | Analyst Agent (clarification logic) | P1 | 2ч |
| 10 | QA Planner Agent (test data gen) | P1 | 2ч |
| 11 | Reviewer Agent (retry logic) | P1 | 1ч |
| 12 | Semantic Cache | P2 | 1ч |
| 13 | fix_truncated_lua | P1 | 30мин |
| 14 | Docker + docker-compose | P0 | 2ч |
| 15 | README для жюри | P0 | 1ч |
| 16 | Тесты (pytest) | P1 | 2ч |
| 17 | C4 диаграмма (draw.io → PNG) | P1 | 1ч |
| 18 | Демо-видео | P0 | 2ч |
| 19 | Презентация (PDF) | P0 | 2ч |
