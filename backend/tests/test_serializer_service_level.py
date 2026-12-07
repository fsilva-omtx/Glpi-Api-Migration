import pytest
from app.serializer.service_level_sanatize_payload import sanatize_payload


# Campos padrão para SLA (conforme migrates_use.py)
SLA_FIELDS = [
    "name", "entities_id", "is_recursive", "comment",
    "number_time", "definition_time", "end_of_working_day",
    "calendars_id", "type",
]

# skip_fields para SLA (conforme migrate_service_levels.py)
SLA_SKIP_FIELDS = []


# =============================================================================
# TESTES: sanatize_payload() para SLA
# =============================================================================

def test_sanatize_sla_mantem_campos_permitidos():
    item = {
        "id": "1",
        "name": "SLA Padrão",
        "entities_id": "0",
        "is_recursive": "1",
        "comment": "SLA padrão 8h",
        "number_time": "4",
        "definition_time": "3600",
        "end_of_working_day": "18:00",
        "calendars_id": "1",
        "type": "1",
        "date_mod": "2024-01-01",
        "links": [],
    }
    # signature: sanatize_payload(item, fields, field_maps, skip_fields)
    result = sanatize_payload(item, SLA_FIELDS, {}, SLA_SKIP_FIELDS)
    
    expected = {
        "name": "SLA Padrão",
        "entities_id": "0",
        "is_recursive": "1",
        "comment": "SLA padrão 8h",
        "number_time": "4",
        "definition_time": "3600",
        "end_of_working_day": "18:00",
        "calendars_id": "1",
        "type": "1",
    }
    assert result == expected


def test_sanatize_sla_exclui_campos_excluidos():
    """id, links, date_mod, completename, level, items_id, itemtype estão em EXCLUDED_FIELDS interno.
    NOTA: date_creation NÃO está em EXCLUDED_FIELDS, então é incluído se estiver na lista de campos.
    """
    item = {
        "id": "1",
        "name": "Test",
        "links": [],
        "date_mod": "2024-01-01",
        "date_creation": "2024-01-01",
        "completename": "Root > Test",
        "level": "1",
        "items_id": "5",
        "itemtype": "SLA",
    }
    result = sanatize_payload(item, SLA_FIELDS + ["id", "links", "date_mod", "date_creation", "completename", "level", "items_id", "itemtype"], {}, [])
    
    # date_creation NÃO está em EXCLUDED_FIELDS, então entra no resultado
    assert result == {"name": "Test", "date_creation": "2024-01-01"}
    assert "id" not in result
    assert "links" not in result
    assert "date_mod" not in result
    assert "completename" not in result
    assert "level" not in result
    assert "items_id" not in result
    assert "itemtype" not in result


def test_sanatize_sla_traduze_ids_com_field_maps():
    item = {"name": "Test", "entities_id": "2", "calendars_id": "1"}
    field_maps = {"entities_id": {"2": "200"}, "calendars_id": {"1": "10"}}
    result = sanatize_payload(item, SLA_FIELDS + ["calendars_id"], field_maps, [])
    
    assert result["entities_id"] == "200"
    assert result["calendars_id"] == "10"


def test_sanatize_sla_mantem_valor_sem_mapa():
    item = {"name": "Test", "type": "2"}
    field_maps = {"entities_id": {"2": "200"}}
    result = sanatize_payload(item, SLA_FIELDS + ["type"], field_maps, [])
    
    assert result["type"] == "2"


def test_sanatize_sla_traduz_id_inteiro_com_chave_textual():
    item = {"name": "Test", "entities_id": 2}
    field_maps = {"entities_id": {"2": "200"}}

    result = sanatize_payload(item, SLA_FIELDS, field_maps, [])

    assert result["entities_id"] == "200"


def test_sanatize_sla_mantem_valor_quando_id_nao_esta_no_mapa():
    item = {"name": "Test", "entities_id": "999"}
    field_maps = {"entities_id": {"2": "200"}}

    result = sanatize_payload(item, SLA_FIELDS, field_maps, [])

    assert result["entities_id"] == "999"


@pytest.mark.parametrize("traduzido", [0, False, None])
def test_sanatize_sla_preserva_resultado_escalar_da_traducao(traduzido):
    item = {"name": "Test", "entities_id": "2"}
    field_maps = {"entities_id": {"2": traduzido}}

    result = sanatize_payload(item, SLA_FIELDS, field_maps, [])

    assert result["entities_id"] is traduzido


@pytest.mark.parametrize("traduzido", [["200"], {"id": "200"}])
def test_sanatize_sla_descarta_traducao_nao_escalar(traduzido):
    item = {"name": "Test", "entities_id": "2"}
    field_maps = {"entities_id": {"2": traduzido}}

    result = sanatize_payload(item, SLA_FIELDS, field_maps, [])

    assert "entities_id" not in result


def test_sanatize_sla_nao_traduz_none_com_entrada_none_no_mapa():
    item = {"name": "Test", "entities_id": None}
    field_maps = {"entities_id": {"None": "200"}}

    result = sanatize_payload(item, SLA_FIELDS, field_maps, [])

    assert result["entities_id"] is None


def test_sanatize_sla_remove_valores_nao_escalares():
    item = {"name": "Test", "tags": ["a", "b"], "meta": {"x": 1}}
    result = sanatize_payload(item, SLA_FIELDS + ["tags", "meta"], {}, [])
    
    assert result == {"name": "Test"}
    assert "tags" not in result
    assert "meta" not in result


def test_sanatize_sla_string_vazia_e_none_mantidos():
    item = {"name": "", "comment": None}
    result = sanatize_payload(item, SLA_FIELDS, {}, [])
    
    assert result == {"name": "", "comment": None}


def test_sanatize_sla_campos_extras_ignorados():
    """Campos não em SLA_FIELDS são removidos."""
    item = {"name": "Test", "custom_field": "valor"}
    result = sanatize_payload(item, SLA_FIELDS, {}, [])
    
    assert result == {"name": "Test"}


def test_sanatize_sla_lista_campos_vazia():
    item = {"name": "Test"}
    result = sanatize_payload(item, [], {}, [])
    
    assert result == {}


# =============================================================================
# TESTES: sanatize_payload() para Project (usa campos genéricos)
# =============================================================================

def test_sanatize_project_mantem_campos_permitidos():
    item = {
        "id": "10",
        "name": "Projeto Migração",
        "entities_id": "0",
        "is_recursive": "1",
        "comment": "Migração 10->11",
        "is_active": "1",
        "date_start": "2024-01-01",
        "date_end": "2024-12-31",
    }
    project_fields = [
        "name", "entities_id", "is_recursive", "comment",
        "is_active", "date_start", "date_end",
    ]
    project_skip = []
    
    result = sanatize_payload(item, project_fields, {}, project_skip)
    
    expected = {
        "name": "Projeto Migração",
        "entities_id": "0",
        "is_recursive": "1",
        "comment": "Migração 10->11",
        "is_active": "1",
        "date_start": "2024-01-01",
        "date_end": "2024-12-31",
    }
    assert result == expected


def test_sanatize_project_traduze_self_reference():
    """projects_id e projecttemplates_id são traduzidos via field_maps."""
    item = {
        "name": "Subprojeto",
        "entities_id": "0",
        "projects_id": "10",
        "projecttemplates_id": "5",
    }
    field_maps = {
        "projects_id": {"10": "1000"},
        "projecttemplates_id": {"5": "500"},
    }
    project_fields = [
        "name", "entities_id", "projects_id", "projecttemplates_id",
        "is_recursive", "comment",
    ]
    
    result = sanatize_payload(item, project_fields, field_maps, [])
    
    assert result["projects_id"] == "1000"
    assert result["projecttemplates_id"] == "500"


def test_sanatize_project_remove_nao_escalares():
    item = {"name": "Test", "entities_id": "0", "tags": ["a", "b"]}
    project_fields = ["name", "entities_id", "is_recursive", "comment", "tags"]
    result = sanatize_payload(item, project_fields, {}, [])
    
    assert result == {"name": "Test", "entities_id": "0"}
    assert "tags" not in result
    
def test_sanatize_sla_fields_none_seleciona_todos_validos():
    """fields=None seleciona todos os campos escalares do item (exceto EXCLUDED_FIELDS e skip_fields)."""
    item = {
        "id": "1",
        "name": "SLA Teste",
        "entities_id": "0",
        "is_recursive": "1",
        "comment": "Comentário",
        "number_time": "4",
        "definition_time": "3600",
        "end_of_working_day": "18:00",
        "calendars_id": "1",
        "type": "1",
        "date_mod": "2024-01-01",
        "links": [],
        "completename": "Root > SLA Teste",
        "level": "1",
        "items_id": "5",
        "itemtype": "SLA",
        "custom_field": "valor",
    }
    # fields=None -> usa item.keys()
    result = sanatize_payload(item, None, {}, SLA_SKIP_FIELDS)
    
    # Deve incluir todos os campos escalares exceto os em EXCLUDED_FIELDS
    assert "id" not in result
    assert "links" not in result
    assert "date_mod" not in result
    assert "completename" not in result
    assert "level" not in result
    assert "items_id" not in result
    assert "itemtype" not in result
    # Campos válidos do SLA devem estar presentes
    assert result["name"] == "SLA Teste"
    assert result["entities_id"] == "0"
    assert result["is_recursive"] == "1"
    assert result["comment"] == "Comentário"
    assert result["number_time"] == "4"
    assert result["definition_time"] == "3600"
    assert result["end_of_working_day"] == "18:00"
    assert result["calendars_id"] == "1"
    assert result["type"] == "1"
    # Campo extra não conhecido também entra (é escalar)
    assert result["custom_field"] == "valor"


def test_sanatize_fields_none_respeita_skip_fields():
    item = {
        "name": "Subprojeto",
        "entities_id": "0",
        "is_recursive": "1",
        "comment": "Filho",
        "projects_id": "10",
        "projecttemplates_id": "5",
    }

    result = sanatize_payload(
        item, None, {}, ["projects_id", "projecttemplates_id"]
    )

    assert result == {
        "name": "Subprojeto",
        "entities_id": "0",
        "is_recursive": "1",
        "comment": "Filho",
    }


def test_sanatize_project_skip_fields_remove_referencias():
    """skip_fields remove projects_id e projecttemplates_id do payload inicial."""
    item = {
        "name": "Subprojeto",
        "entities_id": "0",
        "is_recursive": "1",
        "comment": "Filho do projeto 10",
        "projects_id": "10",
        "projecttemplates_id": "5",
    }
    project_fields = [
        "name", "entities_id", "is_recursive", "comment",
        "projects_id", "projecttemplates_id",
    ]
    # skip_fields preenchido com as referências
    result = sanatize_payload(item, project_fields, {}, ["projects_id", "projecttemplates_id"])
    
    # Referências devem ser removidas pelo skip_fields
    assert "projects_id" not in result
    assert "projecttemplates_id" not in result
    # Demais campos permanecem
    assert result == {
        "name": "Subprojeto",
        "entities_id": "0",
        "is_recursive": "1",
        "comment": "Filho do projeto 10",
    }
    