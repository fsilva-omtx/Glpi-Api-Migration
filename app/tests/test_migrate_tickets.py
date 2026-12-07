import argparse
import json

import pytest
from unittest.mock import call, patch

from app.migrations.migrate_tickets import (
    build_parser,
    fetch_actors,
    fetch_tickets,
    load_depara,
    main,
    map_field,
    migrate,
    save_depara,
)
from app.shared.migrates_use import (
    CREATE_FLAGS,
    MAP_ALIASES,
    TICKET_READALL,
    UPDATE_FLAGS,
)


def _ticket_args(**overrides):
    values = {
        "limit": 50,
        "start": 0,
        "order": "DESC",
        "range_size": 50,
        "depara_file": "dados/tickets_depara.json",
        "update_existing": False,
        "execute": False,
    }
    values.update(overrides)
    return argparse.Namespace(**values)


def _ticket(ticket_id, **fields):
    data = {"id": str(ticket_id), "name": f"Ticket {ticket_id}"}
    data.update(fields)
    return data


def _empty_actors():
    return {"requester": [], "assign": [], "observer": []}


def _query(start, size, order="DESC"):
    return {
        "range": f"{start}-{start + size - 1}",
        "sort": "id",
        "order": order,
        "expand_dropdowns": "false",
        "get_hateoas": "false",
    }


# =============================================================================
# TESTES: map_field()
# =============================================================================

def test_map_field_campo_sem_sufixo_id_permanece():
    assert map_field("status", "2", {"status": {"2": "3"}}, {}) == ("2", None)


def test_map_field_aplica_alias_para_users_id():
    assert map_field("users_id_recipient", "1", {"users_id": {"1": "10"}}, MAP_ALIASES) == ("10", None)


def test_map_field_aplica_alias_para_sla():
    assert map_field("slas_id_ttr", "1", {"slas_id": {"1": "100"}}, MAP_ALIASES) == ("100", None)


def test_map_field_sem_depara_devolve_original_e_campo_logico():
    assert map_field("users_id_recipient", "9", {"users_id": {"1": "10"}}, MAP_ALIASES) == ("9", "users_id")


def test_map_field_sem_mapa_registra_campo():
    assert map_field("groups_id", "5", {}, MAP_ALIASES) == ("5", "groups_id")


def test_map_field_converte_valor_int_para_chave_texto():
    assert map_field("users_id", 1, {"users_id": {"1": "10"}}, {}) == ("10", None)


def test_map_field_preserva_valor_mapeado_nao_texto():
    assert map_field("users_id", "1", {"users_id": {"1": 10}}, {}) == (10, None)


def test_map_field_ignora_campo_que_nao_termina_em_id():
    assert map_field("users_id_assign", "2", {"users_id": {"2": "20"}}, MAP_ALIASES) == ("2", None)


@pytest.mark.parametrize("valor", [None, 0, "0", ""])
def test_map_field_valores_vazios_nao_mapeiam(valor):
    assert map_field("users_id", valor, {"users_id": {"0": "10"}}, {}) == (valor, None)


# =============================================================================
# TESTES: load_depara()
# =============================================================================

def test_load_depara_arquivo_ausente_retorna_vazio(tmp_path):
    assert load_depara(str(tmp_path / "nao_existe.json")) == {}


def test_load_depara_converte_ids_para_int(tmp_path):
    arquivo = tmp_path / "depara.json"
    arquivo.write_text('{"1001": 5001, "1002": 5002}', encoding="utf-8")

    assert load_depara(str(arquivo)) == {1001: 5001, 1002: 5002}


def test_load_depara_json_invalido_propaga_erro(tmp_path):
    arquivo = tmp_path / "depara.json"
    arquivo.write_text("{invalido", encoding="utf-8")

    with pytest.raises(json.JSONDecodeError):
        load_depara(str(arquivo))


@pytest.mark.parametrize("conteudo", ['{"abc": 1}', '{"1": "abc"}'])
def test_load_depara_ids_nao_numericos_propagam_erro(tmp_path, conteudo):
    arquivo = tmp_path / "depara.json"
    arquivo.write_text(conteudo, encoding="utf-8")

    with pytest.raises(ValueError):
        load_depara(str(arquivo))


# =============================================================================
# TESTES: save_depara()
# =============================================================================

def test_save_depara_grava_ids_como_texto_ordenados(tmp_path):
    arquivo = tmp_path / "depara.json"

    save_depara(str(arquivo), {1002: 5002, 1001: 5001})

    texto = arquivo.read_text(encoding="utf-8")
    assert json.loads(texto) == {"1001": 5001, "1002": 5002}
    assert list(json.loads(texto)) == ["1001", "1002"]
    assert '\n  "1001": 5001' in texto


def test_save_depara_remove_arquivo_temporario(tmp_path):
    arquivo = tmp_path / "depara.json"

    save_depara(str(arquivo), {1001: 5001})

    assert not (tmp_path / "depara.json.tmp").exists()


def test_save_depara_sobrescreve_arquivo_existente(tmp_path):
    arquivo = tmp_path / "depara.json"
    arquivo.write_text('{"1": 2}', encoding="utf-8")

    save_depara(str(arquivo), {1001: 5001})

    assert json.loads(arquivo.read_text(encoding="utf-8")) == {"1001": 5001}


def test_save_depara_vazio(tmp_path):
    arquivo = tmp_path / "depara.json"

    save_depara(str(arquivo), {})

    assert json.loads(arquivo.read_text(encoding="utf-8")) == {}


# =============================================================================
# TESTES: fetch_tickets()
# =============================================================================

def test_fetch_tickets_pagina_unica_sem_total():
    with patch("app.migrations.migrate_tickets.send_request") as mock_send:
        mock_send.return_value = ([{"id": "1"}, {"id": "2"}], {})

        tickets, total = fetch_tickets("src_tok", _ticket_args(limit=5, range_size=5))

    assert tickets == [{"id": "1"}, {"id": "2"}]
    assert total is None
    mock_send.assert_called_once_with(
        "source", "GET", "Ticket/",
        session_token="src_tok",
        query=_query(0, 5),
    )


def test_fetch_tickets_para_em_pagina_vazia():
    with patch("app.migrations.migrate_tickets.send_request") as mock_send:
        mock_send.return_value = ([], {})

        tickets, total = fetch_tickets("src_tok", _ticket_args(limit=5, range_size=5))

    assert tickets == []
    assert total is None
    assert mock_send.call_count == 1


def test_fetch_tickets_pagina_por_total_do_content_range():
    with patch("app.migrations.migrate_tickets.send_request") as mock_send:
        mock_send.side_effect = [
            ([{"id": "1"}, {"id": "2"}], {"Content-Range": "items 0-1/4"}),
            ([{"id": "3"}, {"id": "4"}], {"Content-Range": "items 2-3/4"}),
        ]

        tickets, total = fetch_tickets("src_tok", _ticket_args(limit=4, range_size=2))

    assert [ticket["id"] for ticket in tickets] == ["1", "2", "3", "4"]
    assert total == 4
    ranges = [chamada.kwargs["query"]["range"] for chamada in mock_send.call_args_list]
    assert ranges == ["0-1", "2-3"]


def test_fetch_tickets_ultima_pagina_respeita_limite():
    with patch("app.migrations.migrate_tickets.send_request") as mock_send:
        mock_send.side_effect = [
            ([{"id": "1"}, {"id": "2"}], {"Content-Range": "items 0-1/3"}),
            ([{"id": "3"}], {"Content-Range": "items 2-2/3"}),
        ]

        tickets, total = fetch_tickets("src_tok", _ticket_args(limit=3, range_size=2))

    assert [ticket["id"] for ticket in tickets] == ["1", "2", "3"]
    assert total == 3
    ranges = [chamada.kwargs["query"]["range"] for chamada in mock_send.call_args_list]
    assert ranges == ["0-1", "2-2"]


def test_fetch_tickets_limite_do_lote_menor_que_o_total():
    with patch("app.migrations.migrate_tickets.send_request") as mock_send:
        mock_send.side_effect = [
            ([{"id": "1"}, {"id": "2"}], {"Content-Range": "items 0-1/100"}),
            ([{"id": "3"}], {"Content-Range": "items 2-2/100"}),
        ]

        tickets, total = fetch_tickets("src_tok", _ticket_args(limit=3, range_size=2))

    assert [ticket["id"] for ticket in tickets] == ["1", "2", "3"]
    assert total == 100
    assert mock_send.call_count == 2
    ranges = [chamada.kwargs["query"]["range"] for chamada in mock_send.call_args_list]
    assert ranges == ["0-1", "2-2"]


def test_fetch_tickets_pagina_curta_sem_total_encerra():
    with patch("app.migrations.migrate_tickets.send_request") as mock_send:
        mock_send.return_value = ([{"id": "1"}], {})

        tickets, total = fetch_tickets("src_tok", _ticket_args(limit=5, range_size=3))

    assert [ticket["id"] for ticket in tickets] == ["1"]
    assert total is None
    assert mock_send.call_count == 1


def test_fetch_tickets_pagina_curta_com_total_continua():
    with patch("app.migrations.migrate_tickets.send_request") as mock_send:
        mock_send.side_effect = [
            ([{"id": "1"}], {"Content-Range": "items 0-0/2"}),
            ([{"id": "2"}], {"Content-Range": "items 1-1/2"}),
        ]

        tickets, total = fetch_tickets("src_tok", _ticket_args(limit=5, range_size=3))

    assert [ticket["id"] for ticket in tickets] == ["1", "2"]
    assert total == 2
    ranges = [chamada.kwargs["query"]["range"] for chamada in mock_send.call_args_list]
    assert ranges == ["0-2", "1-3"]


def test_fetch_tickets_resposta_nao_lista_erro():
    with patch("app.migrations.migrate_tickets.send_request") as mock_send:
        mock_send.return_value = ({"id": "1"}, {})

        with pytest.raises(RuntimeError, match="Resposta inesperada ao listar chamados na origem."):
            fetch_tickets("src_tok", _ticket_args())


def test_fetch_tickets_usa_start_e_ordem():
    with patch("app.migrations.migrate_tickets.send_request") as mock_send:
        mock_send.return_value = ([{"id": "1"}, {"id": "2"}], {})

        fetch_tickets("src_tok", _ticket_args(limit=2, range_size=2, start=10, order="ASC"))

    query = mock_send.call_args.kwargs["query"]
    assert query["range"] == "10-11"
    assert query["order"] == "ASC"


def test_fetch_tickets_corta_pagina_maior_que_o_tamanho():
    with patch("app.migrations.migrate_tickets.send_request") as mock_send:
        mock_send.return_value = (
            [{"id": "0"}, {"id": "1"}, {"id": "2"}, {"id": "3"}],
            {},
        )

        tickets, total = fetch_tickets("src_tok", _ticket_args(limit=2, range_size=2))

    assert [ticket["id"] for ticket in tickets] == ["0", "1"]
    assert total is None
    assert mock_send.call_count == 1


# =============================================================================
# TESTES: fetch_actors()
# =============================================================================

def test_fetch_actors_traduz_users_e_groups():
    rows_users = [
        {"type": "1", "users_id": "1", "use_notification": "1", "alternative_email": "a@b"},
        {"type": "2", "users_id": "2"},
        {"type": "3", "users_id": "3"},
    ]
    rows_groups = [{"type": "2", "groups_id": "5"}]

    with patch("app.migrations.migrate_tickets.list_subitems") as mock_sub:
        mock_sub.side_effect = [rows_users, rows_groups]
        missing = {}

        actors = fetch_actors(
            "src_tok",
            1001,
            {
                "users_id": {"1": "10", "2": "20", "3": "30"},
                "groups_id": {"5": "50"},
            },
            missing,
        )

    assert actors == {
        "requester": [
            {"itemtype": "User", "items_id": "10", "use_notification": 1, "alternative_email": "a@b"},
        ],
        "assign": [
            {"itemtype": "User", "items_id": "20", "use_notification": 0, "alternative_email": ""},
            {"itemtype": "Group", "items_id": "50"},
        ],
        "observer": [
            {"itemtype": "User", "items_id": "30", "use_notification": 0, "alternative_email": ""},
        ],
    }
    assert missing == {}
    mock_sub.assert_has_calls([
        call("source", "src_tok", "Ticket", 1001, "Ticket_User"),
        call("source", "src_tok", "Ticket", 1001, "Group_Ticket"),
    ])


def test_fetch_actors_registra_ids_sem_depara():
    with patch("app.migrations.migrate_tickets.list_subitems") as mock_sub:
        mock_sub.side_effect = [
            [{"type": "1", "users_id": "9"}],
            [{"type": "2", "groups_id": "7"}],
        ]
        missing = {}

        actors = fetch_actors("src_tok", 1001, {}, missing)

    assert actors["requester"][0]["items_id"] == 9
    assert actors["assign"][0]["items_id"] == 7
    assert missing == {"users_id": {9}, "groups_id": {7}}


def test_fetch_actors_ignora_tipos_desconhecidos():
    with patch("app.migrations.migrate_tickets.list_subitems") as mock_sub:
        mock_sub.side_effect = [
            [{"type": "0", "users_id": "1"}, {"type": "", "users_id": "2"}, {"type": "9", "users_id": "3"}],
            [],
        ]
        missing = {}

        actors = fetch_actors("src_tok", 1001, {}, missing)

    assert actors == _empty_actors()
    assert missing == {}


def test_fetch_actors_ids_zero_nao_entram_em_missing():
    with patch("app.migrations.migrate_tickets.list_subitems") as mock_sub:
        mock_sub.side_effect = [
            [{"type": "1", "users_id": "0"}],
            [{"type": "2", "groups_id": 0}],
        ]
        missing = {}

        actors = fetch_actors("src_tok", 1001, {}, missing)

    assert actors["requester"][0]["items_id"] == 0
    assert actors["assign"][0]["items_id"] == 0
    assert missing == {}


def test_fetch_actors_user_usa_valores_padrao():
    with patch("app.migrations.migrate_tickets.list_subitems") as mock_sub:
        mock_sub.side_effect = [[{"type": "1", "users_id": "1"}], []]

        actors = fetch_actors("src_tok", 1001, {"users_id": {"1": "10"}}, {})

    assert actors["requester"] == [
        {"itemtype": "User", "items_id": "10", "use_notification": 0, "alternative_email": ""},
    ]


def test_fetch_actors_propaga_falha_dos_subitens():
    with patch("app.migrations.migrate_tickets.list_subitems") as mock_sub:
        mock_sub.side_effect = RuntimeError("falha subitens")

        with pytest.raises(RuntimeError, match="falha subitens"):
            fetch_actors("src_tok", 1001, {}, {})


# =============================================================================
# TESTES: migrate() - perfil, criação, atualização e de-para
# =============================================================================

def test_migrate_avisa_perfil_sem_ver_todos(mock_ticket_functions, capsys):
    mock_ticket_functions["send"].return_value = (
        {"active_profile": {"id": "2", "name": "Helpdesk", "ticket": "0"}},
        {},
    )

    assert migrate(_ticket_args()) == 0

    saida = capsys.readouterr().out
    assert "AVISO" in saida
    assert "Helpdesk" in saida
    assert "Origem: ? ticket(s) visiveis" in saida
    assert "Lote: 0 ticket(s) a partir da posicao 0, ordem por id DESC" in saida
    assert "Ja migrados no de-para: 0 (dados/tickets_depara.json)" in saida
    assert "Modo: dry-run" in saida
    assert "Resumo -> created=0 updated=0 skipped=0" in saida
    assert mock_ticket_functions["kill"].call_args_list == [
        call("target", "target_session_token"),
        call("source", "source_session_token"),
    ]


def test_migrate_sem_aviso_quando_perfil_tem_ver_todos(mock_ticket_functions, capsys):
    mock_ticket_functions["send"].return_value = (
        {"active_profile": {"id": "1", "name": "Super-Admin", "ticket": str(TICKET_READALL)}},
        {},
    )
    mock_ticket_functions["fetch_tickets"].return_value = ([], 37)

    assert migrate(_ticket_args()) == 0

    saida = capsys.readouterr().out
    assert "AVISO" not in saida
    assert "Origem: 37 ticket(s) visiveis" in saida


def test_migrate_dry_run_cria_ticket_com_atores(mock_ticket_functions, capsys):
    atores = {
        "requester": [
            {"itemtype": "User", "items_id": "10", "use_notification": 1, "alternative_email": ""},
        ],
        "assign": [],
        "observer": [],
    }
    mock_ticket_functions["fetch_tickets"].return_value = (
        [_ticket(1001, name="Erro", status="2")],
        1,
    )
    mock_ticket_functions["fetch_actors"].return_value = atores
    mock_ticket_functions["parse_json"].return_value = {"users_id": {"1": "10"}}
    args = _ticket_args()

    assert migrate(args) == 0

    mock_ticket_functions["fetch_tickets"].assert_called_once_with("source_session_token", args)
    mock_ticket_functions["fetch_actors"].assert_called_once_with(
        "source_session_token", 1001, {"users_id": {"1": "10"}}, {},
    )
    assert mock_ticket_functions["add"].call_count == 0
    assert mock_ticket_functions["upd"].call_count == 0
    assert mock_ticket_functions["save"].call_count == 0

    saida = capsys.readouterr().out
    assert "CREATE #1001 Erro: status=2 requester=1 assign=0 observer=0" in saida
    assert "Resumo -> created=1 updated=0 skipped=0" in saida


def test_migrate_execute_cria_ticket_com_payload_mapeado_e_flags(
    mock_ticket_functions, tickets_batch, tickets_field_maps, capsys
):
    ticket = dict(tickets_batch[0])
    ticket["links"] = [{"rel": "self"}]
    ticket["extra_obj"] = {"a": 1}
    atores = _empty_actors()

    mock_ticket_functions["fetch_tickets"].return_value = ([ticket], 1)
    mock_ticket_functions["fetch_actors"].return_value = atores
    mock_ticket_functions["parse_json"].return_value = tickets_field_maps
    mock_ticket_functions["add"].return_value = {"id": "9001"}

    assert migrate(_ticket_args(execute=True)) == 0

    expected_payload = {
        "name": "Erro no login SSO",
        "status": "2",
        "users_id_recipient": "10",
        "users_id_assign": "2",
        "groups_id_assign": "5",
        "slas_id_ttr": "100",
        "slas_id_tto": "100",
        "categories_id": "100",
        "itilcategories_id": "100",
        "entities_id": "200",
        "content": "Erro ao autenticar via SSO",
        "date_creation": "2024-01-15 10:00:00",
    }
    mock_ticket_functions["add"].assert_called_once_with(
        "target_session_token",
        "Ticket",
        {**expected_payload, "_actors": atores, **CREATE_FLAGS},
    )
    mock_ticket_functions["save"].assert_called_once_with(
        "dados/tickets_depara.json", {1001: 9001},
    )

    saida = capsys.readouterr().out
    assert "CREATE #1001 Erro no login SSO: novo #9001 status=2 requester=0 assign=0 observer=0" in saida
    assert "IDs copiados sem de-para" not in saida
    assert "Resumo -> created=1 updated=0 skipped=0" in saida


def test_migrate_execute_cria_ticket_com_atores_preenchidos(mock_ticket_functions, capsys):
    atores = {
        "requester": [
            {"itemtype": "User", "items_id": "10", "use_notification": 1,
             "alternative_email": "solicitante@empresa.com"},
        ],
        "assign": [
            {"itemtype": "User", "items_id": "20", "use_notification": 0,
             "alternative_email": ""},
            {"itemtype": "Group", "items_id": "50"},
        ],
        "observer": [
            {"itemtype": "User", "items_id": "30", "use_notification": 1,
             "alternative_email": "observador@empresa.com"},
        ],
    }
    mock_ticket_functions["fetch_tickets"].return_value = ([_ticket(1001, name="Erro")], 1)
    mock_ticket_functions["fetch_actors"].return_value = atores
    mock_ticket_functions["add"].return_value = {"id": "9001"}

    assert migrate(_ticket_args(execute=True)) == 0

    payload = mock_ticket_functions["add"].call_args.args[2]
    assert payload["_actors"]["requester"] == atores["requester"]
    assert payload["_actors"]["assign"] == atores["assign"]
    assert payload["_actors"]["observer"] == atores["observer"]
    saida = capsys.readouterr().out
    assert "requester=1 assign=2 observer=1" in saida
    assert "Resumo -> created=1 updated=0 skipped=0" in saida


def test_migrate_execute_cria_multiplos_e_salva_depara_acumulado(mock_ticket_functions):
    mock_ticket_functions["fetch_tickets"].return_value = (
        [_ticket(1001, name="A"), _ticket(1002, name="B")],
        2,
    )
    mock_ticket_functions["fetch_actors"].side_effect = [_empty_actors(), _empty_actors()]
    mock_ticket_functions["add"].side_effect = [{"id": "9001"}, {"id": "9002"}]
    salvos = []
    mock_ticket_functions["save"].side_effect = lambda path, depara: salvos.append(dict(depara))

    assert migrate(_ticket_args(execute=True)) == 0

    assert mock_ticket_functions["add"].call_count == 2
    assert salvos == [
        {1001: 9001},
        {1001: 9001, 1002: 9002},
    ]


def test_migrate_skip_ticket_ja_no_depara(mock_ticket_functions, capsys):
    mock_ticket_functions["load"].return_value = {1001: 5001}
    mock_ticket_functions["fetch_tickets"].return_value = ([_ticket(1001, name="A")], 1)

    assert migrate(_ticket_args()) == 0

    mock_ticket_functions["load"].assert_called_once_with("dados/tickets_depara.json")
    assert mock_ticket_functions["get"].call_count == 0
    assert mock_ticket_functions["fetch_actors"].call_count == 0
    assert mock_ticket_functions["add"].call_count == 0
    assert mock_ticket_functions["upd"].call_count == 0
    assert mock_ticket_functions["save"].call_count == 0

    saida = capsys.readouterr().out
    assert "SKIP   #1001 A: ja migrado como #5001" in saida
    assert "Resumo -> created=0 updated=0 skipped=1" in saida


def test_migrate_update_dry_run_nao_escreve(mock_ticket_functions, capsys):
    mock_ticket_functions["load"].return_value = {1001: 5001}
    mock_ticket_functions["fetch_tickets"].return_value = (
        [_ticket(1001, name="A", content="Novo")],
        1,
    )
    mock_ticket_functions["get"].return_value = {"name": "A", "content": "Antigo"}

    assert migrate(_ticket_args(update_existing=True)) == 0

    mock_ticket_functions["get"].assert_called_once_with(
        "target", "target_session_token", "Ticket", 5001,
    )
    assert mock_ticket_functions["upd"].call_count == 0
    assert mock_ticket_functions["add"].call_count == 0
    assert mock_ticket_functions["save"].call_count == 0

    saida = capsys.readouterr().out
    assert "UPDATE #1001 A: content" in saida
    assert "Resumo -> created=0 updated=1 skipped=0" in saida


def test_migrate_update_execute_com_flags(mock_ticket_functions, capsys):
    mock_ticket_functions["load"].return_value = {1001: 5001}
    mock_ticket_functions["fetch_tickets"].return_value = (
        [_ticket(1001, name="A", content="Novo")],
        1,
    )
    mock_ticket_functions["get"].return_value = {"name": "A", "content": "Antigo"}

    assert migrate(_ticket_args(update_existing=True, execute=True)) == 0

    mock_ticket_functions["upd"].assert_called_once_with(
        "target_session_token",
        "Ticket",
        5001,
        {"content": "Novo", **UPDATE_FLAGS},
    )
    assert mock_ticket_functions["add"].call_count == 0
    assert mock_ticket_functions["save"].call_count == 0
    assert "Resumo -> created=0 updated=1 skipped=0" in capsys.readouterr().out


def test_migrate_update_sem_diferencas_pula(mock_ticket_functions, capsys):
    mock_ticket_functions["load"].return_value = {1001: 5001}
    mock_ticket_functions["fetch_tickets"].return_value = (
        [_ticket(1001, name="A", content="Novo")],
        1,
    )
    mock_ticket_functions["get"].return_value = {"name": "A", "content": "Novo"}

    assert migrate(_ticket_args(update_existing=True, execute=True)) == 0

    assert mock_ticket_functions["upd"].call_count == 0
    assert mock_ticket_functions["add"].call_count == 0

    saida = capsys.readouterr().out
    assert "SKIP   #1001 A: sem diferencas" in saida
    assert "Resumo -> created=0 updated=0 skipped=1" in saida


def test_migrate_merge_depara_existente_com_novo(mock_ticket_functions):
    mock_ticket_functions["load"].return_value = {1001: 5001}
    mock_ticket_functions["fetch_tickets"].return_value = ([_ticket(1002, name="B")], 1)
    mock_ticket_functions["add"].return_value = {"id": "9002"}
    salvos = []
    mock_ticket_functions["save"].side_effect = lambda path, depara: salvos.append(dict(depara))

    assert migrate(_ticket_args(execute=True)) == 0

    assert salvos == [{1001: 5001, 1002: 9002}]


def test_migrate_reporta_ids_sem_depara(mock_ticket_functions, capsys):
    mock_ticket_functions["fetch_tickets"].return_value = (
        [{"id": "1001", "name": "A", "users_id_recipient": "9", "entities_id": "999"}],
        1,
    )
    mock_ticket_functions["parse_json"].return_value = {}

    assert migrate(_ticket_args()) == 0

    assert mock_ticket_functions["fetch_actors"].call_args.args[3] == {
        "users_id": {"9"},
        "entities_id": {"999"},
    }

    saida = capsys.readouterr().out
    assert "IDs copiados sem de-para em GLPI_FIELD_MAPS:" in saida
    assert "entities_id: ['999']" in saida
    assert "users_id: ['9']" in saida


def test_migrate_limpa_espacos_do_field_maps(mock_ticket_functions, monkeypatch):
    monkeypatch.setattr(
        "app.config.settings.GLPI_FIELD_MAPS",
        '  {"users_id": {"1": "10"}}  ',
    )

    assert migrate(_ticket_args()) == 0

    mock_ticket_functions["parse_json"].assert_called_once_with('{"users_id": {"1": "10"}}')


# =============================================================================
# TESTES: migrate() - falhas e encerramento de sessões
# =============================================================================

def test_migrate_falha_init_source_nao_encerra_sessoes(mock_ticket_functions):
    mock_ticket_functions["init"].side_effect = RuntimeError("falha ao abrir origem")

    with pytest.raises(RuntimeError, match="falha ao abrir origem"):
        migrate(_ticket_args())

    mock_ticket_functions["kill"].assert_not_called()
    mock_ticket_functions["send"].assert_not_called()
    mock_ticket_functions["fetch_tickets"].assert_not_called()


def test_migrate_falha_init_target_encerra_sessao_source(mock_ticket_functions):
    mock_ticket_functions["init"].side_effect = [
        "src_tok",
        RuntimeError("falha ao abrir destino"),
    ]

    with pytest.raises(RuntimeError, match="falha ao abrir destino"):
        migrate(_ticket_args())

    assert mock_ticket_functions["kill"].call_args_list == [
        call("target", None),
        call("source", "src_tok"),
    ]
    mock_ticket_functions["send"].assert_not_called()
    mock_ticket_functions["fetch_tickets"].assert_not_called()


def test_migrate_falha_perfil_encerra_sessoes(mock_ticket_functions):
    mock_ticket_functions["send"].side_effect = RuntimeError("falha no perfil")

    with pytest.raises(RuntimeError, match="falha no perfil"):
        migrate(_ticket_args())

    assert mock_ticket_functions["kill"].call_args_list == [
        call("target", "target_session_token"),
        call("source", "source_session_token"),
    ]
    mock_ticket_functions["fetch_tickets"].assert_not_called()


def test_migrate_falha_fetch_tickets_encerra_sessoes(mock_ticket_functions):
    mock_ticket_functions["fetch_tickets"].side_effect = RuntimeError("falha ao buscar lote")

    with pytest.raises(RuntimeError, match="falha ao buscar lote"):
        migrate(_ticket_args())

    assert mock_ticket_functions["kill"].call_args_list == [
        call("target", "target_session_token"),
        call("source", "source_session_token"),
    ]


def test_migrate_falha_fetch_actors_encerra_sessoes(mock_ticket_functions):
    mock_ticket_functions["fetch_tickets"].return_value = ([_ticket(1001)], 1)
    mock_ticket_functions["fetch_actors"].side_effect = RuntimeError("falha ao buscar atores")

    with pytest.raises(RuntimeError, match="falha ao buscar atores"):
        migrate(_ticket_args())

    assert mock_ticket_functions["add"].call_count == 0
    assert mock_ticket_functions["kill"].call_args_list == [
        call("target", "target_session_token"),
        call("source", "source_session_token"),
    ]


def test_migrate_falha_get_item_encerra_sessoes(mock_ticket_functions):
    mock_ticket_functions["load"].return_value = {1001: 5001}
    mock_ticket_functions["fetch_tickets"].return_value = ([_ticket(1001)], 1)
    mock_ticket_functions["get"].side_effect = RuntimeError("falha ao ler ticket")

    with pytest.raises(RuntimeError, match="falha ao ler ticket"):
        migrate(_ticket_args(update_existing=True))

    assert mock_ticket_functions["upd"].call_count == 0
    assert mock_ticket_functions["kill"].call_args_list == [
        call("target", "target_session_token"),
        call("source", "source_session_token"),
    ]


def test_migrate_falha_add_item_encerra_sessoes(mock_ticket_functions):
    mock_ticket_functions["fetch_tickets"].return_value = ([_ticket(1001)], 1)
    mock_ticket_functions["add"].side_effect = RuntimeError("falha ao criar ticket")

    with pytest.raises(RuntimeError, match="falha ao criar ticket"):
        migrate(_ticket_args(execute=True))

    assert mock_ticket_functions["save"].call_count == 0
    assert mock_ticket_functions["kill"].call_args_list == [
        call("target", "target_session_token"),
        call("source", "source_session_token"),
    ]


def test_migrate_falha_update_item_encerra_sessoes(mock_ticket_functions):
    mock_ticket_functions["load"].return_value = {1001: 5001}
    mock_ticket_functions["fetch_tickets"].return_value = (
        [_ticket(1001, content="Novo")],
        1,
    )
    mock_ticket_functions["get"].return_value = {"content": "Antigo"}
    mock_ticket_functions["upd"].side_effect = RuntimeError("falha ao atualizar ticket")

    with pytest.raises(RuntimeError, match="falha ao atualizar ticket"):
        migrate(_ticket_args(update_existing=True, execute=True))

    assert mock_ticket_functions["add"].call_count == 0
    assert mock_ticket_functions["save"].call_count == 0
    assert mock_ticket_functions["kill"].call_args_list == [
        call("target", "target_session_token"),
        call("source", "source_session_token"),
    ]


def test_migrate_falha_save_depara_interrompe_lote(mock_ticket_functions):
    mock_ticket_functions["fetch_tickets"].return_value = (
        [_ticket(1001, name="A"), _ticket(1002, name="B")],
        2,
    )
    mock_ticket_functions["fetch_actors"].side_effect = [_empty_actors(), _empty_actors()]
    mock_ticket_functions["add"].side_effect = [{"id": "9001"}, {"id": "9002"}]
    mock_ticket_functions["save"].side_effect = OSError("falha ao salvar de-para")

    with pytest.raises(OSError, match="falha ao salvar de-para"):
        migrate(_ticket_args(execute=True))

    assert mock_ticket_functions["add"].call_count == 1
    assert mock_ticket_functions["fetch_actors"].call_count == 1
    assert mock_ticket_functions["save"].call_count == 1
    assert mock_ticket_functions["kill"].call_args_list == [
        call("target", "target_session_token"),
        call("source", "source_session_token"),
    ]


# =============================================================================
# TESTES: build_parser() e main()
# =============================================================================

def test_build_parser_defaults():
    args = build_parser().parse_args([])

    assert args.limit == 50
    assert args.start == 0
    assert args.order == "DESC"
    assert args.range_size == 50
    assert args.depara_file == "dados/tickets_depara.json"
    assert args.update_existing is False
    assert args.execute is False


def test_build_parser_opcoes():
    args = build_parser().parse_args([
        "--limit", "10",
        "--start", "2",
        "--order", "ASC",
        "--range-size", "5",
        "--depara-file", "x.json",
        "--update-existing",
        "--execute",
    ])

    assert args.limit == 10
    assert args.start == 2
    assert args.order == "ASC"
    assert args.range_size == 5
    assert args.depara_file == "x.json"
    assert args.update_existing is True
    assert args.execute is True


def test_build_parser_ordem_invalida():
    with pytest.raises(SystemExit):
        build_parser().parse_args(["--order", "QUALQUER"])


@pytest.mark.parametrize(
    "argv",
    [
        ["--limit", "abc"],
        ["--start", "x"],
        ["--range-size", "y"],
    ],
)
def test_build_parser_rejeita_valor_nao_numerico(argv):
    with pytest.raises(SystemExit) as exc:
        build_parser().parse_args(argv)

    assert exc.value.code == 2


def test_build_parser_converte_numeros():
    args = build_parser().parse_args(
        ["--limit", "10", "--start", "2", "--range-size", "5"]
    )

    assert args.limit == 10
    assert args.start == 2
    assert args.range_size == 5
    assert isinstance(args.limit, int)
    assert isinstance(args.start, int)
    assert isinstance(args.range_size, int)


def test_main_repassa_opcoes_e_retorna_codigo(monkeypatch):
    monkeypatch.setattr(
        "sys.argv",
        [
            "prog", "--limit", "10", "--start", "2", "--order", "ASC",
            "--range-size", "5", "--depara-file", "x.json",
            "--update-existing", "--execute",
        ],
    )

    with patch("app.migrations.migrate_tickets.migrate", return_value=3) as mock_migrate:
        assert main() == 3

    args = mock_migrate.call_args.args[0]
    assert args.limit == 10
    assert args.start == 2
    assert args.order == "ASC"
    assert args.range_size == 5
    assert args.depara_file == "x.json"
    assert args.update_existing is True
    assert args.execute is True


@pytest.mark.parametrize("argv", [
    ["prog", "--limit", "0"],
    ["prog", "--start", "-1"],
    ["prog", "--range-size", "0"],
])
def test_main_valida_parametros(monkeypatch, argv):
    monkeypatch.setattr("sys.argv", argv)

    with patch("app.migrations.migrate_tickets.migrate") as mock_migrate:
        with pytest.raises(SystemExit):
            main()

    assert mock_migrate.call_count == 0