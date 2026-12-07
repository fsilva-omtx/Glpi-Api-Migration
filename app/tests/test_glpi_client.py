import pytest
from unittest.mock import patch, MagicMock
import urllib.error
from app.glpi.client import send_request, init_session, kill_session


# =============================================================================
# TESTES: send_request()
# =============================================================================

def test_send_request_get_sem_payload(mock_settings):
    with patch("urllib.request.urlopen") as mock_urlopen:
        mock_response = MagicMock()
        mock_response.read.return_value = b'{"id": 1, "name": "Test"}'
        mock_response.headers = {"Content-Type": "application/json"}
        mock_urlopen.return_value.__enter__.return_value = mock_response

        data, headers = send_request("source", "GET", "Entity/1")

        assert data == {"id": 1, "name": "Test"}
        assert headers["Content-Type"] == "application/json"


def test_send_request_post_com_payload(mock_settings):
    with patch("urllib.request.urlopen") as mock_urlopen:
        mock_response = MagicMock()
        mock_response.read.return_value = b'{"id": 2}'
        mock_response.headers = {}
        mock_urlopen.return_value.__enter__.return_value = mock_response

        data, headers = send_request(
            "target", "POST", "Entity/",
            payload={"input": {"name": "Novo"}}
        )

        assert data == {"id": 2}
        call_args = mock_urlopen.call_args[0][0]
        assert call_args.data is not None
        assert b"Novo" in call_args.data


def test_send_request_com_query_params(mock_settings):
    with patch("urllib.request.urlopen") as mock_urlopen:
        mock_response = MagicMock()
        mock_response.read.return_value = b'[]'
        mock_response.headers = {}
        mock_urlopen.return_value.__enter__.return_value = mock_response

        data, _ = send_request("source", "GET", "Entity/", query={"range": "0-9", "order": "ASC"})

        assert data == []
        call_args = mock_urlopen.call_args[0][0]
        assert "range=0-9" in call_args.full_url
        assert "order=ASC" in call_args.full_url


def test_send_request_com_session_token(mock_settings):
    with patch("urllib.request.Request") as mock_request_class, \
         patch("urllib.request.urlopen") as mock_urlopen:
        mock_response = MagicMock()
        mock_response.read.return_value = b'{}'
        mock_response.headers = {}
        mock_urlopen.return_value.__enter__.return_value = mock_response

        send_request("source", "GET", "Entity/", session_token="abc123")

        # Verifica headers passados para Request constructor
        call_kwargs = mock_request_class.call_args.kwargs
        assert call_kwargs["headers"]["Session-Token"] == "abc123"


def test_send_request_com_extra_header(mock_settings):
    with patch("urllib.request.Request") as mock_request_class, \
         patch("urllib.request.urlopen") as mock_urlopen:
        mock_response = MagicMock()
        mock_response.read.return_value = b'{}'
        mock_response.headers = {}
        mock_urlopen.return_value.__enter__.return_value = mock_response

        send_request("source", "GET", "Entity/", extra_header={"X-Custom": "value"})

        call_kwargs = mock_request_class.call_args.kwargs
        assert call_kwargs["headers"]["X-Custom"] == "value"


def test_send_request_app_token_no_headers(mock_settings):
    with patch("urllib.request.Request") as mock_request_class, \
         patch("urllib.request.urlopen") as mock_urlopen:
        mock_response = MagicMock()
        mock_response.read.return_value = b'{}'
        mock_response.headers = {}
        mock_urlopen.return_value.__enter__.return_value = mock_response

        send_request("source", "GET", "Entity/")

        call_kwargs = mock_request_class.call_args.kwargs
        assert call_kwargs["headers"]["App-Token"] == "src_app_token"


def test_send_request_target_usa_target_config(mock_settings):
    with patch("urllib.request.Request") as mock_request_class, \
         patch("urllib.request.urlopen") as mock_urlopen:
        mock_response = MagicMock()
        mock_response.read.return_value = b'{}'
        mock_response.headers = {}
        mock_urlopen.return_value.__enter__.return_value = mock_response

        send_request("target", "GET", "Entity/")

        call_kwargs = mock_request_class.call_args.kwargs
        # Verifica URL construída (passada como primeiro arg posicional)
        call_args = mock_request_class.call_args
        assert "target" in call_args.args[0]
        assert call_kwargs["headers"]["App-Token"] == "tgt_app_token"


def test_send_request_url_sem_apirest_adiciona(mock_settings, monkeypatch):
    monkeypatch.setattr("app.config.settings.SOURCE_GLPI_URL", "http://source")
    with patch("urllib.request.Request") as mock_request_class, \
         patch("urllib.request.urlopen") as mock_urlopen:
        mock_response = MagicMock()
        mock_response.read.return_value = b'{}'
        mock_response.headers = {}
        mock_urlopen.return_value.__enter__.return_value = mock_response

        send_request("source", "GET", "Entity/")

        call_args = mock_request_class.call_args
        assert "/apirest.php/Entity/" in call_args.args[0]


def test_send_request_erro_url_nao_configurada(mock_settings, monkeypatch):
    monkeypatch.setattr("app.config.settings.SOURCE_GLPI_URL", "")
    with pytest.raises(ValueError, match="Url nao informada"):
        send_request("source", "GET", "Entity/")


# ---- Tratamento de erros HTTP ----

def test_send_request_http_403_levanta_permission_error(mock_settings):
    with patch("urllib.request.urlopen") as mock_urlopen:
        http_error = urllib.error.HTTPError(
            "http://source/apirest.php/Entity/", 403, "Forbidden", {}, None
        )
        mock_urlopen.side_effect = http_error

        with pytest.raises(PermissionError, match="Acesso negado") as exc_info:
            send_request("source", "GET", "Entity/")

        assert exc_info.value.__cause__ is http_error


def test_send_request_http_404_levanta_lookup_error(mock_settings):
    with patch("urllib.request.urlopen") as mock_urlopen:
        http_error = urllib.error.HTTPError(
            "http://source/apirest.php/Entity/999", 404, "Not Found", {}, None
        )
        mock_urlopen.side_effect = http_error

        with pytest.raises(LookupError, match="Recurso n") as exc_info:
            send_request("source", "GET", "Entity/999")

        assert exc_info.value.__cause__ is http_error


def test_send_request_http_500_levanta_runtime_error(mock_settings):
    with patch("urllib.request.urlopen") as mock_urlopen:
        http_error = urllib.error.HTTPError(
            "http://source/apirest.php/Entity/", 500, "Server Error", {}, None
        )
        mock_urlopen.side_effect = http_error

        with pytest.raises(RuntimeError, match="Erro HTTP 500") as exc_info:
            send_request("source", "GET", "Entity/")

        assert exc_info.value.__cause__ is http_error


def test_send_request_url_error_levanta_runtime_error(mock_settings):
    with patch("urllib.request.urlopen") as mock_urlopen:
        url_error = urllib.error.URLError("Connection refused")
        mock_urlopen.side_effect = url_error

        with pytest.raises(RuntimeError, match="Erro de conex") as exc_info:
            send_request("source", "GET", "Entity/")

        assert exc_info.value.__cause__ is url_error


def test_send_request_resposta_vazia_retorna_dict_vazio(mock_settings):
    with patch("urllib.request.urlopen") as mock_urlopen:
        mock_response = MagicMock()
        mock_response.read.return_value = b""
        mock_response.headers = {}
        mock_urlopen.return_value.__enter__.return_value = mock_response

        data, _ = send_request("source", "GET", "Entity/")
        assert data == {}


def test_send_request_timeout_60_segundos(mock_settings):
    with patch("urllib.request.urlopen") as mock_urlopen:
        mock_response = MagicMock()
        mock_response.read.return_value = b'{}'
        mock_response.headers = {}
        mock_urlopen.return_value.__enter__.return_value = mock_response

        send_request("source", "GET", "Entity/")

        # Verifica que timeout=60 foi passado
        call_args = mock_urlopen.call_args
        assert call_args.kwargs.get("timeout") == 60


# =============================================================================
# TESTES: init_session()
# =============================================================================

def test_init_session_retorna_token(mock_settings):
    with patch("app.glpi.client.send_request") as mock_send:
        mock_send.return_value = ({"session_token": "abc123"}, {})

        token = init_session("source")

        assert token == "abc123"
        mock_send.assert_called_once_with(
            "source", "GET", "initSession",
            extra_header={"Authorization": "user_token src_user_token"}
        )


def test_init_session_target_usa_target_token(mock_settings):
    with patch("app.glpi.client.send_request") as mock_send:
        mock_send.return_value = ({"session_token": "tgt_token"}, {})

        token = init_session("target")

        assert token == "tgt_token"
        mock_send.assert_called_once_with(
            "target", "GET", "initSession",
            extra_header={"Authorization": "user_token tgt_user_token"}
        )


def test_init_session_sem_user_token_levanta_erro(mock_settings, monkeypatch):
    monkeypatch.setattr("app.config.settings.SOURCE_GLPI_USER_TOKEN", "")
    
    with pytest.raises(RuntimeError, match="User token nao informado"):
        init_session("source")


def test_init_session_sem_token_na_resposta_levanta_erro(mock_settings):
    with patch("app.glpi.client.send_request") as mock_send:
        mock_send.return_value = ({}, {})  # sem session_token

        with pytest.raises(RuntimeError, match="Nao foi possivel iniciar sessao"):
            init_session("source")


# =============================================================================
# TESTES: kill_session()
# =============================================================================

def test_kill_session_com_token_chama_send_request(mock_settings):
    with patch("app.glpi.client.send_request") as mock_send:
        kill_session("source", "token123")

        mock_send.assert_called_once_with(
            "source", "GET", "killSession", session_token="token123"
        )


def test_kill_session_sem_token_nao_faz_nada(mock_settings):
    with patch("app.glpi.client.send_request") as mock_send:
        kill_session("source", None)
        kill_session("source", "")

        mock_send.assert_not_called()


<<<<<<< HEAD
def test_kill_session_ignora_erros(mock_settings):
    with patch("app.glpi.client.send_request") as mock_send:
        mock_send.side_effect = Exception("Erro de rede")

        # Não deve levantar exceção
        kill_session("source", "token123")

        mock_send.assert_called_once()
=======
@pytest.mark.parametrize(
    "erro",
    [Exception("Erro de rede"), RuntimeError("falha no kill"), PermissionError("negado")],
)
def test_kill_session_ignora_erros(mock_settings, erro):
    with patch("app.glpi.client.send_request") as mock_send:
        mock_send.side_effect = erro

        assert kill_session("source", "token123") is None

        mock_send.assert_called_once_with(
            "source", "GET", "killSession", session_token="token123"
        )
>>>>>>> feat/test-glpi
        
def test_send_request_get_verifica_metodo_e_data_none(mock_settings):
    """GET: verifica request.get_method() == 'GET' e request.data is None."""
    with patch("urllib.request.urlopen") as mock_urlopen:
        mock_response = MagicMock()
        mock_response.read.return_value = b'{}'
        mock_response.headers = {}
        mock_urlopen.return_value.__enter__.return_value = mock_response

        send_request("source", "GET", "Entity/")

        # Examina o Request real passado para urlopen
        request = mock_urlopen.call_args.args[0]
        assert request.get_method() == "GET"
        assert request.data is None


def test_send_request_post_verifica_payload_json_completo(mock_settings):
    """POST: verifica request.get_method() == 'POST' e JSON do payload decodificado."""
    import json
    payload = {"input": {"name": "Novo", "comment": "Teste", "is_recursive": 1}}
    
    with patch("urllib.request.urlopen") as mock_urlopen:
        mock_response = MagicMock()
        mock_response.read.return_value = b'{"id": 2}'
        mock_response.headers = {}
        mock_urlopen.return_value.__enter__.return_value = mock_response

        send_request("source", "POST", "Entity/", payload=payload)

        # Examina o Request real passado para urlopen
        request = mock_urlopen.call_args.args[0]
        assert request.get_method() == "POST"
        sent_payload = json.loads(request.data.decode("utf-8"))
        # O payload já vem com wrapper {"input": ...} na chamada
        assert sent_payload == payload


def test_send_request_target_url_completa(mock_settings):
    """Verifica URL completa do destino montada corretamente."""
    with patch("urllib.request.Request") as mock_request_class, \
         patch("urllib.request.urlopen") as mock_urlopen:
        mock_response = MagicMock()
        mock_response.read.return_value = b'{}'
        mock_response.headers = {}
        mock_urlopen.return_value.__enter__.return_value = mock_response

        send_request("target", "GET", "Entity/5")

        call_args = mock_request_class.call_args
        full_url = call_args.args[0]
        
        # URL completa esperada
        expected = "http://target/apirest.php/Entity/5"
        assert full_url == expected


def test_send_request_source_url_completa(mock_settings):
    """Verifica URL completa da origem montada corretamente."""
    with patch("urllib.request.Request") as mock_request_class, \
         patch("urllib.request.urlopen") as mock_urlopen:
        mock_response = MagicMock()
        mock_response.read.return_value = b'{}'
        mock_response.headers = {}
        mock_urlopen.return_value.__enter__.return_value = mock_response

        send_request("source", "GET", "Entity/")

        call_args = mock_request_class.call_args
        full_url = call_args.args[0]
        
        expected = "http://source/apirest.php/Entity/"
        assert full_url == expected


def test_send_request_url_com_query_params_completa(mock_settings):
    """Verifica URL completa com query parameters."""
    with patch("urllib.request.Request") as mock_request_class, \
         patch("urllib.request.urlopen") as mock_urlopen:
        mock_response = MagicMock()
        mock_response.read.return_value = b'[]'
        mock_response.headers = {}
        mock_urlopen.return_value.__enter__.return_value = mock_response

        data, _ = send_request("source", "GET", "Entity/", query={"range": "0-9", "order": "ASC"})

        assert data == []
        call_args = mock_request_class.call_args
        full_url = call_args.args[0]
        
        expected = "http://source/apirest.php/Entity/?range=0-9&order=ASC"
        assert full_url == expected


# =============================================================================
# TESTES: Cenários de borda - App-Token vazio, JSON inválido, initSession
# =============================================================================

def test_send_request_app_token_vazio_nao_adiciona_header(mock_settings, monkeypatch):
    """App-Token vazio não deve adicionar header App-Token."""
    monkeypatch.setattr("app.config.settings.SOURCE_GLPI_APP_TOKEN", "")
    
    with patch("urllib.request.Request") as mock_request_class, \
         patch("urllib.request.urlopen") as mock_urlopen:
        mock_response = MagicMock()
        mock_response.read.return_value = b'{}'
        mock_response.headers = {}
        mock_urlopen.return_value.__enter__.return_value = mock_response

        send_request("source", "GET", "Entity/")

        call_kwargs = mock_request_class.call_args.kwargs
        assert "App-Token" not in call_kwargs["headers"]


def test_send_request_app_token_none_nao_adiciona_header(mock_settings, monkeypatch):
    """App-Token None não deve adicionar header App-Token."""
    monkeypatch.setattr("app.config.settings.SOURCE_GLPI_APP_TOKEN", None)
    
    with patch("urllib.request.Request") as mock_request_class, \
         patch("urllib.request.urlopen") as mock_urlopen:
        mock_response = MagicMock()
        mock_response.read.return_value = b'{}'
        mock_response.headers = {}
        mock_urlopen.return_value.__enter__.return_value = mock_response

        send_request("source", "GET", "Entity/")

        call_kwargs = mock_request_class.call_args.kwargs
        assert "App-Token" not in call_kwargs["headers"]


def test_send_request_json_invalido_levanta_value_error(mock_settings):
    """Resposta com JSON inválido deve levantar ValueError (json.JSONDecodeError)."""
    with patch("urllib.request.urlopen") as mock_urlopen:
        mock_response = MagicMock()
        mock_response.read.return_value = b'{invalid json}'
        mock_response.headers = {}
        mock_urlopen.return_value.__enter__.return_value = mock_response

        # json.JSONDecodeError é subclasse de ValueError
        with pytest.raises(ValueError):
            send_request("source", "GET", "Entity/")


def test_init_session_resposta_nao_dict_levanta_erro(mock_settings):
    """initSession: resposta que não é dict (ex: lista, string) deve falhar."""
    with patch("app.glpi.client.send_request") as mock_send:
        # Resposta é uma lista, não dict
        mock_send.return_value = ([{"session_token": "abc"}], {})

        with pytest.raises(RuntimeError, match="Nao foi possivel iniciar sessao"):
            init_session("source")


def test_init_session_resposta_string_levanta_erro(mock_settings):
    """initSession: resposta que é string deve falhar."""
    with patch("app.glpi.client.send_request") as mock_send:
        mock_send.return_value = ("session_token_abc", {})

        with pytest.raises(RuntimeError, match="Nao foi possivel iniciar sessao"):
            init_session("source")


def test_init_session_resposta_none_levanta_erro(mock_settings):
    """initSession: resposta None deve falhar."""
    with patch("app.glpi.client.send_request") as mock_send:
        mock_send.return_value = (None, {})

        with pytest.raises(RuntimeError, match="Nao foi possivel iniciar sessao"):
            init_session("source")


def test_init_session_data_nao_tem_session_token_levanta_erro(mock_settings):
    """initSession: dict sem chave 'session_token' deve falhar."""
    with patch("app.glpi.client.send_request") as mock_send:
        mock_send.return_value = ({"other_key": "value"}, {})

        with pytest.raises(RuntimeError, match="Nao foi possivel iniciar sessao"):
            init_session("source")        


# =============================================================================
# TESTES: send_request() - método, payload e publication
# =============================================================================

def test_send_request_put_verifica_metodo_e_payload(mock_settings):
    """PUT: verifica request.get_method() == 'PUT' e JSON do payload decodificado."""
    import json
    payload = {"input": {"name": "Atualizado", "status": "2"}}

    with patch("urllib.request.urlopen") as mock_urlopen:
        mock_response = MagicMock()
        mock_response.read.return_value = b'{"id": "1"}'
        mock_response.headers = {}
        mock_urlopen.return_value.__enter__.return_value = mock_response

        send_request("target", "PUT", "Entity/1", payload=payload)

        request = mock_urlopen.call_args.args[0]
        assert request.get_method() == "PUT"
        assert json.loads(request.data.decode("utf-8")) == payload


@pytest.mark.parametrize("payload, esperado", [({}, b"{}"), (None, None)])
def test_send_request_payload_vazio_ou_none(mock_settings, payload, esperado):
    """payload={} vira b'{}'; payload=None não envia corpo."""
    with patch("urllib.request.urlopen") as mock_urlopen:
        mock_response = MagicMock()
        mock_response.read.return_value = b'{}'
        mock_response.headers = {}
        mock_urlopen.return_value.__enter__.return_value = mock_response

        send_request("target", "POST", "Entity/", payload=payload)

        request = mock_urlopen.call_args.args[0]
        assert request.data == esperado


def test_send_request_headers_reais(mock_settings):
    """Headers efetivamente enviados no Request (nomes normalizados pelo urllib)."""
    with patch("urllib.request.urlopen") as mock_urlopen:
        mock_response = MagicMock()
        mock_response.read.return_value = b'{}'
        mock_response.headers = {}
        mock_urlopen.return_value.__enter__.return_value = mock_response

        send_request(
            "source", "GET", "Entity/",
            session_token="abc123",
            extra_header={"X-Custom": "value"},
        )

        request = mock_urlopen.call_args.args[0]
        assert request.get_header("Content-type") == "application/json"
        assert request.get_header("App-token") == "src_app_token"
        assert request.get_header("Session-token") == "abc123"
        assert request.get_header("X-custom") == "value"


def test_send_request_sem_session_token_nao_envia_header(mock_settings):
    """Sem session_token o header Session-Token não é enviado."""
    with patch("urllib.request.urlopen") as mock_urlopen:
        mock_response = MagicMock()
        mock_response.read.return_value = b'{}'
        mock_response.headers = {}
        mock_urlopen.return_value.__enter__.return_value = mock_response

        send_request("source", "GET", "Entity/")

        request = mock_urlopen.call_args.args[0]
        assert request.get_header("Session-token") is None


def test_send_request_extra_header_sobrescreve_header_padrao(mock_settings):
    """extra_header tem precedência sobre o Content-Type padrão."""
    with patch("urllib.request.urlopen") as mock_urlopen:
        mock_response = MagicMock()
        mock_response.read.return_value = b'{}'
        mock_response.headers = {}
        mock_urlopen.return_value.__enter__.return_value = mock_response

        send_request(
            "source", "GET", "Entity/",
            extra_header={"Content-Type": "application/json; charset=utf-8"},
        )

        request = mock_urlopen.call_args.args[0]
        assert request.get_header("Content-type") == "application/json; charset=utf-8"


def test_send_request_retorna_lista_json(mock_settings):
    """Resposta JSON em lista é retornada como lista (sem conversão)."""
    with patch("urllib.request.urlopen") as mock_urlopen:
        mock_response = MagicMock()
        mock_response.read.return_value = b'[{"id": "1"}, {"id": "2"}]'
        mock_response.headers = {}
        mock_urlopen.return_value.__enter__.return_value = mock_response

        data, _ = send_request("source", "GET", "Entity/")

        assert data == [{"id": "1"}, {"id": "2"}]


def test_send_request_resposta_apenas_espacos_retorna_dict_vazio(mock_settings):
    """Resposta só com espaços/quebras de linha é tratada como vazia."""
    with patch("urllib.request.urlopen") as mock_urlopen:
        mock_response = MagicMock()
        mock_response.read.return_value = b"   \n\t "
        mock_response.headers = {}
        mock_urlopen.return_value.__enter__.return_value = mock_response

        data, _ = send_request("source", "GET", "Entity/")

        assert data == {}


def test_send_request_normaliza_barras_da_url(mock_settings, monkeypatch):
    """Barra final na URL e barra inicial no endpoint não geram '//'."""
    monkeypatch.setattr("app.config.settings.SOURCE_GLPI_URL", "http://source/apirest.php/")
    with patch("urllib.request.urlopen") as mock_urlopen:
        mock_response = MagicMock()
        mock_response.read.return_value = b'{}'
        mock_response.headers = {}
        mock_urlopen.return_value.__enter__.return_value = mock_response

        send_request("source", "GET", "/Entity/")

        request = mock_urlopen.call_args.args[0]
        assert request.full_url == "http://source/apirest.php/Entity/"


def test_send_request_codifica_query_params(mock_settings):
    """Query params são urlencoded (espaços, acentos e '&')."""
    with patch("urllib.request.urlopen") as mock_urlopen:
        mock_response = MagicMock()
        mock_response.read.return_value = b'[]'
        mock_response.headers = {}
        mock_urlopen.return_value.__enter__.return_value = mock_response

        send_request("source", "GET", "Entity/", query={"q": "São Paulo & Cia", "range": "0-1"})

        request = mock_urlopen.call_args.args[0]
        assert "q=S%C3%A3o+Paulo+%26+Cia" in request.full_url
        assert request.full_url.endswith("?q=S%C3%A3o+Paulo+%26+Cia&range=0-1")


@pytest.mark.parametrize("side", ["", "origem", "SOURCE", "targets", None])
def test_send_request_side_invalido_levanta_value_error(mock_settings, side):
    """side fora de {'source', 'target'} falha antes de qualquer chamada HTTP."""
    with patch("urllib.request.urlopen") as mock_urlopen:
        with pytest.raises(ValueError, match="Lado invalido"):
            send_request(side, "GET", "Entity/")

        mock_urlopen.assert_not_called()


def test_init_session_side_invalido_levanta_value_error(mock_settings):
    """init_session valida o lado antes de consultar settings ou chamar a API."""
    with patch("app.glpi.client.send_request") as mock_send:
        with pytest.raises(ValueError, match="Lado invalido"):
            init_session("origem")

        mock_send.assert_not_called()


def test_kill_session_side_invalido_levanta_value_error(mock_settings):
    """kill_session valida o lado mesmo quando há token."""
    with patch("app.glpi.client.send_request") as mock_send:
        with pytest.raises(ValueError, match="Lado invalido"):
            kill_session("origem", "token123")

        mock_send.assert_not_called()


# =============================================================================
# TESTES: init_session() - token vazio, propagação e user token
# =============================================================================

@pytest.mark.parametrize("token", [None, ""])
def test_init_session_token_vazio_levanta_erro(mock_settings, token):
    """session_token None ou '' na resposta é tratado como ausente."""
    with patch("app.glpi.client.send_request") as mock_send:
        mock_send.return_value = ({"session_token": token}, {})

        with pytest.raises(RuntimeError, match="Nao foi possivel iniciar sessao"):
            init_session("source")


def test_init_session_propaga_excecao_do_send_request(mock_settings):
    """Falha do client (ex.: conexão) sobe como a mesma exceção."""
    with patch("app.glpi.client.send_request") as mock_send:
        erro = RuntimeError("Erro de conexão em source [GET initSession].")
        mock_send.side_effect = erro

        with pytest.raises(RuntimeError) as exc_info:
            init_session("source")

        assert exc_info.value is erro


def test_init_session_target_sem_user_token_nao_chama_send_request(mock_settings, monkeypatch):
    """Target sem user token falha antes de iniciar a chamada HTTP."""
    monkeypatch.setattr("app.config.settings.TARGET_GLPI_USER_TOKEN", "")

    with patch("app.glpi.client.send_request") as mock_send:
        with pytest.raises(RuntimeError, match="User token nao informado"):
            init_session("target")

        mock_send.assert_not_called()


# =============================================================================
# TESTES: send_request() - HTTP 400
# =============================================================================

def test_send_request_http_400_levanta_runtime_error(mock_settings):
    """Status não mapeado (400) vira RuntimeError com o código na mensagem."""
    with patch("urllib.request.urlopen") as mock_urlopen:
        http_error = urllib.error.HTTPError(
            "http://source/apirest.php/Entity/", 400, "Bad Request", {}, None
        )
        mock_urlopen.side_effect = http_error

        with pytest.raises(RuntimeError, match="Erro HTTP 400") as exc_info:
            send_request("source", "GET", "Entity/")

        assert exc_info.value.__cause__ is http_error