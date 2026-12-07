import argparse
import json
import re
from unittest.mock import call

import pytest

from app.config import settings

from app.migrations.migrate_mail_receiver_rules import (
    build_parser,
    fetch_rule_bundle,
    inspect_side,
    list_mail_receiver_rules,
    main,
    migrate,
)


# =============================================================================
# HELPERS
# =============================================================================

def _rule_args(
    execute: bool = False,
    recreate_existing: bool = False,
    rule_subtype: str = "RuleMailCollector",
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


def _expected_rule_payload_51():
    return {
        "name": "Coletor emails suporte@empresa.com",
        "match": "1",
        "is_active": "1",
        "is_recursive": "1",
        "comment": "Auto-atribui categoria Suporte",
        "condition": "0",
        "entities_id": "0",
        "ranking": "100",
        "sub_type": "RuleMailCollector",
    }

# =============================================================================
# TESTES: fetch_rule_bundle()
# =============================================================================

def test_fetch_rule_bundle_busca_regra_e_subitens_com_args_posicionais(mock_mail_rule_functions):
    mock_mail_rule_functions["get"].return_value = {"id": "51", "name": "Regra"}
    mock_mail_rule_functions["list_subitems"].side_effect = [[{"id": "200"}], [{"id": "400"}]]

    result = fetch_rule_bundle("source", "source_session_token", {"id": "51", "name": "Regra"})

    mock_mail_rule_functions["get"].assert_called_once_with("source", "source_session_token", "Rule", 51)
    assert mock_mail_rule_functions["list_subitems"].call_args_list == [
        call("source", "source_session_token", "Rule", 51, "RuleCriteria"),
        call("source", "source_session_token", "Rule", 51, "RuleAction"),
    ]
    assert result == {
        "rule": {"id": "51", "name": "Regra"},
        "criteria": [{"id": "200"}],
        "actions": [{"id": "400"}],
    }


def test_fetch_rule_bundle_aceita_id_inteiro(mock_mail_rule_functions):
    mock_mail_rule_functions["list_subitems"].side_effect = [[], []]

    fetch_rule_bundle("target", "tgt", {"id": 52})

    mock_mail_rule_functions["get"].assert_called_once_with("target", "tgt", "Rule", 52)


def test_fetch_rule_bundle_sem_id_levanta_key_error(mock_mail_rule_functions):
    with pytest.raises(KeyError):
        fetch_rule_bundle("source", "src", {"name": "sem id"})

    mock_mail_rule_functions["get"].assert_not_called()


def test_fetch_rule_bundle_propaga_erro_do_get_item(mock_mail_rule_functions):
    mock_mail_rule_functions["get"].side_effect = RuntimeError("nao encontrada")

    with pytest.raises(RuntimeError, match="nao encontrada"):
        fetch_rule_bundle("source", "src", {"id": "51"})

    mock_mail_rule_functions["list_subitems"].assert_not_called()


def test_fetch_rule_bundle_propaga_erro_ao_listar_criterios(mock_mail_rule_functions):
    mock_mail_rule_functions["list_subitems"].side_effect = PermissionError("negado")

    with pytest.raises(PermissionError, match="negado"):
        fetch_rule_bundle("source", "src", {"id": "51"})

    assert mock_mail_rule_functions["list_subitems"].call_count == 1


def test_fetch_rule_bundle_propaga_erro_ao_listar_acoes(mock_mail_rule_functions):
    mock_mail_rule_functions["list_subitems"].side_effect = [
        [{"id": "200"}],
        RuntimeError("falhou acoes"),
    ]

    with pytest.raises(RuntimeError, match="falhou acoes"):
        fetch_rule_bundle("source", "src", {"id": "51"})

    assert mock_mail_rule_functions["list_subitems"].call_count == 2


# =============================================================================
# TESTES: list_mail_receiver_rules()
# =============================================================================

def test_list_mail_receiver_rules_lista_itemtype_rule(mock_mail_rule_functions):
    mock_mail_rule_functions["list_items"].return_value = []

    result = list_mail_receiver_rules("source", "src", "RuleMailCollector")

    mock_mail_rule_functions["list_items"].assert_called_once_with("source", "src", "Rule")
    assert result == []


def test_list_mail_receiver_rules_filtra_pelo_subtype(mock_mail_rule_functions):
    rules = [
        {"id": "50", "sub_type": "RuleTicket"},
        {"id": "51", "sub_type": "RuleMailCollector"},
        {"id": "52", "sub_type": "RuleMailCollector"},
    ]
    mock_mail_rule_functions["list_items"].return_value = rules

    result = list_mail_receiver_rules("target", "tgt", "RuleMailCollector")

    assert result == [rules[1], rules[2]]


def test_list_mail_receiver_rules_subtype_case_e_espacos(mock_mail_rule_functions):
    rules = [{"id": "51", "sub_type": "  rulemailcollector  "}]
    mock_mail_rule_functions["list_items"].return_value = rules

    assert list_mail_receiver_rules("source", "src", " RuleMailCollector ") == rules


def test_list_mail_receiver_rules_ignora_subtype_ausente_ou_none(mock_mail_rule_functions):
    rules = [
        {"id": "1"},
        {"id": "2", "sub_type": None},
        {"id": "3", "sub_type": "RuleMailCollector"},
    ]
    mock_mail_rule_functions["list_items"].return_value = rules

    assert list_mail_receiver_rules("source", "src", "RuleMailCollector") == [rules[2]]


def test_list_mail_receiver_rules_retorna_os_mesmos_objetos(mock_mail_rule_functions):
    rules = [{"id": "51", "sub_type": "RuleMailCollector"}]
    mock_mail_rule_functions["list_items"].return_value = rules

    result = list_mail_receiver_rules("source", "src", "RuleMailCollector")

    assert result[0] is rules[0]


# =============================================================================
# TESTES: inspect_side()
# =============================================================================

def test_inspect_side_inicializa_e_encerra_sessao(mock_mail_rule_functions, capsys):
    inspect_side("source", 5, "RuleMailCollector")

    mock_mail_rule_functions["init"].assert_called_once_with("source")
    mock_mail_rule_functions["kill"].assert_called_once_with("source", "source_session_token")
    assert "[source] Rule sub_type=RuleMailCollector: 0 item(s)" in capsys.readouterr().out


def test_inspect_side_detalha_somente_a_amostra(
    mock_mail_rule_functions, rules_mail_collector_source, capsys
):
    mock_mail_rule_functions["list_rules"].return_value = rules_mail_collector_source
    mock_mail_rule_functions["list_subitems"].side_effect = [
        [{"id": "200"}],
        [{"id": "400"}, {"id": "401"}],
    ]

    inspect_side("source", 1, "RuleMailCollector")

    assert mock_mail_rule_functions["list_subitems"].call_args_list == [
        call("source", "source_session_token", "Rule", 51, "RuleCriteria"),
        call("source", "source_session_token", "Rule", 51, "RuleAction"),
    ]
    out = capsys.readouterr().out
    assert "id=51 name=Coletor emails suporte@empresa.com" in out
    assert "criterias=1 actions=2" in out
    assert "id=52" not in out


def test_inspect_side_amostra_zero_nao_busca_detalhes(mock_mail_rule_functions):
    mock_mail_rule_functions["list_rules"].return_value = [
        {"id": "51", "sub_type": "RuleMailCollector"}
    ]

    inspect_side("source", 0, "RuleMailCollector")

    mock_mail_rule_functions["list_subitems"].assert_not_called()
    mock_mail_rule_functions["kill"].assert_called_once_with("source", "source_session_token")


def test_inspect_side_amostra_maior_que_total_detalha_todas(
    mock_mail_rule_functions, rules_mail_collector_source
):
    mock_mail_rule_functions["list_rules"].return_value = rules_mail_collector_source

    inspect_side("source", 99, "RuleMailCollector")

    assert mock_mail_rule_functions["list_subitems"].call_count == 4


@pytest.mark.parametrize(
    "erro",
    [PermissionError("negado"), LookupError("sumiu"), RuntimeError("quebrou")],
)
def test_inspect_side_continua_apos_erro_ao_ler_subitens(
    mock_mail_rule_functions, rules_mail_collector_source, capsys, erro
):
    mock_mail_rule_functions["list_rules"].return_value = rules_mail_collector_source
    mock_mail_rule_functions["list_subitems"].side_effect = [
        erro,
        [{"id": "210"}],
        [{"id": "410"}],
    ]

    inspect_side("source", 5, "RuleMailCollector")

    assert mock_mail_rule_functions["list_subitems"].call_count == 3
    out = capsys.readouterr().out
    assert f"erro ao ler subitens: {erro}" in out
    assert "id=52" in out
    assert "criterias=1 actions=1" in out


def test_inspect_side_encerra_sessao_mesmo_com_falha_na_listagem(mock_mail_rule_functions):
    mock_mail_rule_functions["list_rules"].side_effect = RuntimeError("falhou listagem")

    with pytest.raises(RuntimeError, match="falhou listagem"):
        inspect_side("source", 5, "RuleMailCollector")

    mock_mail_rule_functions["kill"].assert_called_once_with("source", "source_session_token")


def test_inspect_side_falha_no_init_nao_encerra_sessao(mock_mail_rule_functions):
    mock_mail_rule_functions["init"].side_effect = RuntimeError("sem conexao")

    with pytest.raises(RuntimeError, match="sem conexao"):
        inspect_side("source", 5, "RuleMailCollector")

    mock_mail_rule_functions["kill"].assert_not_called()


def test_inspect_side_usa_label_com_fallback_para_id(mock_mail_rule_functions, capsys):
    mock_mail_rule_functions["list_rules"].return_value = [
        {"id": "77", "sub_type": "RuleMailCollector"}
    ]

    inspect_side("source", 5, "RuleMailCollector")

    out = capsys.readouterr().out
    assert "id=77 name=id=77" in out
    assert "criterias=0 actions=0" in out


# =============================================================================
# TESTES: migrate()
# =============================================================================

def test_migrate_parseia_mapas_e_abre_e_fecha_sessoes(mock_mail_rule_functions):
    migrate(_rule_args())

    assert mock_mail_rule_functions["parse_json"].call_args_list == [
        call(settings.GLPI_RULE_FIELD_MAPS.strip()),
        call(settings.GLPI_RULE_CHILD_FIELD_MAPS.strip()),
    ]
    assert mock_mail_rule_functions["init"].call_args_list == [
        call("source"),
        call("target"),
    ]
    assert mock_mail_rule_functions["kill"].call_args_list == [
        call("target", "target_session_token"),
        call("source", "source_session_token"),
    ]


def test_migrate_sem_regras_retorna_zero_e_resumo(mock_mail_rule_functions, capsys):
    assert migrate(_rule_args()) == 0

    out = capsys.readouterr().out
    assert "Origem: 0 regra(s)" in out
    assert "Destino: 0 regra(s)" in out
    assert "Modo: dry-run" in out
    assert "Resumo -> created=0 skipped=0 errors=0" in out
    mock_mail_rule_functions["add"].assert_not_called()
    mock_mail_rule_functions["add_subitem"].assert_not_called()


def test_migrate_ignora_regra_ja_existente_no_destino(
    mock_mail_rule_functions, rules_mail_collector_source, rules_target_existing, capsys
):
    source = [rules_mail_collector_source[0]]
    target = [rules_target_existing[1]]
    mock_mail_rule_functions["list_rules"].side_effect = _rules_by_side(source, target)

    assert migrate(_rule_args()) == 0

    mock_mail_rule_functions["fetch_bundle"].assert_not_called()
    mock_mail_rule_functions["add"].assert_not_called()
    out = capsys.readouterr().out
    assert "SKIP  --  Coletor emails suporte@empresa.com: ja existe no destino" in out
    assert "Resumo -> created=0 skipped=1 errors=0" in out


def test_migrate_ignora_nome_com_caixa_e_espacos_diferentes(
    mock_mail_rule_functions, rules_mail_collector_source, capsys
):
    source = [rules_mail_collector_source[0]]
    target = [
        {"id": "300", "name": "  coletor EMAILS suporte@EMPRESA.COM  ", "sub_type": "RuleMailCollector"}
    ]
    mock_mail_rule_functions["list_rules"].side_effect = _rules_by_side(source, target)

    assert migrate(_rule_args()) == 0

    mock_mail_rule_functions["fetch_bundle"].assert_not_called()
    assert "skipped=1" in capsys.readouterr().out


def test_migrate_recreate_existing_nao_ignora(
    mock_mail_rule_functions, rules_mail_collector_source, rules_target_existing
):
    source = [rules_mail_collector_source[0]]
    target = [rules_target_existing[1]]
    mock_mail_rule_functions["list_rules"].side_effect = _rules_by_side(source, target)

    assert migrate(_rule_args(recreate_existing=True)) == 0

    assert mock_mail_rule_functions["fetch_bundle"].call_count == 1


def test_migrate_dry_run_mapeia_payload_e_nao_grava(
    mock_mail_rule_functions,
    rules_mail_collector_source,
    rule_criteria_source,
    rule_actions_source,
    rule_field_maps,
    rule_child_field_maps_groups,
    capsys,
):
    source = [rules_mail_collector_source[0]]
    mock_mail_rule_functions["list_rules"].side_effect = _rules_by_side(source, [])
    mock_mail_rule_functions["fetch_bundle"].return_value = _bundle(
        rules_mail_collector_source[0],
        rule_criteria_source["51"],
        rule_actions_source["51"],
    )
    mock_mail_rule_functions["parse_json"].side_effect = [
        rule_field_maps,
        rule_child_field_maps_groups,
    ]

    assert migrate(_rule_args()) == 0

    mock_mail_rule_functions["add"].assert_not_called()
    mock_mail_rule_functions["add_subitem"].assert_not_called()
    out = capsys.readouterr().out
    assert "Modo: dry-run" in out
    match = re.search(r"CREATE .*?: rule=(\{.*\}) criteria=", out)
    assert match is not None
    assert json.loads(match.group(1)) == _expected_rule_payload_51()
    assert "criteria=2 actions=3" in out
    assert "Resumo -> created=1 skipped=0 errors=0" in out


def test_migrate_execute_grava_regra_criterios_e_acoes_com_payloads_traduzidos(
    mock_mail_rule_functions,
    rules_mail_collector_source,
    rule_criteria_source,
    rule_actions_source,
    rule_field_maps,
    rule_child_field_maps_groups_50,
    capsys,
):
    source = [rules_mail_collector_source[0]]
    mock_mail_rule_functions["list_rules"].side_effect = _rules_by_side(source, [])
    mock_mail_rule_functions["fetch_bundle"].return_value = _bundle(
        rules_mail_collector_source[0],
        rule_criteria_source["51"],
        rule_actions_source["51"],
    )
    mock_mail_rule_functions["parse_json"].side_effect = [
        rule_field_maps,
        rule_child_field_maps_groups_50,
    ]
    mock_mail_rule_functions["add"].return_value = {"id": "9001"}

    assert migrate(_rule_args(execute=True)) == 0

    mock_mail_rule_functions["add"].assert_called_once_with(
        "target_session_token", "Rule", _expected_rule_payload_51()
    )
    assert mock_mail_rule_functions["add_subitem"].call_args_list == [
        call(
            "target_session_token", "Rule", 9001, "RuleCriteria",
            {"criteria": "from", "condition": "0", "pattern": "@suporte.empresa.com", "field": "from"},
        ),
        call(
            "target_session_token", "Rule", 9001, "RuleCriteria",
            {"criteria": "subject", "condition": "1", "pattern": "[URGENTE]", "field": "subject"},
        ),
        call(
            "target_session_token", "Rule", 9001, "RuleAction",
            {"action_type": "assign_category", "field": "categories_id", "value": "20"},
        ),
        call(
            "target_session_token", "Rule", 9001, "RuleAction",
            {"action_type": "assign_group", "field": "groups_id", "value": "5000"},
        ),
        call(
            "target_session_token", "Rule", 9001, "RuleAction",
            {"action_type": "assign_priority", "field": "priority", "value": "5"},
        ),
    ]
    out = capsys.readouterr().out
    assert "Modo: execucao" in out
    assert "CREATE Coletor emails suporte@empresa.com: novo id=9001 criteria=2 actions=3" in out
    assert "Resumo -> created=1 skipped=0 errors=0" in out


def test_migrate_execute_mapa_de_filhos_traduz_value_sem_olhar_tipo_de_acao(
    mock_mail_rule_functions,
    rules_mail_collector_source,
    rule_field_maps,
    rule_child_field_maps_groups,
):
    """O mapa de filhos é aplicado ao campo 'value' sem diferenciar grupo de prioridade."""
    source = [rules_mail_collector_source[0]]
    mock_mail_rule_functions["list_rules"].side_effect = _rules_by_side(source, [])
    mock_mail_rule_functions["fetch_bundle"].return_value = _bundle(
        rules_mail_collector_source[0],
        [],
        [{"action_type": "assign_priority", "field": "priority", "value": "5"}],
    )
    mock_mail_rule_functions["parse_json"].side_effect = [
        rule_field_maps,
        rule_child_field_maps_groups,
    ]

    assert migrate(_rule_args(execute=True)) == 0

    payload = mock_mail_rule_functions["add_subitem"].call_args.args[4]
    assert payload == {"action_type": "assign_priority", "field": "priority", "value": "500"}


def test_migrate_execute_traduz_value_com_mapa_de_filhos_de_categorias(
    mock_mail_rule_functions,
    rules_mail_collector_source,
    rule_actions_source,
    rule_field_maps,
    rule_child_field_maps_categories,
):
    source = [rules_mail_collector_source[1]]
    mock_mail_rule_functions["list_rules"].side_effect = _rules_by_side(source, [])
    mock_mail_rule_functions["fetch_bundle"].return_value = _bundle(
        rules_mail_collector_source[1], [], rule_actions_source["52"]
    )
    mock_mail_rule_functions["parse_json"].side_effect = [
        rule_field_maps,
        rule_child_field_maps_categories,
    ]

    assert migrate(_rule_args(execute=True)) == 0

    payload = mock_mail_rule_functions["add_subitem"].call_args.args[4]
    assert payload == {"action_type": "assign_category", "field": "categories_id", "value": "3000"}


def test_migrate_execute_aplica_mapa_do_campo_da_regra_principal(
    mock_mail_rule_functions,
    rules_mail_collector_source,
    rule_child_field_maps_categories,
):
    """rule_maps traduz entities_id da regra; child_maps seguem separados."""
    regra = {**rules_mail_collector_source[0], "entities_id": "2"}
    mock_mail_rule_functions["list_rules"].side_effect = _rules_by_side([regra], [])
    mock_mail_rule_functions["fetch_bundle"].return_value = _bundle(
        regra,
        [],
        [
            {
                "id": "400", "rules_id": "51", "action_type": "assign_category",
                "field": "categories_id", "value": "30",
            },
        ],
    )
    mock_mail_rule_functions["parse_json"].side_effect = [
        {"entities_id": {"2": "2000"}},
        rule_child_field_maps_categories,
    ]

    assert migrate(_rule_args(execute=True)) == 0

    rule_payload = mock_mail_rule_functions["add"].call_args.args[2]
    assert rule_payload["entities_id"] == "2000"

    child_payload = mock_mail_rule_functions["add_subitem"].call_args.args[4]
    assert child_payload["value"] == "3000"


def test_migrate_execute_descarta_filhos_com_payload_vazio(
    mock_mail_rule_functions, rules_mail_collector_source, capsys
):
    source = [rules_mail_collector_source[0]]
    mock_mail_rule_functions["list_rules"].side_effect = _rules_by_side(source, [])
    mock_mail_rule_functions["fetch_bundle"].return_value = _bundle(
        rules_mail_collector_source[0],
        [
            {"id": "200", "rules_id": "51"},
            {"criteria": "priority", "condition": "0", "pattern": "5", "field": "priority"},
        ],
        [{"id": "400", "rules_id": "51", "date_mod": "2024-01-01"}],
    )

    assert migrate(_rule_args(execute=True)) == 0

    assert mock_mail_rule_functions["add_subitem"].call_args_list == [
        call(
            "target_session_token", "Rule", 9001, "RuleCriteria",
            {"criteria": "priority", "condition": "0", "pattern": "5", "field": "priority"},
        ),
    ]
    out = capsys.readouterr().out
    assert "criteria=2 actions=1" in out
    assert "Resumo -> created=1 skipped=0 errors=0" in out


def test_migrate_forca_subtype_informado_na_regra_e_na_listagem(
    mock_mail_rule_functions, rules_mail_collector_source, capsys
):
    source = [rules_mail_collector_source[0]]
    mock_mail_rule_functions["list_rules"].side_effect = _rules_by_side(source, [])
    mock_mail_rule_functions["fetch_bundle"].return_value = _bundle(
        rules_mail_collector_source[0], [], []
    )

    assert migrate(_rule_args(rule_subtype="RuleMailCollectorCustom")) == 0

    assert [c.args[2] for c in mock_mail_rule_functions["list_rules"].call_args_list] == [
        "RuleMailCollectorCustom",
        "RuleMailCollectorCustom",
    ]
    out = capsys.readouterr().out
    match = re.search(r"CREATE .*?: rule=(\{.*\}) criteria=", out)
    assert match is not None
    assert json.loads(match.group(1))["sub_type"] == "RuleMailCollectorCustom"


def test_migrate_compara_regras_sem_nome_como_string_none(
    mock_mail_rule_functions, capsys
):
    source = [{"id": "51"}]
    target = [{"id": "300"}]
    mock_mail_rule_functions["list_rules"].side_effect = _rules_by_side(source, target)

    assert migrate(_rule_args()) == 0

    mock_mail_rule_functions["fetch_bundle"].assert_not_called()
    out = capsys.readouterr().out
    assert "SKIP  --  id=51: ja existe no destino" in out
    assert "Resumo -> created=0 skipped=1 errors=0" in out


def test_migrate_nao_confunde_nome_ausente_com_nome_vazio(
    mock_mail_rule_functions, capsys
):
    source = [{"id": "51"}]
    target = [{"id": "300", "name": ""}]
    mock_mail_rule_functions["list_rules"].side_effect = _rules_by_side(source, target)

    assert migrate(_rule_args()) == 0

    assert mock_mail_rule_functions["fetch_bundle"].call_count == 1
    out = capsys.readouterr().out
    assert "SKIP" not in out
    assert "created=1" in out


def test_migrate_erro_ao_buscar_bundle_nao_cria_regra(
    mock_mail_rule_functions, rules_mail_collector_source, capsys
):
    source = [rules_mail_collector_source[0]]
    mock_mail_rule_functions["list_rules"].side_effect = _rules_by_side(source, [])
    mock_mail_rule_functions["fetch_bundle"].side_effect = RuntimeError("bundle falhou")

    assert migrate(_rule_args(execute=True)) == 1

    mock_mail_rule_functions["add"].assert_not_called()
    mock_mail_rule_functions["add_subitem"].assert_not_called()
    out = capsys.readouterr().out
    assert "ERROR  Coletor emails suporte@empresa.com : bundle falhou" in out
    assert "Resumo -> created=0 skipped=0 errors=1" in out


def test_migrate_erro_ao_criar_regra_nao_grava_filhos(
    mock_mail_rule_functions,
    rules_mail_collector_source,
    rule_criteria_source,
    rule_actions_source,
    capsys,
):
    source = [rules_mail_collector_source[0]]
    mock_mail_rule_functions["list_rules"].side_effect = _rules_by_side(source, [])
    mock_mail_rule_functions["fetch_bundle"].return_value = _bundle(
        rules_mail_collector_source[0],
        rule_criteria_source["51"],
        rule_actions_source["51"],
    )
    mock_mail_rule_functions["add"].side_effect = PermissionError("sem permissao")

    assert migrate(_rule_args(execute=True)) == 1

    mock_mail_rule_functions["add_subitem"].assert_not_called()
    out = capsys.readouterr().out
    assert "ERROR  Coletor emails suporte@empresa.com : sem permissao" in out
    assert "Resumo -> created=0 skipped=0 errors=1" in out


def test_migrate_retorno_de_criacao_sem_id_e_tratado_como_erro(
    mock_mail_rule_functions, rules_mail_collector_source, capsys
):
    source = [rules_mail_collector_source[0]]
    mock_mail_rule_functions["list_rules"].side_effect = _rules_by_side(source, [])
    mock_mail_rule_functions["fetch_bundle"].return_value = _bundle(
        rules_mail_collector_source[0], [], []
    )
    mock_mail_rule_functions["add"].return_value = {}

    assert migrate(_rule_args(execute=True)) == 1

    mock_mail_rule_functions["add_subitem"].assert_not_called()
    out = capsys.readouterr().out
    assert "ERROR  Coletor emails suporte@empresa.com : 'id'" in out
    assert "Resumo -> created=0 skipped=0 errors=1" in out


def test_migrate_erro_ao_gravar_criterios_usa_mensagem_generica(
    mock_mail_rule_functions,
    rules_mail_collector_source,
    rule_criteria_source,
    rule_actions_source,
    capsys,
):
    source = [rules_mail_collector_source[0]]
    mock_mail_rule_functions["list_rules"].side_effect = _rules_by_side(source, [])
    mock_mail_rule_functions["fetch_bundle"].return_value = _bundle(
        rules_mail_collector_source[0],
        rule_criteria_source["51"],
        rule_actions_source["51"],
    )
    mock_mail_rule_functions["add_subitem"].side_effect = [None, RuntimeError("falhou criterio")]

    assert migrate(_rule_args(execute=True)) == 1

    assert mock_mail_rule_functions["add_subitem"].call_count == 2
    out = capsys.readouterr().out
    assert "ERROR  Coletor emails suporte@empresa.com : falhou criterio" in out
    assert "regra criada no destino" not in out
    assert "Resumo -> created=0 skipped=0 errors=1" in out


def test_migrate_erro_ao_gravar_acoes_usa_mensagem_generica(
    mock_mail_rule_functions,
    rules_mail_collector_source,
    rule_criteria_source,
    rule_actions_source,
    capsys,
):
    source = [rules_mail_collector_source[0]]
    mock_mail_rule_functions["list_rules"].side_effect = _rules_by_side(source, [])
    mock_mail_rule_functions["fetch_bundle"].return_value = _bundle(
        rules_mail_collector_source[0],
        rule_criteria_source["51"],
        rule_actions_source["51"],
    )
    mock_mail_rule_functions["add_subitem"].side_effect = [None, None, RuntimeError("falhou acao")]

    assert migrate(_rule_args(execute=True)) == 1

    assert mock_mail_rule_functions["add_subitem"].call_count == 3
    out = capsys.readouterr().out
    assert "ERROR  Coletor emails suporte@empresa.com : falhou acao" in out
    assert "regra criada no destino" not in out
    assert "Resumo -> created=0 skipped=0 errors=1" in out


def test_migrate_continua_apos_erro_e_retorna_um(
    mock_mail_rule_functions, rules_mail_collector_source, capsys
):
    source = list(rules_mail_collector_source)
    mock_mail_rule_functions["list_rules"].side_effect = _rules_by_side(source, [])
    mock_mail_rule_functions["fetch_bundle"].side_effect = [
        RuntimeError("falha na regra 51"),
        _bundle(rules_mail_collector_source[1], [], []),
    ]

    assert migrate(_rule_args(execute=True)) == 1

    assert mock_mail_rule_functions["add"].call_count == 1
    assert mock_mail_rule_functions["add"].call_args.args[2]["name"] == "Coletor emails TI"
    out = capsys.readouterr().out
    assert "ERROR  Coletor emails suporte@empresa.com : falha na regra 51" in out
    assert "CREATE Coletor emails TI" in out
    assert "Resumo -> created=1 skipped=0 errors=1" in out


def test_migrate_falha_no_init_do_target_encerra_sessoes(mock_mail_rule_functions):
    def _init(side):
        if side == "target":
            raise RuntimeError("target fora")
        return f"{side}_session_token"

    mock_mail_rule_functions["init"].side_effect = _init

    with pytest.raises(RuntimeError, match="target fora"):
        migrate(_rule_args())

    mock_mail_rule_functions["list_rules"].assert_not_called()
    assert mock_mail_rule_functions["kill"].call_args_list == [
        call("target", None),
        call("source", "source_session_token"),
    ]


def test_migrate_falha_no_init_da_source_nao_encerra_sessoes(mock_mail_rule_functions):
    mock_mail_rule_functions["init"].side_effect = RuntimeError("source fora")

    with pytest.raises(RuntimeError, match="source fora"):
        migrate(_rule_args())

    mock_mail_rule_functions["kill"].assert_not_called()


def test_migrate_falha_ao_listar_origem_encerra_target_e_source(mock_mail_rule_functions):
    mock_mail_rule_functions["list_rules"].side_effect = RuntimeError("falhou origem")

    with pytest.raises(RuntimeError, match="falhou origem"):
        migrate(_rule_args())

    mock_mail_rule_functions["list_rules"].assert_called_once_with(
        "source", "source_session_token", "RuleMailCollector"
    )
    assert mock_mail_rule_functions["kill"].call_args_list == [
        call("target", "target_session_token"),
        call("source", "source_session_token"),
    ]


def test_migrate_falha_ao_listar_destino_encerra_target_e_source(mock_mail_rule_functions):
    def _list_rules(side, session_token, subtype):
        if side == "target":
            raise PermissionError("falhou destino")
        return []

    mock_mail_rule_functions["list_rules"].side_effect = _list_rules

    with pytest.raises(PermissionError, match="falhou destino"):
        migrate(_rule_args())

    assert mock_mail_rule_functions["list_rules"].call_args_list == [
        call("source", "source_session_token", "RuleMailCollector"),
        call("target", "target_session_token", "RuleMailCollector"),
    ]
    assert mock_mail_rule_functions["kill"].call_args_list == [
        call("target", "target_session_token"),
        call("source", "source_session_token"),
    ]


def test_migrate_falha_ao_parsear_mapas_nao_abre_sessoes(mock_mail_rule_functions):
    mock_mail_rule_functions["parse_json"].side_effect = ValueError("json invalido")

    with pytest.raises(ValueError, match="json invalido"):
        migrate(_rule_args())

    mock_mail_rule_functions["init"].assert_not_called()
    mock_mail_rule_functions["kill"].assert_not_called()


# =============================================================================
# TESTES: build_parser()
# =============================================================================

def test_build_parser_defaults_do_inspect():
    args = build_parser().parse_args(["inspect"])

    assert args.command == "inspect"
    assert args.env_file == ".env"
    assert args.side == "both"
    assert args.sample_limit == 5
    assert args.rule_subtype == "RuleMailCollector"


def test_build_parser_defaults_do_migrate():
    args = build_parser().parse_args(["migrate"])

    assert args.command == "migrate"
    assert args.env_file == ".env"
    assert args.rule_subtype == "RuleMailCollector"
    assert args.execute is False
    assert args.recreate_existing is False


def test_build_parser_converte_sample_limit_para_inteiro():
    args = build_parser().parse_args(["inspect", "--sample-limit", "2"])

    assert args.sample_limit == 2
    assert isinstance(args.sample_limit, int)


def test_build_parser_aceita_opcoes_personalizadas():
    args = build_parser().parse_args(
        [
            "--env-file", ".env",
            "migrate",
            "--rule-subtype", "RuleMailCollectorCustom",
            "--execute",
            "--recreate-existing",
        ]
    )

    assert args.env_file == ".env"
    assert args.rule_subtype == "RuleMailCollectorCustom"
    assert args.execute is True
    assert args.recreate_existing is True


def test_build_parser_inspect_aceita_lado_e_subtype():
    args = build_parser().parse_args(
        [
            "inspect",
            "--side", "target",
            "--sample-limit", "3",
            "--rule-subtype", "RuleMailCollectorCustom",
        ]
    )

    assert args.side == "target"
    assert args.sample_limit == 3
    assert args.rule_subtype == "RuleMailCollectorCustom"


@pytest.mark.parametrize(
    "argv",
    [
        [],
        ["inspect", "--side", "origem"],
        ["inspect", "--sample-limit", "dois"],
    ],
)
def test_build_parser_rejeita_entrada_invalida(argv):
    with pytest.raises(SystemExit) as exc:
        build_parser().parse_args(argv)

    assert exc.value.code == 2


# =============================================================================
# TESTES: main()
# =============================================================================

def test_main_inspect_ambos_inspeciona_source_e_target(monkeypatch, mock_mail_rule_functions):
    monkeypatch.setattr("sys.argv", ["prog", "inspect"])

    assert main() == 0

    assert mock_mail_rule_functions["inspect_side"].call_args_list == [
        call("source", 5, "RuleMailCollector"),
        call("target", 5, "RuleMailCollector"),
    ]


def test_main_inspect_lado_unico_com_opcoes(monkeypatch, mock_mail_rule_functions):
    monkeypatch.setattr(
        "sys.argv",
        [
            "prog", "inspect",
            "--side", "target",
            "--sample-limit", "2",
            "--rule-subtype", "RuleMailCollectorCustom",
        ],
    )

    assert main() == 0

    mock_mail_rule_functions["inspect_side"].assert_called_once_with(
        "target", 2, "RuleMailCollectorCustom"
    )


def test_main_migrate_dry_run_delega_para_migrate(monkeypatch, mock_mail_rule_functions):
    monkeypatch.setattr("sys.argv", ["prog", "migrate"])
    mock_mail_rule_functions["migrate"].return_value = 0

    assert main() == 0

    args = mock_mail_rule_functions["migrate"].call_args.args[0]
    assert args.command == "migrate"
    assert args.rule_subtype == "RuleMailCollector"
    assert args.execute is False
    assert args.recreate_existing is False


def test_main_migrate_execute_retorna_codigo_da_migracao(monkeypatch, mock_mail_rule_functions):
    monkeypatch.setattr(
        "sys.argv", ["prog", "migrate", "--execute", "--recreate-existing"]
    )
    mock_mail_rule_functions["migrate"].return_value = 1

    assert main() == 1

    args = mock_mail_rule_functions["migrate"].call_args.args[0]
    assert args.execute is True
    assert args.recreate_existing is True


def test_main_env_file_invalido_encerra_antes_de_inspecionar(
    monkeypatch, mock_mail_rule_functions
):
    monkeypatch.setattr("sys.argv", ["prog", "--env-file", "outro.env", "inspect"])

    with pytest.raises(SystemExit) as exc:
        main()

    assert exc.value.code == 2
    mock_mail_rule_functions["inspect_side"].assert_not_called()
    mock_mail_rule_functions["migrate"].assert_not_called()



