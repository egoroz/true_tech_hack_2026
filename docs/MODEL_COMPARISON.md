# Выбор модели для LocalScript

## Ограничения

- GPU 8 GB VRAM (пиковое, `nvidia-smi`)
- Ollama, `num_ctx=4096`, `num_predict=256`, `batch=1`, `parallel=1`
- Квантизация разрешена (Q4_K_M)
- Промпты на русском и английском
- Генерация Lua-кода (не general chat)

**Бюджет VRAM:** веса модели + KV-cache (ctx=4096) + CUDA overhead ≤ 8.0 GB

---

## Сравнительная таблица

| Модель | Params | Ollama tag | Размер Q4_K_M | VRAM (4K ctx) | HumanEval | MBPP | MultiPL-E | Русский | Статус |
|--------|--------|-----------|---------------|---------------|-----------|------|-----------|---------|--------|
| **Qwen2.5-Coder 7B** | 7.6B | `qwen2.5-coder:7b-instruct` | 4.7 GB | **~5.5 GB** | **88.4%** | **83.5%** | **76.5%** | Отличный | Code-specialized |
| **Qwen3 8B** | 8.2B | `qwen3:8b` | 5.2 GB | **~6.2 GB** | ~85-90% | ~75-80% | N/A | Отличный | General + thinking mode |
| **Qwen3.5 9B** | 9.65B | `qwen3.5:9b` | 6.6 GB | **~7.0-7.5 GB** | ~90%+ | N/A | N/A | Отличный (201 язык) | Newest, LiveCodeBench 65.6 |
| **Yi-Coder 9B** | 9B | `yi-coder:9b-chat` | ~5.5 GB | **~6.5 GB** | 85.4% | 73.8% | N/A | Слабый (CN+EN) | Code-specialized |
| **Gemma 3 4B** | 4B | `gemma3:4b` | 3.3 GB | **~3.5 GB** | 71.3% | 63.2% | N/A | Слабый | Lightweight fallback |
| **Gemma 3 12B** | 12B | `gemma3:12b` | 8.1 GB | **~10 GB** | 85.4% | 73.0% | N/A | Средний | **НЕ ВЛЕЗАЕТ** |
| **CodeGemma 7B** | 7B | `codegemma:7b` | 5.0 GB | ~5.5 GB | 60.4% | 63.5% | N/A | Нет | Устарела |
| **DeepSeek-Coder 6.7B** | 6.7B | `deepseek-coder:6.7b-instruct` | ~4.5 GB | ~5.0 GB | 64.6% | 58.8% | 56.3% | Слабый | Устарела |
| **CodeLlama 7B** | 7B | `codellama:7b-instruct` | ~4.5 GB | ~5.0 GB | 34.8% | 44.4% | 25.8% | Нет | Устарела |
| **StarCoder2 7B** | 7B | `starcoder2:7b` | 4.0 GB | ~4.5 GB | 35.4% | ~54% | N/A | Нет | Base-only, нет instruct |

---

## Детальный разбор топ-кандидатов

### 1. Qwen2.5-Coder 7B Instruct — РЕКОМЕНДАЦИЯ

**Плюсы:**
- Лучший HumanEval в классе до 10B — **88.4%** (обходит DeepSeek-Coder-33B и CodeStral-22B)
- MBPP **83.5%**, MultiPL-E avg **76.5%** по 8 языкам
- Специально обучена на 5.5T токенов кода
- Отличный русский (семейство Qwen — 29+ языков)
- Комфортный запас VRAM: **5.5 / 8.0 GB** (2.5 GB headroom)
- Стабильная интеграция с Ollama, проверена сообществом
- В instruct-режиме генерирует код без "воды" — критично при `num_predict=256`

**Минусы:**
- Нет thinking mode (но нам и не нужно — токены дороги)
- Нет Lua-специфичных бенчмарков (но Lua синтаксически прост, трансфер с Python/JS хороший)

**Вердикт:** Безопасный выбор с лучшими бенчмарками. Минимальный риск.

---

### 2. Qwen3 8B — АЛЬТЕРНАТИВА

**Плюсы:**
- Hybrid thinking/non-thinking mode
- По заявлениям — на уровне Qwen2.5 14B по коду
- Отличный русский
- Более новые обучающие данные

**Минусы:**
- General-purpose, не code-specialized
- Thinking mode съедает токены из бюджета 256 (нужно отключать: `/no_think`)
- Чуть больше VRAM: **~6.2 GB** (запас 1.8 GB — ещё норм)
- Нет подтверждённых бенчмарков HumanEval/MBPP в открытых таблицах

**Вердикт:** Интересен если Qwen2.5-Coder не справляется с пониманием сложных промптов. Стоит потестить.

---

### 3. Qwen3.5 9B — HIGH RISK / HIGH REWARD

**Плюсы:**
- Самая новая модель (март 2026)
- LiveCodeBench v6: **65.6** (значительно выше старых моделей)
- SWE-bench Verified: **76.2** (выдающийся для 9B)
- 201 язык

**Минусы:**
- VRAM: **~7.0-7.5 GB** — опасно близко к лимиту 8.0 GB
- Одна аллокация, и `nvidia-smi` покажет >8GB → дисквалификация
- Нет запаса на CUDA overhead / драйвер / OS
- Нет Ollama Q4_K_M тестов от сообщества по VRAM

**Вердикт:** Если железо позволяет — может быть лучшей по качеству. Но риск OOM на машине жюри слишком высок. Нужно тестировать на реальном GPU.

---

### 4. Yi-Coder 9B — КРЕПКИЙ КОДЕР

**Плюсы:**
- HumanEval **85.4%**, MBPP **73.8%**
- 128K контекст, 52 языка программирования
- Code-specialized

**Минусы:**
- **Слабый русский** (только Chinese + English) — критический минус для нашей задачи
- VRAM ~6.5 GB — работает, но без запаса
- Меньше community support в Ollama

**Вердикт:** Был бы хорош если бы промпты были на английском. Русский язык — стоп-фактор.

---

### 5. Gemma 3 — НЕ ПОДХОДИТ

- **Gemma 3 4B** (71.3% HumanEval) — слишком слабая для 50-балльного критерия качества
- **Gemma 3 12B** (85.4% HumanEval) — **не влезает в 8 GB VRAM** (~10 GB)
- **Gemma 3 9B** — не существует как отдельная модель. Есть только 4B и 12B

**Вердикт:** Gemma 3 выпадает из рассмотрения. 4B слишком слаба, 12B не влезает, 9B нет.

---

## НЕ РАССМАТРИВАТЬ

| Модель | Причина |
|--------|---------|
| CodeLlama 7B | HumanEval 34.8% — устарела на 2+ поколения |
| StarCoder2 7B | 35.4%, нет instruct-версии, нет русского |
| CodeGemma 7B | 60.4% — устарела, нет русского |
| DeepSeek-Coder 6.7B | 64.6% — прилично, но сильно уступает Qwen2.5 (88.4%) |
| Любые модели >10B | Не влезают в 8 GB VRAM при Q4_K_M + ctx=4096 |

---

## Итоговый рейтинг для нашей задачи

| Место | Модель | HumanEval | VRAM | Русский | Риск | Рекомендация |
|-------|--------|-----------|------|---------|------|-------------|
| **1** | **Qwen2.5-Coder 7B** | 88.4% | 5.5 GB | Отлично | Низкий | **ОСНОВНАЯ** |
| 2 | Qwen3 8B | ~85-90% | 6.2 GB | Отлично | Средний | Тестировать |
| 3 | Qwen3.5 9B | ~90%+ | 7.0-7.5 GB | Отлично | **Высокий** | Только если VRAM ок |
| 4 | Yi-Coder 9B | 85.4% | 6.5 GB | Плохо | Средний | Нет (русский) |
| 5 | Gemma 3 4B | 71.3% | 3.5 GB | Плохо | Низкий | Нет (качество) |

---

## Решение

**Основная модель: `qwen2.5-coder:7b-instruct` (Q4_K_M)**

```bash
ollama pull qwen2.5-coder:7b-instruct
```

**Почему:**
1. **Лучшие бенчмарки** — 88.4% HumanEval, 83.5% MBPP в классе ≤10B
2. **Безопасный VRAM** — 5.5 из 8.0 GB, запас 2.5 GB
3. **Русский язык** — отличное понимание промптов
4. **Code-specialized** — не тратит токены на "размышления", сразу выдаёт код
5. **num_predict=256** — instruct mode Qwen2.5-Coder оптимизирован для кратких ответов

**План Б:** Если на практике качество Lua-генерации окажется недостаточным — попробовать `qwen3:8b` в non-thinking mode.

---

## Источники

- [Qwen2.5-Coder Technical Report](https://arxiv.org/html/2409.12186v3)
- [Qwen2.5-Coder Blog](https://qwenlm.github.io/blog/qwen2.5-coder-family/)
- [Qwen3 Blog](https://qwenlm.github.io/blog/qwen3/)
- [Qwen3.5-9B HuggingFace](https://huggingface.co/Qwen/Qwen3.5-9B)
- [Gemma 3 Technical Report](https://arxiv.org/html/2503.19786v1)
- [Ollama VRAM Requirements](https://localllm.in/blog/ollama-vram-requirements-for-local-llms)
- [Yi-Coder GitHub](https://github.com/01-ai/Yi-Coder)
- [DeepSeek-Coder Benchmarks](https://deepwiki.com/deepseek-ai/DeepSeek-Coder)
