from typing import Any

def as_int(
    value: Any
) -> int | None:
    """Converte um valor para inteiro, sem lançar exceção.

    Usado para ler ids e níveis que a API do GLPI pode devolver como
    número, texto ou vazio.

    Args:
        value (Any): valor a converter (int, texto numérico, None ou "").

    Returns:
        int | None: o inteiro correspondente, ou None quando o valor é
        None, texto vazio ou não pode ser convertido.

    Examples:
        >>> as_int("12")
        12
        >>> as_int("") is None
        True
        >>> as_int("abc") is None
        True
    """
    
    if value is None or value == "":
        return None
    
    try:
        return int(value)
    
    except (TypeError, ValueError, OverflowError):
        return None
