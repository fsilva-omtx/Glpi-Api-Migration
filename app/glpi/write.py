from typing import Any
from app.glpi.client import send_request

SIDE = "target"

def add_item(
    session_token: str,
    itemtype: str, 
    payload: dict[str, Any]
) -> dict[str, Any]:
        """Cria um item no GLPI de destino e devolve a resposta (com o id criado)."""
        
        data, _ = send_request(
            SIDE,
            "POST", 
            f"{itemtype}/",
            session_token=session_token, 
            payload={"input": payload}
        )
        
        if not isinstance(data, dict):
            raise RuntimeError(f"Resposta inesperada ao criar {itemtype}.")
        
        return data   
    
def add_subitem(
    session_token: str,
    itemtype: str, 
    item_id: int, 
    subitemtype: str, 
    payload: dict[str, Any]
) -> dict[str, Any]:
        """Cria um subitem (ex.: Rule/10/RuleCriteria) no GLPI de destino."""

        data, _ = send_request(
            SIDE,
            "POST",
            f"{itemtype}/{item_id}/{subitemtype}",
            session_token=session_token,
            payload={"input": payload},
        )
        
        if not isinstance(data, dict):
            raise RuntimeError(
                f"Resposta inesperada ao criar {subitemtype} em {itemtype}/{item_id}."
            )
        
        return data
    
def update_item(
    session_token: str,
    itemtype: str, 
    item_id: int, 
    payload: dict[str, Any]
) -> Any:
        """Atualiza um item no GLPI de destino e devolve a resposta."""
        
        data, _  = send_request(
            SIDE,
            "PUT", 
            f"{itemtype}/{item_id}",
            session_token=session_token, 
            payload={"input": payload}
        )
        
        return data
