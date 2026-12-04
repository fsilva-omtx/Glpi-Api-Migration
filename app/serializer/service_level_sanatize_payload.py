from typing import Any

from app.shared.validation import is_calar

EXCLUDED_FIELDS = {
    "id",
    "links",
    "date_mod",
    "completename",
    "level",
    "items_id",
    "itemtype",
}

def sanatize_payload(
    item: dict[str, Any],
    fields: list[str] | None,
    field_maps: dict[str, dict[str, Any]],
    skip_fields: list[str],
) -> dict[str, Any]:
    
    payload: dict[str, Any] = {}
    
    for field in item.keys() if fields is None else fields:
        
        if field in EXCLUDED_FIELDS or field in skip_fields or field not in item:
            continue
        
        value = item[field]
        mapping = field_maps.get(field, {})
        
        if mapping and value is not None and str(value) in mapping:
            value = mapping[str(value)]
            
        if is_calar(value):
            payload[field] = value
        
    return payload
