from typing import Any

def is_calar(value: Any) -> bool:
    """Indica se o valor é escalar e pode ir direto no payload da API.

    Escalares são None, str, int, float e bool. Listas e dicionários
    (como "links" ou campos expandidos) não são escalares e ficam fora
    do payload.

    Args:
        value (Any): valor de um campo do item.

    Returns:
        bool: True para None, str, int, float ou bool; False para
        qualquer outro tipo.

    Examples:
        >>> is_scalar("texto"), is_scalar(None), is_scalar(3)
        (True, True, True)
        >>> is_scalar([1, 2]), is_scalar({"a": 1})
        (False, False)
    """
    
    return value is None or isinstance(
        value,
        (str, int, float, bool)
    )
