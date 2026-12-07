import argparse
import json
import uuid

from unittest.mock import call

import pytest

from app.config import settings

from app.migrations.migrate_service_levels import (
    build_parser,
    inspect_side,
    list_all_items,
    main,
    migrate,
    migrate_task_links,
    migrate_tasks,
    sweep_by_id,
    sweep_tasks,
)

from app.shared.migrates_use import (
    DEFAULT_MATCH_FIELDS,
    PENDENTE,
    SLA_DEFAULT_FIELDS,
)


# =============================================================================
# HELPERS
# =============================================================================

def _args(**overrides) -> argparse.Namespace:
    base = {
        "itemtype": "SLA",
        "range_size": 100,
        "fields": "all",
        "match_fields": "name,entities_id",
        "update_existing": False,
        "execute": False,
        "include_deleted": False,
        "with_tasks": False,
        "task_max_id": 5,
        "task_stop_after": 2,
        "task_pause": 0.0,
        "task_cache": "tarefas.json",
        "with_links": False,
    }
    base.update(overrides)
    return argparse.Namespace(**base)


def _list_by_side(source, target, deleted=None):
    deleted = deleted or {}

    def _side_effect(side, session_token, itemtype, **kwargs):
        if kwargs.get("is_deleted"):
            return list(deleted.get(side, []))
        return list(source if side == "source" else target)

    return _side_effect


def _link(
    link_id=1,
    source_id=100,
    target_id=101,
    link_type=0,
    lag=0,
    lead=0,
    source_uuid=None,
    target_uuid=None,
):
    return {
        "id": str(link_id),
        "projecttasks_id_source": str(source_id),
        "projecttasks_id_target": str(target_id),
        "type": str(link_type),
        "lag": str(lag),
        "lead": str(lead),
        "source_uuid": source_uuid,
        "target_uuid": target_uuid,
    }


def _json_da_linha(linha: str):
    return json.loads(linha.split(": ", 1)[1])


def _sem_id(item):
    return {
        campo: valor
        for campo, valor in item.items()
        if campo != "id"
    }


# =============================================================================
# TESTES: inspect_side()
# =============================================================================

def test_inspect_side_lista_itens_e_campos_detectados(mock_sla_functions, slas_source, capsys):
    mock_sla_functions["list_items"].return_value = slas_source[:2]

    inspect_side("source", "SLA", 50, 5)

    out = capsys.readouterr().out
    assert "[source] SLA: 2 item(s)" in out
    assert "  - id=1 name=SLA Padrão" in out
    assert "  - id=2 name=SLA Crítico" in out
    assert "  Campos detectados na amostra:" in out
    campos = ", ".join(sorted(slas_source[0]))
    assert f"  {campos}" in out
    mock_sla_functions["init"].assert_called_once_with("source")
    mock_sla_functions["list_items"].assert_called_once_with(
        "source", "source_session_token", "SLA", range_size=50
    )
    mock_sla_functions["kill"].assert_called_once_with("source", "source_session_token")


def test_inspect_side_respeita_limite_da_amostra(mock_sla_functions, slas_source, capsys):
    mock_sla_functions["list_items"].return_value = slas_source

    inspect_side("target", "SLA", 100, 1)

    out = capsys.readouterr().out
    assert "[target] SLA: 3 item(s)" in out
    assert "  - id=1 name=SLA Padrão" in out
    assert "id=2" not in out


def test_inspect_side_usa_completename_quando_nao_ha_name(mock_sla_functions, capsys):
    mock_sla_functions["list_items"].return_value = [
        {"id": "7", "completename": "Raiz > Filho"}
    ]

    inspect_side("source", "SLA", 100, 5)

    assert "  - id=7 name=Raiz > Filho" in capsys.readouterr().out


def test_inspect_side_usa_sem_nome_quando_item_nao_tem_rotulo(mock_sla_functions, capsys):
    mock_sla_functions["list_items"].return_value = [{"id": "8", "comment": "x"}]

    inspect_side("target", "SLA", 100, 5)

    assert "  - id=8 name=(sem nome)" in capsys.readouterr().out


def test_inspect_side_encerra_sessao_quando_listagem_falha(mock_sla_functions):
    mock_sla_functions["list_items"].side_effect = RuntimeError("falha na listagem")

    with pytest.raises(RuntimeError, match="falha na listagem"):
        inspect_side("source", "SLA", 100, 5)

    mock_sla_functions["kill"].assert_called_once_with("source", "source_session_token")


def test_inspect_side_nao_encerra_sessao_quando_init_falha(mock_sla_functions):
    mock_sla_functions["init"].side_effect = RuntimeError("sem sessao")

    with pytest.raises(RuntimeError, match="sem sessao"):
        inspect_side("source", "SLA", 100, 5)

    mock_sla_functions["kill"].assert_not_called()
    mock_sla_functions["list_items"].assert_not_called()


# =============================================================================
# TESTES: list_all_items()
# =============================================================================

def test_list_all_items_sem_lixeira_faz_uma_chamada(mock_sla_functions, slas_source):
    mock_sla_functions["list_items"].return_value = list(slas_source)

    itens = list_all_items("source", "token", "SLA", 50, False)

    assert itens == slas_source
    mock_sla_functions["list_items"].assert_called_once_with(
        "source", "token", "SLA", range_size=50
    )


def test_list_all_items_com_lixeira_mescla_as_duas_listas(mock_sla_functions, slas_source):
    deletado = {"id": "9", "name": "SLA Removido", "is_deleted": "1"}
    mock_sla_functions["list_items"].side_effect = [list(slas_source), [deletado]]

    itens = list_all_items("source", "token", "SLA", 50, True)

    assert itens == slas_source + [deletado]
    assert mock_sla_functions["list_items"].call_args_list == [
        call("source", "token", "SLA", range_size=50),
        call("source", "token", "SLA", range_size=50, is_deleted=True),
    ]


def test_list_all_items_deduplica_por_id_e_preserva_ordem(mock_sla_functions):
    normais = [{"id": "1", "name": "Atual"}, {"id": "2", "name": "Outro"}]
    deletados = [{"id": "1", "name": "Na lixeira"}]
    mock_sla_functions["list_items"].side_effect = [normais, deletados]

    itens = list_all_items("source", "token", "SLA", 100, True)

    assert [item["name"] for item in itens] == ["Na lixeira", "Outro"]


def test_list_all_items_retorna_vazio_quando_nao_ha_itens(mock_sla_functions):
    mock_sla_functions["list_items"].return_value = []

    assert list_all_items("target", "token", "SLA", 100, False) == []
    mock_sla_functions["list_items"].assert_called_once()
    
# =============================================================================
# TESTES: sweep_by_id()
# =============================================================================

def test_sweep_by_id_encontra_itens_e_imprime_resumo(mock_sla_functions, capsys):
    args = _args(task_max_id=5, task_stop_after=2)
    mock_sla_functions["get"].side_effect = [
        {"id": "1"}, {"id": "2"}, {"id": "3"},
        LookupError("nao encontrado"), LookupError("nao encontrado"),
    ]

    itens = sweep_by_id("source", "token", "ProjectTask", args, 0)

    assert [item["id"] for item in itens] == ["1", "2", "3"]
    assert mock_sla_functions["get"].call_args_list == [
        call("source", "token", "ProjectTask", 1),
        call("source", "token", "ProjectTask", 2),
        call("source", "token", "ProjectTask", 3),
        call("source", "token", "ProjectTask", 4),
        call("source", "token", "ProjectTask", 5),
    ]
    out = capsys.readouterr().out
    assert (
        "Varredura ProjectTask (source): ids 1..5, encontradas=3, "
        "maior id=3, 404=2, 403 (sem direito)=0"
    ) in out
    mock_sla_functions["sleep"].assert_not_called()


def test_sweep_by_id_para_apos_ids_seguidos_sem_item(mock_sla_functions, capsys):
    args = _args(task_max_id=10, task_stop_after=2)
    mock_sla_functions["get"].side_effect = [
        {"id": "1"},
        LookupError("nao encontrado"),
        LookupError("nao encontrado"),
    ]

    itens = sweep_by_id("source", "token", "ProjectTask", args, 0)

    assert itens == [{"id": "1"}]
    assert mock_sla_functions["get"].call_count == 3
    out = capsys.readouterr().out
    assert "ids 1..3" in out
    assert "encontradas=1, maior id=1" in out
    assert "404=2" in out


@pytest.mark.parametrize(
    "erro, chave",
    [
        (LookupError("nao encontrado"), "404"),
        (PermissionError("negado"), "403 (sem direito)"),
    ],
    ids=["lookup", "permission"],
)
def test_sweep_by_id_conta_erros_por_tipo(mock_sla_functions, erro, chave, capsys):
    args = _args(task_max_id=3, task_stop_after=10)
    mock_sla_functions["get"].side_effect = erro

    itens = sweep_by_id("source", "token", "ProjectTask", args, 0)

    assert itens == []
    out = capsys.readouterr().out
    assert f"{chave}=3" in out
    outra = "404" if chave.startswith("403") else "403 (sem direito)"
    assert f"{outra}=0" in out


def test_sweep_by_id_erros_intercalados_contam_separadamente(mock_sla_functions, capsys):
    args = _args(task_max_id=4, task_stop_after=5)
    mock_sla_functions["get"].side_effect = [
        PermissionError("negado"),
        {"id": "2"},
        LookupError("nao encontrado"),
        PermissionError("negado"),
    ]

    itens = sweep_by_id("source", "token", "ProjectTask", args, 0)

    assert itens == [{"id": "2"}]
    out = capsys.readouterr().out
    assert (
        "Varredura ProjectTask (source): ids 1..4, encontradas=1, "
        "maior id=2, 404=1, 403 (sem direito)=2"
    ) in out


def test_sweep_by_id_respeita_task_max_id_inclusive_com_acertos(mock_sla_functions):
    args = _args(task_max_id=3, task_stop_after=1)
    mock_sla_functions["get"].side_effect = [
        {"id": "1"}, {"id": "2"}, {"id": "3"},
    ]

    itens = sweep_by_id("source", "token", "ProjectTask", args, 0)

    assert len(itens) == 3
    assert mock_sla_functions["get"].call_args_list == [
        call("source", "token", "ProjectTask", 1),
        call("source", "token", "ProjectTask", 2),
        call("source", "token", "ProjectTask", 3),
    ]


def test_sweep_by_id_aplica_pausa_em_acertos_e_erros_que_nao_quebram(mock_sla_functions):
    args = _args(task_max_id=3, task_stop_after=2)
    mock_sla_functions["get"].side_effect = [
        {"id": "1"},
        LookupError("nao encontrado"),
        {"id": "3"},
    ]

    sweep_by_id("source", "token", "ProjectTask", args, 0.3)

    assert mock_sla_functions["sleep"].call_args_list == [
        call(0.3), call(0.3), call(0.3),
    ]


def test_sweep_by_id_nao_dorme_no_id_que_interrompe_a_varredura(mock_sla_functions, capsys):
    args = _args(task_max_id=5, task_stop_after=2)
    mock_sla_functions["get"].side_effect = [
        {"id": "1"},
        {"id": "2"},
        LookupError("nao encontrado"),
        LookupError("nao encontrado"),
    ]

    sweep_by_id("source", "token", "ProjectTask", args, 0.5)

    assert mock_sla_functions["get"].call_count == 4
    assert mock_sla_functions["sleep"].call_count == 3
    out = capsys.readouterr().out
    assert "ids 1..4" in out
    assert "404=2" in out


def test_sweep_by_id_com_stop_after_zero_para_na_primeira_falta(mock_sla_functions, capsys):
    args = _args(task_max_id=5, task_stop_after=0)
    mock_sla_functions["get"].side_effect = LookupError("nao encontrado")

    itens = sweep_by_id("source", "token", "ProjectTask", args, 0.9)

    assert itens == []
    assert mock_sla_functions["get"].call_count == 1
    mock_sla_functions["sleep"].assert_not_called()
    out = capsys.readouterr().out
    assert "ids 1..1" in out
    assert "404=1" in out


# =============================================================================
# TESTES: sweep_tasks()
# =============================================================================

def test_sweep_tasks_carrega_cache_existente(mock_sla_functions, tasks_source, tmp_path, capsys):
    cache = tmp_path / "tarefas_origem.json"
    cache.write_text(json.dumps(tasks_source, ensure_ascii=False), encoding="utf-8")
    args = _args(task_cache=str(cache))

    tarefas = sweep_tasks("source_token", args)

    assert tarefas == tasks_source
    mock_sla_functions["sweep_by_id"].assert_not_called()
    assert f"Tarefas: usando {cache} (4 tarefa(s))" in capsys.readouterr().out


def test_sweep_tasks_varre_origem_e_grava_cache_quando_nao_existe(
    mock_sla_functions, tasks_source, tmp_path
):
    cache = tmp_path / "tarefas_origem.json"
    args = _args(task_cache=str(cache), task_pause=0.1)
    mock_sla_functions["sweep_by_id"].return_value = list(tasks_source)

    tarefas = sweep_tasks("source_token", args)

    assert tarefas == tasks_source
    mock_sla_functions["sweep_by_id"].assert_called_once_with(
        side="source",
        session_token="source_token",
        itemtype="ProjectTask",
        args=args,
        pause=0.1,
    )
    assert cache.exists()
    assert json.loads(cache.read_text(encoding="utf-8")) == tasks_source


def test_sweep_tasks_grava_json_com_acentos_e_identacao(
    mock_sla_functions, tasks_source, tmp_path
):
    cache = tmp_path / "tarefas_origem.json"
    args = _args(task_cache=str(cache))
    mock_sla_functions["sweep_by_id"].return_value = list(tasks_source)

    sweep_tasks("source_token", args)

    raw = cache.read_text(encoding="utf-8")
    assert "Execução da migração" in raw
    assert "\n  " in raw
    assert json.loads(raw) == tasks_source


def test_sweep_tasks_cache_vazio_retorna_lista_vazia(mock_sla_functions, tmp_path, capsys):
    cache = tmp_path / "tarefas_origem.json"
    cache.write_text("[]", encoding="utf-8")
    args = _args(task_cache=str(cache))

    assert sweep_tasks("source_token", args) == []
    mock_sla_functions["sweep_by_id"].assert_not_called()
    assert "(0 tarefa(s))" in capsys.readouterr().out


def test_sweep_tasks_propaga_erro_de_cache_invalido(mock_sla_functions, tmp_path):
    cache = tmp_path / "tarefas_origem.json"
    cache.write_text("{invalido", encoding="utf-8")
    args = _args(task_cache=str(cache))

    with pytest.raises(json.JSONDecodeError):
        sweep_tasks("source_token", args)

    mock_sla_functions["sweep_by_id"].assert_not_called()


def test_sweep_tasks_propaga_erro_ao_gravar_cache(mock_sla_functions, tmp_path):
    cache = tmp_path / "pasta_inexistente" / "tarefas_origem.json"
    args = _args(task_cache=str(cache))
    mock_sla_functions["sweep_by_id"].return_value = [{"id": "1"}]

    with pytest.raises(FileNotFoundError):
        sweep_tasks("source_token", args)

    assert not cache.exists()
    
# =============================================================================
# TESTES: migrate() - criacao, atualizacao, chave e sessao
# =============================================================================

def test_migrate_dry_run_cria_novos_itens(mock_sla_functions, slas_source, capsys):
    mock_sla_functions["list_items"].side_effect = _list_by_side(list(slas_source), [])
    args = _args()

    resultado = migrate(args)

    assert resultado == 0
    out = capsys.readouterr().out
    assert "Itemtype: SLA" in out
    assert "Origem: 3 item(s)" in out
    assert "Destino: 0 item(s)" in out
    assert "Campos migrados: todos" in out
    assert "Chave de comparacao: name, entities_id" in out
    assert "Modo: dry-run" in out
    cria = [linha for linha in out.splitlines() if linha.startswith("CREATE ")]
    assert len(cria) == 3
    assert _json_da_linha(cria[0]) == _sem_id(slas_source[0])
    assert _json_da_linha(cria[1]) == _sem_id(slas_source[1])
    assert _json_da_linha(cria[2]) == _sem_id(slas_source[2])
    assert "SLA Padrão" in out
    assert "\\u00e3" not in out
    assert "Resumo -> created=3 updated=0 skipped=0 linked=0" in out
    mock_sla_functions["add"].assert_not_called()
    mock_sla_functions["update"].assert_not_called()
    assert mock_sla_functions["kill"].call_args_list == [
        call("target", "target_session_token"),
        call("source", "source_session_token"),
    ]


def test_migrate_execute_cria_novos_com_ids_do_destino(mock_sla_functions, slas_source, capsys):
    mock_sla_functions["list_items"].side_effect = _list_by_side(list(slas_source), [])
    mock_sla_functions["add"].side_effect = [{"id": "9001"}, {"id": "9002"}, {"id": "9003"}]
    args = _args(execute=True)

    migrate(args)

    assert mock_sla_functions["add"].call_args_list == [
        call("target_session_token", "SLA", _sem_id(slas_source[0])),
        call("target_session_token", "SLA", _sem_id(slas_source[1])),
        call("target_session_token", "SLA", _sem_id(slas_source[2])),
    ]
    out = capsys.readouterr().out
    assert "Modo: execucao" in out
    assert "CREATE SLA Padrão: novo id=9001" in out
    assert "CREATE SLA Crítico: novo id=9002" in out
    assert "CREATE SLA VIP: novo id=9003" in out
    assert "Resumo -> created=3 updated=0 skipped=0 linked=0" in out
    mock_sla_functions["update"].assert_not_called()


def test_migrate_atualiza_item_existente_com_diferencas(mock_sla_functions, slas_source, capsys):
    source = [slas_source[0]]
    target = [
        {"id": "100", "name": "SLA Padrão", "entities_id": "0",
         "is_recursive": "1", "number_time": "9"},
    ]
    mock_sla_functions["list_items"].side_effect = _list_by_side(source, target)
    args = _args(update_existing=True, execute=True)

    migrate(args)

    esperado = {
        "comment": "SLA padrão 8h",
        "number_time": "4",
        "definition_time": "3600",
        "end_of_working_day": "18:00",
        "calendars_id": "1",
        "type": "1",
    }
    mock_sla_functions["update"].assert_called_once_with(
        "target_session_token", "SLA", 100, esperado
    )
    out = capsys.readouterr().out
    linha = [l for l in out.splitlines() if l.startswith("UPDATE ")][0]
    assert _json_da_linha(linha) == esperado
    assert "Resumo -> created=0 updated=1 skipped=0 linked=0" in out
    mock_sla_functions["add"].assert_not_called()


def test_migrate_update_existing_dry_run_imprime_mas_nao_grava(
    mock_sla_functions, slas_source, capsys
):
    source = [slas_source[0]]
    target = [
        {"id": "100", "name": "SLA Padrão", "entities_id": "0",
         "is_recursive": "1", "number_time": "9"},
    ]
    mock_sla_functions["list_items"].side_effect = _list_by_side(source, target)
    args = _args(update_existing=True, execute=False)

    migrate(args)

    out = capsys.readouterr().out
    assert "UPDATE SLA Padrão: " in out
    assert "Resumo -> created=0 updated=1 skipped=0 linked=0" in out
    mock_sla_functions["update"].assert_not_called()


def test_migrate_ignora_item_existente_sem_update_existing(
    mock_sla_functions, slas_source, slas_target, capsys
):
    mock_sla_functions["list_items"].side_effect = _list_by_side(
        [slas_source[0]], [slas_target[0]]
    )
    args = _args()

    migrate(args)

    out = capsys.readouterr().out
    assert "SKIP   SLA Padrão: ja existe" in out
    assert "Resumo -> created=0 updated=0 skipped=1 linked=0" in out
    mock_sla_functions["add"].assert_not_called()
    mock_sla_functions["update"].assert_not_called()


def test_migrate_ignora_item_existente_sem_diferencas(mock_sla_functions, slas_source, capsys):
    alvo = dict(slas_source[0])
    alvo["id"] = "100"
    mock_sla_functions["list_items"].side_effect = _list_by_side([slas_source[0]], [alvo])
    args = _args(update_existing=True)

    migrate(args)

    out = capsys.readouterr().out
    assert "SKIP   SLA Padrão: sem diferencas" in out
    assert "Resumo -> created=0 updated=0 skipped=1 linked=0" in out
    mock_sla_functions["update"].assert_not_called()


def test_migrate_ignora_item_sem_payload_valido(mock_sla_functions, capsys):
    sem_payload = {"id": "7", "date_mod": "2024-01-01 00:00:00", "links": []}
    mock_sla_functions["list_items"].side_effect = _list_by_side([sem_payload], [])
    args = _args()

    migrate(args)

    out = capsys.readouterr().out
    assert "SKIP   id=7: sem payload valido" in out
    assert "Resumo -> created=0 updated=0 skipped=1 linked=0" in out
    mock_sla_functions["add"].assert_not_called()


def test_migrate_usa_fields_informados(mock_sla_functions, slas_source, capsys):
    mock_sla_functions["list_items"].side_effect = _list_by_side([slas_source[0]], [])
    args = _args(fields="name,entities_id,comment")

    migrate(args)

    out = capsys.readouterr().out
    assert "Campos migrados: name, entities_id, comment" in out
    cria = [l for l in out.splitlines() if l.startswith("CREATE ")][0]
    assert _json_da_linha(cria) == {
        "name": "SLA Padrão",
        "entities_id": "0",
        "comment": "SLA padrão 8h",
    }
    mock_sla_functions["parse_csv"].assert_any_call(
        "name,entities_id,comment", SLA_DEFAULT_FIELDS
    )


def test_migrate_aplica_field_maps_no_payload(mock_sla_functions, slas_source, field_maps, capsys):
    mock_sla_functions["list_items"].side_effect = _list_by_side([slas_source[2]], [])
    mock_sla_functions["parse_json"].return_value = field_maps
    args = _args()

    migrate(args)

    esperado = _sem_id(slas_source[2])
    esperado["entities_id"] = "200"
    esperado["calendars_id"] = "20"
    cria = [l for l in capsys.readouterr().out.splitlines() if l.startswith("CREATE ")][0]
    assert _json_da_linha(cria) == esperado
    mock_sla_functions["parse_json"].assert_called_once_with(
        settings.GLPI_FIELD_MAPS.strip()
    )


def test_migrate_usa_field_maps_na_chave_de_comparacao(
    mock_sla_functions, slas_source, field_maps, capsys
):
    source = [slas_source[2]]
    target = [{"id": "300", "name": "SLA VIP", "entities_id": "200"}]
    mock_sla_functions["list_items"].side_effect = _list_by_side(source, target)
    mock_sla_functions["parse_json"].return_value = field_maps
    args = _args()

    migrate(args)

    assert "SKIP   SLA VIP: ja existe" in capsys.readouterr().out


def test_migrate_respeita_match_fields_customizados(mock_sla_functions, slas_source, capsys):
    source = [slas_source[0]]
    target = [{"id": "100", "name": "SLA Padrão", "entities_id": "999"}]
    mock_sla_functions["list_items"].side_effect = _list_by_side(source, target)
    args = _args(match_fields="name")

    migrate(args)

    out = capsys.readouterr().out
    assert "Chave de comparacao: name" in out
    assert "SKIP   SLA Padrão: ja existe" in out
    mock_sla_functions["parse_csv"].assert_any_call("name", DEFAULT_MATCH_FIELDS)


def test_migrate_usa_match_fields_padrao_quando_vazio(mock_sla_functions, slas_source, capsys):
    mock_sla_functions["list_items"].side_effect = _list_by_side([slas_source[0]], [])
    args = _args(match_fields=None)

    migrate(args)

    assert "Chave de comparacao: name, entities_id" in capsys.readouterr().out
    mock_sla_functions["parse_csv"].assert_any_call(None, DEFAULT_MATCH_FIELDS)


def test_migrate_inclui_itens_da_lixeira_quando_include_deleted(
    mock_sla_functions, slas_source, capsys
):
    deletado = {"id": "9", "name": "SLA Removido", "entities_id": "0", "is_deleted": "1"}
    mock_sla_functions["list_items"].side_effect = _list_by_side(
        [slas_source[0]], [], deleted={"source": [deletado]}
    )
    args = _args(include_deleted=True)

    migrate(args)

    assert mock_sla_functions["list_items"].call_args_list == [
        call("source", "source_session_token", "SLA", range_size=100),
        call("source", "source_session_token", "SLA", range_size=100, is_deleted=True),
        call("target", "target_session_token", "SLA", range_size=100),
        call("target", "target_session_token", "SLA", range_size=100, is_deleted=True),
    ]
    cria = [l for l in capsys.readouterr().out.splitlines() if l.startswith("CREATE ")]
    assert _json_da_linha(cria[1]) == _sem_id(deletado)


def test_migrate_erro_ao_iniciar_destino_encerra_origem(mock_sla_functions):
    def _init(side):
        if side == "target":
            raise RuntimeError("sem target")
        return f"{side}_session_token"

    mock_sla_functions["init"].side_effect = _init
    args = _args()

    with pytest.raises(RuntimeError, match="sem target"):
        migrate(args)

    assert mock_sla_functions["kill"].call_args_list == [
        call("target", None),
        call("source", "source_session_token"),
    ]
    mock_sla_functions["list_items"].assert_not_called()


def test_migrate_erro_na_listagem_encerra_as_duas_sessoes(mock_sla_functions):
    mock_sla_functions["list_items"].side_effect = RuntimeError("falha na listagem")
    args = _args()

    with pytest.raises(RuntimeError, match="falha na listagem"):
        migrate(args)

    assert mock_sla_functions["kill"].call_args_list == [
        call("target", "target_session_token"),
        call("source", "source_session_token"),
    ]


def test_migrate_sem_itens_na_origem(mock_sla_functions, capsys):
    mock_sla_functions["list_items"].return_value = []
    args = _args()

    assert migrate(args) == 0

    out = capsys.readouterr().out
    assert "Origem: 0 item(s)" in out
    assert "Destino: 0 item(s)" in out
    assert "Resumo -> created=0 updated=0 skipped=0 linked=0" in out
    mock_sla_functions["add"].assert_not_called()
    mock_sla_functions["update"].assert_not_called()


def test_migrate_erro_ao_iniciar_origem_nao_encerra_sessao(mock_sla_functions):
    mock_sla_functions["init"].side_effect = RuntimeError("sem source")
    args = _args()

    with pytest.raises(RuntimeError, match="sem source"):
        migrate(args)

    mock_sla_functions["kill"].assert_not_called()
    mock_sla_functions["list_items"].assert_not_called()


def test_migrate_erro_ao_criar_encerra_as_duas_sessoes(mock_sla_functions, slas_source):
    mock_sla_functions["list_items"].side_effect = _list_by_side([slas_source[0]], [])
    mock_sla_functions["add"].side_effect = RuntimeError("falha na criacao")
    args = _args(execute=True)

    with pytest.raises(RuntimeError, match="falha na criacao"):
        migrate(args)

    assert mock_sla_functions["kill"].call_args_list == [
        call("target", "target_session_token"),
        call("source", "source_session_token"),
    ]


def test_migrate_erro_ao_atualizar_encerra_as_duas_sessoes(mock_sla_functions, slas_source):
    target = [
        {"id": "100", "name": "SLA Padrão", "entities_id": "0", "number_time": "9"},
    ]
    mock_sla_functions["list_items"].side_effect = _list_by_side([slas_source[0]], target)
    mock_sla_functions["update"].side_effect = RuntimeError("falha na atualizacao")
    args = _args(update_existing=True, execute=True)

    with pytest.raises(RuntimeError, match="falha na atualizacao"):
        migrate(args)

    assert mock_sla_functions["kill"].call_args_list == [
        call("target", "target_session_token"),
        call("source", "source_session_token"),
    ]


def test_migrate_erro_ao_vincular_pai_encerra_as_duas_sessoes(mock_sla_functions):
    pai = {"id": "1", "name": "Pai", "entities_id": "0"}
    filho = {"id": "2", "name": "Filho", "entities_id": "0", "projects_id": "1"}
    mock_sla_functions["list_items"].side_effect = _list_by_side([pai, filho], [])
    mock_sla_functions["add"].side_effect = [{"id": "9001"}, {"id": "9002"}]
    mock_sla_functions["update"].side_effect = RuntimeError("falha no vinculo")
    args = _args(itemtype="Project", execute=True)

    with pytest.raises(RuntimeError, match="falha no vinculo"):
        migrate(args)

    assert mock_sla_functions["kill"].call_args_list == [
        call("target", "target_session_token"),
        call("source", "source_session_token"),
    ]
    
# =============================================================================
# TESTES: migrate() - Project, vinculos de pai e with_tasks
# =============================================================================

def test_migrate_project_vincula_pai_no_dry_run(mock_sla_functions, projects_source, projects_target, capsys):
    mock_sla_functions["list_items"].side_effect = _list_by_side(
        list(projects_source), list(projects_target)
    )
    args = _args(itemtype="Project")

    migrate(args)

    out = capsys.readouterr().out
    assert "SKIP   Projeto Migração GLPI: ja existe" in out
    cria = [l for l in out.splitlines() if l.startswith("CREATE ")]
    assert len(cria) == 2
    assert _json_da_linha(cria[0]) == {
        "name": "Projeto Infraestrutura",
        "entities_id": "2",
        "is_recursive": "0",
        "comment": "Upgrade de servidores",
        "is_active": "1",
    }
    assert "projects_id" not in _json_da_linha(cria[0])
    assert _json_da_linha(cria[1]) == {
        "name": "Projeto Segurança",
        "entities_id": "2",
        "is_recursive": "0",
        "comment": "Implementação firewall",
        "is_active": "1",
    }
    link = [l for l in out.splitlines() if l.startswith("LINK ")][0]
    assert link.startswith("LINK   Projeto Infraestrutura: ")
    assert _json_da_linha(link) == {"projects_id": 1000}
    assert "Resumo -> created=2 updated=0 skipped=1 linked=1" in out
    mock_sla_functions["update"].assert_not_called()
    mock_sla_functions["migrate_tasks"].assert_not_called()


def test_migrate_project_vincula_pai_com_execute(mock_sla_functions, projects_source, projects_target, capsys):
    mock_sla_functions["list_items"].side_effect = _list_by_side(
        list(projects_source), list(projects_target)
    )
    mock_sla_functions["add"].side_effect = [{"id": "9001"}, {"id": "9002"}]
    args = _args(itemtype="Project", execute=True)

    migrate(args)

    assert mock_sla_functions["add"].call_args_list == [
        call("target_session_token", "Project", {
            "name": "Projeto Infraestrutura",
            "entities_id": "2",
            "is_recursive": "0",
            "comment": "Upgrade de servidores",
            "is_active": "1",
        }),
        call("target_session_token", "Project", {
            "name": "Projeto Segurança",
            "entities_id": "2",
            "is_recursive": "0",
            "comment": "Implementação firewall",
            "is_active": "1",
        }),
    ]
    mock_sla_functions["update"].assert_called_once_with(
        "target_session_token", "Project", 9001, {"projects_id": 1000}
    )
    out = capsys.readouterr().out
    assert "CREATE Projeto Infraestrutura: novo id=9001" in out
    assert "LINK   Projeto Infraestrutura: {\"projects_id\": 1000}" in out
    assert "Resumo -> created=2 updated=0 skipped=1 linked=1" in out


def test_migrate_project_nao_vincula_pai_quando_ja_igual_no_destino(
    mock_sla_functions, projects_source, capsys
):
    source = [projects_source[0], projects_source[1]]
    alvo_10 = dict(projects_source[0])
    alvo_10["id"] = "1000"
    alvo_11 = dict(projects_source[1])
    alvo_11["id"] = "1001"
    alvo_11["projects_id"] = 1000
    mock_sla_functions["list_items"].side_effect = _list_by_side(source, [alvo_10, alvo_11])
    args = _args(itemtype="Project", update_existing=True)

    migrate(args)

    out = capsys.readouterr().out
    assert "SKIP   Projeto Migração GLPI: sem diferencas" in out
    assert "SKIP   Projeto Infraestrutura: sem diferencas" in out
    assert "LINK" not in out
    assert "Resumo -> created=0 updated=0 skipped=2 linked=0" in out
    mock_sla_functions["update"].assert_not_called()


def test_migrate_project_avisa_quando_pai_fora_da_origem(mock_sla_functions, capsys):
    orfao = {
        "id": "11", "name": "Projeto Órfão", "entities_id": "0",
        "projects_id": "99", "is_active": "1",
    }
    mock_sla_functions["list_items"].side_effect = _list_by_side([orfao], [])
    args = _args(itemtype="Project")

    migrate(args)

    out = capsys.readouterr().out
    assert "AVISO  Projeto Órfão: projects_id=99 nao esta na origem migrada" in out
    assert "Resumo -> created=1 updated=0 skipped=0 linked=0" in out


def test_migrate_project_ignora_vinculo_quando_campo_fora_de_fields(mock_sla_functions, capsys):
    filho = {
        "id": "11", "name": "Filho", "entities_id": "0", "projects_id": "10",
    }
    mock_sla_functions["list_items"].side_effect = _list_by_side([filho], [])
    args = _args(itemtype="Project", fields="name,entities_id")

    migrate(args)

    out = capsys.readouterr().out
    assert "LINK" not in out
    assert "AVISO" not in out
    assert "Resumo -> created=1 updated=0 skipped=0 linked=0" in out


def test_migrate_project_link_usa_pendente_no_dry_run(mock_sla_functions, capsys):
    pai = {"id": "1", "name": "Pai", "entities_id": "0"}
    filho = {"id": "2", "name": "Filho", "entities_id": "0", "projects_id": "1"}
    mock_sla_functions["list_items"].side_effect = _list_by_side([pai, filho], [])
    args = _args(itemtype="Project")

    migrate(args)

    out = capsys.readouterr().out
    link = [l for l in out.splitlines() if l.startswith("LINK ")][0]
    assert link.startswith("LINK   Filho: ")
    assert _json_da_linha(link) == {"projects_id": PENDENTE}
    assert "Resumo -> created=2 updated=0 skipped=0 linked=1" in out


def test_migrate_project_atualiza_vinculo_de_item_existente(
    mock_sla_functions, projects_source, capsys
):
    source = [projects_source[0], projects_source[1]]
    alvo_10 = dict(projects_source[0])
    alvo_10["id"] = "1000"
    alvo_11 = dict(projects_source[1])
    alvo_11["id"] = "1001"
    alvo_11.pop("projects_id")
    mock_sla_functions["list_items"].side_effect = _list_by_side(source, [alvo_10, alvo_11])
    args = _args(itemtype="Project", update_existing=True, execute=True)

    migrate(args)

    mock_sla_functions["update"].assert_called_once_with(
        "target_session_token", "Project", 1001, {"projects_id": 1000}
    )
    out = capsys.readouterr().out
    assert "LINK   Projeto Infraestrutura: {\"projects_id\": 1000}" in out
    assert "Resumo -> created=0 updated=0 skipped=2 linked=1" in out
    mock_sla_functions["add"].assert_not_called()


def test_migrate_project_nao_vincula_item_existente_sem_update_existing(
    mock_sla_functions, projects_source, capsys
):
    source = [projects_source[0], projects_source[1]]
    alvo_11 = {"id": "1001", "name": "Projeto Infraestrutura", "entities_id": "2"}
    mock_sla_functions["list_items"].side_effect = _list_by_side(
        source, [alvo_11]
    )
    args = _args(itemtype="Project")

    migrate(args)

    out = capsys.readouterr().out
    assert "SKIP   Projeto Infraestrutura: ja existe" in out
    assert "LINK" not in out
    assert "Resumo -> created=1 updated=0 skipped=1 linked=0" in out


def test_migrate_chama_migrate_tasks_quando_project_com_with_tasks(
    mock_sla_functions, projects_source, projects_target
):
    mock_sla_functions["list_items"].side_effect = _list_by_side(
        list(projects_source), list(projects_target)
    )
    args = _args(
        itemtype="Project",
        with_tasks=True,
        include_deleted=True,
        match_fields="name,entities_id,is_deleted",
    )

    migrate(args)

    mock_sla_functions["migrate_tasks"].assert_called_once_with(
        "source_session_token",
        "target_session_token",
        args,
        {10: 1000, 11: PENDENTE, 12: PENDENTE},
        {},
    )


def test_migrate_erro_em_migrate_tasks_encerra_as_duas_sessoes(
    mock_sla_functions, projects_source, projects_target
):
    mock_sla_functions["list_items"].side_effect = _list_by_side(
        list(projects_source), list(projects_target)
    )
    mock_sla_functions["migrate_tasks"].side_effect = RuntimeError("falha nas tarefas")
    args = _args(
        itemtype="Project",
        with_tasks=True,
        include_deleted=True,
        match_fields="name,entities_id,is_deleted",
    )

    with pytest.raises(RuntimeError, match="falha nas tarefas"):
        migrate(args)

    assert mock_sla_functions["kill"].call_args_list == [
        call("target", "target_session_token"),
        call("source", "source_session_token"),
    ]


def test_migrate_nao_chama_migrate_tasks_para_itemtype_diferente(mock_sla_functions, slas_source):
    mock_sla_functions["list_items"].side_effect = _list_by_side([slas_source[0]], [])
    args = _args(with_tasks=True)

    migrate(args)

    mock_sla_functions["migrate_tasks"].assert_not_called()


def test_migrate_nao_chama_migrate_tasks_com_with_tasks_falso(mock_sla_functions, projects_source):
    mock_sla_functions["list_items"].side_effect = _list_by_side([projects_source[0]], [])
    args = _args(itemtype="Project", with_tasks=False)

    migrate(args)

    mock_sla_functions["migrate_tasks"].assert_not_called()


# =============================================================================
# TESTES: migrate() - resumo misto
# =============================================================================

def test_migrate_resumo_misto_de_criacao_atualizacao_e_skip(
    mock_sla_functions, slas_source, capsys
):
    alvo_1 = dict(slas_source[0])
    alvo_1["id"] = "100"
    alvo_2 = {
        "id": "101", "name": "SLA Crítico", "entities_id": "0",
        "is_recursive": "1", "number_time": "99",
    }
    mock_sla_functions["list_items"].side_effect = _list_by_side(
        list(slas_source), [alvo_1, alvo_2]
    )
    args = _args(update_existing=True, execute=True)

    migrate(args)

    esperado = {
        "comment": "SLA crítico 2h",
        "number_time": "1",
        "definition_time": "7200",
        "end_of_working_day": "18:00",
        "calendars_id": "1",
        "type": "2",
    }
    mock_sla_functions["update"].assert_called_once_with(
        "target_session_token", "SLA", 101, esperado
    )
    mock_sla_functions["add"].assert_called_once_with(
        "target_session_token", "SLA", _sem_id(slas_source[2])
    )
    out = capsys.readouterr().out
    assert "SKIP   SLA Padrão: sem diferencas" in out
    assert "UPDATE SLA Crítico: " in out
    assert "CREATE SLA VIP: novo id=9001" in out
    assert "Resumo -> created=1 updated=1 skipped=1 linked=0" in out
    
# =============================================================================
# TESTES: migrate_tasks()
# =============================================================================

def _tarefa_payload(task, project_id):
    payload = {
        key: task[key]
        for key in ("name", "uuid", "planned_start_date", "planned_end_date", "progress")
        if key in task
    }
    payload["projects_id"] = project_id
    return payload


def test_migrate_tasks_cria_novas_e_vincula_pais_no_dry_run(
    mock_sla_functions, tasks_source, tasks_target, capsys
):
    mock_sla_functions["sweep_tasks"].return_value = list(tasks_source)
    mock_sla_functions["sweep_by_id"].return_value = list(tasks_target)
    args = _args(itemtype="Project")

    migrate_tasks("source_token", "target_token", args, {10: 1000, 11: 1001}, {})

    mock_sla_functions["sweep_tasks"].assert_called_once_with("source_token", args)
    mock_sla_functions["sweep_by_id"].assert_called_once_with(
        "target", "target_token", "ProjectTask", args, pause=0
    )
    out = capsys.readouterr().out
    assert "Tarefas na origem: 4 | no destino: 1" in out
    assert "SKIP   tarefa Levantamento de requisitos: ja existe" in out
    assert "CREATE tarefa Execução da migração: projeto=1000" in out
    assert "CREATE tarefa Validação e testes: projeto=1000" in out
    assert "CREATE tarefa Deploy servidores: projeto=1001" in out
    assert "LINK   tarefa Execução da migração: projecttasks_id=5000" in out
    assert "LINK   tarefa Validação e testes: projecttasks_id=-1" in out
    assert "Resumo tarefas -> created=3 updated=0 skipped=1 linked=2" in out
    mock_sla_functions["add"].assert_not_called()
    mock_sla_functions["update"].assert_not_called()
    mock_sla_functions["migrate_task_links"].assert_not_called()


def test_migrate_tasks_execute_cria_com_payload_mapeado(
    mock_sla_functions, tasks_source, capsys
):
    mock_sla_functions["sweep_tasks"].return_value = list(tasks_source)
    mock_sla_functions["sweep_by_id"].return_value = []
    mock_sla_functions["add"].side_effect = [
        {"id": "5001"}, {"id": "5002"}, {"id": "5003"}, {"id": "5004"},
    ]
    args = _args(itemtype="Project", execute=True)

    migrate_tasks("source_token", "target_token", args, {10: 1000, 11: 1001}, {})

    assert mock_sla_functions["add"].call_args_list == [
        call("target_token", "ProjectTask", _tarefa_payload(tasks_source[0], 1000)),
        call("target_token", "ProjectTask", _tarefa_payload(tasks_source[1], 1000)),
        call("target_token", "ProjectTask", _tarefa_payload(tasks_source[2], 1000)),
        call("target_token", "ProjectTask", _tarefa_payload(tasks_source[3], 1001)),
    ]
    assert mock_sla_functions["update"].call_args_list == [
        call("target_token", "ProjectTask", 5002, {"projecttasks_id": 5001}),
        call("target_token", "ProjectTask", 5003, {"projecttasks_id": 5002}),
    ]
    out = capsys.readouterr().out
    assert "CREATE tarefa Levantamento de requisitos: novo id=5001 projeto=1000" in out
    assert "LINK   tarefa Execução da migração: projecttasks_id=5001" in out
    assert "Resumo tarefas -> created=4 updated=0 skipped=0 linked=2" in out


def test_migrate_tasks_aplica_field_maps_no_payload_e_mapeia_projects_id(
    mock_sla_functions, field_maps
):
    """field_maps traduz campos da tarefa; projects_id vem do mapa de projetos."""
    tarefa = {
        "id": "1", "name": "Tarefa", "projects_id": "10",
        "entities_id": "2", "calendars_id": "1", "uuid": "u1",
    }
    mock_sla_functions["sweep_tasks"].return_value = [tarefa]
    mock_sla_functions["sweep_by_id"].return_value = []
    args = _args(itemtype="Project", execute=True)

    migrate_tasks("source_token", "target_token", args, {10: 1000}, field_maps)

    payload = mock_sla_functions["add"].call_args.args[2]
    assert payload["entities_id"] == "200"
    assert payload["calendars_id"] == "10"
    assert payload["projects_id"] == 1000


def test_migrate_tasks_skip_projeto_fora_da_migracao(mock_sla_functions, capsys):
    tarefas = [
        {"id": "1", "name": "Fora", "projects_id": "99", "uuid": "u1"},
        {"id": "2", "name": "Dentro", "projects_id": "10", "uuid": "u2"},
    ]
    mock_sla_functions["sweep_tasks"].return_value = tarefas
    mock_sla_functions["sweep_by_id"].return_value = []
    args = _args(itemtype="Project")

    migrate_tasks("source_token", "target_token", args, {10: 1000}, {})

    out = capsys.readouterr().out
    assert "SKIP   tarefa Fora: projeto 99 fora desta migracao" in out
    assert "CREATE tarefa Dentro: projeto=1000" in out
    assert "Resumo tarefas -> created=1 updated=0 skipped=1 linked=0" in out


def test_migrate_tasks_atualiza_existente_com_diferencas(
    mock_sla_functions, tasks_source, capsys
):
    existente = {
        "id": "5000", "uuid": tasks_source[0]["uuid"], "name": "Nome antigo",
        "projects_id": 1000, "planned_start_date": "2024-01-15",
        "planned_end_date": "2024-01-31", "progress": "0",
    }
    mock_sla_functions["sweep_tasks"].return_value = list(tasks_source)
    mock_sla_functions["sweep_by_id"].return_value = [existente]
    mock_sla_functions["add"].side_effect = [{"id": "5001"}, {"id": "5002"}, {"id": "5003"}]
    args = _args(itemtype="Project", update_existing=True, execute=True)

    migrate_tasks("source_token", "target_token", args, {10: 1000, 11: 1001}, {})

    assert mock_sla_functions["update"].call_args_list == [
        call("target_token", "ProjectTask", 5000, {"name": "Levantamento de requisitos"}),
        call("target_token", "ProjectTask", 5001, {"projecttasks_id": 5000}),
        call("target_token", "ProjectTask", 5002, {"projecttasks_id": 5001}),
    ]
    out = capsys.readouterr().out
    assert "UPDATE tarefa Levantamento de requisitos: name" in out
    assert "LINK   tarefa Execução da migração: projecttasks_id=5000" in out
    assert "Resumo tarefas -> created=3 updated=1 skipped=0 linked=2" in out


def test_migrate_tasks_ignora_existente_sem_diferencas(mock_sla_functions, tasks_source, capsys):
    existente = _tarefa_payload(tasks_source[0], 1000)
    existente["id"] = "5000"
    mock_sla_functions["sweep_tasks"].return_value = [tasks_source[0]]
    mock_sla_functions["sweep_by_id"].return_value = [existente]
    args = _args(itemtype="Project", update_existing=True)

    migrate_tasks("source_token", "target_token", args, {10: 1000}, {})

    out = capsys.readouterr().out
    assert "SKIP   tarefa Levantamento de requisitos: sem diferencas" in out
    assert "Resumo tarefas -> created=0 updated=0 skipped=1 linked=0" in out
    mock_sla_functions["update"].assert_not_called()


@pytest.mark.parametrize("url", ["http://source/apirest.php", "http://source/"])
def test_migrate_tasks_gera_uuid_quando_ausente(mock_sla_functions, url, monkeypatch):
    monkeypatch.setattr(settings, "SOURCE_GLPI_URL", url)
    tarefa = {"id": "7", "name": "Sem UUID", "projects_id": "10", "progress": "0"}
    mock_sla_functions["sweep_tasks"].return_value = [tarefa]
    mock_sla_functions["sweep_by_id"].return_value = []
    args = _args(itemtype="Project", execute=True)

    migrate_tasks("source_token", "target_token", args, {10: 1000}, {})

    esperado = str(uuid.uuid5(uuid.NAMESPACE_URL, "http://source/apirest.php/ProjectTask/7"))
    payload = mock_sla_functions["add"].call_args[0][2]
    assert payload["uuid"] == esperado
    assert tarefa["uuid"] == esperado


def test_migrate_tasks_avisa_pai_fora_da_migracao(mock_sla_functions, capsys):
    tarefa = {
        "id": "1", "name": "Filho", "projects_id": "10",
        "uuid": "u1", "projecttasks_id": "99",
    }
    mock_sla_functions["sweep_tasks"].return_value = [tarefa]
    mock_sla_functions["sweep_by_id"].return_value = []
    args = _args(itemtype="Project")

    migrate_tasks("source_token", "target_token", args, {10: 1000}, {})

    out = capsys.readouterr().out
    assert "AVISO  tarefa Filho: tarefa pai 99 nao esta nesta migracao" in out
    assert "Resumo tarefas -> created=1 updated=0 skipped=0 linked=0" in out


def test_migrate_tasks_nao_vincula_pai_quando_ja_igual_no_destino(
    mock_sla_functions, tasks_source, capsys
):
    alvo_100 = _tarefa_payload(tasks_source[0], 1000)
    alvo_100["id"] = "5000"
    alvo_101 = _tarefa_payload(tasks_source[1], 1000)
    alvo_101["id"] = "5001"
    alvo_101["projecttasks_id"] = "5000"
    mock_sla_functions["sweep_tasks"].return_value = [tasks_source[0], tasks_source[1]]
    mock_sla_functions["sweep_by_id"].return_value = [alvo_100, alvo_101]
    args = _args(itemtype="Project", update_existing=True)

    migrate_tasks("source_token", "target_token", args, {10: 1000}, {})

    out = capsys.readouterr().out
    assert "SKIP   tarefa Execução da migração: sem diferencas" in out
    assert "LINK" not in out
    assert "Resumo tarefas -> created=0 updated=0 skipped=2 linked=0" in out


def test_migrate_tasks_atualiza_pai_de_item_existente(
    mock_sla_functions, tasks_source, capsys
):
    alvo_100 = _tarefa_payload(tasks_source[0], 1000)
    alvo_100["id"] = "5000"
    alvo_101 = _tarefa_payload(tasks_source[1], 1000)
    alvo_101["id"] = "5001"
    mock_sla_functions["sweep_tasks"].return_value = [tasks_source[0], tasks_source[1]]
    mock_sla_functions["sweep_by_id"].return_value = [alvo_100, alvo_101]
    args = _args(itemtype="Project", update_existing=True, execute=True)

    migrate_tasks("source_token", "target_token", args, {10: 1000}, {})

    mock_sla_functions["update"].assert_called_once_with(
        "target_token", "ProjectTask", 5001, {"projecttasks_id": 5000}
    )
    out = capsys.readouterr().out
    assert "LINK   tarefa Execução da migração: projecttasks_id=5000" in out
    assert "Resumo tarefas -> created=0 updated=0 skipped=2 linked=1" in out


def test_migrate_tasks_chama_migrate_task_links_quando_with_links(
    mock_sla_functions, tasks_source, tasks_target, capsys
):
    tarefas = list(tasks_source)
    fora = {"id": "104", "name": "Tarefa fora", "projects_id": "12", "uuid": "fora"}
    mock_sla_functions["sweep_tasks"].return_value = tarefas + [fora]
    mock_sla_functions["sweep_by_id"].return_value = list(tasks_target)
    args = _args(itemtype="Project", with_links=True)

    migrate_tasks("source_token", "target_token", args, {10: 1000, 11: 1001}, {})

    mock_sla_functions["migrate_task_links"].assert_called_once_with(
        "source_token",
        "target_token",
        args,
        tarefas,
        {100: 5000, 101: PENDENTE, 102: PENDENTE, 103: PENDENTE},
    )
    out = capsys.readouterr().out
    assert "SKIP   tarefa Tarefa fora: projeto 12 fora desta migracao" in out


def test_migrate_tasks_ignora_destino_sem_uuid(mock_sla_functions, capsys):
    mock_sla_functions["sweep_tasks"].return_value = [
        {"id": "1", "name": "Sem UUID", "projects_id": "10", "uuid": "u1"},
    ]
    mock_sla_functions["sweep_by_id"].return_value = [{"id": "5000", "name": "Sem UUID"}]
    args = _args(itemtype="Project")

    migrate_tasks("source_token", "target_token", args, {10: 1000}, {})

    out = capsys.readouterr().out
    assert "ja existe" not in out
    assert "CREATE tarefa Sem UUID: projeto=1000" in out
    assert "Resumo tarefas -> created=1 updated=0 skipped=0 linked=0" in out


def test_migrate_tasks_propaga_erro_ao_criar(mock_sla_functions):
    mock_sla_functions["sweep_tasks"].return_value = [
        {"id": "1", "name": "Nova", "projects_id": "10", "uuid": "u1"},
    ]
    mock_sla_functions["sweep_by_id"].return_value = []
    mock_sla_functions["add"].side_effect = RuntimeError("falha ao criar tarefa")
    args = _args(itemtype="Project", execute=True)

    with pytest.raises(RuntimeError, match="falha ao criar tarefa"):
        migrate_tasks("source_token", "target_token", args, {10: 1000}, {})

    mock_sla_functions["kill"].assert_not_called()


def test_migrate_tasks_propaga_erro_ao_atualizar(mock_sla_functions, tasks_source):
    existente = {
        "id": "5000", "uuid": tasks_source[0]["uuid"], "name": "Nome antigo",
        "projects_id": 1000, "planned_start_date": "2024-01-15",
        "planned_end_date": "2024-01-31", "progress": "0",
    }
    mock_sla_functions["sweep_tasks"].return_value = [tasks_source[0]]
    mock_sla_functions["sweep_by_id"].return_value = [existente]
    mock_sla_functions["update"].side_effect = RuntimeError("falha ao atualizar tarefa")
    args = _args(itemtype="Project", update_existing=True, execute=True)

    with pytest.raises(RuntimeError, match="falha ao atualizar tarefa"):
        migrate_tasks("source_token", "target_token", args, {10: 1000}, {})

    mock_sla_functions["kill"].assert_not_called()


def test_migrate_tasks_propaga_erro_ao_vincular_pai(mock_sla_functions, tasks_source):
    alvo_100 = _tarefa_payload(tasks_source[0], 1000)
    alvo_100["id"] = "5000"
    alvo_101 = _tarefa_payload(tasks_source[1], 1000)
    alvo_101["id"] = "5001"
    mock_sla_functions["sweep_tasks"].return_value = [tasks_source[0], tasks_source[1]]
    mock_sla_functions["sweep_by_id"].return_value = [alvo_100, alvo_101]
    mock_sla_functions["update"].side_effect = RuntimeError("falha ao vincular tarefa")
    args = _args(itemtype="Project", update_existing=True, execute=True)

    with pytest.raises(RuntimeError, match="falha ao vincular tarefa"):
        migrate_tasks("source_token", "target_token", args, {10: 1000}, {})

    mock_sla_functions["kill"].assert_not_called()


# =============================================================================
# TESTES: migrate_task_links()
# =============================================================================

def test_migrate_task_links_cria_vinculos_no_dry_run(
    mock_sla_functions, tasks_source, capsys
):
    u = {int(task["id"]): task["uuid"] for task in tasks_source}
    source_links = [
        _link(1, 100, 101, source_uuid=u[100], target_uuid=u[101]),
        _link(2, 101, 102, source_uuid=u[101], target_uuid=u[102]),
    ]
    mock_sla_functions["list_items"].side_effect = (
        lambda side, session_token, itemtype, **kwargs: source_links if side == "source" else []
    )
    args = _args(itemtype="Project")
    task_map = {100: 5000, 101: 5001, 102: 5002, 103: 5003}

    migrate_task_links("source_token", "target_token", args, list(tasks_source), task_map)

    assert mock_sla_functions["list_items"].call_args_list == [
        call("source", "source_token", "ProjectTaskLink", range_size=100),
        call("target", "target_token", "ProjectTaskLink", range_size=100),
    ]
    out = capsys.readouterr().out
    assert "Vinculos na origem: 2 | no destino: 0" in out
    assert "CREATE vinculo 1 (100 -> 101): 5000 -> 5001 type=0" in out
    assert "CREATE vinculo 2 (101 -> 102): 5001 -> 5002 type=0" in out
    assert "AVISO" not in out
    assert "Resumo vinculos -> created=2 skipped=0" in out
    mock_sla_functions["add"].assert_not_called()


def test_migrate_task_links_execute_cria_com_payload(
    mock_sla_functions, tasks_source, capsys
):
    u = {int(task["id"]): task["uuid"] for task in tasks_source}
    link = _link(1, 100, 101, source_uuid=u[100], target_uuid=u[101])
    mock_sla_functions["list_items"].side_effect = (
        lambda side, session_token, itemtype, **kwargs: [link] if side == "source" else []
    )
    mock_sla_functions["add"].return_value = {"id": "7001"}
    args = _args(itemtype="Project", execute=True)
    task_map = {100: 5000, 101: 5001}

    migrate_task_links("source_token", "target_token", args, list(tasks_source), task_map)

    mock_sla_functions["add"].assert_called_once_with(
        "target_token",
        "ProjectTaskLink",
        {
            "projecttasks_id_source": 5000,
            "projecttasks_id_target": 5001,
            "source_uuid": u[100],
            "target_uuid": u[101],
            "type": 0,
            "lag": 0,
            "lead": 0,
        },
    )
    out = capsys.readouterr().out
    assert "CREATE vinculo 1 (100 -> 101): novo id=7001 | 5000 -> 5001 type=0" in out
    assert "Resumo vinculos -> created=1 skipped=0" in out


@pytest.mark.parametrize(
    "source_id, target_id",
    [(999, 101), (100, 999)],
    ids=["origem", "destino"],
)
def test_migrate_task_links_skip_tarefa_fora_da_migracao(
    mock_sla_functions, tasks_source, source_id, target_id, capsys
):
    link = _link(1, source_id, target_id)
    mock_sla_functions["list_items"].side_effect = (
        lambda side, session_token, itemtype, **kwargs: [link] if side == "source" else []
    )
    args = _args(itemtype="Project")
    task_map = {100: 5000, 101: 5001}

    migrate_task_links("source_token", "target_token", args, list(tasks_source), task_map)

    out = capsys.readouterr().out
    assert f"SKIP   vinculo 1 ({source_id} -> {target_id}): tarefa fora desta migracao" in out
    assert "Resumo vinculos -> created=0 skipped=1" in out
    mock_sla_functions["add"].assert_not_called()


@pytest.mark.parametrize(
    "link_type, lag, lead",
    [(9, 0, 0), (0, 32768, 0), (0, 0, -32768)],
    ids=["type", "lag", "lead"],
)
def test_migrate_task_links_skip_fora_dos_limites(
    mock_sla_functions, tasks_source, link_type, lag, lead, capsys
):
    u = {int(task["id"]): task["uuid"] for task in tasks_source}
    link = _link(
        1, 100, 101, link_type=link_type, lag=lag, lead=lead,
        source_uuid=u[100], target_uuid=u[101],
    )
    mock_sla_functions["list_items"].side_effect = (
        lambda side, session_token, itemtype, **kwargs: [link] if side == "source" else []
    )
    args = _args(itemtype="Project")
    task_map = {100: 5000, 101: 5001}

    migrate_task_links("source_token", "target_token", args, list(tasks_source), task_map)

    out = capsys.readouterr().out
    assert "type/lag/lead fora do que o GLPI aceita" in out
    assert "Resumo vinculos -> created=0 skipped=1" in out


def test_migrate_task_links_aceita_limites_do_smallint(
    mock_sla_functions, tasks_source, capsys
):
    u = {int(task["id"]): task["uuid"] for task in tasks_source}
    link = _link(
        1, 100, 101, link_type=3, lag=32767, lead=-32767,
        source_uuid=u[100], target_uuid=u[101],
    )
    mock_sla_functions["list_items"].side_effect = (
        lambda side, session_token, itemtype, **kwargs: [link] if side == "source" else []
    )
    mock_sla_functions["add"].return_value = {"id": "7001"}
    args = _args(itemtype="Project", execute=True)
    task_map = {100: 5000, 101: 5001}

    migrate_task_links("source_token", "target_token", args, list(tasks_source), task_map)

    payload = mock_sla_functions["add"].call_args[0][2]
    assert payload["type"] == 3
    assert payload["lag"] == 32767
    assert payload["lead"] == -32767
    out = capsys.readouterr().out
    assert "CREATE vinculo 1 (100 -> 101): novo id=7001 | 5000 -> 5001 type=3" in out


def test_migrate_task_links_skip_quando_ja_existe_no_destino(
    mock_sla_functions, tasks_source, capsys
):
    u = {int(task["id"]): task["uuid"] for task in tasks_source}
    link = _link(1, 100, 101, source_uuid=u[100], target_uuid=u[101])
    existente = _link(9, 5000, 5001)
    mock_sla_functions["list_items"].side_effect = (
        lambda side, session_token, itemtype, **kwargs: [link] if side == "source" else [existente]
    )
    args = _args(itemtype="Project")
    task_map = {100: 5000, 101: 5001}

    migrate_task_links("source_token", "target_token", args, list(tasks_source), task_map)

    out = capsys.readouterr().out
    assert "SKIP   vinculo 1 (100 -> 101): ja existe no destino" in out
    assert "Resumo vinculos -> created=0 skipped=1" in out


def test_migrate_task_links_pendente_cria_mesmo_com_par_existente(
    mock_sla_functions, tasks_source, capsys
):
    u = {int(task["id"]): task["uuid"] for task in tasks_source}
    link = _link(1, 100, 101, source_uuid=u[100], target_uuid=u[101])
    existente = _link(9, PENDENTE, PENDENTE)
    mock_sla_functions["list_items"].side_effect = (
        lambda side, session_token, itemtype, **kwargs: [link] if side == "source" else [existente]
    )
    args = _args(itemtype="Project")
    task_map = {100: PENDENTE, 101: PENDENTE}

    migrate_task_links("source_token", "target_token", args, list(tasks_source), task_map)

    out = capsys.readouterr().out
    assert "ja existe no destino" not in out
    assert "CREATE vinculo 1 (100 -> 101): -1 -> -1 type=0" in out
    assert "Resumo vinculos -> created=1 skipped=0" in out


def test_migrate_task_links_usa_uuid_da_tarefa_e_avisa_divergencia(
    mock_sla_functions, tasks_source, capsys
):
    u = {int(task["id"]): task["uuid"] for task in tasks_source}
    link = _link(1, 100, 101, source_uuid="uuid-errado", target_uuid=u[101])
    mock_sla_functions["list_items"].side_effect = (
        lambda side, session_token, itemtype, **kwargs: [link] if side == "source" else []
    )
    mock_sla_functions["add"].return_value = {"id": "7001"}
    args = _args(itemtype="Project", execute=True)
    task_map = {100: 5000, 101: 5001}

    migrate_task_links("source_token", "target_token", args, list(tasks_source), task_map)

    payload = mock_sla_functions["add"].call_args[0][2]
    assert payload["source_uuid"] == u[100]
    assert payload["target_uuid"] == u[101]
    out = capsys.readouterr().out
    assert (
        "AVISO  1 vinculo(s) da origem com UUID divergente. "
        "Foi usado o UUID da propria tarefa."
    ) in out
    assert "Resumo vinculos -> created=1 skipped=0" in out


def test_migrate_task_links_sem_vinculos(mock_sla_functions, tasks_source, capsys):
    mock_sla_functions["list_items"].return_value = []
    args = _args(itemtype="Project")

    migrate_task_links("source_token", "target_token", args, list(tasks_source), {})

    out = capsys.readouterr().out
    assert "Vinculos na origem: 0 | no destino: 0" in out
    assert "Resumo vinculos -> created=0 skipped=0" in out
    mock_sla_functions["add"].assert_not_called()


def test_migrate_task_links_deduplica_links_repetidos_na_mesma_execucao(
    mock_sla_functions, tasks_source, capsys
):
    u = {int(task["id"]): task["uuid"] for task in tasks_source}
    link_1 = _link(1, 100, 101, source_uuid=u[100], target_uuid=u[101])
    link_2 = _link(2, 100, 101, source_uuid=u[100], target_uuid=u[101])
    mock_sla_functions["list_items"].side_effect = (
        lambda side, session_token, itemtype, **kwargs: [link_1, link_2] if side == "source" else []
    )
    args = _args(itemtype="Project")
    task_map = {100: 5000, 101: 5001}

    migrate_task_links("source_token", "target_token", args, list(tasks_source), task_map)

    out = capsys.readouterr().out
    assert "CREATE vinculo 1 (100 -> 101)" in out
    assert "SKIP   vinculo 2 (100 -> 101): ja existe no destino" in out
    assert "Resumo vinculos -> created=1 skipped=1" in out


def test_migrate_task_links_propaga_erro_ao_criar(mock_sla_functions, tasks_source):
    u = {int(task["id"]): task["uuid"] for task in tasks_source}
    link = _link(1, 100, 101, source_uuid=u[100], target_uuid=u[101])
    mock_sla_functions["list_items"].side_effect = (
        lambda side, session_token, itemtype, **kwargs: [link] if side == "source" else []
    )
    mock_sla_functions["add"].side_effect = RuntimeError("falha ao criar vinculo")
    args = _args(itemtype="Project", execute=True)
    task_map = {100: 5000, 101: 5001}

    with pytest.raises(RuntimeError, match="falha ao criar vinculo"):
        migrate_task_links("source_token", "target_token", args, list(tasks_source), task_map)

    mock_sla_functions["kill"].assert_not_called()


def test_migrate_task_links_propaga_erro_ao_listar_vinculos(mock_sla_functions, tasks_source):
    mock_sla_functions["list_items"].side_effect = RuntimeError("falha ao listar vinculos")
    args = _args(itemtype="Project")

    with pytest.raises(RuntimeError, match="falha ao listar vinculos"):
        migrate_task_links("source_token", "target_token", args, list(tasks_source), {100: 5000})

    mock_sla_functions["add"].assert_not_called()
    mock_sla_functions["kill"].assert_not_called()


# =============================================================================
# TESTES: build_parser()
# =============================================================================

def test_build_parser_defaults_do_inspect():
    args = build_parser().parse_args(["inspect"])

    assert args.command == "inspect"
    assert args.env_file == ".env"
    assert args.itemtype == "SLA"
    assert args.range_size == 100
    assert args.sample_limit == 5
    assert args.side == "both"


def test_build_parser_defaults_do_migrate():
    args = build_parser().parse_args(["migrate"])

    assert args.command == "migrate"
    assert args.env_file == ".env"
    assert args.itemtype == "SLA"
    assert args.range_size == 100
    assert args.fields is None
    assert args.match_fields is None
    assert args.update_existing is False
    assert args.execute is False
    assert args.include_deleted is False
    assert args.with_tasks is False
    assert args.task_max_id == 3000
    assert args.task_stop_after == 200
    assert args.task_pause == 0.1
    assert args.task_cache == "tarefas_origem.json"
    assert args.with_links is False


def test_build_parser_inspect_converte_numeros_e_aceita_opcoes():
    args = build_parser().parse_args(
        [
            "inspect",
            "--itemtype", "Project",
            "--range-size", "25",
            "--sample-limit", "2",
            "--side", "target",
        ]
    )

    assert args.itemtype == "Project"
    assert args.range_size == 25
    assert args.sample_limit == 2
    assert args.side == "target"
    assert isinstance(args.range_size, int)
    assert isinstance(args.sample_limit, int)


def test_build_parser_migrate_aceita_opcoes_e_converte_numeros():
    args = build_parser().parse_args(
        [
            "migrate",
            "--itemtype", "Project",
            "--range-size", "50",
            "--fields", "name,entities_id",
            "--match-fields", "name",
            "--update-existing",
            "--execute",
            "--include-deleted",
            "--with-tasks",
            "--task-max-id", "10",
            "--task-stop-after", "1",
            "--task-pause", "0.5",
            "--task-cache", "cache.json",
            "--with-links",
        ]
    )

    assert args.itemtype == "Project"
    assert args.range_size == 50
    assert args.fields == "name,entities_id"
    assert args.match_fields == "name"
    assert args.update_existing is True
    assert args.execute is True
    assert args.include_deleted is True
    assert args.with_tasks is True
    assert args.task_max_id == 10
    assert args.task_stop_after == 1
    assert args.task_pause == 0.5
    assert args.task_cache == "cache.json"
    assert args.with_links is True
    assert isinstance(args.range_size, int)
    assert isinstance(args.task_max_id, int)
    assert isinstance(args.task_stop_after, int)
    assert isinstance(args.task_pause, float)


@pytest.mark.parametrize(
    "argv",
    [
        [],
        ["inspect", "--side", "origem"],
        ["inspect", "--range-size", "dez"],
        ["inspect", "--sample-limit", "dez"],
        ["migrate", "--range-size", "dez"],
        ["migrate", "--task-max-id", "dez"],
        ["migrate", "--task-pause", "lento"],
    ],
)
def test_build_parser_rejeita_entrada_invalida(argv):
    with pytest.raises(SystemExit) as exc:
        build_parser().parse_args(argv)

    assert exc.value.code == 2


# =============================================================================
# TESTES: main()
# =============================================================================

def test_main_inspect_ambos_inspeciona_source_e_target(monkeypatch, mock_sla_functions):
    monkeypatch.setattr("sys.argv", ["prog", "inspect"])

    assert main() == 0

    assert mock_sla_functions["inspect_side"].call_args_list == [
        call("source", "SLA", 100, 5),
        call("target", "SLA", 100, 5),
    ]


def test_main_inspect_lado_unico_com_opcoes(monkeypatch, mock_sla_functions):
    monkeypatch.setattr(
        "sys.argv",
        [
            "prog", "inspect",
            "--side", "target",
            "--itemtype", "Project",
            "--range-size", "20",
            "--sample-limit", "3",
        ],
    )

    assert main() == 0

    mock_sla_functions["inspect_side"].assert_called_once_with(
        "target", "Project", 20, 3
    )


def test_main_migrate_repassa_opcoes_e_retorna_codigo(monkeypatch, mock_sla_functions):
    monkeypatch.setattr(
        "sys.argv",
        ["prog", "migrate", "--itemtype", "Project", "--execute", "--with-tasks", "--with-links"],
    )
    mock_sla_functions["migrate"].return_value = 1

    assert main() == 1

    args = mock_sla_functions["migrate"].call_args.args[0]
    assert args.command == "migrate"
    assert args.itemtype == "Project"
    assert args.execute is True
    assert args.with_tasks is True
    assert args.with_links is True


def test_main_env_file_invalido_encerra_antes_de_inspecionar(
    monkeypatch, mock_sla_functions
):
    monkeypatch.setattr("sys.argv", ["prog", "--env-file", "outro.env", "inspect"])

    with pytest.raises(SystemExit) as exc:
        main()

    assert exc.value.code == 2
    mock_sla_functions["inspect_side"].assert_not_called()
    mock_sla_functions["migrate"].assert_not_called()