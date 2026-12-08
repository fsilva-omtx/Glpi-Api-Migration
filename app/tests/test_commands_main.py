import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from app.commands.__main__ import main


EXECUTAVEL = r"C:\Python312\python.exe"
RAIZ_PROJETO = Path(__file__).resolve().parents[2]

# No Windows, os.execv encerra o processo atual com 0 apos iniciar o filho,
# sem propagar o SystemExit(2) do parser da migration.
CODIGO_DA_MIGRATION = 0 if sys.platform == "win32" else 2


# =============================================================================
# HELPERS
# =============================================================================

def _esperado(modulo, argumentos, executavel=EXECUTAVEL):
    return (
        executavel,
        [executavel, "-m", f"app.migrations.{modulo}", *argumentos],
    )


def _executa(monkeypatch, argv, executavel=EXECUTAVEL):
    monkeypatch.setattr(sys, "argv", ["prog", *argv])
    monkeypatch.setattr(sys, "executable", executavel)

    with patch("app.commands.__main__.os.execv") as mock_execv:
        retorno = main()

    return retorno, mock_execv


def _executa_com_system_exit(monkeypatch, argv, executavel=EXECUTAVEL):
    monkeypatch.setattr(sys, "argv", ["prog", *argv])
    monkeypatch.setattr(sys, "executable", executavel)

    with patch("app.commands.__main__.os.execv") as mock_execv:
        with pytest.raises(SystemExit) as exc_info:
            main()

    return exc_info.value, mock_execv


def _roda_entrypoint(*args):
    return subprocess.run(
        [sys.executable, "-m", "app.commands", *args],
        cwd=RAIZ_PROJETO,
        capture_output=True,
        text=True,
        timeout=30,
    )


# =============================================================================
# MATRIZES
# =============================================================================

ROTAS_MIGRATE = [
    pytest.param(["entity"], "migrate_entities", ["migrate"], id="entity"),
    pytest.param(["generica"], "migrate_service_levels", ["migrate"], id="generica"),
    pytest.param(
        ["projetos"],
        "migrate_service_levels",
        ["migrate", "--itemtype", "Project", "--fields", "all"],
        id="projetos",
    ),
    pytest.param(
        ["rule", "--subtipo", "RuleMailCollector"],
        "migrate_mail_receiver_rules",
        ["migrate", "--rule-subtype", "RuleMailCollector"],
        id="rule-mail",
    ),
    pytest.param(
        ["rule", "--subtipo", "RuleTicket"],
        "migrate_ticket_business_rules",
        ["migrate", "--rule-subtype", "RuleTicket"],
        id="rule-ticket",
    ),
    pytest.param(["ticket"], "migrate_tickets", [], id="ticket"),
]

ROTAS_INSPECT = [
    pytest.param(
        ["inspecao", "entity"],
        "migrate_entities",
        ["inspect"],
        id="entity",
    ),
    pytest.param(
        ["inspecao", "generica"],
        "migrate_service_levels",
        ["inspect"],
        id="generica",
    ),
    pytest.param(
        ["inspecao", "projetos"],
        "migrate_service_levels",
        ["inspect", "--itemtype", "Project"],
        id="projetos-sem-fields-all",
    ),
    pytest.param(
        ["inspecao", "rule", "--subtipo", "RuleMailCollector"],
        "migrate_mail_receiver_rules",
        ["inspect", "--rule-subtype", "RuleMailCollector"],
        id="rule-mail",
    ),
    pytest.param(
        ["inspecao", "rule", "--subtipo", "RuleTicket"],
        "migrate_ticket_business_rules",
        ["inspect", "--rule-subtype", "RuleTicket"],
        id="rule-ticket",
    ),
]

OPCOES_ENCAMINHADAS = [
    pytest.param(
        ["entity", "--execute", "--range-size", "25", "--with-tasks"],
        "migrate_entities",
        ["migrate", "--execute", "--range-size", "25", "--with-tasks"],
        id="entity",
    ),
    pytest.param(
        ["inspecao", "generica", "--side", "source", "--sample-limit", "3"],
        "migrate_service_levels",
        ["inspect", "--side", "source", "--sample-limit", "3"],
        id="inspecao-generica",
    ),
    pytest.param(
        ["projetos", "--fields", "name", "--with-tasks", "--execute"],
        "migrate_service_levels",
        [
            "migrate", "--itemtype", "Project", "--fields", "all",
            "--fields", "name", "--with-tasks", "--execute",
        ],
        id="projetos-opcoes-depois-dos-padroes",
    ),
    pytest.param(
        ["inspecao", "projetos", "--range-size", "10", "--side", "target"],
        "migrate_service_levels",
        ["inspect", "--itemtype", "Project", "--range-size", "10", "--side", "target"],
        id="inspecao-projetos-sem-fields-all",
    ),
    pytest.param(
        ["rule", "--subtipo", "RuleTicket", "--execute"],
        "migrate_ticket_business_rules",
        ["migrate", "--rule-subtype", "RuleTicket", "--execute"],
        id="rule",
    ),
    pytest.param(
        ["inspecao", "rule", "--subtipo", "RuleMailCollector", "--execute"],
        "migrate_mail_receiver_rules",
        ["inspect", "--rule-subtype", "RuleMailCollector", "--execute"],
        id="inspecao-rule",
    ),
    pytest.param(
        [
            "ticket", "--limit", "10", "--execute",
            "--depara-file", r"C:\dados de saída\depara.json",
        ],
        "migrate_tickets",
        [
            "--limit", "10", "--execute",
            "--depara-file", r"C:\dados de saída\depara.json",
        ],
        id="ticket-caminho-com-espaco",
    ),
    pytest.param(
        ["entity", "--opcao-desconhecida", "valor"],
        "migrate_entities",
        ["migrate", "--opcao-desconhecida", "valor"],
        id="opcao-desconhecida",
    ),
]

ENTRADAS_INVALIDAS = [
    pytest.param([], id="sem-comando"),
    pytest.param(["comando-inexistente"], id="comando-inexistente"),
    pytest.param(["inspecao"], id="inspecao-sem-recurso"),
    pytest.param(["inspecao", "ticket"], id="inspecao-ticket"),
    pytest.param(["inspecao", "recurso-invalido"], id="inspecao-recurso-invalido"),
    pytest.param(["rule"], id="rule-sem-subtipo"),
    pytest.param(["rule", "--subtipo"], id="rule-subtipo-sem-valor"),
    pytest.param(["rule", "--subtipo", "RuleInvalido"], id="rule-subtipo-invalido"),
    pytest.param(["inspecao", "rule"], id="inspecao-rule-sem-subtipo"),
    pytest.param(
        ["inspecao", "rule", "--subtipo"], id="inspecao-rule-subtipo-sem-valor"
    ),
    pytest.param(
        ["inspecao", "rule", "--subtipo", "RuleInvalido"],
        id="inspecao-rule-subtipo-invalido",
    ),
]

AJUDAS_QUE_ENCERRAM = [
    pytest.param(["--help"], id="principal"),
    pytest.param(["inspecao", "--help"], id="inspecao"),
    pytest.param(["rule", "--help"], id="rule"),
    pytest.param(["inspecao", "rule", "--help"], id="inspecao-rule"),
]

AJUDAS_ENCAMINHADAS = [
    pytest.param(
        ["entity", "--help"],
        "migrate_entities",
        ["migrate", "--help"],
        id="entity",
    ),
    pytest.param(
        ["generica", "--help"],
        "migrate_service_levels",
        ["migrate", "--help"],
        id="generica",
    ),
    pytest.param(
        ["projetos", "--help"],
        "migrate_service_levels",
        ["migrate", "--itemtype", "Project", "--fields", "all", "--help"],
        id="projetos",
    ),
    pytest.param(
        ["ticket", "--help"],
        "migrate_tickets",
        ["--help"],
        id="ticket",
    ),
    pytest.param(
        ["inspecao", "entity", "--help"],
        "migrate_entities",
        ["inspect", "--help"],
        id="inspecao-entity",
    ),
    pytest.param(
        ["inspecao", "generica", "--help"],
        "migrate_service_levels",
        ["inspect", "--help"],
        id="inspecao-generica",
    ),
    pytest.param(
        ["inspecao", "projetos", "--help"],
        "migrate_service_levels",
        ["inspect", "--itemtype", "Project", "--help"],
        id="inspecao-projetos",
    ),
]

REJEICOES_DA_MIGRATION = [
    pytest.param(
        ["entity", "--opcao-invalida"],
        "migrate_entities",
        id="entity",
    ),
    pytest.param(
        ["rule", "--subtipo", "RuleTicket", "--opcao-invalida"],
        "migrate_ticket_business_rules",
        id="rule-ticket",
    ),
    pytest.param(
        ["rule", "--subtipo", "RuleMailCollector", "--opcao-invalida"],
        "migrate_mail_receiver_rules",
        id="rule-mail",
    ),
]


# =============================================================================
# TESTES: encaminhamento de todos os comandos
# =============================================================================

@pytest.mark.parametrize("argv, modulo, argumentos", ROTAS_MIGRATE)
def test_encaminha_comandos_de_migracao(monkeypatch, argv, modulo, argumentos):
    retorno, mock_execv = _executa(monkeypatch, argv)

    assert retorno is None
    mock_execv.assert_called_once_with(*_esperado(modulo, argumentos))


@pytest.mark.parametrize("argv, modulo, argumentos", ROTAS_INSPECT)
def test_encaminha_comandos_de_inspecao(monkeypatch, argv, modulo, argumentos):
    retorno, mock_execv = _executa(monkeypatch, argv)

    assert retorno is None
    mock_execv.assert_called_once_with(*_esperado(modulo, argumentos))


# =============================================================================
# TESTES: repasse das opções
# =============================================================================

@pytest.mark.parametrize("argv, modulo, argumentos", OPCOES_ENCAMINHADAS)
def test_repasse_opcoes_completas_na_ordem_recebida(
    monkeypatch, argv, modulo, argumentos
):
    _, mock_execv = _executa(monkeypatch, argv)

    mock_execv.assert_called_once_with(*_esperado(modulo, argumentos))


def test_repasse_mantem_ordem_nao_alfabetica(monkeypatch):
    _, mock_execv = _executa(
        monkeypatch,
        ["ticket", "--zeta", "1", "--alpha", "2", "--execute"],
    )

    mock_execv.assert_called_once_with(
        EXECUTAVEL,
        [
            EXECUTAVEL, "-m", "app.migrations.migrate_tickets",
            "--zeta", "1", "--alpha", "2", "--execute",
        ],
    )


# =============================================================================
# TESTES: entradas inválidas
# =============================================================================

@pytest.mark.parametrize("argv", ENTRADAS_INVALIDAS)
def test_entradas_invalidas_encerram_com_dois_sem_executar(monkeypatch, argv):
    exc, mock_execv = _executa_com_system_exit(monkeypatch, argv)

    assert exc.code == 2
    mock_execv.assert_not_called()


# =============================================================================
# TESTES: ajuda
# =============================================================================

@pytest.mark.parametrize("argv", AJUDAS_QUE_ENCERRAM)
def test_ajuda_encerra_com_zero_sem_executar(monkeypatch, argv):
    exc, mock_execv = _executa_com_system_exit(monkeypatch, argv)

    assert exc.code == 0
    mock_execv.assert_not_called()


@pytest.mark.parametrize("argv, modulo, argumentos", AJUDAS_ENCAMINHADAS)
def test_ajuda_dos_recursos_sem_add_help_e_encaminhada(
    monkeypatch, argv, modulo, argumentos
):
    retorno, mock_execv = _executa(monkeypatch, argv)

    assert retorno is None
    mock_execv.assert_called_once_with(*_esperado(modulo, argumentos))


# =============================================================================
# TESTES: execução do processo
# =============================================================================

def test_execv_recebe_executavel_e_argv_completos(monkeypatch):
    retorno, mock_execv = _executa(
        monkeypatch,
        ["rule", "--subtipo", "RuleMailCollector", "--execute"],
    )

    assert retorno is None
    mock_execv.assert_called_once_with(
        EXECUTAVEL,
        [
            EXECUTAVEL,
            "-m",
            "app.migrations.migrate_mail_receiver_rules",
            "migrate",
            "--rule-subtype",
            "RuleMailCollector",
            "--execute",
        ],
    )


def test_execv_propaga_os_error(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["prog", "entity", "--execute"])
    monkeypatch.setattr(sys, "executable", EXECUTAVEL)

    with patch("app.commands.__main__.os.execv") as mock_execv:
        mock_execv.side_effect = OSError("exec falhou")

        with pytest.raises(OSError, match="exec falhou"):
            main()


# =============================================================================
# TESTES: códigos de saída
# =============================================================================

def test_main_retorna_none_quando_execv_retorna_normalmente(monkeypatch):
    retorno, mock_execv = _executa(monkeypatch, ["generica"])

    assert retorno is None
    mock_execv.assert_called_once()


def test_entrypoint_ajuda_principal_encerra_com_zero():
    resultado = _roda_entrypoint("--help")

    assert resultado.returncode == 0
    assert "Escolha" in resultado.stdout


def test_entrypoint_ajuda_de_inspecao_encerra_com_zero():
    resultado = _roda_entrypoint("inspecao", "--help")

    assert resultado.returncode == 0


def test_entrypoint_sem_argumentos_encerra_com_dois():
    resultado = _roda_entrypoint()

    assert resultado.returncode == 2


def test_entrypoint_inspecao_sem_recurso_encerra_com_dois():
    resultado = _roda_entrypoint("inspecao")

    assert resultado.returncode == 2


def test_entrypoint_rule_sem_subtipo_encerra_com_dois():
    resultado = _roda_entrypoint("rule")

    assert resultado.returncode == 2


def test_entrypoint_entity_help_exibe_ajuda_da_migration():
    resultado = _roda_entrypoint("entity", "--help")

    assert resultado.returncode == 0
    assert "usage: migrate_entities.py migrate" in resultado.stdout
    assert "--skip-root" in resultado.stdout


def test_entrypoint_inspecao_projetos_help_exibe_ajuda_da_inspecao():
    resultado = _roda_entrypoint("inspecao", "projetos", "--help")

    assert resultado.returncode == 0
    assert "usage: migrate_service_levels.py inspect" in resultado.stdout
    assert "--sample-limit" in resultado.stdout


@pytest.mark.parametrize("argv, modulo", REJEICOES_DA_MIGRATION)
def test_entrypoint_rejeicao_da_migration_chega_ao_stderr(argv, modulo):
    resultado = _roda_entrypoint(*argv)

    assert resultado.returncode == CODIGO_DA_MIGRATION
    assert "unrecognized arguments: --opcao-invalida" in resultado.stderr
    assert modulo in resultado.stderr