import pytest

from app.shared.normalize import as_int


# =============================================================================
# TESTES: as_int()
# =============================================================================

def test_as_int_string_numerica():
    assert as_int("12") == 12


def test_as_int_string_negativa():
    assert as_int("-5") == -5


def test_as_int_zero_string():
    assert as_int("0") == 0


def test_as_int_inteiro_retorna_mesmo():
    assert as_int(42) == 42


def test_as_int_none_retorna_none():
    assert as_int(None) is None


def test_as_int_string_vazia_retorna_none():
    assert as_int("") is None


def test_as_int_whitespace_retorna_none():
    assert as_int("   ") is None


def test_as_int_string_nao_numerica_retorna_none():
    assert as_int("abc") is None


def test_as_int_float_string_retorna_none():
    """int('3.14') falha - retorna None."""
    assert as_int("3.14") is None


def test_as_int_bool_true_retorna_um():
    """bool é subclasse de int: int(True) == 1."""
    assert as_int(True) == 1


def test_as_int_bool_false_retorna_zero():
    """bool é subclasse de int: int(False) == 0."""
    assert as_int(False) == 0


def test_as_int_lista_retorna_none():
    assert as_int([1, 2]) is None


def test_as_int_dict_retorna_none():
    assert as_int({"a": 1}) is None


def test_as_int_string_com_espacos_retorna_int():
    """int(' 12 ') aceita espaços ao redor."""
    assert as_int(" 12 ") == 12


def test_as_int_string_com_espacos_negativa():
    assert as_int(" -5 ") == -5


def test_as_int_float_positivo_trunca():
    assert as_int(3.9) == 3


def test_as_int_float_negativo_trunca():
    assert as_int(-3.9) == -3


def test_as_int_float_nan_retorna_none():
    assert as_int(float("nan")) is None


@pytest.mark.parametrize("value", [float("inf"), float("-inf")])
def test_as_int_infinito_retorna_none(value):
    assert as_int(value) is None