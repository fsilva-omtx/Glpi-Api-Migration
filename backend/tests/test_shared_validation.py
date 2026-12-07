from app.shared.validation import is_calar

# =============================================================================
# TESTES: is_calar()
# =============================================================================

def test_is_calar_none_retorna_true():
    assert is_calar(None) is True


def test_is_calar_string_retorna_true():
    assert is_calar("texto") is True


def test_is_calar_string_vazia_retorna_true():
    assert is_calar("") is True


def test_is_calar_int_retorna_true():
    assert is_calar(42) is True


def test_is_calar_float_retorna_true():
    assert is_calar(3.14) is True


def test_is_calar_bool_true_retorna_true():
    assert is_calar(True) is True


def test_is_calar_bool_false_retorna_true():
    assert is_calar(False) is True


def test_is_calar_zero_retorna_true():
    assert is_calar(0) is True


def test_is_calar_lista_retorna_false():
    assert is_calar([1, 2, 3]) is False


def test_is_calar_dict_retorna_false():
    assert is_calar({"a": 1}) is False


def test_is_calar_tupla_retorna_false():
    assert is_calar((1, 2)) is False


def test_is_calar_set_retorna_false():
    assert is_calar({1, 2}) is False


def test_is_calar_objeto_personalizado_retorna_false():
    class Custom:
        pass
    assert is_calar(Custom()) is False