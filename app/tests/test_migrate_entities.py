import argparse

import pytest
from unittest.mock import call, patch

from app.migrations.migrate_entities import build_parser, inspect_side, main, migrate
from app.serializer.entity_sanitize_payload import sanatize_payload as real_sanatize_payload


def _entity_args(**overrides):
    values = {
        "itemtype": "Entity",
        "range_size": 100,
        "fields": "name,comment",
        "update_existing": False,
        "skip_root": True,
        "execute": False,
    }
    values.update(overrides)
    return argparse.Namespace(**values)


def _source_item(entity_id, name, parent, level, **extra):
    item = {
        "id": str(entity_id),
        "name": name,
        "entities_id": str(parent),
        "level": str(level),
    }
    item.update(extra)
    return item


def _serialized_ids(mock_sanatize):
    return [str(call_args.args[0].get("id")) for call_args in mock_sanatize.call_args_list]


def _serializer_parent_ids(mock_sanatize):
    return [call_args.args[2] for call_args in mock_sanatize.call_args_list]


# =============================================================================
# TESTES: inspect_side()
# =============================================================================

def test_inspect_side_lista_amostra_e_encerra_sessao(mock_glpi_functions, entities_source, capsys):
    mock_glpi_functions["list"].return_value = entities_source

    inspect_side("source", "Entity", 100, 2)

    mock_glpi_functions["init"].assert_called_once_with("source")
    mock_glpi_functions["list"].assert_called_once_with(
        "source", "source_session_token", "Entity", range_size=100
    )
    mock_glpi_functions["kill"].assert_called_once_with("source", "source_session_token")

    saida = capsys.readouterr().out
    assert "[source] Entity: 5 item(s)" in saida
    assert saida.count("  - ") == 2
    assert "id=0" in saida
    assert "id=2" in saida
    assert "id=3" not in saida


def test_inspect_side_encerra_sessao_quando_listagem_falha(mock_glpi_functions):
    mock_glpi_functions["list"].side_effect = RuntimeError("falha ao listar")

    with pytest.raises(RuntimeError, match="falha ao listar"):
        inspect_side("target", "Entity", 100, 5)

    mock_glpi_functions["init"].assert_called_once_with("target")
    mock_glpi_functions["kill"].assert_called_once_with("target", "target_session_token")


def test_inspect_side_sem_itens_exibe_saida_vazia(mock_glpi_functions, capsys):
    mock_glpi_functions["list"].return_value = []

    inspect_side("target", "Entity", 100, 5)

    mock_glpi_functions["kill"].assert_called_once_with("target", "target_session_token")

    saida = capsys.readouterr().out
    assert "[target] Entity: 0 item(s)" in saida
    assert "  - " not in saida


def test_inspect_side_propaga_falha_init_sem_encerrar_sessao(mock_glpi_functions):
    mock_glpi_functions["init"].side_effect = RuntimeError("falha ao abrir sessao")

    with pytest.raises(RuntimeError, match="falha ao abrir sessao"):
        inspect_side("source", "Entity", 100, 5)

    assert mock_glpi_functions["kill"].call_count == 0
    assert mock_glpi_functions["list"].call_count == 0


# =============================================================================
# TESTES: migrate() - DRY-RUN
# =============================================================================

def test_migrate_dry_run_resumo_e_sem_escritas(mock_glpi_functions, entities_source, entities_target, capsys):
    mock_glpi_functions["list"].side_effect = [entities_source, entities_target]

    resultado = migrate(_entity_args(fields="name,comment"))

    assert resultado == 0
    assert mock_glpi_functions["add"].call_count == 0
    assert mock_glpi_functions["upd"].call_count == 0
    mock_glpi_functions["init"].assert_has_calls([call("source"), call("target")])
    mock_glpi_functions["parse_csv"].assert_called_once_with(
        "name,comment", ["name", "comment", "is_recursive"]
    )
    mock_glpi_functions["kill"].assert_has_calls([
        call("target", "target_session_token"),
        call("source", "source_session_token"),
    ])
    saida = capsys.readouterr().out
    assert "Modo: dry-run" in saida
    assert "Resumo -> created=2 updated=0 skipped=3" in saida


def test_migrate_dry_run_mapeia_raiz_e_existentes_para_serializer(
    mock_glpi_functions, entities_source, entities_target
):
    mock_glpi_functions["list"].side_effect = [entities_source, entities_target]

    with patch(
        "app.migrations.migrate_entities.sanatize_payload",
        wraps=real_sanatize_payload,
    ) as mock_sanatize:
        assert migrate(_entity_args()) == 0

    assert _serializer_parent_ids(mock_sanatize) == [0, 0, 200, 200]
    assert _serialized_ids(mock_sanatize) == ["5", "2", "4", "3"]
    assert "0" not in _serialized_ids(mock_sanatize)
    assert mock_glpi_functions["add"].call_count == 0
    assert mock_glpi_functions["upd"].call_count == 0


def test_migrate_dry_run_sem_skip_root_cria_raiz_com_id_provisorio(mock_glpi_functions):
    raiz = _source_item(0, "Root entity", 0, 0)
    filho = _source_item(2, "TI", 0, 1)
    mock_glpi_functions["list"].side_effect = [
        [filho, raiz],
        [{"id": "77", "name": "Outra", "entities_id": "0", "level": "0"}],
    ]

    with patch(
        "app.migrations.migrate_entities.sanatize_payload",
        wraps=real_sanatize_payload,
    ) as mock_sanatize:
        assert migrate(_entity_args(skip_root=False)) == 0

    assert _serialized_ids(mock_sanatize) == ["0", "2"]
    assert _serializer_parent_ids(mock_sanatize) == [0, -1]
    assert mock_glpi_functions["add"].call_count == 0
    assert mock_glpi_functions["upd"].call_count == 0


def test_migrate_dry_run_hierarquia_desordenada_usa_pai_provisorio(mock_glpi_functions):
    suporte = _source_item(3, "Suporte", 2, 2)
    ti = _source_item(2, "TI", 0, 1)
    mock_glpi_functions["list"].side_effect = [
        [suporte, ti],
        [{"id": "0", "name": "Root entity", "entities_id": "0", "level": "0"}],
    ]

    with patch(
        "app.migrations.migrate_entities.sanatize_payload",
        wraps=real_sanatize_payload,
    ) as mock_sanatize:
        assert migrate(_entity_args()) == 0

    assert _serialized_ids(mock_sanatize) == ["2", "3"]
    assert _serializer_parent_ids(mock_sanatize) == [0, -3]
    assert mock_glpi_functions["add"].call_count == 0
    assert mock_glpi_functions["upd"].call_count == 0


def test_migrate_dry_run_atualizacao_nao_escreve(mock_glpi_functions, capsys):
    mock_glpi_functions["list"].side_effect = [
        [_source_item(2, "TI", 0, 1, comment="Novo")],
        [{"id": "200", "name": "TI", "entities_id": "0", "level": "1", "comment": "Antigo"}],
    ]

    assert migrate(_entity_args(update_existing=True)) == 0

    assert mock_glpi_functions["upd"].call_count == 0
    assert mock_glpi_functions["add"].call_count == 0
    saida = capsys.readouterr().out
    assert "UPDATE" in saida
    assert "Resumo -> created=0 updated=1 skipped=0" in saida


# =============================================================================
# TESTES: migrate() - EXECUTE
# =============================================================================

def test_migrate_execute_cria_com_payload_e_mapeia_filho_para_id_retornado(mock_glpi_functions):
    mock_glpi_functions["list"].side_effect = [
        [_source_item(3, "Suporte", 2, 2), _source_item(2, "TI", 0, 1)],
        [{"id": "0", "name": "Root entity", "entities_id": "0", "level": "0"}],
    ]
    mock_glpi_functions["parse_csv"].return_value = ["name"]
    mock_glpi_functions["add"].side_effect = [{"id": "300"}, {"id": "301"}]

    assert migrate(_entity_args(execute=True)) == 0

    assert mock_glpi_functions["add"].call_count == 2
    mock_glpi_functions["add"].assert_has_calls([
        call("target_session_token", "Entity", {"name": "TI", "entities_id": 0}),
        call("target_session_token", "Entity", {"name": "Suporte", "entities_id": 300}),
    ])
    assert mock_glpi_functions["upd"].call_count == 0


def test_migrate_execute_atualiza_existente_por_mesmo_nome(mock_glpi_functions, capsys):
    mock_glpi_functions["list"].side_effect = [
        [_source_item(2, "TI", 0, 1, comment="Novo")],
        [{"id": "200", "name": "TI", "entities_id": "0", "level": "1", "comment": "Antigo"}],
    ]

    assert migrate(_entity_args(update_existing=True, execute=True)) == 0

    mock_glpi_functions["upd"].assert_called_once_with(
        "target_session_token", "Entity", 200, {"comment": "Novo"}
    )
    assert mock_glpi_functions["add"].call_count == 0
    assert "Resumo -> created=0 updated=1 skipped=0" in capsys.readouterr().out


def test_migrate_execute_skip_quando_sem_diferencas(mock_glpi_functions):
    mock_glpi_functions["list"].side_effect = [
        [_source_item(2, "TI", 0, 1, comment="Mesmo")],
        [{"id": "200", "name": "TI", "entities_id": "0", "level": "1", "comment": "Mesmo"}],
    ]

    assert migrate(_entity_args(update_existing=True, execute=True)) == 0

    assert mock_glpi_functions["upd"].call_count == 0
    assert mock_glpi_functions["add"].call_count == 0


def test_migrate_execute_skip_existente_sem_update_existing(mock_glpi_functions):
    mock_glpi_functions["list"].side_effect = [
        [_source_item(2, "TI", 0, 1, comment="Novo")],
        [{"id": "200", "name": "TI", "entities_id": "0", "level": "1", "comment": "Antigo"}],
    ]

    assert migrate(_entity_args(execute=True)) == 0

    assert mock_glpi_functions["upd"].call_count == 0
    assert mock_glpi_functions["add"].call_count == 0


# =============================================================================
# TESTES: duplicadas e origem vazia
# =============================================================================

def test_migrate_dry_run_duplicadas_cria_uma_e_pula_repetida(mock_glpi_functions, capsys):
    mock_glpi_functions["list"].side_effect = [
        [_source_item(2, "TI", 0, 1), _source_item(6, "TI", 0, 1)],
        [{"id": "0", "name": "Root entity", "entities_id": "0", "level": "0"}],
    ]

    with patch(
        "app.migrations.migrate_entities.sanatize_payload",
        wraps=real_sanatize_payload,
    ) as mock_sanatize:
        assert migrate(_entity_args()) == 0

    assert _serializer_parent_ids(mock_sanatize) == [0, 0]
    assert mock_glpi_functions["add"].call_count == 0
    assert mock_glpi_functions["upd"].call_count == 0
    assert "Resumo -> created=1 updated=0 skipped=1" in capsys.readouterr().out


def test_migrate_origem_vazia(mock_glpi_functions):
    mock_glpi_functions["list"].side_effect = [
        [],
        [{"id": "0", "name": "Root entity", "entities_id": "0", "level": "0"}],
    ]

    assert migrate(_entity_args()) == 0

    assert mock_glpi_functions["add"].call_count == 0
    assert mock_glpi_functions["upd"].call_count == 0
    mock_glpi_functions["kill"].assert_has_calls([
        call("target", "target_session_token"),
        call("source", "source_session_token"),
    ])


# =============================================================================
# TESTES: correspondência por nome normalizado e pai
# =============================================================================

def test_migrate_correspondencia_ignora_caixa_e_espacos_no_nome(mock_glpi_functions, capsys):
    mock_glpi_functions["list"].side_effect = [
        [_source_item(2, "  TI  ", 0, 1, comment="Novo")],
        [{"id": "200", "name": "ti", "entities_id": "0", "level": "1", "comment": "Antigo"}],
    ]

    assert migrate(_entity_args(update_existing=True, execute=True)) == 0

    mock_glpi_functions["upd"].assert_called_once_with(
        "target_session_token", "Entity", 200,
        {"name": "  TI  ", "comment": "Novo"},
    )
    assert mock_glpi_functions["add"].call_count == 0
    assert "Resumo -> created=0 updated=1 skipped=0" in capsys.readouterr().out


def test_migrate_nao_associa_mesmo_nome_em_outro_pai(mock_glpi_functions, capsys):
    mock_glpi_functions["list"].side_effect = [
        [_source_item(2, "TI", 0, 1), _source_item(3, "Suporte", 2, 2)],
        [
            {"id": "0", "name": "Root entity", "entities_id": "0", "level": "0"},
            {"id": "200", "name": "TI", "entities_id": "0", "level": "1"},
            {"id": "201", "name": "RH", "entities_id": "0", "level": "1"},
            {"id": "300", "name": "Suporte", "entities_id": "201", "level": "2"},
        ],
    ]

    with patch(
        "app.migrations.migrate_entities.sanatize_payload",
        wraps=real_sanatize_payload,
    ) as mock_sanatize:
        assert migrate(_entity_args()) == 0

    assert _serialized_ids(mock_sanatize) == ["2", "3"]
    assert _serializer_parent_ids(mock_sanatize) == [0, 200]
    assert mock_glpi_functions["add"].call_count == 0
    assert mock_glpi_functions["upd"].call_count == 0
    assert "Resumo -> created=1 updated=0 skipped=1" in capsys.readouterr().out


# =============================================================================
# TESTES: raiz do destino
# =============================================================================

def test_migrate_target_root_configurado_chega_ao_serializer(mock_glpi_functions, monkeypatch, capsys):
    monkeypatch.setattr("app.config.settings.TARGET_ENTITY_ROOT_ID", "999")
    mock_glpi_functions["list"].side_effect = [
        [_source_item(2, "TI", 0, 1)],
        [{"id": "0", "name": "Root entity", "entities_id": "0", "level": "0"}],
    ]

    with patch(
        "app.migrations.migrate_entities.sanatize_payload",
        wraps=real_sanatize_payload,
    ) as mock_sanatize:
        assert migrate(_entity_args()) == 0

    assert _serializer_parent_ids(mock_sanatize) == [999]
    saida = capsys.readouterr().out
    assert "TARGET_ENTITY_ROOT_ID: 999" in saida
    assert "Resumo -> created=1 updated=0 skipped=0" in saida


def test_migrate_sem_configuracao_usa_raiz_zero_do_destino(mock_glpi_functions, monkeypatch):
    monkeypatch.setattr("app.config.settings.TARGET_ENTITY_ROOT_ID", "")
    mock_glpi_functions["list"].side_effect = [
        [_source_item(2, "TI", 0, 1)],
        [{"id": "0", "name": "Root entity", "entities_id": "0", "level": "0"}],
    ]

    with patch(
        "app.migrations.migrate_entities.sanatize_payload",
        wraps=real_sanatize_payload,
    ) as mock_sanatize:
        assert migrate(_entity_args()) == 0

    assert _serializer_parent_ids(mock_sanatize) == [0]


def test_migrate_erro_quando_raiz_indeterminada(mock_glpi_functions, monkeypatch):
    monkeypatch.setattr("app.config.settings.TARGET_ENTITY_ROOT_ID", "")
    mock_glpi_functions["list"].side_effect = [
        [_source_item(2, "TI", 0, 1)],
        [{"id": "5", "name": "Outra", "entities_id": "0", "level": "1"}],
    ]

    with pytest.raises(RuntimeError, match="raiz do destino"):
        migrate(_entity_args())

    assert mock_glpi_functions["add"].call_count == 0
    assert mock_glpi_functions["upd"].call_count == 0
    mock_glpi_functions["kill"].assert_has_calls([
        call("target", "target_session_token"),
        call("source", "source_session_token"),
    ])


# =============================================================================
# TESTES: validação de itens e vínculos
# =============================================================================

def test_migrate_pula_id_ou_nome_invalido_sem_escrita(mock_glpi_functions):
    mock_glpi_functions["list"].side_effect = [
        [
            {"id": "", "name": "Invalido", "entities_id": "0", "level": "1"},
            {"id": "2", "name": "   ", "entities_id": "0", "level": "1"},
            _source_item(3, "Valido", 0, 1),
        ],
        [{"id": "0", "name": "Root entity", "entities_id": "0", "level": "0"}],
    ]

    with patch(
        "app.migrations.migrate_entities.sanatize_payload",
        wraps=real_sanatize_payload,
    ) as mock_sanatize:
        assert migrate(_entity_args()) == 0

    assert _serialized_ids(mock_sanatize) == ["3"]
    assert _serializer_parent_ids(mock_sanatize) == [0]
    assert mock_glpi_functions["add"].call_count == 0
    assert mock_glpi_functions["upd"].call_count == 0


def test_migrate_pula_filho_com_pai_nao_mapeado(mock_glpi_functions, capsys):
    mock_glpi_functions["list"].side_effect = [
        [_source_item(3, "Suporte", 999, 2)],
        [{"id": "0", "name": "Root entity", "entities_id": "0", "level": "0"}],
    ]

    with patch(
        "app.migrations.migrate_entities.sanatize_payload",
        wraps=real_sanatize_payload,
    ) as mock_sanatize:
        assert migrate(_entity_args()) == 0

    assert mock_sanatize.call_count == 0
    assert mock_glpi_functions["add"].call_count == 0
    assert "pai source id=999 ainda nao mapeado" in capsys.readouterr().out


# =============================================================================
# TESTES: falhas e encerramento de sessões
# =============================================================================

def test_migrate_falha_init_source_nao_encerra_sessoes(mock_glpi_functions):
    mock_glpi_functions["init"].side_effect = RuntimeError("falha ao abrir origem")

    with pytest.raises(RuntimeError, match="falha ao abrir origem"):
        migrate(_entity_args())

    assert mock_glpi_functions["kill"].call_count == 0
    assert mock_glpi_functions["list"].call_count == 0


def test_migrate_falha_init_target_encerra_sessao_source(mock_glpi_functions):
    mock_glpi_functions["init"].side_effect = ["src_tok", RuntimeError("falha ao abrir destino")]

    with pytest.raises(RuntimeError, match="falha ao abrir destino"):
        migrate(_entity_args())

    mock_glpi_functions["kill"].assert_has_calls([
        call("target", None),
        call("source", "src_tok"),
    ])
    assert mock_glpi_functions["kill"].call_count == 2


def test_migrate_falha_list_source_encerra_sessoes(mock_glpi_functions):
    mock_glpi_functions["init"].side_effect = ["src_tok", "tgt_tok"]
    mock_glpi_functions["list"].side_effect = RuntimeError("falha ao listar origem")

    with pytest.raises(RuntimeError, match="falha ao listar origem"):
        migrate(_entity_args())

    mock_glpi_functions["kill"].assert_has_calls([
        call("target", "tgt_tok"),
        call("source", "src_tok"),
    ])
    assert mock_glpi_functions["kill"].call_count == 2


def test_migrate_falha_list_target_encerra_sessoes(mock_glpi_functions):
    mock_glpi_functions["init"].side_effect = ["src_tok", "tgt_tok"]
    mock_glpi_functions["list"].side_effect = [
        [_source_item(2, "TI", 0, 1)],
        RuntimeError("falha ao listar destino"),
    ]

    with pytest.raises(RuntimeError, match="falha ao listar destino"):
        migrate(_entity_args())

    mock_glpi_functions["kill"].assert_has_calls([
        call("target", "tgt_tok"),
        call("source", "src_tok"),
    ])
    assert mock_glpi_functions["kill"].call_count == 2


def test_migrate_falha_create_encerra_sessoes(mock_glpi_functions):
    mock_glpi_functions["list"].side_effect = [
        [_source_item(2, "TI", 0, 1)],
        [{"id": "0", "name": "Root entity", "entities_id": "0", "level": "0"}],
    ]
    mock_glpi_functions["add"].side_effect = RuntimeError("falha ao criar")

    with pytest.raises(RuntimeError, match="falha ao criar"):
        migrate(_entity_args(execute=True))

    assert mock_glpi_functions["add"].call_count == 1
    assert mock_glpi_functions["kill"].call_args_list == [
        call("target", "target_session_token"),
        call("source", "source_session_token"),
    ]


def test_migrate_falha_update_encerra_sessoes(mock_glpi_functions):
    mock_glpi_functions["list"].side_effect = [
        [_source_item(2, "TI", 0, 1, comment="Novo")],
        [{"id": "200", "name": "TI", "entities_id": "0", "level": "1", "comment": "Antigo"}],
    ]
    mock_glpi_functions["upd"].side_effect = RuntimeError("falha ao atualizar")

    with pytest.raises(RuntimeError, match="falha ao atualizar"):
        migrate(_entity_args(update_existing=True, execute=True))

    assert mock_glpi_functions["upd"].call_count == 1
    assert mock_glpi_functions["add"].call_count == 0
    assert mock_glpi_functions["kill"].call_args_list == [
        call("target", "target_session_token"),
        call("source", "source_session_token"),
    ]


@pytest.mark.parametrize(
    "resposta_invalida",
    [{}, {"id": None}, {"id": ""}, {"id": "abc"}],
    ids=["sem_id", "id_none", "id_vazio", "id_texto"],
)
def test_migrate_create_sem_id_valido_nao_mapeia_filho(mock_glpi_functions, capsys, resposta_invalida):
    mock_glpi_functions["list"].side_effect = [
        [_source_item(3, "Suporte", 2, 2), _source_item(2, "TI", 0, 1)],
        [{"id": "0", "name": "Root entity", "entities_id": "0", "level": "0"}],
    ]
    mock_glpi_functions["add"].return_value = resposta_invalida

    assert migrate(_entity_args(execute=True)) == 0

    assert mock_glpi_functions["add"].call_count == 1
    assert mock_glpi_functions["upd"].call_count == 0
    saida = capsys.readouterr().out
    assert "Resumo -> created=1 updated=0 skipped=1" in saida
    assert "pai source id=2 ainda nao mapeado" in saida


# =============================================================================
# TESTES: parâmetros de listagem e itemtype
# =============================================================================

def test_migrate_usa_range_size_na_listagem(mock_glpi_functions):
    mock_glpi_functions["list"].side_effect = [[], []]

    assert migrate(_entity_args(range_size=50)) == 0

    mock_glpi_functions["list"].assert_has_calls([
        call("source", "source_session_token", "Entity", range_size=50),
        call("target", "target_session_token", "Entity", range_size=50),
    ])


def test_migrate_itemtype_customizado(mock_glpi_functions):
    mock_glpi_functions["list"].side_effect = [
        [{"id": "10", "name": "Custom", "entities_id": "0", "level": "1"}],
        [{"id": "0", "name": "Root entity", "entities_id": "0", "level": "0"}],
    ]
    mock_glpi_functions["parse_csv"].return_value = ["name"]
    mock_glpi_functions["add"].return_value = {"id": "999"}

    assert migrate(_entity_args(itemtype="CustomType", execute=True)) == 0

    mock_glpi_functions["add"].assert_called_once_with(
        "target_session_token", "CustomType", {"name": "Custom", "entities_id": 0}
    )


# =============================================================================
# TESTES: build_parser() e main()
# =============================================================================

def test_build_parser_migrate_defaults():
    parser = build_parser()

    args = parser.parse_args(["migrate"])

    assert args.command == "migrate"
    assert args.itemtype == "Entity"
    assert args.range_size == 100
    assert args.fields is None
    assert args.update_existing is False
    assert args.skip_root is True
    assert args.execute is False


def test_build_parser_migrate_flags():
    parser = build_parser()

    args = parser.parse_args([
        "migrate",
        "--itemtype", "CustomType",
        "--range-size", "50",
        "--fields", "name,comment",
        "--update-existing",
        "--no-skip-root",
        "--execute",
    ])

    assert args.itemtype == "CustomType"
    assert args.range_size == 50
    assert args.fields == "name,comment"
    assert args.update_existing is True
    assert args.skip_root is False
    assert args.execute is True


def test_build_parser_inspect_defaults():
    parser = build_parser()

    args = parser.parse_args(["inspect"])

    assert args.command == "inspect"
    assert args.itemtype == "Entity"
    assert args.range_size == 100
    assert args.sample_limit == 10
    assert args.side == "both"


def test_build_parser_inspect_side_e_limite():
    parser = build_parser()

    args = parser.parse_args(["inspect", "--side", "source", "--sample-limit", "3"])

    assert args.side == "source"
    assert args.sample_limit == 3


def test_build_parser_exige_comando():
    parser = build_parser()

    with pytest.raises(SystemExit):
        parser.parse_args([])


def test_build_parser_converte_numeros():
    parser = build_parser()

    migrate_args = parser.parse_args(["migrate", "--range-size", "25"])
    inspect_args = parser.parse_args(
        ["inspect", "--range-size", "30", "--sample-limit", "2"]
    )

    assert migrate_args.range_size == 25
    assert isinstance(migrate_args.range_size, int)
    assert inspect_args.range_size == 30
    assert inspect_args.sample_limit == 2
    assert isinstance(inspect_args.range_size, int)
    assert isinstance(inspect_args.sample_limit, int)


@pytest.mark.parametrize(
    "argv",
    [
        ["inspect", "--side", "origem"],
        ["migrate", "--range-size", "dez"],
        ["inspect", "--sample-limit", "dez"],
    ],
)
def test_build_parser_rejeita_entrada_invalida(argv):
    parser = build_parser()

    with pytest.raises(SystemExit) as exc:
        parser.parse_args(argv)

    assert exc.value.code == 2


def test_main_inspect_source(monkeypatch):
    monkeypatch.setattr(
        "sys.argv",
        ["prog", "inspect", "--side", "source", "--range-size", "50", "--sample-limit", "2"],
    )

    with patch("app.migrations.migrate_entities.inspect_side") as mock_inspect:
        assert main() == 0

    mock_inspect.assert_called_once_with("source", "Entity", 50, 2)


def test_main_inspect_target(monkeypatch):
    monkeypatch.setattr("sys.argv", ["prog", "inspect", "--side", "target"])

    with patch("app.migrations.migrate_entities.inspect_side") as mock_inspect:
        assert main() == 0

    mock_inspect.assert_called_once_with("target", "Entity", 100, 10)


def test_main_inspect_both_chama_origem_e_destino(monkeypatch):
    monkeypatch.setattr("sys.argv", ["prog", "inspect", "--side", "both"])

    with patch("app.migrations.migrate_entities.inspect_side") as mock_inspect:
        assert main() == 0

    mock_inspect.assert_has_calls([
        call("source", "Entity", 100, 10),
        call("target", "Entity", 100, 10),
    ])
    assert mock_inspect.call_count == 2


def test_main_migrate_repassa_opcoes_e_retorna_codigo(monkeypatch):
    monkeypatch.setattr("sys.argv", ["prog", "migrate", "--execute"])

    with patch("app.migrations.migrate_entities.migrate", return_value=7) as mock_migrate:
        assert main() == 7

    args = mock_migrate.call_args.args[0]
    assert args.command == "migrate"
    assert args.execute is True
    assert args.itemtype == "Entity"
    