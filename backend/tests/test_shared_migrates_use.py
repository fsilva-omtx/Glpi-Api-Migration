import pytest

from app.shared.migrates_use import (
    labels,
    compute_changes_entities,
    detect_target_root_id,
    sort_entities,
    is_mail_receiver_rule,
    is_ticket_business_rule,
    build_key,
    compute_change_service_level,
)


# =============================================================================
# TESTES: labels()
# =============================================================================

def test_labels_prioriza_completename(entities_source):
    item = entities_source[1]  # TI com completename
    assert labels(item) == "Root entity > TI"


def test_labels_fallback_para_name():
    item = {"id": "5", "name": "Apenas Nome"}
    assert labels(item) == "Apenas Nome"


def test_labels_fallback_para_id():
    item = {"id": "99"}
    assert labels(item) == "id=99"


def test_labels_com_id_numerico():
    item = {"id": 42, "name": "Teste"}
    assert labels(item) == "Teste"


# =============================================================================
# TESTES: compute_changes_entities()
# =============================================================================

def test_compute_changes_entities_detecta_mudanca_em_name():
    source = {"name": "Novo Nome", "comment": "Comentário"}
    target = {"name": "Nome Antigo", "comment": "Comentário"}
    changes = compute_changes_entities(source, target)
    assert changes == {"name": "Novo Nome"}


def test_compute_changes_entities_ignora_entities_id_mesmo_se_diferente():
    source = {"name": "Teste", "entities_id": 999}
    target = {"name": "Teste", "entities_id": 0}
    changes = compute_changes_entities(source, target)
    assert changes == {}
    assert "entities_id" not in changes


def test_compute_changes_entities_retorna_vazio_quando_sao_iguais():
    source = {"name": "Teste", "comment": "Comentário"}
    target = {"name": "Teste", "comment": "Comentário"}
    assert compute_changes_entities(source, target) == {}


def test_compute_changes_entities_detecta_multiplas_mudancas():
    source = {"name": "Novo", "comment": "Novo comentário", "is_recursive": "0"}
    target = {"name": "Antigo", "comment": "Comentário antigo", "is_recursive": "1"}
    changes = compute_changes_entities(source, target)
    assert changes == {
        "name": "Novo",
        "comment": "Novo comentário",
        "is_recursive": "0",
    }


def test_compute_changes_entities_ignora_campos_ausentes_no_source():
    source = {"name": "Teste"}
    target = {"name": "Teste", "comment": "Existia antes"}
    assert compute_changes_entities(source, target) == {}


@pytest.mark.parametrize("novo", [None, "", 0])
def test_compute_changes_entities_preserva_limpeza_de_campo(novo):
    source = {"name": "Teste", "comment": novo}
    target = {"name": "Teste", "comment": "Preenchido"}
    assert compute_changes_entities(source, target) == {"comment": novo}


# =============================================================================
# TESTES: detect_target_root_id()
# =============================================================================

def test_detect_target_root_id_usa_root_id_configurado(entities_target):
    assert detect_target_root_id(entities_target, 99) == 99


def test_detect_target_root_id_aceita_root_configurado_zero(entities_target):
    assert detect_target_root_id(entities_target, 0) == 0


def test_detect_target_root_id_aceita_root_configurado_zero_sem_itens():
    assert detect_target_root_id([], 0) == 0


def test_detect_target_root_id_fallback_para_zero_quando_existe_na_lista(entities_target):
    assert detect_target_root_id(entities_target, None) == 0


def test_detect_target_root_id_retorna_none_quando_zero_nao_existe_e_sem_config():
    items = [{"id": 1}, {"id": 2}]
    assert detect_target_root_id(items, None) is None


def test_detect_target_root_id_retorna_none_lista_vazia():
    assert detect_target_root_id([], None) is None


# =============================================================================
# TESTES: sort_entities()
# =============================================================================

def test_sort_entities_ordena_por_level_asc_then_name():
    items = [
        {"id": 3, "level": 2, "name": "C"},
        {"id": 1, "level": 0, "name": "A"},
        {"id": 2, "level": 1, "name": "B"},
    ]
    sorted_items = sort_entities(items)
    assert [i["id"] for i in sorted_items] == [1, 2, 3]


def test_sort_entities_mesmo_level_ordena_por_name():
    items = [
        {"id": 2, "level": 1, "name": "Zebra"},
        {"id": 1, "level": 1, "name": "Alpha"},
    ]
    sorted_items = sort_entities(items)
    assert [i["id"] for i in sorted_items] == [1, 2]


def test_sort_entities_level_none_vai_para_o_final():
    items = [
        {"id": 1, "level": None, "name": "Sem Level"},
        {"id": 2, "level": 0, "name": "Root"},
    ]
    sorted_items = sort_entities(items)
    assert [i["id"] for i in sorted_items] == [2, 1]


def test_sort_entities_lista_vazia_retorna_vazia():
    assert sort_entities([]) == []


def test_sort_entities_nao_modifica_lista_original():
    original = [{"id": 2, "level": 1}, {"id": 1, "level": 0}]
    copia = [dict(x) for x in original]
    sort_entities(original)
    assert original == copia


def test_sort_entities_desempate_ignora_caixa():
    items = [
        {"id": 1, "level": 1, "name": "Zebra"},
        {"id": 2, "level": 1, "name": "alpha"},
    ]
    ordenados = sort_entities(items)
    assert [i["id"] for i in ordenados] == [2, 1]


def test_sort_entities_usa_completename_quando_difere_do_name():
    items = [
        {"id": 1, "level": 1, "name": "Zeta", "completename": "Root > Alpha"},
        {"id": 2, "level": 1, "name": "Beta", "completename": "Root > Zeta"},
    ]
    ordenados = sort_entities(items)
    assert [i["id"] for i in ordenados] == [1, 2]


# =============================================================================
# TESTES: is_mail_receiver_rule()
# =============================================================================

def test_is_mail_receiver_rule_match_exato_subtype():
    rule = {"sub_type": "RuleMailCollector"}
    assert is_mail_receiver_rule(rule, "RuleMailCollector") is True


def test_is_mail_receiver_rule_case_insensitive():
    rule = {"sub_type": "rulemailcollector"}
    assert is_mail_receiver_rule(rule, "RuleMailCollector") is True


def test_is_mail_receiver_rule_ignora_espacos():
    rule = {"sub_type": "  RuleMailCollector  "}
    assert is_mail_receiver_rule(rule, "RuleMailCollector") is True


def test_is_mail_receiver_rule_retorna_false_para_outro_subtype():
    rule = {"sub_type": "RuleTicket"}
    assert is_mail_receiver_rule(rule, "RuleMailCollector") is False


def test_is_mail_receiver_rule_subtype_none_retorna_false():
    rule = {"sub_type": None}
    assert is_mail_receiver_rule(rule, "RuleMailCollector") is False


def test_is_mail_receiver_rule_subtype_ausente_retorna_false():
    rule = {}
    assert is_mail_receiver_rule(rule, "RuleMailCollector") is False


def test_is_mail_receiver_rule_ignora_espacos_no_argumento():
    rule = {"sub_type": "RuleMailCollector"}
    assert is_mail_receiver_rule(rule, "  RuleMailCollector  ") is True


# =============================================================================
# TESTES: is_ticket_business_rule()
# =============================================================================

def test_is_ticket_business_rule_match_exato_subtype():
    rule = {"sub_type": "RuleTicket"}
    assert is_ticket_business_rule(rule, "RuleTicket") is True


def test_is_ticket_business_rule_case_insensitive():
    rule = {"sub_type": "ruleticket"}
    assert is_ticket_business_rule(rule, "RuleTicket") is True


def test_is_ticket_business_rule_retorna_false_para_mail_collector():
    rule = {"sub_type": "RuleMailCollector"}
    assert is_ticket_business_rule(rule, "RuleTicket") is False


def test_is_ticket_business_rule_ignora_espacos_no_subtype():
    rule = {"sub_type": "  RuleTicket  "}
    assert is_ticket_business_rule(rule, "RuleTicket") is True


def test_is_ticket_business_rule_ignora_espacos_no_argumento():
    rule = {"sub_type": "RuleTicket"}
    assert is_ticket_business_rule(rule, "  RuleTicket  ") is True


def test_is_ticket_business_rule_subtype_none_retorna_false():
    rule = {"sub_type": None}
    assert is_ticket_business_rule(rule, "RuleTicket") is False


def test_is_ticket_business_rule_subtype_ausente_retorna_false():
    rule = {}
    assert is_ticket_business_rule(rule, "RuleTicket") is False


# =============================================================================
# TESTES: build_key()
# =============================================================================

def test_build_key_cria_tupla_com_campos_na_ordem():
    item = {"name": "SLA", "entities_id": 0, "is_recursive": "1"}
    key = build_key(item, ["entities_id", "name"])
    assert key == (0, "SLA")


def test_build_key_campo_ausente_vira_none():
    item = {"name": "SLA"}
    key = build_key(item, ["name", "entities_id"])
    assert key == ("SLA", None)


def test_build_key_lista_vazia_de_campos_retorna_tupla_vazia():
    item = {"name": "SLA"}
    key = build_key(item, [])
    assert key == ()


def test_build_key_valores_numericos_sao_preservados():
    item = {"entities_id": 42, "slas_id": 100}
    key = build_key(item, ["entities_id", "slas_id"])
    assert key == (42, 100)


# =============================================================================
# TESTES: compute_change_service_level()
# =============================================================================

def test_compute_change_service_level_exclui_match_fields_da_comparacao():
    """
    Testa que match_fields são EXCLUÍDOS da comparação.
    Usa valores DIFERENTES nos match_fields para provar que são ignorados.
    """
    source = {"name": "SLA-Origem", "entities_id": 999, "number_time": 4}
    target = {"name": "SLA-Destino", "entities_id": 888, "number_time": 8}
    changes = compute_change_service_level(source, target, ["name", "entities_id"])
    assert changes == {"number_time": 4}
    assert "name" not in changes
    assert "entities_id" not in changes


def test_compute_change_service_level_detecta_mudanca_em_campo_nao_match():
    source = {"name": "SLA", "entities_id": 0, "definition_time": 7200}
    target = {"name": "SLA", "entities_id": 0, "definition_time": 3600}
    changes = compute_change_service_level(source, target, ["name", "entities_id"])
    assert changes == {"definition_time": 7200}


def test_compute_change_service_level_retorna_vazio_quando_iguais_nos_nao_match():
    source = {"name": "SLA", "entities_id": 0, "number_time": 4}
    target = {"name": "SLA", "entities_id": 0, "number_time": 4}
    assert compute_change_service_level(source, target, ["name", "entities_id"]) == {}


def test_compute_change_service_level_campo_so_no_source_eh_incluido():
    source = {"name": "SLA", "entities_id": 0, "novo_campo": "valor"}
    target = {"name": "SLA", "entities_id": 0}
    changes = compute_change_service_level(source, target, ["name", "entities_id"])
    assert changes == {"novo_campo": "valor"}


def test_compute_change_service_level_campo_so_no_target_nao_eh_incluido():
    source = {"name": "SLA", "entities_id": 0}
    target = {"name": "SLA", "entities_id": 0, "campo_extra": "valor"}
    changes = compute_change_service_level(source, target, ["name", "entities_id"])
    assert changes == {}


@pytest.mark.parametrize("novo", [None, "", 0])
def test_compute_change_service_level_preserva_limpeza_de_campo(novo):
    source = {"name": "SLA", "entities_id": 0, "comment": novo}
    target = {"name": "SLA", "entities_id": 0, "comment": "Preenchido"}
    changes = compute_change_service_level(source, target, ["name", "entities_id"])
    assert changes == {"comment": novo}
