import pytest
from app.serializer.mail_receiver_sanatize_payload import sanatize_payload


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
# TESTES: sanatize_payload() para Rule (Mail Receiver)
# =============================================================================

def test_sanatize_rule_mantem_campos_permitidos():
    item = {
        "id": "51",
        "name": "Coletor emails suporte",
        "match": "1",
        "is_active": "1",
        "is_recursive": "1",
        "comment": "Auto atribui categoria",
        "condition": "0",
        "entities_id": "0",
        "ranking": "100",
        "date_mod": "2024-01-01",
        "date_creation": "2024-01-01",
        "links": [],
    }
    # Mail receiver usa as mesmas constantes de RULE_EXCLUDED_FIELDS
    from app.shared.migrates_use import RULE_EXCLUDED_FIELDS
    result = sanatize_payload(item, RULE_FIELDS, RULE_EXCLUDED_FIELDS, {})
    
    expected = {
        "name": "Coletor emails suporte",
        "match": "1",
        "is_active": "1",
        "is_recursive": "1",
        "comment": "Auto atribui categoria",
        "condition": "0",
        "entities_id": "0",
        "ranking": "100",
    }
    assert result == expected


def test_sanatize_rule_exclui_campos_excluidos():
    """id, links, date_mod, date_creation, sub_type estão em EXCLUDED_FIELDS."""
    item = {
        "id": "51",
        "name": "Test",
        "sub_type": "RuleMailCollector",
        "links": [],
        "date_mod": "2024-01-01",
        "date_creation": "2024-01-01",
    }
    from app.shared.migrates_use import RULE_EXCLUDED_FIELDS
    result = sanatize_payload(item, RULE_FIELDS + list(RULE_EXCLUDED_FIELDS), RULE_EXCLUDED_FIELDS, {})
    
    assert result == {"name": "Test"}
    assert "id" not in result
    assert "sub_type" not in result
    assert "links" not in result
    assert "date_mod" not in result
    assert "date_creation" not in result


def test_sanatize_rule_traduze_ids_com_field_maps():
    item = {"name": "Test", "categories_id": "20", "groups_id": "50"}
    field_maps = {"categories_id": {"20": "2000"}, "groups_id": {"50": "5000"}}
    result = sanatize_payload(item, RULE_FIELDS + ["categories_id", "groups_id"], set(), field_maps)
    
    assert result["categories_id"] == "2000"
    assert result["groups_id"] == "5000"


def test_sanatize_rule_mantem_valor_sem_mapa():
    item = {"name": "Test", "entities_id": "999"}
    field_maps = {"categories_id": {"20": "2000"}}
    result = sanatize_payload(item, RULE_FIELDS + ["entities_id"], set(), field_maps)
    
    assert result["entities_id"] == "999"


def test_sanatize_rule_traduz_id_inteiro_com_chave_textual():
    item = {"name": "Test", "entities_id": 2}
    field_maps = {"entities_id": {"2": "200"}}

    result = sanatize_payload(item, RULE_FIELDS, set(), field_maps)

    assert result["entities_id"] == "200"


def test_sanatize_rule_mantem_valor_quando_id_nao_esta_no_mapa():
    item = {"name": "Test", "entities_id": "999"}
    field_maps = {"entities_id": {"2": "200"}}

    result = sanatize_payload(item, RULE_FIELDS, set(), field_maps)

    assert result["entities_id"] == "999"


@pytest.mark.parametrize("traduzido", [0, False, None])
def test_sanatize_rule_preserva_resultado_escalar_da_traducao(traduzido):
    item = {"name": "Test", "entities_id": "2"}
    field_maps = {"entities_id": {"2": traduzido}}

    result = sanatize_payload(item, RULE_FIELDS, set(), field_maps)

    assert result["entities_id"] is traduzido


@pytest.mark.parametrize("traduzido", [["200"], {"id": "200"}])
def test_sanatize_rule_descarta_traducao_nao_escalar(traduzido):
    item = {"name": "Test", "entities_id": "2"}
    field_maps = {"entities_id": {"2": traduzido}}

    result = sanatize_payload(item, RULE_FIELDS, set(), field_maps)

    assert "entities_id" not in result


def test_sanatize_rule_nao_traduz_none_com_entrada_none_no_mapa():
    item = {"name": "Test", "entities_id": None}
    field_maps = {"entities_id": {"None": "200"}}

    result = sanatize_payload(item, RULE_FIELDS, set(), field_maps)

    assert result["entities_id"] is None


def test_sanatize_rule_remove_valores_nao_escalares():
    item = {"name": "Test", "tags": ["a", "b"], "meta": {"x": 1}}
    result = sanatize_payload(item, RULE_FIELDS + ["tags", "meta"], set(), {})
    
    assert result == {"name": "Test"}
    assert "tags" not in result
    assert "meta" not in result


def test_sanatize_rule_string_vazia_e_none_mantidos():
    item = {"name": "", "comment": None}
    result = sanatize_payload(item, RULE_FIELDS, set(), {})
    
    assert result == {"name": "", "comment": None}


# =============================================================================
# TESTES: sanatize_payload() para Filhos (RuleCriteria / RuleAction)
# =============================================================================

def test_sanatize_child_mantem_campos_permitidos():
    item = {
        "id": "200",
        "criteria": "from",
        "condition": "0",
        "pattern": "@suporte.empresa.com",
        "field": "from",
        "links": [],
        "date_mod": "2024-01-01",
        "date_creation": "2024-01-01",
        "rules_id": "51",
    }
    from app.shared.migrates_use import CHILD_EXCLUDED_FIELDS
    result = sanatize_payload(item, CHILD_FIELDS, CHILD_EXCLUDED_FIELDS, {})
    
    assert result == {
        "criteria": "from",
        "condition": "0",
        "pattern": "@suporte.empresa.com",
        "field": "from",
    }


def test_sanatize_child_exclui_campos_excluidos():
    """id, links, date_mod, date_creation, rules_id em CHILD_EXCLUDED_FIELDS."""
    item = {
        "id": "200",
        "criteria": "from",
        "rules_id": "51",
        "links": [],
        "date_mod": "2024-01-01",
        "date_creation": "2024-01-01",
    }
    from app.shared.migrates_use import CHILD_EXCLUDED_FIELDS
    result = sanatize_payload(item, CHILD_FIELDS + list(CHILD_EXCLUDED_FIELDS), CHILD_EXCLUDED_FIELDS, {})
    
    assert result == {"criteria": "from"}
    assert "id" not in result
    assert "rules_id" not in result
    assert "links" not in result
    assert "date_mod" not in result
    assert "date_creation" not in result


def test_sanatize_child_traduze_value_com_field_maps():
    """O serializer busca tradução pelo campo 'value'."""
    item = {"action_type": "assign_category", "field": "categories_id", "value": "20"}
    field_maps = {"value": {"20": "2000"}}
    result = sanatize_payload(item, CHILD_FIELDS, set(), field_maps)
    
    assert result["value"] == "2000"


def test_sanatize_child_action_type_mantido():
    item = {"action_type": "assign_priority", "field": "priority", "value": "5"}
    result = sanatize_payload(item, CHILD_FIELDS, set(), {})
    
    assert result["action_type"] == "assign_priority"


def test_sanatize_child_remove_nao_escalares():
    item = {"criteria": "from", "tags": ["a", "b"]}
    result = sanatize_payload(item, CHILD_FIELDS + ["tags"], set(), {})
    
    assert result == {"criteria": "from"}
    assert "tags" not in result


def test_sanatize_child_lista_campos_vazia():
    item = {"criteria": "from"}
    result = sanatize_payload(item, [], set(), {})
    
    assert result == {}
    