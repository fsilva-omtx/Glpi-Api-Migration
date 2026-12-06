import os
import runpy
from pathlib import Path
from unittest.mock import patch

import pytest


RAIZ_PROJETO = Path(__file__).resolve().parents[2]
SETTINGS_REAL = RAIZ_PROJETO / "app" / "config" / "settings.py"

CONSTANTES = [
    "SOURCE_GLPI_URL",
    "SOURCE_GLPI_APP_TOKEN",
    "SOURCE_GLPI_USER_TOKEN",
    "TARGET_GLPI_URL",
    "TARGET_ENTITY_ROOT_ID",
    "TARGET_GLPI_APP_TOKEN",
    "TARGET_GLPI_USER_TOKEN",
    "GLPI_FIELD_MAPS",
    "GLPI_RULE_FIELD_MAPS",
    "GLPI_RULE_CHILD_FIELD_MAPS",
]

CASOS_PRIORIDADE = [
    pytest.param(None, "valor_arquivo", "valor_arquivo", id="ausente-no-ambiente"),
    pytest.param(
        "valor_ambiente",
        "valor_arquivo",
        "valor_ambiente",
        id="ambiente-preenchido",
    ),
    pytest.param("", "valor_arquivo", "", id="ambiente-vazio"),
    pytest.param(
        "valor_ambiente",
        None,
        "valor_ambiente",
        id="chave-ausente-no-env",
    ),
    pytest.param(None, None, "", id="ausente-em-ambos"),
]

VALORES_PRESERVADOS = [
    pytest.param(
        "TARGET_ENTITY_ROOT_ID",
        "0",
        id="id-zero-continua-string",
    ),
    pytest.param(
        "SOURCE_GLPI_URL",
        "nao-e-uma-url-valida",
        id="url-nao-validada",
    ),
    pytest.param(
        "GLPI_FIELD_MAPS",
        '{"users_id": {"1": "10"}}',
        id="mapa-de-campos-continua-string",
    ),
    pytest.param(
        "GLPI_RULE_FIELD_MAPS",
        '{"entities_id": {"2": "2000"}}',
        id="mapa-de-regras-continua-string",
    ),
    pytest.param(
        "GLPI_RULE_CHILD_FIELD_MAPS",
        "{invalido",
        id="mapa-invalido-nao-interpretado",
    ),
]


# =============================================================================
# HELPERS
# =============================================================================

def _cria_app_temporario(tmp_path, linhas_env=None):
    app = tmp_path / "app"
    config = app / "config"
    config.mkdir(parents=True)

    settings = config / "settings.py"
    settings.write_text(SETTINGS_REAL.read_text(encoding="utf-8"), encoding="utf-8")

    if linhas_env is not None:
        conteudo = "\n".join(linhas_env)
        (app / ".env").write_text(conteudo, encoding="utf-8")

    return app, settings


def _executa_settings(settings, ambiente):
    with patch.dict(os.environ, ambiente, clear=True):
        return runpy.run_path(str(settings.resolve()))


# =============================================================================
# TESTES: caminho e isolamento do .env
# =============================================================================

def test_base_dir_aponta_para_app_temporario(tmp_path):
    app, settings = _cria_app_temporario(
        tmp_path, ["SOURCE_GLPI_URL=http://arquivo"]
    )

    namespace = _executa_settings(settings, {})

    assert namespace["BASE_DIR"] == app.resolve()
    assert (namespace["BASE_DIR"] / ".env").exists()
    assert namespace["SOURCE_GLPI_URL"] == "http://arquivo"


def test_carregamento_independe_do_cwd(tmp_path, monkeypatch):
    app, settings = _cria_app_temporario(
        tmp_path, ["SOURCE_GLPI_URL=http://da-app"]
    )
    cwd = tmp_path / "cwd"
    cwd.mkdir()
    (cwd / ".env").write_text("SOURCE_GLPI_URL=http://do-cwd\n", encoding="utf-8")
    monkeypatch.chdir(cwd)

    namespace = _executa_settings(settings, {})

    assert namespace["BASE_DIR"] == app.resolve()
    assert namespace["SOURCE_GLPI_URL"] == "http://da-app"


# =============================================================================
# TESTES: prioridade entre ambiente e .env
# =============================================================================

@pytest.mark.parametrize("constante", CONSTANTES)
@pytest.mark.parametrize("ambiente, valor_env, esperado", CASOS_PRIORIDADE)
def test_prioridade_entre_ambiente_e_env(
    tmp_path, constante, ambiente, valor_env, esperado
):
    linhas_env = [] if valor_env is None else [f"{constante}={valor_env}"]
    _, settings = _cria_app_temporario(tmp_path, linhas_env)
    valores_ambiente = {} if ambiente is None else {constante: ambiente}

    namespace = _executa_settings(settings, valores_ambiente)

    assert namespace[constante] == esperado


# =============================================================================
# TESTES: arquivo .env ausente ou vazio
# =============================================================================

@pytest.mark.parametrize(
    "linhas_env",
    [None, []],
    ids=["arquivo-ausente", "arquivo-vazio"],
)
def test_env_ausente_ou_vazio_nao_lanca_e_preserva_ambiente(tmp_path, linhas_env):
    _, settings = _cria_app_temporario(tmp_path, linhas_env)

    namespace = _executa_settings(
        settings, {"SOURCE_GLPI_URL": "http://ambiente"}
    )

    assert namespace["SOURCE_GLPI_URL"] == "http://ambiente"
    for constante in CONSTANTES:
        if constante != "SOURCE_GLPI_URL":
            assert namespace[constante] == ""


# =============================================================================
# TESTES: preservação dos valores
# =============================================================================

@pytest.mark.parametrize("constante, valor", VALORES_PRESERVADOS)
def test_preserva_valores_sem_validar_nem_interpretar(tmp_path, constante, valor):
    _, settings = _cria_app_temporario(
        tmp_path, [f"{constante}={valor}"]
    )

    namespace = _executa_settings(settings, {})

    assert namespace[constante] == valor
    assert isinstance(namespace[constante], str)
    assert not isinstance(namespace[constante], (int, dict))


# =============================================================================
# TESTES: momento do carregamento
# =============================================================================

def test_constante_nao_muda_quando_ambiente_muda_apos_carregamento(tmp_path):
    _, settings = _cria_app_temporario(
        tmp_path, ["SOURCE_GLPI_URL=http://do-arquivo"]
    )

    with patch.dict(os.environ, {}, clear=True):
        namespace = runpy.run_path(str(settings.resolve()))
        os.environ["SOURCE_GLPI_URL"] = "http://alterado"

        assert namespace["SOURCE_GLPI_URL"] == "http://do-arquivo"

        novo_namespace = runpy.run_path(str(settings.resolve()))

    assert novo_namespace["SOURCE_GLPI_URL"] == "http://alterado"