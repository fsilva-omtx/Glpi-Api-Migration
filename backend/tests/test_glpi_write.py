import pytest
from unittest.mock import patch, MagicMock
from app.glpi.write import add_item, add_subitem, update_item


# =============================================================================
# TESTES: add_item()
# =============================================================================

def test_add_item_retorna_resposta_com_id(mock_settings):
    with patch("app.glpi.write.send_request") as mock_send:
        mock_send.return_value = ({"id": "123"}, {})

        result = add_item("token123", "Entity", {"name": "Nova Entidade"})

        assert result == {"id": "123"}
        mock_send.assert_called_once_with(
            "target", "POST", "Entity/",
            session_token="token123",
            payload={"input": {"name": "Nova Entidade"}}
        )


def test_add_item_payload_envolto_em_input(mock_settings):
    with patch("app.glpi.write.send_request") as mock_send:
        mock_send.return_value = ({"id": "456"}, {})

        add_item("token123", "Ticket", {"name": "Teste", "status": "2"})

        call_kwargs = mock_send.call_args.kwargs
        assert call_kwargs["payload"] == {"input": {"name": "Teste", "status": "2"}}


def test_add_item_usa_target_side(mock_settings):
    with patch("app.glpi.write.send_request") as mock_send:
        mock_send.return_value = ({"id": "789"}, {})

        add_item("token123", "Entity", {"name": "Teste"})

        call_args = mock_send.call_args
        assert call_args.args[0] == "target"
        assert call_args.args[1] == "POST"


def test_add_item_levanta_erro_se_resposta_nao_dict(mock_settings):
    with patch("app.glpi.write.send_request") as mock_send:
        mock_send.return_value = ([{"id": "1"}], {})

        with pytest.raises(RuntimeError, match="Resposta inesperada ao criar Entity."):
            add_item("token123", "Entity", {"name": "Teste"})


def test_add_item_propaga_permission_error_do_client(mock_settings):
    """Client lança PermissionError -> writer propaga a mesma exceção."""
    with patch("app.glpi.write.send_request") as mock_send:
        erro = PermissionError("Acesso negado em target [POST Entity/].")
        mock_send.side_effect = erro

        with pytest.raises(PermissionError) as exc_info:
            add_item("token123", "Entity", {"name": "Teste"})

        assert exc_info.value is erro


def test_add_item_propaga_lookup_error_do_client(mock_settings):
    """Client lança LookupError -> writer propaga a mesma exceção."""
    with patch("app.glpi.write.send_request") as mock_send:
        erro = LookupError("Recurso não encontrado em target [POST Entity/].")
        mock_send.side_effect = erro

        with pytest.raises(LookupError) as exc_info:
            add_item("token123", "Entity", {"name": "Teste"})

        assert exc_info.value is erro


def test_add_item_propaga_runtime_error_conexao_do_client(mock_settings):
    """Client lança RuntimeError (conexão) -> writer propaga a mesma exceção."""
    with patch("app.glpi.write.send_request") as mock_send:
        erro = RuntimeError("Erro de conexão em target [POST Entity/]: Connection refused")
        mock_send.side_effect = erro

        with pytest.raises(RuntimeError) as exc_info:
            add_item("token123", "Entity", {"name": "Teste"})

        assert exc_info.value is erro


# =============================================================================
# TESTES: add_subitem()
# =============================================================================

def test_add_subitem_retorna_resposta_com_id(mock_settings):
    with patch("app.glpi.write.send_request") as mock_send:
        mock_send.return_value = ({"id": "10"}, {})

        result = add_subitem("token123", "Rule", 50, "RuleCriteria", {"criteria": "categories_id"})

        assert result == {"id": "10"}
        mock_send.assert_called_once_with(
            "target", "POST", "Rule/50/RuleCriteria",
            session_token="token123",
            payload={"input": {"criteria": "categories_id"}}
        )


def test_add_subitem_payload_envolto_em_input(mock_settings):
    with patch("app.glpi.write.send_request") as mock_send:
        mock_send.return_value = ({"id": "11"}, {})

        add_subitem("token123", "Ticket", 100, "Ticket_User", {"users_id": "1", "type": "1"})

        call_kwargs = mock_send.call_args.kwargs
        assert call_kwargs["payload"] == {"input": {"users_id": "1", "type": "1"}}


def test_add_subitem_endpoint_correto(mock_settings):
    with patch("app.glpi.write.send_request") as mock_send:
        mock_send.return_value = ({"id": "12"}, {})

        add_subitem("token123", "Rule", 50, "RuleAction", {"action_type": "assign_group"})

        call_args = mock_send.call_args
        assert call_args.args[2] == "Rule/50/RuleAction"


def test_add_subitem_levanta_erro_se_resposta_nao_dict(mock_settings):
    with patch("app.glpi.write.send_request") as mock_send:
        mock_send.return_value = ([{"id": "1"}], {})

        with pytest.raises(RuntimeError, match="Resposta inesperada ao criar RuleCriteria em Rule/50."):
            add_subitem("token123", "Rule", 50, "RuleCriteria", {"criteria": "categories_id"})


def test_add_subitem_propaga_permission_error_do_client(mock_settings):
    with patch("app.glpi.write.send_request") as mock_send:
        erro = PermissionError("Acesso negado em target [POST Rule/50/RuleCriteria].")
        mock_send.side_effect = erro

        with pytest.raises(PermissionError) as exc_info:
            add_subitem("token123", "Rule", 50, "RuleCriteria", {"criteria": "categories_id"})

        assert exc_info.value is erro


def test_add_subitem_propaga_lookup_error_do_client(mock_settings):
    with patch("app.glpi.write.send_request") as mock_send:
        erro = LookupError("Recurso não encontrado em target [POST Rule/50/RuleCriteria].")
        mock_send.side_effect = erro

        with pytest.raises(LookupError) as exc_info:
            add_subitem("token123", "Rule", 50, "RuleCriteria", {"criteria": "categories_id"})

        assert exc_info.value is erro


def test_add_subitem_propaga_runtime_error_conexao_do_client(mock_settings):
    with patch("app.glpi.write.send_request") as mock_send:
        erro = RuntimeError("Erro de conexão em target [POST Rule/50/RuleCriteria]: Connection refused")
        mock_send.side_effect = erro

        with pytest.raises(RuntimeError) as exc_info:
            add_subitem("token123", "Rule", 50, "RuleCriteria", {"criteria": "categories_id"})

        assert exc_info.value is erro


# =============================================================================
# TESTES: update_item()
# =============================================================================

def test_update_item_retorna_resposta(mock_settings):
    with patch("app.glpi.write.send_request") as mock_send:
        mock_send.return_value = ({"id": "50", "name": "Atualizado"}, {})

        result = update_item("token123", "Entity", 50, {"name": "Atualizado"})

        assert result == {"id": "50", "name": "Atualizado"}
        mock_send.assert_called_once_with(
            "target", "PUT", "Entity/50",
            session_token="token123",
            payload={"input": {"name": "Atualizado"}}
        )


def test_update_item_payload_envolto_em_input(mock_settings):
    with patch("app.glpi.write.send_request") as mock_send:
        mock_send.return_value = ({"status": "5"}, {})

        update_item("token123", "Ticket", 100, {"status": "5", "priority": "3"})

        call_kwargs = mock_send.call_args.kwargs
        assert call_kwargs["payload"] == {"input": {"status": "5", "priority": "3"}}


def test_update_item_usa_put_e_target(mock_settings):
    with patch("app.glpi.write.send_request") as mock_send:
        mock_send.return_value = ({}, {})

        update_item("token123", "Ticket", 100, {"status": "5"})

        call_args = mock_send.call_args
        assert call_args.args[0] == "target"
        assert call_args.args[1] == "PUT"
        assert call_args.args[2] == "Ticket/100"


def test_update_item_nao_valida_tipo_resposta(mock_settings):
    """update_item NÃO valida tipo de resposta (diferente de add_item/add_subitem)."""
    with patch("app.glpi.write.send_request") as mock_send:
        # Retorna lista - add_item/add_subitem falhariam, update_item passa
        mock_send.return_value = ([{"id": "1"}], {})

        result = update_item("token123", "Entity", 1, {"name": "Teste"})

        assert result == [{"id": "1"}]


def test_update_item_retorna_resposta_vazia(mock_settings):
    with patch("app.glpi.write.send_request") as mock_send:
        mock_send.return_value = ({}, {})

        result = update_item("token123", "Entity", 1, {"name": "Teste"})

        assert result == {}


def test_update_item_propaga_permission_error_do_client(mock_settings):
    with patch("app.glpi.write.send_request") as mock_send:
        erro = PermissionError("Acesso negado em target [PUT Entity/50].")
        mock_send.side_effect = erro

        with pytest.raises(PermissionError) as exc_info:
            update_item("token123", "Entity", 50, {"name": "Teste"})

        assert exc_info.value is erro


def test_update_item_propaga_lookup_error_do_client(mock_settings):
    with patch("app.glpi.write.send_request") as mock_send:
        erro = LookupError("Recurso não encontrado em target [PUT Entity/999].")
        mock_send.side_effect = erro

        with pytest.raises(LookupError) as exc_info:
            update_item("token123", "Entity", 999, {"name": "Teste"})

        assert exc_info.value is erro


def test_update_item_propaga_runtime_error_conexao_do_client(mock_settings):
    with patch("app.glpi.write.send_request") as mock_send:
        erro = RuntimeError("Erro de conexão em target [PUT Entity/50]: Connection refused")
        mock_send.side_effect = erro

        with pytest.raises(RuntimeError) as exc_info:
            update_item("token123", "Entity", 50, {"name": "Teste"})

        assert exc_info.value is erro


# =============================================================================
# TESTES: Unitario - payload wrapper
# =============================================================================

def test_add_item_add_subitem_update_item_payload_sempre_envolto_em_input(mock_settings):
    """Todas as 3 funções envolvem payload em {'input': ...}."""
    with patch("app.glpi.write.send_request") as mock_send:
        mock_send.return_value = ({"id": "1"}, {})

        add_item("token", "Entity", {"name": "Test"})
        call_kwargs = mock_send.call_args.kwargs
        assert call_kwargs["payload"] == {"input": {"name": "Test"}}

        mock_send.reset_mock()
        add_subitem("token", "Rule", 1, "RuleCriteria", {"field": "categories_id"})
        call_kwargs = mock_send.call_args.kwargs
        assert call_kwargs["payload"] == {"input": {"field": "categories_id"}}

        mock_send.reset_mock()
        update_item("token", "Entity", 1, {"name": "Updated"})
        call_kwargs = mock_send.call_args.kwargs
        assert call_kwargs["payload"] == {"input": {"name": "Updated"}}


# =============================================================================
# TESTES: preservação de valores falsos no input
# =============================================================================

@pytest.mark.parametrize("valor", [None, False, 0, ""])
def test_add_item_preserva_valores_falsos_no_input(mock_settings, valor):
    """None, False, 0 e '' não são descartados do payload."""
    with patch("app.glpi.write.send_request") as mock_send:
        mock_send.return_value = ({"id": "1"}, {})

        add_item("token123", "Entity", {"campo": valor})

        assert mock_send.call_args.kwargs["payload"] == {"input": {"campo": valor}}
        enviado = mock_send.call_args.kwargs["payload"]["input"]["campo"]
        assert enviado == valor
        assert type(enviado) is type(valor)


@pytest.mark.parametrize("valor", [None, False, 0, ""])
def test_add_subitem_preserva_valores_falsos_no_input(mock_settings, valor):
    """None, False, 0 e '' não são descartados do payload do subitem."""
    with patch("app.glpi.write.send_request") as mock_send:
        mock_send.return_value = ({"id": "10"}, {})

        add_subitem("token123", "Rule", 50, "RuleCriteria", {"campo": valor})

        assert mock_send.call_args.kwargs["payload"] == {"input": {"campo": valor}}
        enviado = mock_send.call_args.kwargs["payload"]["input"]["campo"]
        assert enviado == valor
        assert type(enviado) is type(valor)


@pytest.mark.parametrize("valor", [None, False, 0, ""])
def test_update_item_preserva_valores_falsos_no_input(mock_settings, valor):
    """None, False, 0 e '' não são descartados no update."""
    with patch("app.glpi.write.send_request") as mock_send:
        mock_send.return_value = ({"id": "50"}, {})

        update_item("token123", "Entity", 50, {"campo": valor})

        assert mock_send.call_args.kwargs["payload"] == {"input": {"campo": valor}}
        enviado = mock_send.call_args.kwargs["payload"]["input"]["campo"]
        assert enviado == valor
        assert type(enviado) is type(valor)


# =============================================================================
# TESTES: payload vazio
# =============================================================================

def test_add_item_payload_vazio_envolto_em_input(mock_settings):
    """Payload {} vira {'input': {}}."""
    with patch("app.glpi.write.send_request") as mock_send:
        mock_send.return_value = ({"id": "1"}, {})

        add_item("token123", "Entity", {})

        assert mock_send.call_args.kwargs["payload"] == {"input": {}}


def test_add_subitem_payload_vazio_envolto_em_input(mock_settings):
    """Payload {} vira {'input': {}} no subitem."""
    with patch("app.glpi.write.send_request") as mock_send:
        mock_send.return_value = ({"id": "10"}, {})

        add_subitem("token123", "Rule", 50, "RuleCriteria", {})

        assert mock_send.call_args.kwargs["payload"] == {"input": {}}


def test_update_item_payload_vazio_envolto_em_input(mock_settings):
    """Payload {} vira {'input': {}} no update."""
    with patch("app.glpi.write.send_request") as mock_send:
        mock_send.return_value = ({}, {})

        update_item("token123", "Entity", 50, {})

        assert mock_send.call_args.kwargs["payload"] == {"input": {}}


# =============================================================================
# TESTES: tipos inválidos de resposta
# =============================================================================

@pytest.mark.parametrize("resposta", [None, "texto", 123, True])
def test_add_item_rejeita_resposta_nao_dict(mock_settings, resposta):
    """add_item exige dict; None, string, número e booleano falham."""
    with patch("app.glpi.write.send_request") as mock_send:
        mock_send.return_value = (resposta, {})

        with pytest.raises(RuntimeError, match="Resposta inesperada ao criar Entity."):
            add_item("token123", "Entity", {"name": "Teste"})


@pytest.mark.parametrize("resposta", [None, "texto", 123, True])
def test_add_subitem_rejeita_resposta_nao_dict(mock_settings, resposta):
    """add_subitem exige dict; None, string, número e booleano falham."""
    with patch("app.glpi.write.send_request") as mock_send:
        mock_send.return_value = (resposta, {})

        with pytest.raises(RuntimeError, match="Resposta inesperada ao criar RuleCriteria em Rule/50."):
            add_subitem("token123", "Rule", 50, "RuleCriteria", {"criteria": "categories_id"})


def test_add_item_aceita_resposta_dict_vazia(mock_settings):
    """Dict vazio é resposta válida para add_item."""
    with patch("app.glpi.write.send_request") as mock_send:
        mock_send.return_value = ({}, {})

        result = add_item("token123", "Entity", {"name": "Teste"})

        assert result == {}


def test_add_subitem_aceita_resposta_dict_vazia(mock_settings):
    """Dict vazio é resposta válida para add_subitem."""
    with patch("app.glpi.write.send_request") as mock_send:
        mock_send.return_value = ({}, {})

        result = add_subitem("token123", "Rule", 50, "RuleCriteria", {"criteria": "categories_id"})

        assert result == {}


@pytest.mark.parametrize("resposta", [None, False, 0, [], "texto"])
def test_update_item_repasse_resposta_sem_validacao(mock_settings, resposta):
    """update_item repassa qualquer resposta do client, sem validar tipo."""
    with patch("app.glpi.write.send_request") as mock_send:
        mock_send.return_value = (resposta, {})

        result = update_item("token123", "Entity", 50, {"name": "Teste"})

        assert result is resposta


# =============================================================================
# TESTES: payload do chamador não é alterado
# =============================================================================

def test_funcoes_nao_modificam_payload_do_chamador(mock_settings):
    """As 3 funções envolvem o payload sem mutar o dict original."""
    with patch("app.glpi.write.send_request") as mock_send:
        mock_send.return_value = ({"id": "1"}, {})

        payload_item = {"name": "Teste"}
        add_item("token123", "Entity", payload_item)
        assert payload_item == {"name": "Teste"}
        assert mock_send.call_args.kwargs["payload"]["input"] == {"name": "Teste"}

        payload_subitem = {"criteria": "categories_id"}
        add_subitem("token123", "Rule", 50, "RuleCriteria", payload_subitem)
        assert payload_subitem == {"criteria": "categories_id"}
        assert mock_send.call_args.kwargs["payload"]["input"] == {"criteria": "categories_id"}

        payload_update = {"status": "5"}
        update_item("token123", "Entity", 50, payload_update)
        assert payload_update == {"status": "5"}
        assert mock_send.call_args.kwargs["payload"]["input"] == {"status": "5"}
