import re
import logging

logger = logging.getLogger(__name__)

_BLOCKED_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    # Direct module access
    (re.compile(r"\bos\s*[.\[]"), "os — доступ к ОС запрещён"),
    (re.compile(r"\bio\s*[.\[]"), "io — файловый ввод/вывод запрещён"),
    (re.compile(r"\bpackage\s*[.\[]"), "package — менеджер пакетов запрещён"),
    (re.compile(r"\bdebug\s*[.\[]"), "debug — отладочная библиотека запрещена"),
    (re.compile(r"\bcoroutine\s*[.\[]"), "coroutine — сопрограммы запрещены"),
    # Dynamic code loading
    (re.compile(r"\brequire\s*[\(\"']"), "require — импорт модулей запрещён"),
    (re.compile(r"\bdofile\s*\("), "dofile — загрузка файлов запрещена"),
    (re.compile(r"\bloadfile\s*\("), "loadfile — загрузка файлов запрещена"),
    (re.compile(r"\bload\s*\("), "load — динамическое выполнение запрещено"),
    (re.compile(r"\bloadstring\s*\("), "loadstring — динамическое выполнение запрещено"),
    # Raw table manipulation
    (re.compile(r"\brawset\s*\("), "rawset — низкоуровневый доступ запрещён"),
    (re.compile(r"\brawget\s*\("), "rawget — низкоуровневый доступ запрещён"),
    (re.compile(r"\brawequal\s*\("), "rawequal — низкоуровневый доступ запрещён"),
    (re.compile(r"\brawlen\s*\("), "rawlen — низкоуровневый доступ запрещён"),
    # Metatable manipulation
    (re.compile(r"\bsetmetatable\s*\("), "setmetatable — модификация метатаблиц запрещена"),
    (re.compile(r"\bgetmetatable\s*\("), "getmetatable — чтение метатаблиц запрещено"),
    # Environment manipulation
    (re.compile(r"\bgetfenv\s*\("), "getfenv — доступ к окружению запрещён"),
    (re.compile(r"\bsetfenv\s*\("), "setfenv — модификация окружения запрещена"),
    # Global table access (evasion vector)
    (re.compile(r"\b_G\s*[.\[]"), "_G — прямой доступ к глобальной таблице запрещён"),
    # Other dangerous
    (re.compile(r"\bcollectgarbage\s*\("), "collectgarbage — управление GC запрещено"),
    (re.compile(r"\bstring\.dump\s*\("), "string.dump — дамп байткода запрещён"),
    # Bracket-notation evasion for known dangerous modules
    (re.compile(r"""\[\s*["']os["']\s*\]"""), "bracket access to 'os' запрещён"),
    (re.compile(r"""\[\s*["']io["']\s*\]"""), "bracket access to 'io' запрещён"),
    (re.compile(r"""\[\s*["']debug["']\s*\]"""), "bracket access to 'debug' запрещён"),
    (re.compile(r"""\[\s*["']package["']\s*\]"""), "bracket access to 'package' запрещён"),
]


def check_security(code: str) -> tuple[bool, list[str]]:
    """
    Check Lua code for forbidden/dangerous patterns.

    Returns:
        (is_safe, violations) — True if safe, list of violation descriptions
    """
    violations = []

    for pattern, description in _BLOCKED_PATTERNS:
        if pattern.search(code):
            violations.append(f"Security violation: {description}")

    if violations:
        logger.warning("Security check FAILED: %s", violations)
    else:
        logger.debug("Security check passed")

    return len(violations) == 0, violations
