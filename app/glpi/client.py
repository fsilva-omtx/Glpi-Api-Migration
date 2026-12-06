import json
import urllib.error
import urllib.parse
import urllib.request

from typing import Any
from app.config import settings

VALID_SIDES = {"source", "target"}

def _validate_side(side: str) -> None:
    if side not in VALID_SIDES:
        raise ValueError(f"Lado invalido: {side!r}. Use 'source' ou 'target'.")

def send_request(
    side: str,
    method: str,
    endpoint: str,
    session_token: str | None = None,
    query: dict[str, str] | None = None,
    payload: dict[str, Any] | None = None,
    extra_header: dict[str, str] | None = None,
) -> tuple[Any, Any]:
    """Faz uma chamada à API REST do GLPI do lado informado ("source" ou "target").

    A URL e o App-Token vêm do settings. Devolve (dados, cabeçalhos da resposta).
    """
    
    _validate_side(side)
    
    url = settings.SOURCE_GLPI_URL if side == "source" else settings.TARGET_GLPI_URL
    app_token = settings.SOURCE_GLPI_APP_TOKEN if side == "source" else settings.TARGET_GLPI_APP_TOKEN
    
    if not url:
        raise ValueError("Url nao informada, Informe SOURCE_GLPI_URL no .env")
    
    base_url = url.rstrip("/")
    if not base_url.endswith("/apirest.php"):
        base_url = f"{base_url}/apirest.php"
        
    full_url = f"{base_url}/{endpoint.lstrip('/')}"
    if query:
        full_url = f"{full_url}?{urllib.parse.urlencode(query)}" 

    headers = { "Content-Type" : "application/json" }
    if app_token:
        headers["App-Token"] = app_token
        
    if session_token:
        headers["Session-Token"] = session_token
        
    if extra_header:
        headers.update(extra_header)
        
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    
    request = urllib.request.Request(
        full_url,
        data=body,
        method=method,
        headers=headers
    )
    
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            raw = response.read().decode("utf-8").strip()
            return (json.loads(raw) if raw else {}), response.headers
            
    except urllib.error.HTTPError as exc:
        
        match exc.code:
            
            case 403:
                raise PermissionError(
                    f"Acesso negado em {side} [{method} {endpoint}]."
                ) from exc
                
            case 404:
                raise LookupError(
                    f"Recurso não encontrado em {side} [{method} {endpoint}]."
                ) from exc
                
            case _:
                raise RuntimeError(
                    f"Erro HTTP {exc.code} em {side} [{method} {endpoint}]."
                ) from exc
        
    except urllib.error.URLError as exc:
        
        raise RuntimeError(
            f"Erro de conexão em {side} [{method} {endpoint}]: {exc.reason}"
        ) from exc
    
def init_session(side: str) -> str:
    """Abre uma sessão no GLPI do lado informado e devolve o session_token.

    O token do usuário vem do settings ({SIDE}_GLPI_USER_TOKEN).
    """
    
    _validate_side(side)
    
    user_token = settings.SOURCE_GLPI_USER_TOKEN if side == "source" else settings.TARGET_GLPI_USER_TOKEN
    if not user_token:
        raise RuntimeError("User token nao informado. Preencha .env")
    
    data, _ = send_request(
        side, 
        "GET",
        "initSession",
        extra_header={"Authorization" : f"user_token {user_token}"}
    )
    
    token = data.get("session_token") if isinstance(data, dict) else None
    if not token:
        raise RuntimeError("Nao foi possivel iniciar sessao")
    
    return token

def kill_session(
    side: str,
    session_token: str | None
) -> None:
    
    """Encerra a sessão no GLPI do lado informado. Uma falha ao encerrar não interrompe o script."""
    
    _validate_side(side)
    
    if not session_token:
        return 
    
    try:
        send_request(
            side,
            "GET",
            "killSession",
            session_token=session_token
        )
        
    except Exception:
        pass
