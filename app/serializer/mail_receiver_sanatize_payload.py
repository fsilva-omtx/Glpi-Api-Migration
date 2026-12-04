from typing import Any

from app.shared.validation import is_calar

def sanatize_payload(
    item: dict[str, Any],
    fields: list[str],
    excluded: set[str],
    field_maps: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    
    payload: dict[str, Any] = {}
    
    for field in fields:
        
        if field in excluded or field not in item:
            continue
        
        value = item[field]
        mapping = field_maps.get(field, {})
        
        if mapping and value is not None and str(value) in mapping:
            value = mapping[str(value)]
            
        if is_calar(value):
            payload[field] = value
            
    return payload  
