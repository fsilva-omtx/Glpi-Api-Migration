import pytest
from unittest.mock import patch, MagicMock, call
from app.glpi.loader import list_items, get_item, list_subitems


# =============================================================================
# TESTES: list_items()
# =============================================================================

def test_list_items_retorna_lista_vazia_quando_api_retorna_vazio(mock_settings):
    with patch("app.glpi.loader.send_request") as mock_send:
        mock_send.return_value = ([], {"Content-Range": "items 0-0/0"})

        result = list_items("source", "token123", "Entity")

        assert result == []
        mock_send.assert_called_once()


def test_list_items_retorna_itens_da_primeira_pagina(mock_settings):
    with patch("app.glpi.loader.send_request") as mock_send:
        items_pagina = [{"id": "1"}, {"id": "2"}]
        mock_send.return_value = (items_pagina, {"Content-Range": "items 0-1/2"})

        result = list_items("source", "token123", "Entity", range_size=100)

        assert result == items_pagina
        assert mock_send.call_count == 1


def test_list_items_pagina_multiplas(mock_settings):
    with patch("app.glpi.loader.send_request") as mock_send:
        mock_send.side_effect = [
            ([{"id": "1"}, {"id": "2"}], {"Content-Range": "items 0-1/6"}),
            ([{"id": "3"}, {"id": "4"}], {"Content-Range": "items 2-3/6"}),
            ([{"id": "5"}, {"id": "6"}], {"Content-Range": "items 4-5/6"}),
        ]

        result = list_items("source", "token123", "Entity", range_size=2)

        assert len(result) == 6
        assert result == [{"id": str(i)} for i in range(1, 7)]
        assert mock_send.call_count == 3

        # Verifica a chamada completa (argumentos e query) em cada página
        base_query = {"expand_dropdowns": "false", "get_hateoas": "false", "is_deleted": "0"}
        assert mock_send.call_args_list == [
            call("source", "GET", "Entity/", session_token="token123",
                 query={**base_query, "range": "0-1"}),
            call("source", "GET", "Entity/", session_token="token123",
                 query={**base_query, "range": "2-3"}),
            call("source", "GET", "Entity/", session_token="token123",
                 query={**base_query, "range": "4-5"}),
        ]


def test_list_items_para_quando_dados_menor_que_range(mock_settings):
    with patch("app.glpi.loader.send_request") as mock_send:
        mock_send.return_value = ([{"id": "1"}], {"Content-Range": "items 0-0/1"})

        result = list_items("source", "token123", "Entity", range_size=100)

        assert result == [{"id": "1"}]
        assert mock_send.call_count == 1


def test_list_items_para_quando_atinge_total(mock_settings):
    """Para quando atinge o total declarado no Content-Range, não pelo tamanho da página."""
    with patch("app.glpi.loader.send_request") as mock_send:
        mock_send.side_effect = [
            ([{"id": "1"}, {"id": "2"}], {"Content-Range": "items 0-1/4"}),
            ([{"id": "3"}, {"id": "4"}], {"Content-Range": "items 2-3/4"}),
        ]

        result = list_items("source", "token123", "Entity", range_size=2)

        assert len(result) == 4
        assert mock_send.call_count == 2

        # Verifica que parou pelo total (4), não porque a página veio menor
        calls = mock_send.call_args_list
        assert calls[0].kwargs["query"]["range"] == "0-1"
        assert calls[1].kwargs["query"]["range"] == "2-3"


def test_list_items_com_is_deleted_true(mock_settings):
    with patch("app.glpi.loader.send_request") as mock_send:
        mock_send.return_value = ([], {"Content-Range": "items 0-0/0"})

        list_items("source", "token123", "Entity", is_deleted=True)

        call_kwargs = mock_send.call_args.kwargs
        assert call_kwargs["query"]["is_deleted"] == "1"


def test_list_items_com_is_deleted_false(mock_settings):
    with patch("app.glpi.loader.send_request") as mock_send:
        mock_send.return_value = ([], {"Content-Range": "items 0-0/0"})

        list_items("source", "token123", "Entity", is_deleted=False)

        call_kwargs = mock_send.call_args.kwargs
        assert call_kwargs["query"]["is_deleted"] == "0"


def test_list_items_usa_range_size_padrao(mock_settings):
    with patch("app.glpi.loader.send_request") as mock_send:
        mock_send.return_value = ([], {"Content-Range": "items 0-0/0"})

        list_items("source", "token123", "Entity")

        call_kwargs = mock_send.call_args.kwargs
        assert "range" in call_kwargs["query"]
        assert call_kwargs["query"]["range"] == "0-99"


def test_list_items_usa_range_size_customizado(mock_settings):
    with patch("app.glpi.loader.send_request") as mock_send:
        mock_send.return_value = ([], {"Content-Range": "items 0-0/0"})

        list_items("source", "token123", "Entity", range_size=50)

        call_kwargs = mock_send.call_args.kwargs
        assert call_kwargs["query"]["range"] == "0-49"


def test_list_items_levanta_erro_se_resposta_nao_lista(mock_settings):
    with patch("app.glpi.loader.send_request") as mock_send:
        mock_send.return_value = ({"id": "1"}, {"Content-Range": "items 0-0/1"})

        with pytest.raises(RuntimeError, match="Resposta inesperada"):
            list_items("source", "token123", "Entity")


def test_list_items_query_params_corretos(mock_settings):
    with patch("app.glpi.loader.send_request") as mock_send:
        mock_send.return_value = ([], {"Content-Range": "items 0-0/0"})

        list_items("target", "token456", "Ticket", range_size=10, is_deleted=True)

        call_args = mock_send.call_args
        assert call_args.args[0] == "target"
        assert call_args.args[1] == "GET"
        assert call_args.args[2] == "Ticket/"
        assert call_args.kwargs["session_token"] == "token456"
        assert call_args.kwargs["query"]["range"] == "0-9"
        assert call_args.kwargs["query"]["is_deleted"] == "1"
        assert call_args.kwargs["query"]["expand_dropdowns"] == "false"
        assert call_args.kwargs["query"]["get_hateoas"] == "false"


def test_list_items_sem_content_range_pagina_cheia_proxima_curta(mock_settings):
    """Sem Content-Range: primeira página cheia (range_size) -> faz próxima; página curta -> para."""
    with patch("app.glpi.loader.send_request") as mock_send:
        mock_send.side_effect = [
            ([{"id": "1"}, {"id": "2"}], {}),      # página 1: cheia (2 itens), sem Content-Range
            ([{"id": "3"}], {}),                    # página 2: curta (1 item)
        ]

        result = list_items("source", "token123", "Entity", range_size=2)

        assert result == [{"id": "1"}, {"id": "2"}, {"id": "3"}]
        assert mock_send.call_count == 2

        calls = mock_send.call_args_list
        assert calls[0].kwargs["query"]["range"] == "0-1"
        assert calls[1].kwargs["query"]["range"] == "2-3"


def test_list_items_content_range_invalido_pagina_cheia_proxima_curta(mock_settings):
    """Content-Range inválido: comporta como ausente -> mesma lógica de página cheia -> próxima."""
    with patch("app.glpi.loader.send_request") as mock_send:
        mock_send.side_effect = [
            ([{"id": "1"}, {"id": "2"}], {"Content-Range": "invalido"}),  # página 1: cheia
            ([{"id": "3"}], {"Content-Range": "invalido"}),                # página 2: curta
        ]

        result = list_items("source", "token123", "Entity", range_size=2)

        assert result == [{"id": "1"}, {"id": "2"}, {"id": "3"}]
        assert mock_send.call_count == 2


def test_list_items_propaga_permission_error_do_client(mock_settings):
    """Client lança PermissionError (403 já convertido) -> loader propaga a mesma exceção."""
    with patch("app.glpi.loader.send_request") as mock_send:
        erro = PermissionError("Acesso negado em source [GET Entity/].")
        mock_send.side_effect = erro

        with pytest.raises(PermissionError) as exc_info:
            list_items("source", "token123", "Entity")

        # Propaga A MESMA exceção (identidade), não cria nova
        assert exc_info.value is erro


def test_list_items_propaga_lookup_error_do_client(mock_settings):
    """Client lança LookupError (404 já convertido) -> loader propaga a mesma exceção."""
    with patch("app.glpi.loader.send_request") as mock_send:
        erro = LookupError("Recurso não encontrado em source [GET Entity/999].")
        mock_send.side_effect = erro

        with pytest.raises(LookupError) as exc_info:
            list_items("source", "token123", "Entity")

        assert exc_info.value is erro


def test_list_items_propaga_runtime_error_conexao_do_client(mock_settings):
    """Client lança RuntimeError (conexão) -> loader propaga a mesma exceção."""
    with patch("app.glpi.loader.send_request") as mock_send:
        erro = RuntimeError("Erro de conexão em source [GET Entity/]: Connection refused")
        mock_send.side_effect = erro

        with pytest.raises(RuntimeError) as exc_info:
            list_items("source", "token123", "Entity")

        assert exc_info.value is erro


def test_get_item_propaga_excecoes_do_client(mock_settings):
    """get_item propaga PermissionError, LookupError, RuntimeError do client."""
    for exc_class, msg in [
        (PermissionError, "Acesso negado"),
        (LookupError, "Recurso não encontrado"),
        (RuntimeError, "Erro de conexão"),
    ]:
        with patch("app.glpi.loader.send_request") as mock_send:
            erro = exc_class(msg)
            mock_send.side_effect = erro

            with pytest.raises(exc_class) as exc_info:
                get_item("source", "token123", "Entity", 999)

            assert exc_info.value is erro


def test_list_subitems_propaga_excecoes_do_client(mock_settings):
    """list_subitems propaga PermissionError, LookupError, RuntimeError do client."""
    for exc_class, msg in [
        (PermissionError, "Acesso negado"),
        (LookupError, "Recurso não encontrado"),
        (RuntimeError, "Erro de conexão"),
    ]:
        with patch("app.glpi.loader.send_request") as mock_send:
            erro = exc_class(msg)
            mock_send.side_effect = erro

            with pytest.raises(exc_class) as exc_info:
                list_subitems("source", "token123", "Ticket", 100, "Ticket_User")

            assert exc_info.value is erro


# =============================================================================
# TESTES: get_item()
# =============================================================================

def test_get_item_retorna_item(mock_settings):
    with patch("app.glpi.loader.send_request") as mock_send:
        mock_send.return_value = ({"id": "1", "name": "Teste"}, {})

        result = get_item("source", "token123", "Entity", 1)

        assert result == {"id": "1", "name": "Teste"}
        mock_send.assert_called_once_with(
            "source", "GET", "Entity/1",
            session_token="token123",
            query={"expand_dropdowns": "false", "get_hateoas": "false"}
        )


def test_get_item_levanta_erro_se_resposta_nao_dict(mock_settings):
    with patch("app.glpi.loader.send_request") as mock_send:
        mock_send.return_value = ([{"id": "1"}], {})

        with pytest.raises(RuntimeError, match="Resposta inesperada"):
            get_item("source", "token123", "Entity", 1)


def test_get_item_query_params_corretos(mock_settings):
    with patch("app.glpi.loader.send_request") as mock_send:
        mock_send.return_value = ({"id": "5"}, {})

        get_item("target", "token456", "Ticket", 5)

        call_args = mock_send.call_args
        assert call_args.args[0] == "target"
        assert call_args.args[2] == "Ticket/5"
        assert call_args.kwargs["query"]["expand_dropdowns"] == "false"
        assert call_args.kwargs["query"]["get_hateoas"] == "false"


# =============================================================================
# TESTES: list_subitems()
# =============================================================================

def test_list_subitems_retorna_subitens(mock_settings):
    with patch("app.glpi.loader.send_request") as mock_send:
        subitens = [{"id": "10"}, {"id": "11"}]
        mock_send.return_value = (subitens, {})

        result = list_subitems("source", "token123", "Ticket", 100, "Ticket_User")

        assert result == subitens
        mock_send.assert_called_once_with(
            "source", "GET", "Ticket/100/Ticket_User",
            session_token="token123",
            query={"expand_dropdowns": "false", "get_hateoas": "false"}
        )


def test_list_subitems_retorna_lista_vazia(mock_settings):
    with patch("app.glpi.loader.send_request") as mock_send:
        mock_send.return_value = ([], {})

        result = list_subitems("source", "token123", "Ticket", 100, "Ticket_User")

        assert result == []


def test_list_subitems_levanta_erro_se_resposta_nao_lista(mock_settings):
    with patch("app.glpi.loader.send_request") as mock_send:
        mock_send.return_value = ({"id": "10"}, {})

        with pytest.raises(RuntimeError, match="Resposta inesperada"):
            list_subitems("source", "token123", "Ticket", 100, "Ticket_User")


def test_list_subitems_query_params_corretos(mock_settings):
    with patch("app.glpi.loader.send_request") as mock_send:
        mock_send.return_value = ([], {})

        list_subitems("source", "token123", "Ticket", 100, "Group_Ticket")

        call_args = mock_send.call_args
        assert call_args.args[2] == "Ticket/100/Group_Ticket"
        assert call_args.kwargs["query"]["expand_dropdowns"] == "false"
        assert call_args.kwargs["query"]["get_hateoas"] == "false"


# =============================================================================
# TESTES: list_items() - falhas na segunda página
# =============================================================================

def test_list_items_propaga_excecao_na_segunda_pagina(mock_settings):
    """Falha na página seguinte sobe como a mesma exceção do client."""
    with patch("app.glpi.loader.send_request") as mock_send:
        erro = PermissionError("Acesso negado em source [GET Entity/].")
        mock_send.side_effect = [
            ([{"id": "1"}, {"id": "2"}], {"Content-Range": "items 0-1/4"}),
            erro,
        ]

        with pytest.raises(PermissionError) as exc_info:
            list_items("source", "token123", "Entity", range_size=2)

        assert exc_info.value is erro
        assert mock_send.call_count == 2


def test_list_items_resposta_invalida_na_segunda_pagina_levanta_erro(mock_settings):
    """Resposta não-lista na página seguinte interrompe com RuntimeError."""
    with patch("app.glpi.loader.send_request") as mock_send:
        mock_send.side_effect = [
            ([{"id": "1"}, {"id": "2"}], {"Content-Range": "items 0-1/4"}),
            ({"id": "3"}, {"Content-Range": "items 2-3/4"}),
        ]

        with pytest.raises(RuntimeError, match="Resposta inesperada ao listar Entity."):
            list_items("source", "token123", "Entity", range_size=2)

        assert mock_send.call_count == 2


# =============================================================================
# TESTES: respostas vazias e tipos inválidos
# =============================================================================

def test_get_item_retorna_dict_vazio(mock_settings):
    """Dict vazio é uma resposta válida para get_item."""
    with patch("app.glpi.loader.send_request") as mock_send:
        mock_send.return_value = ({}, {})

        result = get_item("source", "token123", "Entity", 1)

        assert result == {}


@pytest.mark.parametrize("resposta", [None, "texto", 123, True])
def test_list_items_rejeita_resposta_nao_lista(mock_settings, resposta):
    """list_items exige lista; None, string, número e booleano falham."""
    with patch("app.glpi.loader.send_request") as mock_send:
        mock_send.return_value = (resposta, {})

        with pytest.raises(RuntimeError, match="Resposta inesperada ao listar Entity."):
            list_items("source", "token123", "Entity")


@pytest.mark.parametrize("resposta", [None, "texto", 123, True])
def test_get_item_rejeita_resposta_nao_dict(mock_settings, resposta):
    """get_item exige dict; None, string, número e booleano falham."""
    with patch("app.glpi.loader.send_request") as mock_send:
        mock_send.return_value = (resposta, {})

        with pytest.raises(RuntimeError, match="Resposta inesperada ao ler Entity/1."):
            get_item("source", "token123", "Entity", 1)


@pytest.mark.parametrize("resposta", [None, "texto", 123, True])
def test_list_subitems_rejeita_resposta_nao_lista(mock_settings, resposta):
    """list_subitems exige lista; None, string, número e booleano falham."""
    with patch("app.glpi.loader.send_request") as mock_send:
        mock_send.return_value = (resposta, {})

        with pytest.raises(RuntimeError, match="Resposta inesperada ao listar Ticket_User de Ticket/100."):
            list_subitems("source", "token123", "Ticket", 100, "Ticket_User")


# =============================================================================
# TESTES: list_items() - validação de range_size
# =============================================================================

@pytest.mark.parametrize("range_size", [0, -1, -100])
def test_list_items_range_size_invalido_levanta_erro(mock_settings, range_size):
    """range_size menor que 1 falha antes de chamar o client."""
    with patch("app.glpi.loader.send_request") as mock_send:
        with pytest.raises(ValueError, match="range_size precisa ser >= 1."):
            list_items("source", "token123", "Entity", range_size=range_size)

        mock_send.assert_not_called()