import argparse
import json
import re
from unittest.mock import call

import pytest

from app.config import settings

from app.migrations.migrate_ticket_business_rules import (
    build_parser,
    fetch_rule_bundle,
    inspect_side,
    list_ticket_business_rules,
    main,
    migrate,
)


# =============================================================================
# HELPERS
# =============================================================================

def _rule_args(
    execute: bool = False,
    recreate_existing: bool = False,
    rule_subtype: str = "RuleTicket",
) -> argparse.Namespace:
    return argparse.Namespace(
        rule_subtype=rule_subtype,
        execute=execute,
        recreate_existing=recreate_existing,
    )


def _rules_by_side(source, target):
    def _side_effect(side, session_token, subtype):
        return source if side == "source" else target
    return _side_effect


def _bundle(rule, criteria=None, actions=None):
    return {"rule": rule, "criteria": criteria or [], "actions": actions or []}


def _expected_rule_payload_50():
    return {
        "name": "Atribuir TI por categoria Hardware",
        "match": "1",
        "is_active": "1",
        "is_recursive": "1",
        "condition": "0",
        "entities_id": "0",
        "ranking": "50",
        "sub_type": "RuleTicket",
    }

# =============================================================================
# TESTES: fetch_rule_bundle()
# =============================================================================

def test_fetch_rule_bundle_busca_regra_e_subitens_com_args_posicionais(mock_rule_functions):
    mock_rule_functions["get"].return_value = {"id": "50", "name": "Regra"}
    mock_rule_functions["list_subitems"].side_effect = [[{"id": "100"}], [{"id": "300"}]]

    result = fetch_rule_bundle("source", "source_session_token", {"id": "50", "name": "Regra"})

    mock_rule_functions["get"].assert_called_once_with("source", "source_session_token", "Rule", 50)
    assert mock_rule_functions["list_subitems"].call_args_list == [
        call("source", "source_session_token", "Rule", 50, "RuleCriteria"),
        call("source", "source_session_token", "Rule", 50, "RuleAction"),
    ]
    assert result == {
        "rule": {"id": "50", "name": "Regra"},
        "criteria": [{"id": "100"}],
        "actions": [{"id": "300"}],
    }


def test_fetch_rule_bundle_aceita_id_inteiro(mock_rule_functions):
    mock_rule_functions["list_subitems"].side_effect = [[], []]

    fetch_rule_bundle("target", "tgt", {"id": 53})

    mock_rule_functions["get"].assert_called_once_with("target", "tgt", "Rule", 53)


def test_fetch_rule_bundle_sem_id_levanta_key_error(mock_rule_functions):
    with pytest.raises(KeyError):
        fetch_rule_bundle("source", "src", {"name": "sem id"})

    mock_rule_functions["get"].assert_not_called()


def test_fetch_rule_bundle_propaga_erro_do_get_item(mock_rule_functions):
    mock_rule_functions["get"].side_effect = RuntimeError("nao encontrada")

    with pytest.raises(RuntimeError, match="nao encontrada"):
        fetch_rule_bundle("source", "src", {"id": "50"})

    mock_rule_functions["list_subitems"].assert_not_called()


def test_fetch_rule_bundle_propaga_erro_ao_listar_criterios(mock_rule_functions):
    mock_rule_functions["list_subitems"].side_effect = PermissionError("negado")

    with pytest.raises(PermissionError, match="negado"):
        fetch_rule_bundle("source", "src", {"id": "50"})

    assert mock_rule_functions["list_subitems"].call_count == 1


def test_fetch_rule_bundle_propaga_erro_ao_listar_acoes(mock_rule_functions):
    mock_rule_functions["list_subitems"].side_effect = [
        [{"id": "100"}],
        RuntimeError("falhou acoes"),
    ]

    with pytest.raises(RuntimeError, match="falhou acoes"):
        fetch_rule_bundle("source", "src", {"id": "50"})

    assert mock_rule_functions["list_subitems"].call_count == 2


# =============================================================================
# TESTES: list_ticket_business_rules()
# =============================================================================

def test_list_ticket_business_rules_lista_itemtype_rule(mock_rule_functions):
    mock_rule_functions["list_items"].return_value = []

    result = list_ticket_business_rules("source", "src", "RuleTicket")

    mock_rule_functions["list_items"].assert_called_once_with("source", "src", "Rule")
    assert result == []


def test_list_ticket_business_rules_filtra_pelo_subtype(mock_rule_functions):
    rules = [
        {"id": "50", "sub_type": "RuleTicket"},
        {"id": "51", "sub_type": "RuleMailCollector"},
        {"id": "53", "sub_type": "RuleTicket"},
    ]
    mock_rule_functions["list_items"].return_value = rules

    result = list_ticket_business_rules("target", "tgt", "RuleTicket")

    assert result == [rules[0], rules[2]]


def test_list_ticket_business_rules_subtype_case_e_espacos(mock_rule_functions):
    rules = [{"id": "50", "sub_type": "  ruleticket  "}]
    mock_rule_functions["list_items"].return_value = rules

    assert list_ticket_business_rules("source", "src", " RuleTicket ") == rules


def test_list_ticket_business_rules_ignora_subtype_ausente_ou_none(mock_rule_functions):
    rules = [
        {"id": "1"},
        {"id": "2", "sub_type": None},
        {"id": "3", "sub_type": "RuleTicket"},
    ]
    mock_rule_functions["list_items"].return_value = rules

    assert list_ticket_business_rules("source", "src", "RuleTicket") == [rules[2]]


def test_list_ticket_business_rules_retorna_os_mesmos_objetos(mock_rule_functions):
    rules = [{"id": "50", "sub_type": "RuleTicket"}]
    mock_rule_functions["list_items"].return_value = rules

    result = list_ticket_business_rules("source", "src", "RuleTicket")

    assert result[0] is rules[0]


# =============================================================================
# TESTES: inspect_side()
# =============================================================================

def test_inspect_side_inicializa_e_encerra_sessao(mock_rule_functions, capsys):
    inspect_side("source", 5, "RuleTicket")

    mock_rule_functions["init"].assert_called_once_with("source")
    mock_rule_functions["kill"].assert_called_once_with("source", "source_session_token")
    assert "[source] Rule sub_type=RuleTicket: 0 item(s)" in capsys.readouterr().out


def test_inspect_side_detalha_somente_a_amostra(mock_rule_functions, rules_ticket_business_source, capsys):
    mock_rule_functions["list_rules"].return_value = rules_ticket_business_source
    mock_rule_functions["fetch_bundle"].return_value = _bundle(
        {}, [{"id": "100"}], [{"id": "300"}, {"id": "301"}]
    )

    inspect_side("source", 1, "RuleTicket")

    mock_rule_functions["fetch_bundle"].assert_called_once_with(
        "source", "source_session_token", rules_ticket_business_source[0]
    )
    out = capsys.readouterr().out
    assert "id=50 name=Atribuir TI por categoria Hardware" in out
    assert "criteria=1 actions=2" in out
    assert "id=53" not in out


def test_inspect_side_amostra_zero_nao_busca_detalhes(mock_rule_functions):
    mock_rule_functions["list_rules"].return_value = [{"id": "50", "sub_type": "RuleTicket"}]

    inspect_side("source", 0, "RuleTicket")

    mock_rule_functions["fetch_bundle"].assert_not_called()
    mock_rule_functions["kill"].assert_called_once_with("source", "source_session_token")


def test_inspect_side_amostra_maior_que_total_detalha_todas(
    mock_rule_functions, rules_ticket_business_source
):
    mock_rule_functions["list_rules"].return_value = rules_ticket_business_source

    inspect_side("source", 99, "RuleTicket")

    assert mock_rule_functions["fetch_bundle"].call_count == 2


@pytest.mark.parametrize(
    "erro",
    [PermissionError("negado"), LookupError("sumiu"), RuntimeError("quebrou")],
)
def test_inspect_side_continua_apos_erro_ao_ler_detalhes(
    mock_rule_functions, rules_ticket_business_source, capsys, erro
):
    mock_rule_functions["list_rules"].return_value = rules_ticket_business_source
    mock_rule_functions["fetch_bundle"].side_effect = [erro, _bundle({}, [], [])]

    inspect_side("source", 5, "RuleTicket")

    assert mock_rule_functions["fetch_bundle"].call_count == 2
    out = capsys.readouterr().out
    assert f"erro ao ler detalhes da regra: {erro}" in out
    assert "id=53" in out


def test_inspect_side_encerra_sessao_mesmo_com_falha_na_listagem(mock_rule_functions):
    mock_rule_functions["list_rules"].side_effect = RuntimeError("falhou listagem")

    with pytest.raises(RuntimeError, match="falhou listagem"):
        inspect_side("source", 5, "RuleTicket")

    mock_rule_functions["kill"].assert_called_once_with("source", "source_session_token")


def test_inspect_side_falha_no_init_nao_encerra_sessao(mock_rule_functions):
    mock_rule_functions["init"].side_effect = RuntimeError("sem conexao")

    with pytest.raises(RuntimeError, match="sem conexao"):
        inspect_side("source", 5, "RuleTicket")

    mock_rule_functions["kill"].assert_not_called()


def test_inspect_side_usa_label_com_fallback_para_id(mock_rule_functions, capsys):
    mock_rule_functions["list_rules"].return_value = [{"id": "77", "sub_type": "RuleTicket"}]

    inspect_side("source", 5, "RuleTicket")

    assert "id=77 name=id=77" in capsys.readouterr().out


# =============================================================================
# TESTES: migrate()
# =============================================================================

def test_migrate_parseia_mapas_e_abre_e_fecha_sessoes(mock_rule_functions):
    migrate(_rule_args())

    assert mock_rule_functions["parse_json"].call_args_list == [
        call(settings.GLPI_RULE_FIELD_MAPS.strip()),
        call(settings.GLPI_RULE_CHILD_FIELD_MAPS.strip()),
    ]
    assert mock_rule_functions["init"].call_args_list == [
        call("source"),
        call("target"),
    ]
    assert mock_rule_functions["kill"].call_args_list == [
        call("target", "target_session_token"),
        call("source", "source_session_token"),
    ]


def test_migrate_sem_regras_retorna_zero_e_resumo(mock_rule_functions, capsys):
    assert migrate(_rule_args()) == 0

    out = capsys.readouterr().out
    assert "Origem: 0 regra(s)" in out
    assert "Destino: 0 regra(s)" in out
    assert "Modo: dry-run" in out
    assert "Resumo -> created=0 skipped=0 errors=0" in out
    mock_rule_functions["add"].assert_not_called()


def test_migrate_ignora_regra_ja_existente_no_destino(
    mock_rule_functions, rules_ticket_business_source, rules_target_existing, capsys
):
    source = [rules_ticket_business_source[0]]
    target = [rules_target_existing[0]]
    mock_rule_functions["list_rules"].side_effect = _rules_by_side(source, target)

    assert migrate(_rule_args()) == 0

    mock_rule_functions["fetch_bundle"].assert_not_called()
    mock_rule_functions["add"].assert_not_called()
    out = capsys.readouterr().out
    assert "SKIP   Atribuir TI por categoria Hardware: ja existe no destino" in out
    assert "Resumo -> created=0 skipped=1 errors=0" in out


def test_migrate_ignora_nome_com_caixa_e_espacos_diferentes(
    mock_rule_functions, rules_ticket_business_source, capsys
):
    source = [rules_ticket_business_source[0]]
    target = [
        {"id": "300", "name": "  atribuir ti por categoria HARDWARE  ", "sub_type": "RuleTicket"}
    ]
    mock_rule_functions["list_rules"].side_effect = _rules_by_side(source, target)

    assert migrate(_rule_args()) == 0

    mock_rule_functions["fetch_bundle"].assert_not_called()
    assert "skipped=1" in capsys.readouterr().out


def test_migrate_recreate_existing_nao_ignora(
    mock_rule_functions, rules_ticket_business_source, rules_target_existing
):
    source = [rules_ticket_business_source[0]]
    target = [rules_target_existing[0]]
    mock_rule_functions["list_rules"].side_effect = _rules_by_side(source, target)

    assert migrate(_rule_args(recreate_existing=True)) == 0

    assert mock_rule_functions["fetch_bundle"].call_count == 1


def test_migrate_dry_run_mapeia_payload_e_nao_grava(
    mock_rule_functions,
    rules_ticket_business_source,
    rule_criteria_source,
    rule_actions_source,
    rule_field_maps,
    rule_child_field_maps_groups,
    capsys,
):
    source = [rules_ticket_business_source[0]]
    mock_rule_functions["list_rules"].side_effect = _rules_by_side(source, [])
    mock_rule_functions["fetch_bundle"].return_value = _bundle(
        rules_ticket_business_source[0],
        rule_criteria_source["50"],
        rule_actions_source["50"],
    )
    mock_rule_functions["parse_json"].side_effect = [
        rule_field_maps,
        rule_child_field_maps_groups,
    ]

    assert migrate(_rule_args()) == 0

    mock_rule_functions["add"].assert_not_called()
    mock_rule_functions["add_subitem"].assert_not_called()
    out = capsys.readouterr().out
    assert "Modo: dry-run" in out
    match = re.search(r"CREATE .*?: rule=(\{.*\}) criteria=", out)
    assert match is not None
    assert json.loads(match.group(1)) == _expected_rule_payload_50()
    assert "criteria=2 actions=3" in out
    assert "Resumo -> created=1 skipped=0 errors=0" in out


def test_migrate_execute_grava_regra_criterios_e_acoes_com_payloads_traduzidos(
    mock_rule_functions,
    rules_ticket_business_source,
    rule_criteria_source,
    rule_actions_source,
    rule_field_maps,
    rule_child_field_maps_groups,
    capsys,
):
    source = [rules_ticket_business_source[0]]
    mock_rule_functions["list_rules"].side_effect = _rules_by_side(source, [])
    mock_rule_functions["fetch_bundle"].return_value = _bundle(
        rules_ticket_business_source[0],
        rule_criteria_source["50"],
        rule_actions_source["50"],
    )
    mock_rule_functions["parse_json"].side_effect = [
        rule_field_maps,
        rule_child_field_maps_groups,
    ]
    mock_rule_functions["add"].return_value = {"id": "9001"}

    assert migrate(_rule_args(execute=True)) == 0

    mock_rule_functions["add"].assert_called_once_with(
        "target_session_token", "Rule", _expected_rule_payload_50()
    )
    assert mock_rule_functions["add_subitem"].call_args_list == [
        call(
            "target_session_token", "Rule", 9001, "RuleCriteria",
            {"criteria": "categories_id", "condition": "0", "pattern": "100", "field": "categories_id"},
        ),
        call(
            "target_session_token", "Rule", 9001, "RuleCriteria",
            {"criteria": "entities_id", "condition": "0", "pattern": "2", "field": "entities_id"},
        ),
        call(
            "target_session_token", "Rule", 9001, "RuleAction",
            {"action_type": "assign_group", "field": "groups_id", "value": "500"},
        ),
        call(
            "target_session_token", "Rule", 9001, "RuleAction",
            {"action_type": "assign_sla", "field": "slas_id", "value": "1"},
        ),
        call(
            "target_session_token", "Rule", 9001, "RuleAction",
            {"action_type": "assign_tech", "field": "users_id_tech", "value": "2"},
        ),
    ]
    out = capsys.readouterr().out
    assert "Modo: execucao" in out
    assert "CREATE Atribuir TI por categoria Hardware: novo id=9001 criteria=2 actions=3" in out
    assert "Resumo -> created=1 skipped=0 errors=0" in out


def test_migrate_execute_traduz_value_com_mapa_de_filhos_da_sla(
    mock_rule_functions,
    rules_ticket_business_source,
    rule_actions_source,
    rule_field_maps,
    rule_child_field_maps_sla,
):
    source = [rules_ticket_business_source[1]]
    mock_rule_functions["list_rules"].side_effect = _rules_by_side(source, [])
    mock_rule_functions["fetch_bundle"].return_value = _bundle(
        rules_ticket_business_source[1], [], rule_actions_source["53"]
    )
    mock_rule_functions["parse_json"].side_effect = [
        rule_field_maps,
        rule_child_field_maps_sla,
    ]

    assert migrate(_rule_args(execute=True)) == 0

    payload = mock_rule_functions["add_subitem"].call_args.args[4]
    assert payload == {"action_type": "assign_sla", "field": "slas_id", "value": "20000"}


def test_migrate_execute_aplica_mapa_do_campo_da_regra_principal(
    mock_rule_functions,
    rules_ticket_business_source,
    rule_child_field_maps_groups,
):
    """rule_maps traduz entities_id da regra; child_maps seguem separados."""
    regra = {**rules_ticket_business_source[0], "entities_id": "2"}
    mock_rule_functions["list_rules"].side_effect = _rules_by_side([regra], [])
    mock_rule_functions["fetch_bundle"].return_value = _bundle(
        regra,
        [],
        [
            {
                "id": "300", "rules_id": "50", "action_type": "assign_group",
                "field": "groups_id", "value": "5",
            },
        ],
    )
    mock_rule_functions["parse_json"].side_effect = [
        {"entities_id": {"2": "2000"}},
        rule_child_field_maps_groups,
    ]

    assert migrate(_rule_args(execute=True)) == 0

    rule_payload = mock_rule_functions["add"].call_args.args[2]
    assert rule_payload["entities_id"] == "2000"

    child_payload = mock_rule_functions["add_subitem"].call_args.args[4]
    assert child_payload["value"] == "500"


def test_migrate_execute_descarta_filhos_com_payload_vazio(
    mock_rule_functions, rules_ticket_business_source, capsys
):
    source = [rules_ticket_business_source[0]]
    mock_rule_functions["list_rules"].side_effect = _rules_by_side(source, [])
    mock_rule_functions["fetch_bundle"].return_value = _bundle(
        rules_ticket_business_source[0],
        [
            {"id": "100", "rules_id": "50"},
            {"criteria": "priority", "condition": "0", "pattern": "5", "field": "priority"},
        ],
        [{"id": "300", "rules_id": "50", "date_mod": "2024-01-01"}],
    )

    assert migrate(_rule_args(execute=True)) == 0

    assert mock_rule_functions["add_subitem"].call_args_list == [
        call(
            "target_session_token", "Rule", 9001, "RuleCriteria",
            {"criteria": "priority", "condition": "0", "pattern": "5", "field": "priority"},
        ),
    ]
    out = capsys.readouterr().out
    assert "criteria=1 actions=0" in out
    assert "Resumo -> created=1 skipped=0 errors=0" in out


def test_migrate_forca_subtype_informado_na_regra_e_na_listagem(
    mock_rule_functions, rules_ticket_business_source, capsys
):
    source = [rules_ticket_business_source[0]]
    mock_rule_functions["list_rules"].side_effect = _rules_by_side(source, [])
    mock_rule_functions["fetch_bundle"].return_value = _bundle(
        rules_ticket_business_source[0], [], []
    )

    assert migrate(_rule_args(rule_subtype="RuleTicketCustom")) == 0

    assert [c.args[2] for c in mock_rule_functions["list_rules"].call_args_list] == [
        "RuleTicketCustom",
        "RuleTicketCustom",
    ]
    out = capsys.readouterr().out
    match = re.search(r"CREATE .*?: rule=(\{.*\}) criteria=", out)
    assert match is not None
    assert json.loads(match.group(1))["sub_type"] == "RuleTicketCustom"


def test_migrate_compara_regras_sem_nome_como_string_vazia(
    mock_rule_functions, capsys
):
    source = [{"id": "50", "sub_type": "RuleTicket"}]
    target = [{"id": "300", "sub_type": "RuleTicket"}]
    mock_rule_functions["list_rules"].side_effect = _rules_by_side(source, target)

    assert migrate(_rule_args()) == 0

    mock_rule_functions["fetch_bundle"].assert_not_called()
    out = capsys.readouterr().out
    assert "SKIP   id=50: ja existe no destino" in out
    assert "Resumo -> created=0 skipped=1 errors=0" in out


def test_migrate_erro_ao_buscar_bundle_nao_cria_regra(
    mock_rule_functions, rules_ticket_business_source, capsys
):
    source = [rules_ticket_business_source[0]]
    mock_rule_functions["list_rules"].side_effect = _rules_by_side(source, [])
    mock_rule_functions["fetch_bundle"].side_effect = RuntimeError("bundle falhou")

    assert migrate(_rule_args(execute=True)) == 1

    mock_rule_functions["add"].assert_not_called()
    mock_rule_functions["add_subitem"].assert_not_called()
    out = capsys.readouterr().out
    assert "ERROR  Atribuir TI por categoria Hardware: bundle falhou" in out
    assert "regra criada no destino" not in out
    assert "Resumo -> created=0 skipped=0 errors=1" in out


def test_migrate_erro_ao_criar_regra_nao_grava_filhos(
    mock_rule_functions,
    rules_ticket_business_source,
    rule_criteria_source,
    rule_actions_source,
    capsys,
):
    source = [rules_ticket_business_source[0]]
    mock_rule_functions["list_rules"].side_effect = _rules_by_side(source, [])
    mock_rule_functions["fetch_bundle"].return_value = _bundle(
        rules_ticket_business_source[0],
        rule_criteria_source["50"],
        rule_actions_source["50"],
    )
    mock_rule_functions["add"].side_effect = PermissionError("sem permissao")

    assert migrate(_rule_args(execute=True)) == 1

    mock_rule_functions["add_subitem"].assert_not_called()
    out = capsys.readouterr().out
    assert "ERROR  Atribuir TI por categoria Hardware: sem permissao" in out
    assert "regra criada no destino" not in out
    assert "Resumo -> created=0 skipped=0 errors=1" in out


def test_migrate_retorno_de_criacao_sem_id_e_tratado_como_erro(
    mock_rule_functions, rules_ticket_business_source, capsys
):
    source = [rules_ticket_business_source[0]]
    mock_rule_functions["list_rules"].side_effect = _rules_by_side(source, [])
    mock_rule_functions["fetch_bundle"].return_value = _bundle(
        rules_ticket_business_source[0], [], []
    )
    mock_rule_functions["add"].return_value = {}

    assert migrate(_rule_args(execute=True)) == 1

    mock_rule_functions["add_subitem"].assert_not_called()
    out = capsys.readouterr().out
    assert "ERROR  Atribuir TI por categoria Hardware: 'id'" in out
    assert "Resumo -> created=0 skipped=0 errors=1" in out


def test_migrate_erro_ao_gravar_criterios_apos_criar_regra_informa_gravacao_incompleta(
    mock_rule_functions,
    rules_ticket_business_source,
    rule_criteria_source,
    rule_actions_source,
    capsys,
):
    source = [rules_ticket_business_source[0]]
    mock_rule_functions["list_rules"].side_effect = _rules_by_side(source, [])
    mock_rule_functions["fetch_bundle"].return_value = _bundle(
        rules_ticket_business_source[0],
        rule_criteria_source["50"],
        rule_actions_source["50"],
    )
    mock_rule_functions["add_subitem"].side_effect = [None, RuntimeError("falhou criterio")]

    assert migrate(_rule_args(execute=True)) == 1

    assert mock_rule_functions["add_subitem"].call_count == 2
    out = capsys.readouterr().out
    assert (
        "ERROR  Atribuir TI por categoria Hardware: regra criada no destino com id=9001, "
        "mas a gravacao dos criterios e acoes ficou incompleta: falhou criterio"
    ) in out
    assert "Resumo -> created=0 skipped=0 errors=1" in out


def test_migrate_erro_ao_gravar_acoes_apos_criar_regra_informa_gravacao_incompleta(
    mock_rule_functions,
    rules_ticket_business_source,
    rule_criteria_source,
    rule_actions_source,
    capsys,
):
    source = [rules_ticket_business_source[0]]
    mock_rule_functions["list_rules"].side_effect = _rules_by_side(source, [])
    mock_rule_functions["fetch_bundle"].return_value = _bundle(
        rules_ticket_business_source[0],
        rule_criteria_source["50"],
        rule_actions_source["50"],
    )
    mock_rule_functions["add_subitem"].side_effect = [None, None, RuntimeError("falhou acao")]

    assert migrate(_rule_args(execute=True)) == 1

    assert mock_rule_functions["add_subitem"].call_count == 3
    out = capsys.readouterr().out
    assert (
        "ERROR  Atribuir TI por categoria Hardware: regra criada no destino com id=9001, "
        "mas a gravacao dos criterios e acoes ficou incompleta: falhou acao"
    ) in out
    assert "Resumo -> created=0 skipped=0 errors=1" in out


def test_migrate_continua_apos_erro_e_retorna_um(
    mock_rule_functions, rules_ticket_business_source, capsys
):
    source = list(rules_ticket_business_source)
    mock_rule_functions["list_rules"].side_effect = _rules_by_side(source, [])
    mock_rule_functions["fetch_bundle"].side_effect = [
        RuntimeError("falha na regra 50"),
        _bundle(rules_ticket_business_source[1], [], []),
    ]

    assert migrate(_rule_args(execute=True)) == 1

    assert mock_rule_functions["add"].call_count == 1
    assert mock_rule_functions["add"].call_args.args[2]["name"] == "SLA Critico para VIP"
    out = capsys.readouterr().out
    assert "ERROR  Atribuir TI por categoria Hardware: falha na regra 50" in out
    assert "CREATE SLA Critico para VIP" in out
    assert "Resumo -> created=1 skipped=0 errors=1" in out


def test_migrate_falha_no_init_do_target_encerra_sessoes(mock_rule_functions):
    def _init(side):
        if side == "target":
            raise RuntimeError("target fora")
        return f"{side}_session_token"

    mock_rule_functions["init"].side_effect = _init

    with pytest.raises(RuntimeError, match="target fora"):
        migrate(_rule_args())

    mock_rule_functions["list_rules"].assert_not_called()
    assert mock_rule_functions["kill"].call_args_list == [
        call("target", None),
        call("source", "source_session_token"),
    ]


def test_migrate_falha_no_init_da_source_nao_encerra_sessoes(mock_rule_functions):
    mock_rule_functions["init"].side_effect = RuntimeError("source fora")

    with pytest.raises(RuntimeError, match="source fora"):
        migrate(_rule_args())

    mock_rule_functions["kill"].assert_not_called()


def test_migrate_falha_ao_listar_origem_encerra_target_e_source(mock_rule_functions):
    mock_rule_functions["list_rules"].side_effect = RuntimeError("falhou origem")

    with pytest.raises(RuntimeError, match="falhou origem"):
        migrate(_rule_args())

    mock_rule_functions["list_rules"].assert_called_once_with(
        "source", "source_session_token", "RuleTicket"
    )
    assert mock_rule_functions["kill"].call_args_list == [
        call("target", "target_session_token"),
        call("source", "source_session_token"),
    ]


def test_migrate_falha_ao_listar_destino_encerra_target_e_source(mock_rule_functions):
    def _list_rules(side, session_token, subtype):
        if side == "target":
            raise PermissionError("falhou destino")
        return []

    mock_rule_functions["list_rules"].side_effect = _list_rules

    with pytest.raises(PermissionError, match="falhou destino"):
        migrate(_rule_args())

    assert mock_rule_functions["list_rules"].call_args_list == [
        call("source", "source_session_token", "RuleTicket"),
        call("target", "target_session_token", "RuleTicket"),
    ]
    assert mock_rule_functions["kill"].call_args_list == [
        call("target", "target_session_token"),
        call("source", "source_session_token"),
    ]


def test_migrate_falha_ao_parsear_mapas_nao_abre_sessoes(mock_rule_functions):
    mock_rule_functions["parse_json"].side_effect = ValueError("json invalido")

    with pytest.raises(ValueError, match="json invalido"):
        migrate(_rule_args())

    mock_rule_functions["init"].assert_not_called()
    mock_rule_functions["kill"].assert_not_called()


# =============================================================================
# TESTES: build_parser()
# =============================================================================

def test_build_parser_defaults_do_inspect():
    args = build_parser().parse_args(["inspect"])

    assert args.command == "inspect"
    assert args.env_file == ".env"
    assert args.side == "both"
    assert args.sample_limit == 5
    assert args.rule_subtype == "RuleTicket"


def test_build_parser_defaults_do_migrate():
    args = build_parser().parse_args(["migrate"])

    assert args.command == "migrate"
    assert args.rule_subtype == "RuleTicket"
    assert args.execute is False
    assert args.recreate_existing is False


def test_build_parser_aceita_opcoes_personalizadas():
    args = build_parser().parse_args(
        [
            "--env-file", ".env",
            "migrate",
            "--rule-subtype", "RuleTicketCustom",
            "--execute",
            "--recreate-existing",
        ]
    )

    assert args.env_file == ".env"
    assert args.rule_subtype == "RuleTicketCustom"
    assert args.execute is True
    assert args.recreate_existing is True


def test_build_parser_exige_subcomando():
    with pytest.raises(SystemExit) as exc:
        build_parser().parse_args([])

    assert exc.value.code == 2


def test_build_parser_rejeita_env_file_diferente():
    with pytest.raises(SystemExit) as exc:
        build_parser().parse_args(["--env-file", "outro.env", "inspect"])

    assert exc.value.code == 2


def test_build_parser_rejeita_side_invalido():
    with pytest.raises(SystemExit) as exc:
        build_parser().parse_args(["inspect", "--side", "origem"])

    assert exc.value.code == 2


def test_build_parser_converte_sample_limit_para_inteiro():
    args = build_parser().parse_args(["inspect", "--sample-limit", "7"])

    assert args.sample_limit == 7
    assert isinstance(args.sample_limit, int)


def test_build_parser_rejeita_sample_limit_invalido():
    with pytest.raises(SystemExit) as exc:
        build_parser().parse_args(["inspect", "--sample-limit", "abc"])

    assert exc.value.code == 2


# =============================================================================
# TESTES: main()
# =============================================================================

def test_main_inspect_ambos_inspeciona_source_e_target(monkeypatch, mock_rule_functions):
    monkeypatch.setattr("sys.argv", ["prog", "inspect"])

    assert main() == 0

    assert mock_rule_functions["inspect_side"].call_args_list == [
        call("source", 5, "RuleTicket"),
        call("target", 5, "RuleTicket"),
    ]


def test_main_inspect_lado_unico_com_opcoes(monkeypatch, mock_rule_functions):
    monkeypatch.setattr(
        "sys.argv",
        [
            "prog", "inspect",
            "--side", "target",
            "--sample-limit", "2",
            "--rule-subtype", "RuleTicketCustom",
        ],
    )

    assert main() == 0

    mock_rule_functions["inspect_side"].assert_called_once_with(
        "target", 2, "RuleTicketCustom"
    )


def test_main_migrate_dry_run_delega_para_migrate(monkeypatch, mock_rule_functions):
    monkeypatch.setattr("sys.argv", ["prog", "migrate"])
    mock_rule_functions["migrate"].return_value = 0

    assert main() == 0

    args = mock_rule_functions["migrate"].call_args.args[0]
    assert args.command == "migrate"
    assert args.rule_subtype == "RuleTicket"
    assert args.execute is False
    assert args.recreate_existing is False


def test_main_migrate_execute_retorna_codigo_da_migracao(monkeypatch, mock_rule_functions):
    monkeypatch.setattr(
        "sys.argv", ["prog", "migrate", "--execute", "--recreate-existing"]
    )
    mock_rule_functions["migrate"].return_value = 1

    assert main() == 1

    args = mock_rule_functions["migrate"].call_args.args[0]
    assert args.execute is True
    assert args.recreate_existing is True


def test_main_env_file_invalido_encerra_antes_de_inspecionar(monkeypatch, mock_rule_functions):
    monkeypatch.setattr("sys.argv", ["prog", "--env-file", "outro.env", "inspect"])

    with pytest.raises(SystemExit) as exc:
        main()

    assert exc.value.code == 2
    mock_rule_functions["inspect_side"].assert_not_called()
    mock_rule_functions["migrate"].assert_not_called()
