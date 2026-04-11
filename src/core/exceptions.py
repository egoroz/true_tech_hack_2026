class LocalScriptBaseException(Exception):
    pass

class LLMConnectionError(LocalScriptBaseException):
    pass

class LLMGenerationError(LocalScriptBaseException):
    pass