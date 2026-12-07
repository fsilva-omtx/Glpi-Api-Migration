import pytest
from app.serializer.ticket_business_sanatize_payload import sanitize_payload
from app.shared.migrates_use import RULE_EXCLUDED_FIELDS, CHILD_EXCLUDED_FIELDS


# Campos padrão para Rule (conforme migrates_use.py)
RULE_FIELDS = [
    "name", "match", "is_active", "is_recursive", "comment",
    "condition", "entities_id", "ranking",
]

# Campos padrão para filhos (RuleCriteria / RuleAction)
CHILD_FIELDS = [
    "criteria", "condition", "pattern", "field",
    "action_type", "value",
]


# =============================================================================
# TESTES: sanitize_payload() para Rule (Ticket Business)
# =============================================================================

def test_sanitize_rule_mantem_campos_permitidos():
    item = {
        "id": "50",
        "name": "Atribuir TI por categoria",
        "match": "1",
        "is_active": "1",
        "is_recursive": "1",
        "comment": "Auto atribui",
        "condition": "0",
        "entities_id": "0",
        "ranking": "50",
        "date_mod": "2024-01-01",
        "date_creation": "2024-01-01",
        "links": [],
    }
    result = sanitize_payload(item, RULE_FIELDS, RULE_EXCLUDED_FIELDS, {})
    
    expected = {
        "name": "Atribuir TI por categoria",
        "match": "1",
        "is_active": "1",
        "is_recursive": "1",
        "comment": "Auto atribui",
        "condition": "0",
        "entities_id": "0",
        "ranking": "50",
    }
    assert result == expected


def test_sanitize_rule_exclui_campos_excluidos():
    """id, links, date_mod, date_creation, sub_type estão em RULE_EXCLUDED_FIELDS."""
    item = {
        "id": "50",
        "name": "Test",
        "sub_type": "RuleTicket",
        "links": [],
        "date_mod": "2024-01-01",
        "date_creation": "2024-01-01",
    }
    # Solicita TODOS os campos excluídos na lista para testar bloqueio completo
    result = sanitize_payload(
        item, 
        RULE_FIELDS + list(RULE_EXCLUDED_FIELDS), 
        RULE_EXCLUDED_FIELDS, 
        {}
    )
    
    assert result == {"name": "Test"}
    assert "id" not in result
    assert "sub_type" not in result
    assert "links" not in result
    assert "date_mod" not in result
    assert "date_creation" not in result


def test_sanitize_rule_traduze_ids_com_field_maps():
    item = {"name": "Test", "categories_id": "100", "groups_id": "5"}
    field_maps = {"categories_id": {"100": "1000"}, "groups_id": {"5": "500"}}
    result = sanitize_payload(item, RULE_FIELDS + ["categories_id", "groups_id"], set(), field_maps)
    
    assert result["categories_id"] == "1000"
    assert result["groups_id"] == "500"


def test_sanitize_rule_mantem_valor_sem_mapa():
    item = {"name": "Test", "entities_id": "999"}
    field_maps = {"categories_id": {"100": "1000"}}
    result = sanitize_payload(item, RULE_FIELDS + ["entities_id"], set(), field_maps)
    
    assert result["entities_id"] == "999"


def test_sanitize_rule_traduz_id_inteiro_com_chave_textual():
    item = {"name": "Test", "entities_id": 2}
    field_maps = {"entities_id": {"2": "200"}}

    result = sanitize_payload(item, RULE_FIELDS, set(), field_maps)

    assert result["entities_id"] == "200"


def test_sanitize_rule_mantem_valor_quando_id_nao_esta_no_mapa():
    item = {"name": "Test", "entities_id": "999"}
    field_maps = {"entities_id": {"2": "200"}}

    result = sanitize_payload(item, RULE_FIELDS, set(), field_maps)

    assert result["entities_id"] == "999"


@pytest.mark.parametrize("traduzido", [0, False, None])
def test_sanitize_rule_preserva_resultado_escalar_da_traducao(traduzido):
    item = {"name": "Test", "entities_id": "2"}
    field_maps = {"entities_id": {"2": traduzido}}

    result = sanitize_payload(item, RULE_FIELDS, set(), field_maps)

    assert result["entities_id"] is traduzido


@pytest.mark.parametrize("traduzido", [["200"], {"id": "200"}])
def test_sanitize_rule_descarta_traducao_nao_escalar(traduzido):
    item = {"name": "Test", "entities_id": "2"}
    field_maps = {"entities_id": {"2": traduzido}}

    result = sanitize_payload(item, RULE_FIELDS, set(), field_maps)

    assert "entities_id" not in result


def test_sanitize_rule_nao_traduz_none_com_entrada_none_no_mapa():
    item = {"name": "Test", "entities_id": None}
    field_maps = {"entities_id": {"None": "200"}}

    result = sanitize_payload(item, RULE_FIELDS, set(), field_maps)

    assert result["entities_id"] is None


def test_sanitize_rule_remove_valores_nao_escalares():
    item = {"name": "Test", "tags": ["a", "b"], "meta": {"x": 1}}
    result = sanitize_payload(item, RULE_FIELDS + ["tags", "meta"], set(), {})
    
    assert result == {"name": "Test"}
    assert "tags" not in result
    assert "meta" not in result


def test_sanitize_rule_string_vazia_e_none_mantidos():
    item = {"name": "", "comment": None}
    result = sanitize_payload(item, RULE_FIELDS, set(), {})
    
    assert result == {"name": "", "comment": None}


# =============================================================================
# TESTES: sanitize_payload() para Filhos (RuleCriteria / RuleAction)
# =============================================================================

def test_sanitize_child_mantem_campos_permitidos():
    item = {
        "id": "100",
        "criteria": "categories_id",
        "condition": "0",
        "pattern": "100",
        "field": "categories_id",
        "links": [],
        "date_mod": "2024-01-01",
        "date_creation": "2024-01-01",
        "rules_id": "50",
    }
    result = sanitize_payload(item, CHILD_FIELDS, CHILD_EXCLUDED_FIELDS, {})
    
    assert result == {
        "criteria": "categories_id",
        "condition": "0",
        "pattern": "100",
        "field": "categories_id",
    }


def test_sanitize_child_exclui_campos_excluidos():
    """id, links, date_mod, date_creation, rules_id em CHILD_EXCLUDED_FIELDS."""
    item = {
        "id": "100",
        "criteria": "categories_id",
        "rules_id": "50",
        "links": [],
        "date_mod": "2024-01-01",
        "date_creation": "2024-01-01",
    }
    # Solicita TODOS os campos excluídos na lista para testar bloqueio completo
    result = sanitize_payload(
        item, 
        CHILD_FIELDS + list(CHILD_EXCLUDED_FIELDS), 
        CHILD_EXCLUDED_FIELDS, 
        {}
    )
    
    assert result == {"criteria": "categories_id"}
    assert "id" not in result
    assert "rules_id" not in result
    assert "links" not in result
    assert "date_mod" not in result
    assert "date_creation" not in result


def test_sanitize_child_traduze_value_com_field_maps():
    """O serializer busca tradução pelo campo 'value', não por 'groups_id'."""
    item = {"action_type": "assign_group", "field": "groups_id", "value": "5"}
    field_maps = {"value": {"5": "500"}}
    result = sanitize_payload(item, CHILD_FIELDS, set(), field_maps)
    
    assert result["value"] == "500"


def test_sanitize_child_action_type_mantido():
    item = {"action_type": "assign_group", "field": "groups_id", "value": "5"}
    result = sanitize_payload(item, CHILD_FIELDS, set(), {})
    
    assert result["action_type"] == "assign_group"


def test_sanitize_child_remove_nao_escalares():
    item = {"criteria": "categories_id", "tags": ["a", "b"]}
    result = sanitize_payload(item, CHILD_FIELDS + ["tags"], set(), {})
    
    assert result == {"criteria": "categories_id"}
    assert "tags" not in result


def test_sanitize_child_lista_campos_vazia():
    item = {"criteria": "categories_id"}
    result = sanitize_payload(item, [], set(), {})
    
    assert result == {}