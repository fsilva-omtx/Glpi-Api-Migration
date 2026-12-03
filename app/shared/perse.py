import json
from typing import Any

def parse_csv(
    value: str | None,
    default: list[str]    
) -> list[str]:
    """Converte um texto separado por vírgulas em lista.

    Usado nos argumentos --fields e --match-fields. Remove os espaços em
    volta de cada item e descarta itens vazios.

    Args:
        value (str | None): texto no formato "campo1,campo2,...". Vazio ou
            None significa "usar o padrão".
        default (list[str]): lista devolvida quando value está vazio.

    Returns:
        list[str]: os itens do texto, ou uma cópia de default.

    Examples:
        >>> parse_csv("name, comment,,is_recursive", [])
        ['name', 'comment', 'is_recursive']
        >>> parse_csv(None, ["name"])
        ['name']
    """
    
    if not value:
        return list(default)

    return[
        item.strip() for item in value.strip(",") if item.strip()
    ] 
    
def parse_json(
    name: str
) -> dict[str, Any]:
    """Converte um texto JSON em dicionário.

    Usado para os mapas de de-para (GLPI_FIELD_MAPS e afins), depois que
    a camada de configuração leu o texto do ambiente.

    Args:
        raw (str): texto JSON. Vazio ou só espaços resulta em {}.
        label (str): nome usado nas mensagens de erro (ex.: o nome da
            variável de ambiente), para não exibir o conteúdo do mapa.

    Returns:
        dict[str, Any]: o objeto JSON convertido.

    Raises:
        ValueError: se o texto não for JSON válido ou não for um objeto
            ({...}).

    Examples:
        >>> parse_json('{"users_id": {"7": 12}}')
        {'users_id': {'7': 12}}
        >>> parse_json("")
        {}
    """
    
    raw = name
    
    if not raw:
        return {}
    
    try:    
        data = json.loads(raw)
        
    except json.JSONDecodeError as exc:
        raise SystemError(
            f"Variavel {name} contem json invalido: {exc}"
        )
    
    if not isinstance(data, dict):
        raise SystemError(
            f"Variavel {name} contem json invalido: {exc}"
        )
    
    return data

def parse_total(
    content_range: str
) -> int | None:
    
    if "/" not in content_range:
        return None
    
    total = content_range.rsplit("/", 1)[-1].strip()
    
    return int(total) if total.isdigit() else None
