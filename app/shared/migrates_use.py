"""Regras puras da migração de entidades (Entity).

Funções puras: não acessam rede, arquivos nem variáveis de ambiente.
"""

from typing import Any
from app.shared.normalize import as_int


# MIGRATES

def labels(
    item: dict[str, Any]
) -> str:
    """Rótulo legível da entidade: nome completo, nome ou id."""
    
    label = item.get("completename") or item.get("name") or f"id={item.get("id")}"
    
    return label

# ----- ENTITIES -----

ROOT_ENTITY_ID = 0

ENTITY_DEFAULT_ITEMTYPE = "Entity"

ENTITY_DEFAULT_FIELDS = [
    "name",
    "comment",
    "is_recursive",
]

def compute_changes_entities(
    source_payload: dict[str, Any],
    target_item: dict[str, Any],
) -> dict[str, Any]:
    """Campos do payload da origem que estão diferentes no destino (exceto o pai)."""

    changes: dict[str, Any] = {}
    
    for key, value in source_payload.items():
        
        if key == "entities_id":
            continue

        if target_item.get(key) != value:
            changes[key] = value
            
    return changes

def detect_target_root_id(
    target_items: list[dict[str, Any]],
    configured_root_id: int | None,
) -> int | None:

    """Id da entidade do destino que recebe a raiz da origem.

    Usa o valor configurado quando informado. Sem ele, usa a raiz do destino
    (id 0), se ela estiver na lista. Devolve None quando não dá para decidir.
    """
    
    if configured_root_id is not None:
        return configured_root_id
    
    has_root = any(as_int(item.get("id")) == ROOT_ENTITY_ID for item in target_items)
    
    root_id = ROOT_ENTITY_ID if has_root else None

    return root_id

def sort_entities(
    items: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Ordena por nível (pais antes dos filhos) e depois pelo rótulo."""

    def sort_key(
        item: dict[str, Any]
    ) -> tuple[int, str]:
    
        level = as_int(item.get("level"))
    
        return (level if level is not None else 999999, labels(item).lower())

    ordered = sorted(items, key=sort_key)
    return ordered

# ----- MAIL RECEIVER RULES -----

RULE_ITEMTYPE = "Rule"

MAIL_RULE_SUBTYPE = "RuleMailCollector"

CRITERIA_ITEMTYPE = "RuleCriteria"

ACTION_ITEMTYPE = "RuleAction"

RULE_EXCLUDED_FIELDS = {
    "id",
    "links",
    "date_mod",
    "date_creation",
    "sub_type",
}

CHILD_EXCLUDED_FIELDS = {
    "id",
    "links",
    "date_mod",
    "date_creation",
    "rules_id",
}

DEFAULT_RULE_FIELDS = [
    "name",
    "match",
    "is_active",
    "is_recursive",
    "comment",
    "condition",
    "entities_id",
    "ranking",
]

DEFAULT_CHILD_FIELDS = [
    "criteria",
    "condition",
    "pattern",
    "field",
    "action_type",
    "value",
]

def is_mail_receiver_rule(
    rule: dict[str, Any], 
    subtype: str
) -> bool:
    
    value = str(rule.get("sub_type") or "").strip().lower()
    
    return value == subtype.strip().lower()

# ----- SERVICE LEVELS -----

SLA_DEFAULT_ITEMTYPE = "SLA"

SLA_DEFAULT_FIELDS = [
    "name",
    "entities_id",
    "is_recursive",
    "comment",
    "number_time",
    "definition_time",
    "end_of_working_day",
    "calendars_id",
    "type",
]

DEFAULT_MATCH_FIELDS = ["name", "entities_id"]

ALL_FIELDS = "all"

SELF_REFERENCE_FIELDS = {
    "Project": ["projects_id", "projecttemplates_id"],
}

PENDENTE = -1

LINK_TYPES = {0, 1, 2, 3}

SMALLINT = 32767

def build_key(
    item: dict[str, Any],
    match_fields: list[str],
) -> tuple[Any, ...]:
    
    field = tuple(item.get(field) for field in match_fields)
    
    return field

def compute_change_service_level(
    source_payload: dict[str, Any],
    target_item: dict[str, Any],
    match_fields: list[str],
) -> dict[str, Any]:
    
    changes: dict[str, Any] = {}
    
    for key, value in source_payload.items():
        
        if key in match_fields:
            continue
        
        if target_item.get(key) != value:
            changes[key] = value
            
    return changes

# ----- TICKET BUSINESS -----

TICKET_RULE_SUBTYPE = "RuleTicket"

def is_ticket_business_rule(
    rule: dict[str, Any], 
    subtype: str
) -> bool:
    value = str(rule.get("sub_type") or "").strip().lower()
    return value == subtype.strip().lower()

# ----- TICKET -----

DEFAULT_LIMIT = 50

TICKET_READALL = 1024 

MAP_ALIASES = {
    "users_id_recipient": "users_id",
    "slas_id_ttr": "slas_id",
    "slas_id_tto": "slas_id",
    "olas_id_ttr": "olas_id",
    "olas_id_tto": "olas_id",
    "slalevels_id_ttr": "slalevels_id",
    "olalevels_id_ttr": "olalevels_id",
}

EXCLUDED_FIELDS = {
    "id", 
    "links", 
    "date_mod", 
    "users_id_lastupdater"
}

# Ticket_User.type e Group_Ticket.type -> chave de _actors (CommonITILActor).
ACTOR_TYPES = {
    1: "requester", 
    2: "assign", 
    3: "observer"
}

# Na criacao: sem e-mail, sem regra de negocio e sem trocar quem abriu o ticket.
CREATE_FLAGS = {
    "_disablenotif": True, 
    "_skip_rules": True, 
    "_skip_auto_assign": True
}

UPDATE_FLAGS = {
    "_disablenotif": True, 
    "_skip_rules": True
}
