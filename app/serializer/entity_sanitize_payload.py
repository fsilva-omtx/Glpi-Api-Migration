from typing import Any

from app.shared.validation import is_calar

EXCLUDED_FIELDS = {
    "id",
    "links",
    "date_mod",
    "date_creation",
    "completename",
    "level",
    "sons_cache",
    "ancestors_cache",
}

def sanatize_payload(
    item: dict[str, Any],
    fields: list[str],
    parent_id: int | None
) -> dict[str, Any]:

    payload: dict[str, Any] = {}
    
    for field in fields:
        
        if field in EXCLUDED_FIELDS or field not in item:
            continue
        
        value = item[field]
        
        if is_calar(value):
            payload[field] = value

    if parent_id is not None:
        payload["entities_id"] = parent_id

    return payload
