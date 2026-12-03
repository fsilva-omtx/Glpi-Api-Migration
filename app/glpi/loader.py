from typing import Any

from app.shared.perse import parse_total
from app.glpi.client import send_request

def list_items(
    side: str,
    session_token: str,
    itemtype: str, 
    range_size: int = 100, 
    is_deleted: bool = False,
) -> list[dict[str, Any]]:
        """Lista todos os itens de um itemtype, paginando pela API."""
    
        items: list[dict[str, Any]] = []
        offset = 0

        while True:
            
            query = {
                "range": f"{offset}-{offset + range_size - 1}",
                "expand_dropdowns": "false",
                "get_hateoas": "false",
                "is_deleted": "1" if is_deleted else "0",
            }
            
            data, headers = send_request(
                side,
                "GET", 
                f"{itemtype}/",
                session_token=session_token,
                query=query,
            )
            
            if not isinstance(data, list):
                raise RuntimeError(f"Resposta inesperada ao listar {itemtype}.")

            items.extend(data)
            total = parse_total(headers.get("Content-Range", ""))

            if len(data) < range_size:
                break
            
            if total is not None and len(items) >= total:
                break
            
            offset += range_size

        return items
    
def get_item(
    side: str,
    session_token: str,
    itemtype: str, 
    item_id: int
) -> dict[str, Any]:
        """Lê um item pelo id."""

        data, _ = send_request(
            side,
            "GET",
            f"{itemtype}/{item_id}",
            session_token=session_token,
            query={
                "expand_dropdowns": "false",
                "get_hateoas": "false",
            },
        )
        
        if not isinstance(data, dict):
            raise RuntimeError(f"Resposta inesperada ao ler {itemtype}/{item_id}.")
        
        return data
    
def try_get_item(
    side: str,
    session_token: str,
    itemtype: str, 
    item_id: int,
) -> tuple[int, dict[str, Any] | None]:
        """Le um item por id; 403 (sem direito) e 404 (inexistente) voltam como status."""
        
        try:
            item = get_item(
                side,
                session_token,
                itemtype,
                item_id
            )
            
        except Exception as exc:
            raise RuntimeError(
                f"Erro ao recuperar item {exc}"
            ) from exc
    
        return 200, item
    
def list_subitems(
    side: str,
    session_token: str,
    itemtype: str, 
    item_id: int, 
    subitemtype: str
) -> list[dict[str, Any]]:
        """Lista os subitens de um item (ex.: Ticket/10/Ticket_User)."""
        
        data, _ = send_request(
            side,
            "GET",
            f"{itemtype}/{item_id}/{subitemtype}",
            session_token=session_token,
            query={
                "expand_dropdowns": "false",
                "get_hateoas": "false",
            },
        )
        
        if not isinstance(data, list):
            raise RuntimeError(
                f"Resposta inesperada ao listar {subitemtype} de {itemtype}/{item_id}."
            )
            
        return data     
