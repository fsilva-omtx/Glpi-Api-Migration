import json

import pytest
from app.shared.parse import parse_csv, parse_json, parse_total


# =============================================================================
# TESTES: parse_csv()
# =============================================================================

def test_parse_csv_retorna_default_quando_none():
    assert parse_csv(None, ["a", "b"]) == ["a", "b"]


def test_parse_csv_retorna_default_quando_string_vazia():
    assert parse_csv("", ["a", "b"]) == ["a", "b"]


def test_parse_csv_whitespace_retorna_lista_vazia():
    """Whitespace é splitado e itens vazios são filtrados, resultando em lista vazia."""
    assert parse_csv("   ", ["a", "b"]) == []


def test_parse_csv_split_simples():
    assert parse_csv("a,b,c", []) == ["a", "b", "c"]


def test_parse_csv_remove_espacos_ao_redor():
    assert parse_csv("a, b , c ", []) == ["a", "b", "c"]


def test_parse_csv_ignora_itens_vazios():
    assert parse_csv("a,,b, ,c", []) == ["a", "b", "c"]


def test_parse_csv_lista_vazia_retorna_default():
    assert parse_csv("", ["default"]) == ["default"]


@pytest.mark.parametrize("value", [None, ""])
def test_parse_csv_nao_modifica_default_original(value):
    default = ["a", "b"]
    result = parse_csv(value, default)
    assert result == default
    assert result is not default
    result[0] = "x"
    result.append("c")
    assert default == ["a", "b"]


# =============================================================================
# TESTES: parse_json()
# =============================================================================

def test_parse_json_retorna_dict_vazio_quando_none():
    assert parse_json(None) == {}


def test_parse_json_retorna_dict_vazio_quando_string_vazia():
    assert parse_json("") == {}


def test_parse_json_whitespace_levanta_value_error():
    """Whitespace não é considerado vazio - json.loads falha."""
    with pytest.raises(ValueError, match="JSON invalido"):
        parse_json("   ")


def test_parse_json_parse_valido():
    assert parse_json('{"a": 1, "b": "test"}') == {"a": 1, "b": "test"}


def test_parse_json_parse_array_retorna_erro():
    with pytest.raises(ValueError, match="O JSON precisa ser um objeto"):
        parse_json("[1, 2, 3]")


def test_parse_json_parse_string_retorna_erro():
    with pytest.raises(ValueError, match="O JSON precisa ser um objeto"):
        parse_json('"string"')


def test_parse_json_parse_number_retorna_erro():
    with pytest.raises(ValueError, match="O JSON precisa ser um objeto"):
        parse_json("123")


@pytest.mark.parametrize("raw", ["null", "true", "false"])
def test_parse_json_literais_nao_objeto_retornam_erro(raw):
    with pytest.raises(ValueError, match="O JSON precisa ser um objeto"):
        parse_json(raw)


def test_parse_json_invalido_levanta_value_error():
    with pytest.raises(ValueError, match="JSON invalido"):
        parse_json("{invalid}")


def test_parse_json_invalido_mensagem_contem_erro_original():
    with pytest.raises(ValueError, match="JSON invalido") as exc:
        parse_json("{invalid}")

    assert "Expecting" in str(exc.value)
    assert isinstance(exc.value.__cause__, json.JSONDecodeError)


# =============================================================================
# TESTES: parse_total()
# =============================================================================

def test_parse_total_retorna_none_quando_sem_barra():
    assert parse_total("items 0-49") is None


def test_parse_total_retorna_none_quando_vazio():
    assert parse_total("") is None


def test_parse_total_extrai_total_valido():
    assert parse_total("items 0-49/150") == 150


def test_parse_total_extrai_total_com_espacos():
    assert parse_total("items 0-49 / 150 ") == 150


def test_parse_total_retorna_none_quando_total_nao_numerico():
    assert parse_total("items 0-49/abc") is None


def test_parse_total_funciona_com_diferentes_formatos():
    assert parse_total("0-9/100") == 100
    assert parse_total("*/500") == 500
    assert parse_total("10-19/200") == 200


def test_parse_total_zero_retorna_zero():
    assert parse_total("items 0-0/0") == 0


def test_parse_total_desconhecido_retorna_none():
    assert parse_total("items 0-49/*") is None


def test_parse_total_sufixo_vazio_retorna_none():
    assert parse_total("items 0-49/") is None
