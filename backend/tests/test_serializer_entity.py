from app.serializer.entity_sanitize_payload import sanatize_payload

# Campos padrão de Entity (conforme migrates_use.py)
ENTITY_FIELDS = ["name", "comment", "is_recursive"]

# =============================================================================
# TESTES: sanatize_payload() para Entity
# =============================================================================

def test_sanatize_entity_mantem_campos_permitidos():
    item = {
        "id": "2",
        "name": "TI",
        "comment": "Tecnologia da Informação",
        "is_recursive": "1",
        "level": "1",
        "completename": "Root > TI",
        "links": [{"rel": "self", "href": "..."}],
    }
    result = sanatize_payload(item, ENTITY_FIELDS, parent_id=0)
    
    assert result == {
        "name": "TI",
        "comment": "Tecnologia da Informação",
        "is_recursive": "1",
        "entities_id": 0,  # parent_id injetado como entities_id
    }


def test_sanatize_entity_exclui_campos_nao_permitidos():
    """Campos não em ENTITY_FIELDS são removidos (id, level, completename)."""
    item = {"name": "Test", "level": "1", "links": [], "tags": ["a", "b"]}
    result = sanatize_payload(item, ENTITY_FIELDS, parent_id=0)
    
    assert "level" not in result
    assert "links" not in result
    assert "tags" not in result
    assert result == {"name": "Test", "entities_id": 0}


def test_sanatize_entity_inclui_parent_id():
    item = {"name": "Filho", "comment": ""}
    result = sanatize_payload(item, ENTITY_FIELDS, parent_id=200)
    
    assert result["entities_id"] == 200


def test_sanatize_entity_parent_id_substitui_entities_id_da_origem():
    item = {"name": "Filho", "entities_id": "2"}
    result = sanatize_payload(item, ENTITY_FIELDS + ["entities_id"], parent_id=200)

    assert result == {"name": "Filho", "entities_id": 200}


def test_sanatize_entity_parent_id_none_nao_adiciona_entities_id():
    """Sem entities_id no item, parent_id=None não adiciona o campo."""
    item = {"name": "Raiz"}
    result = sanatize_payload(item, ENTITY_FIELDS, parent_id=None)
    
    assert result == {"name": "Raiz"}


def test_sanatize_entity_parent_id_none_mantem_entities_id_da_origem():
    item = {"name": "Filho", "entities_id": "2"}
    result = sanatize_payload(item, ENTITY_FIELDS + ["entities_id"], parent_id=None)

    assert result == {"name": "Filho", "entities_id": "2"}


def test_sanatize_entity_valores_nao_escalares_sao_removidos():
    """Lista e dict são removidos quando campo está na lista permitida."""
    item = {"name": "Test", "tags": ["a", "b"], "meta": {"x": 1}, "is_recursive": "1"}
    # Inclui tags e meta na lista para testar que são rejeitados por não serem escalares
    result = sanatize_payload(item, ENTITY_FIELDS + ["tags", "meta"], parent_id=0)
    
    assert result == {"name": "Test", "is_recursive": "1", "entities_id": 0}
    assert "tags" not in result
    assert "meta" not in result


def test_sanatize_entity_string_vazia_mantida():
    item = {"name": "", "comment": ""}
    result = sanatize_payload(item, ENTITY_FIELDS, parent_id=0)
    
    assert result == {"name": "", "comment": "", "entities_id": 0}


def test_sanatize_entity_none_mantido():
    item = {"name": "Test", "comment": None}
    result = sanatize_payload(item, ENTITY_FIELDS, parent_id=0)
    
    assert result == {"name": "Test", "comment": None, "entities_id": 0}


def test_sanatize_entity_bool_mantido():
    item = {"name": "Test", "is_recursive": True}
    result = sanatize_payload(item, ENTITY_FIELDS, parent_id=0)
    
    assert result == {"name": "Test", "is_recursive": True, "entities_id": 0}


def test_sanatize_entity_int_float_mantidos():
    item = {"name": "Test", "custom_int": 42, "custom_float": 3.14}
    result = sanatize_payload(item, ENTITY_FIELDS + ["custom_int", "custom_float"], parent_id=0)
    
    assert result["custom_int"] == 42
    assert result["custom_float"] == 3.14
    assert result["entities_id"] == 0


def test_sanatize_entity_exclui_campos_excluidos():
    """Todos os EXCLUDED_FIELDS são bloqueados mesmo se solicitados em fields."""
    campos_com_excluidos = ENTITY_FIELDS + [
        "id", "links", "date_mod", "date_creation",
        "completename", "level", "sons_cache", "ancestors_cache",
    ]
    item = {
        "name": "Test",
        "id": "2",
        "links": [{"rel": "self"}],
        "date_mod": "2024-01-01",
        "date_creation": "2024-01-01",
        "completename": "Root > Test",
        "level": "1",
        "sons_cache": "cache",
        "ancestors_cache": "cache",
    }
    result = sanatize_payload(item, campos_com_excluidos, parent_id=0)
    
    assert "id" not in result
    assert "links" not in result
    assert "date_mod" not in result
    assert "date_creation" not in result
    assert "completename" not in result
    assert "level" not in result
    assert "sons_cache" not in result
    assert "ancestors_cache" not in result
    assert result == {"name": "Test", "entities_id": 0}


def test_sanatize_entity_lista_campos_vazia():
    item = {"name": "Test"}
    result = sanatize_payload(item, [], parent_id=0)
    
    assert result == {"entities_id": 0}