import urllib.error
import urllib.request

from typing import Any
from app.shared.perse import parse_total
from app.glpi.client import send_request

def list_items(
    itemtype: str, 
    range_size: int = 100, 
    is_deleted: bool = False,
) -> list[dict[str, Any]]:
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
                "GET", 
                f"{itemtype}/", 
                query=query
            )
            if not isinstance(data, list):
                raise SystemExit(f"Resposta inesperada ao listar {itemtype}.")

            items.extend(data)
            content_range = headers.get("Content-Range", "")
            total = parse_total(content_range)

            if len(data) < range_size:
                break
            if total is not None and len(items) >= total:
                break
            offset += range_size

        return items
    
def get_item(self, itemtype: str, item_id: int) -> dict[str, Any]:
        data = urllib.request(
            "GET",
            f"{itemtype}/{item_id}",
            query={
                "expand_dropdowns": "false",
                "get_hateoas": "false",
            },
        )
        if not isinstance(data, dict):
            raise SystemExit(f"Resposta inesperada ao ler {itemtype}/{item_id} em {self.config.name}.")
        return data
    
def try_get_item(itemtype: str, item_id: int) -> tuple[int, dict[str, Any] | None]:
        """Le um item por id; 403 (sem direito) e 404 (inexistente) voltam como status."""
        try:
            return 200
        except SystemExit as exc:
            cause = exc.__cause__
            if isinstance(cause, urllib.error.HTTPError) and cause.code in (403, 404):
                return cause.code, None
            raise
    
def list_subitems(itemtype: str, item_id: int, subitemtype: str) -> list[dict[str, Any]]:
        data = send_request(
            "GET",
            f"{itemtype}/{item_id}/{subitemtype}",
            query={
                "expand_dropdowns": "false",
                "get_hateoas": "false",
            },
        )
        if not isinstance(data, list):
            raise SystemExit(
                f"Resposta inesperada ao listar {subitemtype} de {itemtype}/{item_id} em."
            )
        return data    

def add_item(itemtype: str, payload: dict[str, Any]) -> dict[str, Any]:
        data = urllib.request.Request("POST", f"{itemtype}/", payload={"input": payload})
        if not isinstance(data, dict):
            raise SystemExit(f"Resposta inesperada ao criar {itemtype}.")
        return data    
    
def add_subitem(itemtype: str, item_id: int, subitemtype: str, payload: dict[str, Any]) -> dict[str, Any]:
        data = urllib.request.Request(
            "POST",
            f"{itemtype}/{item_id}/{subitemtype}",
            payload={"input": payload},
        )
        if not isinstance(data, dict):
            raise SystemExit(
                f"Resposta inesperada ao criar {subitemtype} em {itemtype}/{item_id} em."
            )
        return data
    
def update_item(itemtype: str, item_id: int, payload: dict[str, Any]) -> Any:
        return urllib.request.Request("PUT", f"{itemtype}/{item_id}", payload={"input": payload})
