import pytest
import argparse
import uuid
from unittest.mock import MagicMock, patch
from typing import Any, Dict, List

# =============================================================================
# FIXTURES: ISOLAMENTO DE SETTINGS (autouse, antes de cada teste)
# =============================================================================

@pytest.fixture(autouse=True)
def isolate_settings(monkeypatch):
    """Patcha settings antes de cada teste. Não roda antes dos imports da coleta."""
    monkeypatch.setattr("app.config.settings.SOURCE_GLPI_URL", "http://source/apirest.php")
    monkeypatch.setattr("app.config.settings.SOURCE_GLPI_APP_TOKEN", "src_app")
    monkeypatch.setattr("app.config.settings.SOURCE_GLPI_USER_TOKEN", "src_user")
    monkeypatch.setattr("app.config.settings.TARGET_GLPI_URL", "http://target/apirest.php")
    monkeypatch.setattr("app.config.settings.TARGET_GLPI_APP_TOKEN", "tgt_app")
    monkeypatch.setattr("app.config.settings.TARGET_GLPI_USER_TOKEN", "tgt_user")
    monkeypatch.setattr("app.config.settings.TARGET_ENTITY_ROOT_ID", "0")
    monkeypatch.setattr("app.config.settings.GLPI_FIELD_MAPS", '{"users_id": {"1": "10"}, "groups_id": {"5": "50"}}')
    monkeypatch.setattr("app.config.settings.GLPI_RULE_FIELD_MAPS", '{"categories_id": {"100": "1000"}, "entities_id": {"2": "2000"}}')
    monkeypatch.setattr("app.config.settings.GLPI_RULE_CHILD_FIELD_MAPS", "{}")


# =============================================================================
# FIXTURES: DADOS DE ENTIDADES (Entity)
# =============================================================================

@pytest.fixture
def entities_source() -> List[Dict[str, Any]]:
    return [
        {"id": "0", "name": "Root entity", "completename": "Root entity", "entities_id": "0", "level": "0", "comment": "Entidade raiz"},
        {"id": "2", "name": "TI", "completename": "Root entity > TI", "entities_id": "0", "level": "1", "comment": "Tecnologia da Informação"},
        {"id": "3", "name": "Suporte", "completename": "Root entity > TI > Suporte", "entities_id": "2", "level": "2", "comment": "Helpdesk"},
        {"id": "4", "name": "Desenvolvimento", "completename": "Root entity > TI > Desenvolvimento", "entities_id": "2", "level": "2", "comment": "Dev team"},
        {"id": "5", "name": "RH", "completename": "Root entity > RH", "entities_id": "0", "level": "1", "comment": "Recursos Humanos"},
    ]


@pytest.fixture
def entities_target() -> List[Dict[str, Any]]:
    return [
        {"id": "0", "name": "Root entity", "completename": "Root entity", "entities_id": "0", "level": "0"},
        {"id": "200", "name": "TI", "completename": "Root entity > TI", "entities_id": "0", "level": "1"},
        {"id": "201", "name": "RH", "completename": "Root entity > RH", "entities_id": "0", "level": "1"},
    ]


@pytest.fixture
def entities_depara_expected() -> Dict[int, int]:
    return {0: 0, 2: 200, 3: -4, 4: -5, 5: 201}


# =============================================================================
# FIXTURES: DADOS DE TICKETS
# =============================================================================

@pytest.fixture
def tickets_batch() -> List[Dict[str, Any]]:
    return [
        {
            "id": "1001", "name": "Erro no login SSO", "status": "2",
            "users_id_recipient": "1", "users_id_assign": "2", "groups_id_assign": "5",
            "slas_id_ttr": "1", "slas_id_tto": "1", "categories_id": "10",
            "itilcategories_id": "10", "entities_id": "2",
            "content": "Erro ao autenticar via SSO",
            "date_creation": "2024-01-15 10:00:00", "date_mod": "2024-01-15 11:00:00",
            "users_id_lastupdater": "2",
        },
        {
            "id": "1002", "name": "Solicitação de acesso VPN", "status": "1",
            "users_id_recipient": "3", "users_id_assign": "0", "groups_id_assign": "6",
            "categories_id": "15", "entities_id": "3",
            "content": "Preciso de acesso VPN para home office",
            "date_creation": "2024-01-16 09:00:00",
        },
        {
            "id": "1003", "name": "Impressora não funciona", "status": "5",
            "users_id_recipient": "2", "users_id_assign": "4", "groups_id_assign": "5",
            "categories_id": "20", "entities_id": "2",
            "content": "Impressora da sala 301 travando",
            "date_creation": "2024-01-17 14:30:00",
        },
    ]


@pytest.fixture
def ticket_actors_raw() -> Dict[str, Dict[str, List[Dict[str, Any]]]]:
    """Atores no formato bruto da API (Ticket_User + Group_Ticket)."""
    return {
        "1001": {
            "Ticket_User": [
                {"id": "10", "type": "1", "users_id": "1", "use_notification": "1", "alternative_email": ""},
                {"id": "11", "type": "2", "users_id": "2", "use_notification": "0", "alternative_email": ""},
                {"id": "12", "type": "3", "users_id": "3", "use_notification": "1", "alternative_email": "obs@test.com"},
            ],
            "Group_Ticket": [{"id": "20", "type": "2", "groups_id": "5"}],
        },
        "1002": {
            "Ticket_User": [{"id": "13", "type": "1", "users_id": "3", "use_notification": "1", "alternative_email": "user@test.com"}],
            "Group_Ticket": [{"id": "21", "type": "2", "groups_id": "6"}],
        },
        "1003": {
            "Ticket_User": [
                {"id": "14", "type": "1", "users_id": "2", "use_notification": "1", "alternative_email": ""},
                {"id": "15", "type": "2", "users_id": "4", "use_notification": "1", "alternative_email": ""},
            ],
            "Group_Ticket": [],
        },
    }


@pytest.fixture
def ticket_actors() -> Dict[str, Dict[str, List[Dict[str, Any]]]]:
    """Atores no formato processado pela migração (requester, assign, observer)."""
    return {
        "1001": {
            "requester": [
                {"itemtype": "User", "items_id": "10", "use_notification": 1, "alternative_email": ""},
            ],
            "assign": [
                {"itemtype": "User", "items_id": "20", "use_notification": 0, "alternative_email": ""},
            ],
            "observer": [
                {"itemtype": "Group", "items_id": "50", "use_notification": 1, "alternative_email": ""},
            ],
        },
        "1002": {
            "requester": [
                {"itemtype": "User", "items_id": "30", "use_notification": 1, "alternative_email": "user@test.com"},
            ],
            "assign": [],
            "observer": [],
        },
        "1003": {
            "requester": [
                {"itemtype": "User", "items_id": "20", "use_notification": 1, "alternative_email": ""},
            ],
            "assign": [
                {"itemtype": "User", "items_id": "40", "use_notification": 1, "alternative_email": ""},
            ],
            "observer": [],
        },
    }


@pytest.fixture
def tickets_depara_existing() -> Dict[int, int]:
    return {1001: 5001}


@pytest.fixture
def tickets_field_maps() -> Dict[str, Dict[str, str]]:
    return {
        "users_id": {"1": "10", "2": "20", "3": "30", "4": "40"},
        "groups_id": {"5": "50", "6": "60"},
        "slas_id": {"1": "100", "2": "200"},
        "categories_id": {"10": "100", "15": "150", "20": "200"},
        "itilcategories_id": {"10": "100"},
        "entities_id": {"2": "200", "3": "201"},
    }


# =============================================================================
# FIXTURES: DADOS DE REGRAS (Rules)
# =============================================================================

@pytest.fixture
def rules_mail_collector_source() -> List[Dict[str, Any]]:
    return [
        {
            "id": "51", "name": "Coletor emails suporte@empresa.com", "sub_type": "RuleMailCollector",
            "match": "1", "is_active": "1", "is_recursive": "1", "condition": "0",
            "entities_id": "0", "ranking": "100", "comment": "Auto-atribui categoria Suporte",
        },
        {
            "id": "52", "name": "Coletor emails TI", "sub_type": "RuleMailCollector",
            "match": "1", "is_active": "1", "is_recursive": "0", "condition": "1",
            "entities_id": "2", "ranking": "50",
        },
    ]


@pytest.fixture
def rules_ticket_business_source() -> List[Dict[str, Any]]:
    return [
        {
            "id": "50", "name": "Atribuir TI por categoria Hardware", "sub_type": "RuleTicket",
            "match": "1", "is_active": "1", "is_recursive": "1", "condition": "0",
            "entities_id": "0", "ranking": "50",
        },
        {
            "id": "53", "name": "SLA Critico para VIP", "sub_type": "RuleTicket",
            "match": "1", "is_active": "1", "is_recursive": "1", "condition": "0",
            "entities_id": "0", "ranking": "10",
        },
    ]


@pytest.fixture
def rules_target_existing() -> List[Dict[str, Any]]:
    return [
        {"id": "300", "name": "Atribuir TI por categoria Hardware", "sub_type": "RuleTicket"},
        {"id": "301", "name": "Coletor emails suporte@empresa.com", "sub_type": "RuleMailCollector"},
    ]


@pytest.fixture
def rule_criteria_source() -> Dict[str, List[Dict[str, Any]]]:
    return {
        "50": [
            {"id": "100", "criteria": "categories_id", "condition": "0", "pattern": "100", "field": "categories_id"},
            {"id": "101", "criteria": "entities_id", "condition": "0", "pattern": "2", "field": "entities_id"},
        ],
        "51": [
            {"id": "200", "criteria": "from", "condition": "0", "pattern": "@suporte.empresa.com", "field": "from"},
            {"id": "201", "criteria": "subject", "condition": "1", "pattern": "[URGENTE]", "field": "subject"},
        ],
        "52": [
            {"id": "210", "criteria": "from", "condition": "0", "pattern": "@ti.empresa.com", "field": "from"},
        ],
        "53": [
            {"id": "300", "criteria": "priority", "condition": "0", "pattern": "5", "field": "priority"},
            {"id": "301", "criteria": "groups_id", "condition": "0", "pattern": "50", "field": "groups_id"},
        ],
    }


@pytest.fixture
def rule_actions_source() -> Dict[str, List[Dict[str, Any]]]:
    return {
        "50": [
            {"id": "300", "action_type": "assign_group", "field": "groups_id", "value": "5"},
            {"id": "301", "action_type": "assign_sla", "field": "slas_id", "value": "1"},
            {"id": "302", "action_type": "assign_tech", "field": "users_id_tech", "value": "2"},
        ],
        "51": [
            {"id": "400", "action_type": "assign_category", "field": "categories_id", "value": "20"},
            {"id": "401", "action_type": "assign_group", "field": "groups_id", "value": "50"},
            {"id": "402", "action_type": "assign_priority", "field": "priority", "value": "5"},
        ],
        "52": [
            {"id": "410", "action_type": "assign_category", "field": "categories_id", "value": "30"},
        ],
        "53": [
            {"id": "500", "action_type": "assign_sla", "field": "slas_id", "value": "200"},
        ],
    }


@pytest.fixture
def rule_field_maps() -> Dict[str, Dict[str, str]]:
    return {
        "categories_id": {"100": "1000", "30": "3000"},
        "entities_id": {"2": "2000"},
        "groups_id": {"5": "500", "50": "5000"},
        "slas_id": {"1": "1000", "200": "20000"},
        "users_id": {"2": "200"},
        "priority": {"5": "5"},
    }


@pytest.fixture
def rule_child_field_maps_groups() -> Dict[str, Dict[str, str]]:
    """Mapa para traduzir 'value' quando field='groups_id'."""
    return {
        "value": {"5": "500", "50": "5000"}
    }


@pytest.fixture
def rule_child_field_maps_groups_50() -> Dict[str, Dict[str, str]]:
    """Mapa que traduz apenas o grupo 50, sem colidir com valores de outros campos."""
    return {
        "value": {"50": "5000"}
    }


@pytest.fixture
def rule_child_field_maps_sla() -> Dict[str, Dict[str, str]]:
    """Mapa para traduzir 'value' quando field='slas_id'."""
    return {
        "value": {"1": "1000", "200": "20000"}
    }


@pytest.fixture
def rule_child_field_maps_users() -> Dict[str, Dict[str, str]]:
    """Mapa para traduzir 'value' quando field='users_id'."""
    return {
        "value": {"2": "200"}
    }


@pytest.fixture
def rule_child_field_maps_categories() -> Dict[str, Dict[str, str]]:
    """Mapa para traduzir 'value' quando field='categories_id'."""
    return {
        "value": {"100": "1000", "30": "3000"}
    }


@pytest.fixture
def rule_child_field_maps_priority() -> Dict[str, Dict[str, str]]:
    """Mapa para traduzir 'value' quando field='priority'."""
    return {
        "value": {"5": "5"}
    }


# =============================================================================
# FIXTURES: SERVICE LEVELS (SLA, Project, Task)
# =============================================================================

@pytest.fixture
def slas_source() -> List[Dict[str, Any]]:
    return [
        {"id": "1", "name": "SLA Padrão", "entities_id": "0", "is_recursive": "1", "comment": "SLA padrão 8h",
         "number_time": "4", "definition_time": "3600", "end_of_working_day": "18:00", "calendars_id": "1", "type": "1"},
        {"id": "2", "name": "SLA Crítico", "entities_id": "0", "is_recursive": "1", "comment": "SLA crítico 2h",
         "number_time": "1", "definition_time": "7200", "end_of_working_day": "18:00", "calendars_id": "1", "type": "2"},
        {"id": "3", "name": "SLA VIP", "entities_id": "2", "is_recursive": "0", "comment": "SLA para clientes VIP",
         "number_time": "2", "definition_time": "1800", "end_of_working_day": "20:00", "calendars_id": "2", "type": "1"},
    ]


@pytest.fixture
def slas_target() -> List[Dict[str, Any]]:
    return [
        {"id": "100", "name": "SLA Padrão", "entities_id": "0", "is_recursive": "1",
         "number_time": "4", "definition_time": "3600", "calendars_id": "1", "type": "1"},
    ]


@pytest.fixture
def projects_source() -> List[Dict[str, Any]]:
    return [
        {"id": "10", "name": "Projeto Migração GLPI", "entities_id": "0", "is_recursive": "1",
         "comment": "Migração 10 -> 11", "is_active": "1", "date_start": "2024-01-01", "date_end": "2024-12-31"},
        {"id": "11", "name": "Projeto Infraestrutura", "entities_id": "2", "is_recursive": "0",
         "comment": "Upgrade de servidores", "projects_id": "10", "is_active": "1"},
        {"id": "12", "name": "Projeto Segurança", "entities_id": "2", "is_recursive": "0",
         "comment": "Implementação firewall", "is_active": "1"},
    ]


@pytest.fixture
def projects_target() -> List[Dict[str, Any]]:
    return [
        {"id": "1000", "name": "Projeto Migração GLPI", "entities_id": "0", "is_recursive": "1", "is_active": "1"},
    ]


@pytest.fixture
def tasks_source() -> List[Dict[str, Any]]:
    """Tasks com UUID determinístico igual ao gerado pela migração (uuid5 NAMESPACE_URL)."""
    base = "http://source/apirest.php"
    return [
        {"id": "100", "name": "Levantamento de requisitos", "projects_id": "10", "projecttasks_id": "0",
         "uuid": str(uuid.uuid5(uuid.NAMESPACE_URL, f"{base}/ProjectTask/100")),
         "planned_start_date": "2024-01-15", "planned_end_date": "2024-01-31", "progress": "0"},
        {"id": "101", "name": "Execução da migração", "projects_id": "10", "projecttasks_id": "100",
         "uuid": str(uuid.uuid5(uuid.NAMESPACE_URL, f"{base}/ProjectTask/101")),
         "planned_start_date": "2024-02-01", "planned_end_date": "2024-03-31", "progress": "0"},
        {"id": "102", "name": "Validação e testes", "projects_id": "10", "projecttasks_id": "101",
         "uuid": str(uuid.uuid5(uuid.NAMESPACE_URL, f"{base}/ProjectTask/102")),
         "planned_start_date": "2024-04-01", "planned_end_date": "2024-04-30", "progress": "0"},
        {"id": "103", "name": "Deploy servidores", "projects_id": "11", "projecttasks_id": "0",
         "uuid": str(uuid.uuid5(uuid.NAMESPACE_URL, f"{base}/ProjectTask/103")),
         "planned_start_date": "2024-02-01", "planned_end_date": "2024-02-28", "progress": "0"},
    ]


@pytest.fixture
def tasks_target() -> List[Dict[str, Any]]:
    base = "http://source/apirest.php"
    return [
        {"id": "5000", "name": "Levantamento de requisitos", "projects_id": "1000", "projecttasks_id": "0",
         "uuid": str(uuid.uuid5(uuid.NAMESPACE_URL, f"{base}/ProjectTask/100"))},
    ]


@pytest.fixture
def task_links_source() -> List[Dict[str, Any]]:
    return [
        {"id": "1", "projecttasks_id_source": "100", "projecttasks_id_target": "101", "type": "0", "lag": "0", "lead": "0"},
        {"id": "2", "projecttasks_id_source": "101", "projecttasks_id_target": "102", "type": "0", "lag": "0", "lead": "0"},
    ]


# =============================================================================
# FIXTURES: FIELD MAPS GENÉRICOS
# =============================================================================

@pytest.fixture
def field_maps() -> Dict[str, Dict[str, str]]:
    return {
        "users_id": {"1": "10", "2": "20", "3": "30", "4": "40"},
        "groups_id": {"5": "50", "6": "60", "50": "500"},
        "slas_id": {"1": "100", "2": "200", "200": "20000"},
        "categories_id": {"10": "100", "15": "150", "20": "200", "30": "3000", "100": "1000"},
        "itilcategories_id": {"10": "100"},
        "entities_id": {"0": "0", "2": "200", "3": "201"},
        "projects_id": {"10": "1000", "11": "1001"},
        "projecttemplates_id": {},
        "projecttasks_id": {"100": "5000", "101": "5001", "102": "5002"},
        "calendars_id": {"1": "10", "2": "20"},
        "priority": {"5": "5"},
        "from": {},
        "subject": {},
    }


# =============================================================================
# FIXTURES: OPÇÕES COMO argparse.Namespace (compatível com migrações atuais)
# =============================================================================

@pytest.fixture
def entity_opts() -> argparse.Namespace:
    return argparse.Namespace(
        itemtype="Entity", range_size=100, fields="name,comment,is_recursive",
        update_existing=False, skip_root=True, execute=False,
    )


@pytest.fixture
def ticket_opts() -> argparse.Namespace:
    return argparse.Namespace(
        limit=50, start=0, order="DESC", range_size=50,
        depara_file="dados/tickets_depara.json",
        update_existing=False, execute=False,
    )


@pytest.fixture
def rule_opts() -> argparse.Namespace:
    return argparse.Namespace(
        rule_subtype="RuleTicket", recreate_existing=False, execute=False,
    )


@pytest.fixture
def sla_opts() -> argparse.Namespace:
    return argparse.Namespace(
        itemtype="SLA", range_size=100, fields="all",
        match_fields="name,entities_id", update_existing=False,
        execute=False, include_deleted=False,
        with_tasks=False,
        task_max_id=3000, task_stop_after=200, task_pause=0.1,
        task_cache="dados/tarefas_origem.json", with_links=True,
    )


@pytest.fixture
def project_opts() -> argparse.Namespace:
    return argparse.Namespace(
        itemtype="Project", range_size=100, fields="all",
        match_fields="name,entities_id,is_deleted", update_existing=False,
        execute=False, include_deleted=True,
        with_tasks=True, task_max_id=3000, task_stop_after=200,
        task_pause=0.1, task_cache="dados/tarefas_origem.json", with_links=True,
    )


@pytest.fixture
def inspect_opts() -> argparse.Namespace:
    return argparse.Namespace(
        itemtype="Entity", range_size=100, sample_limit=5, side="both",
    )


# =============================================================================
# FIXTURE: MOCK DO CLIENTE GLPI - Patch SOMENTE o que migrate_entities IMPORTA
# =============================================================================

@pytest.fixture
def mock_glpi_functions():
    """
    Mock das funções GLPI patchando NO MÓDULO DE MIGRAÇÃO que as usa.
    migrate_entities importa:
    - app.glpi.loader.list_items
    - app.glpi.client.init_session, kill_session
    - app.glpi.write.add_item, update_item
    NÃO importa: send_request, get_item, list_subitems, add_subitem, parse_json
    """
    with patch("app.migrations.migrate_entities.init_session", autospec=True) as mock_init, \
         patch("app.migrations.migrate_entities.kill_session", autospec=True) as mock_kill, \
         patch("app.migrations.migrate_entities.list_items", autospec=True) as mock_list, \
         patch("app.migrations.migrate_entities.add_item", autospec=True) as mock_add, \
         patch("app.migrations.migrate_entities.update_item", autospec=True) as mock_upd, \
         patch("app.migrations.migrate_entities.parse_csv", autospec=True) as mock_parse_csv:

        mock_init.side_effect = lambda side: f"{side}_session_token"
        mock_kill.return_value = None
        mock_list.return_value = []
        mock_add.return_value = {"id": "999"}
        mock_upd.return_value = {}
        mock_parse_csv.return_value = ["name", "comment", "is_recursive"]

        yield {
            "init": mock_init, "kill": mock_kill,
            "list": mock_list, "add": mock_add, "upd": mock_upd,
            "parse_csv": mock_parse_csv,
        }


# =============================================================================
# FIXTURES: ERROS HTTP E PAGINAÇÃO
# =============================================================================

@pytest.fixture
def http_403_error() -> Dict[str, Any]:
    return {"code": 403, "message": "Access denied"}


@pytest.fixture
def http_404_error() -> Dict[str, Any]:
    return {"code": 404, "message": "Not found"}


@pytest.fixture
def http_500_error() -> Dict[str, Any]:
    return {"code": 500, "message": "Internal server error"}


@pytest.fixture
def content_range_full() -> str:
    return "items 0-49/150"


@pytest.fixture
def content_range_last() -> str:
    return "items 100-149/150"


@pytest.fixture
def content_range_single() -> str:
    return "items 0-0/1"


# =============================================================================
# MARKERS
# =============================================================================

def pytest_configure(config: pytest.Config):
    config.addinivalue_line("markers", "unit: testes unitários rápidos (regras puras, serializers)")
    config.addinivalue_line("markers", "integration: testes de integração (loader, writer, client)")
    config.addinivalue_line("markers", "e2e: testes end-to-end (fluxo completo via Service Layer)")
    config.addinivalue_line("markers", "cli: testes de linha de comando")
    config.addinivalue_line("markers", "slow: testes que demoram mais")
    
# =============================================================================
# GLPI CLIENT
# =============================================================================
    
@pytest.fixture
def mock_settings(monkeypatch):
    """Configura settings para testes do client GLPI."""
    monkeypatch.setattr("app.config.settings.SOURCE_GLPI_URL", "http://source/apirest.php")
    monkeypatch.setattr("app.config.settings.SOURCE_GLPI_APP_TOKEN", "src_app_token")
    monkeypatch.setattr("app.config.settings.SOURCE_GLPI_USER_TOKEN", "src_user_token")
    monkeypatch.setattr("app.config.settings.TARGET_GLPI_URL", "http://target/apirest.php")
    monkeypatch.setattr("app.config.settings.TARGET_GLPI_APP_TOKEN", "tgt_app_token")
    monkeypatch.setattr("app.config.settings.TARGET_GLPI_USER_TOKEN", "tgt_user_token")


@pytest.fixture
def mock_urllib_response():
    """Mock response padrão para urllib."""
    def _make_response(data=b'{"id": 1}', headers=None):
        response = MagicMock()
        response.read.return_value = data
        response.headers = headers if headers is not None else {"Content-Type": "application/json"}
        return response
    return _make_response

# =============================================================================
# FIXTURE: MOCK DO CLIENTE GLPI - Patch SOMENTE o que migrate_tickets IMPORTA
# =============================================================================

@pytest.fixture
def mock_ticket_functions():
    """
    Mock das funções usadas por migrate_tickets, patchando NO MÓDULO DA MIGRAÇÃO.
    fetch_tickets/fetch_actors são mockados aqui porque têm testes próprios.
    send_request cobre apenas getActiveProfile dentro de migrate().
    """
    with patch("app.migrations.migrate_tickets.init_session", autospec=True) as mock_init, \
         patch("app.migrations.migrate_tickets.kill_session", autospec=True) as mock_kill, \
         patch("app.migrations.migrate_tickets.send_request", autospec=True) as mock_send, \
         patch("app.migrations.migrate_tickets.fetch_tickets", autospec=True) as mock_fetch_tickets, \
         patch("app.migrations.migrate_tickets.fetch_actors", autospec=True) as mock_fetch_actors, \
         patch("app.migrations.migrate_tickets.get_item", autospec=True) as mock_get, \
         patch("app.migrations.migrate_tickets.add_item", autospec=True) as mock_add, \
         patch("app.migrations.migrate_tickets.update_item", autospec=True) as mock_upd, \
         patch("app.migrations.migrate_tickets.load_depara", autospec=True) as mock_load, \
         patch("app.migrations.migrate_tickets.save_depara", autospec=True) as mock_save, \
         patch("app.migrations.migrate_tickets.parse_json", autospec=True) as mock_parse_json:

        mock_init.side_effect = lambda side: f"{side}_session_token"
        mock_kill.return_value = None
        mock_send.return_value = (
            {"active_profile": {"id": "1", "name": "Super-Admin", "ticket": "1024"}},
            {},
        )
        mock_fetch_tickets.return_value = ([], None)
        mock_fetch_actors.return_value = {"requester": [], "assign": [], "observer": []}
        mock_get.return_value = {}
        mock_add.return_value = {"id": "9001"}
        mock_upd.return_value = {}
        mock_load.return_value = {}
        mock_save.return_value = None
        mock_parse_json.return_value = {}

        yield {
            "init": mock_init,
            "kill": mock_kill,
            "send": mock_send,
            "fetch_tickets": mock_fetch_tickets,
            "fetch_actors": mock_fetch_actors,
            "get": mock_get,
            "add": mock_add,
            "upd": mock_upd,
            "load": mock_load,
            "save": mock_save,
            "parse_json": mock_parse_json,
        }
        
# =============================================================================
# FIXTURE: MOCK DO CLIENTE GLPI - Patch SOMENTE o que migrate_ticket_business_rules IMPORTA
# =============================================================================

@pytest.fixture
def mock_rule_functions():
    """
    Mock das funções usadas por migrate_ticket_business_rules, patchando NO MÓDULO DA MIGRAÇÃO.
    sanitize_payload, labels e is_ticket_business_rule NÃO são mockados (têm testes próprios).
    """
    with patch("app.migrations.migrate_ticket_business_rules.init_session", autospec=True) as mock_init, \
         patch("app.migrations.migrate_ticket_business_rules.kill_session", autospec=True) as mock_kill, \
         patch("app.migrations.migrate_ticket_business_rules.list_items", autospec=True) as mock_list_items, \
         patch("app.migrations.migrate_ticket_business_rules.list_ticket_business_rules", autospec=True) as mock_list_rules, \
         patch("app.migrations.migrate_ticket_business_rules.fetch_rule_bundle", autospec=True) as mock_fetch_bundle, \
         patch("app.migrations.migrate_ticket_business_rules.get_item", autospec=True) as mock_get, \
         patch("app.migrations.migrate_ticket_business_rules.list_subitems", autospec=True) as mock_list_subitems, \
         patch("app.migrations.migrate_ticket_business_rules.add_item", autospec=True) as mock_add, \
         patch("app.migrations.migrate_ticket_business_rules.add_subitem", autospec=True) as mock_add_subitem, \
         patch("app.migrations.migrate_ticket_business_rules.parse_json", autospec=True) as mock_parse_json, \
         patch("app.migrations.migrate_ticket_business_rules.inspect_side", autospec=True) as mock_inspect, \
         patch("app.migrations.migrate_ticket_business_rules.migrate", autospec=True) as mock_migrate:

        mock_init.side_effect = lambda side: f"{side}_session_token"
        mock_kill.return_value = None
        mock_list_items.return_value = []
        mock_list_rules.return_value = []
        mock_fetch_bundle.return_value = {"rule": {}, "criteria": [], "actions": []}
        mock_get.return_value = {}
        mock_list_subitems.return_value = []
        mock_add.return_value = {"id": "9001"}
        mock_add_subitem.return_value = {"id": "1"}
        mock_parse_json.return_value = {}
        mock_inspect.return_value = None
        mock_migrate.return_value = 0

        yield {
            "init": mock_init,
            "kill": mock_kill,
            "list_items": mock_list_items,
            "list_rules": mock_list_rules,
            "fetch_bundle": mock_fetch_bundle,
            "get": mock_get,
            "list_subitems": mock_list_subitems,
            "add": mock_add,
            "add_subitem": mock_add_subitem,
            "parse_json": mock_parse_json,
            "inspect_side": mock_inspect,
            "migrate": mock_migrate,
        }
        
# =============================================================================
# FIXTURE: MOCK DO CLIENTE GLPI - Patch SOMENTE o que migrate_mail_receiver_rules IMPORTA
# =============================================================================

@pytest.fixture
def mock_mail_rule_functions():
    """
    Mock das funções usadas por migrate_mail_receiver_rules, patchando NO MÓDULO DA MIGRAÇÃO.
    sanatize_payload, labels e is_mail_receiver_rule NÃO são mockados (têm testes próprios).
    """
    with patch("app.migrations.migrate_mail_receiver_rules.init_session", autospec=True) as mock_init, \
         patch("app.migrations.migrate_mail_receiver_rules.kill_session", autospec=True) as mock_kill, \
         patch("app.migrations.migrate_mail_receiver_rules.list_items", autospec=True) as mock_list_items, \
         patch("app.migrations.migrate_mail_receiver_rules.list_mail_receiver_rules", autospec=True) as mock_list_rules, \
         patch("app.migrations.migrate_mail_receiver_rules.fetch_rule_bundle", autospec=True) as mock_fetch_bundle, \
         patch("app.migrations.migrate_mail_receiver_rules.get_item", autospec=True) as mock_get, \
         patch("app.migrations.migrate_mail_receiver_rules.list_subitems", autospec=True) as mock_list_subitems, \
         patch("app.migrations.migrate_mail_receiver_rules.add_item", autospec=True) as mock_add, \
         patch("app.migrations.migrate_mail_receiver_rules.add_subitem", autospec=True) as mock_add_subitem, \
         patch("app.migrations.migrate_mail_receiver_rules.parse_json", autospec=True) as mock_parse_json, \
         patch("app.migrations.migrate_mail_receiver_rules.inspect_side", autospec=True) as mock_inspect, \
         patch("app.migrations.migrate_mail_receiver_rules.migrate", autospec=True) as mock_migrate:

        mock_init.side_effect = lambda side: f"{side}_session_token"
        mock_kill.return_value = None
        mock_list_items.return_value = []
        mock_list_rules.return_value = []
        mock_fetch_bundle.return_value = {"rule": {}, "criteria": [], "actions": []}
        mock_get.return_value = {}
        mock_list_subitems.return_value = []
        mock_add.return_value = {"id": "9001"}
        mock_add_subitem.return_value = {"id": "1"}
        mock_parse_json.return_value = {}
        mock_inspect.return_value = None
        mock_migrate.return_value = 0

        yield {
            "init": mock_init,
            "kill": mock_kill,
            "list_items": mock_list_items,
            "list_rules": mock_list_rules,
            "fetch_bundle": mock_fetch_bundle,
            "get": mock_get,
            "list_subitems": mock_list_subitems,
            "add": mock_add,
            "add_subitem": mock_add_subitem,
            "parse_json": mock_parse_json,
            "inspect_side": mock_inspect,
            "migrate": mock_migrate,
        }
        
# =============================================================================
# FIXTURE: MOCK DO CLIENTE GLPI - Patch SOMENTE o que migrate_service_levels IMPORTA
# =============================================================================

@pytest.fixture
def mock_sla_functions():
    """
    Mock das funções usadas por migrate_service_levels, patchando NO MÓDULO DA MIGRAÇÃO.
    sanatize_payload, build_key e compute_change_service_level NÃO são mockados.
    sweep_by_id/sweep_tasks/migrate_tasks/migrate_task_links são mockados para os
    testes de migrate(); os testes diretos importam as funções reais.
    """
    def _parse_csv(value, default):
        if not value:
            return list(default)
        return [item.strip() for item in value.split(",") if item.strip()]

    with patch("app.migrations.migrate_service_levels.init_session", autospec=True) as mock_init, \
         patch("app.migrations.migrate_service_levels.kill_session", autospec=True) as mock_kill, \
         patch("app.migrations.migrate_service_levels.list_items", autospec=True) as mock_list_items, \
         patch("app.migrations.migrate_service_levels.get_item", autospec=True) as mock_get, \
         patch("app.migrations.migrate_service_levels.add_item", autospec=True) as mock_add, \
         patch("app.migrations.migrate_service_levels.add_subitem", autospec=True) as mock_add_subitem, \
         patch("app.migrations.migrate_service_levels.update_item", autospec=True) as mock_update, \
         patch("app.migrations.migrate_service_levels.parse_csv", autospec=True) as mock_parse_csv, \
         patch("app.migrations.migrate_service_levels.parse_json", autospec=True) as mock_parse_json, \
         patch("app.migrations.migrate_service_levels.sweep_by_id", autospec=True) as mock_sweep_by_id, \
         patch("app.migrations.migrate_service_levels.sweep_tasks", autospec=True) as mock_sweep_tasks, \
         patch("app.migrations.migrate_service_levels.migrate_tasks", autospec=True) as mock_migrate_tasks, \
         patch("app.migrations.migrate_service_levels.migrate_task_links", autospec=True) as mock_migrate_task_links, \
         patch("app.migrations.migrate_service_levels.inspect_side", autospec=True) as mock_inspect, \
         patch("app.migrations.migrate_service_levels.migrate", autospec=True) as mock_migrate, \
         patch("app.migrations.migrate_service_levels.time.sleep") as mock_sleep:

        mock_init.side_effect = lambda side: f"{side}_session_token"
        mock_kill.return_value = None
        mock_list_items.return_value = []
        mock_get.return_value = {}
        mock_add.return_value = {"id": "9001"}
        mock_add_subitem.return_value = {"id": "1"}
        mock_update.return_value = {}
        mock_parse_csv.side_effect = _parse_csv
        mock_parse_json.return_value = {}
        mock_sweep_by_id.return_value = []
        mock_sweep_tasks.return_value = []
        mock_migrate_tasks.return_value = None
        mock_migrate_task_links.return_value = None
        mock_inspect.return_value = None
        mock_migrate.return_value = 0
        mock_sleep.return_value = None

        yield {
            "init": mock_init,
            "kill": mock_kill,
            "list_items": mock_list_items,
            "get": mock_get,
            "add": mock_add,
            "add_subitem": mock_add_subitem,
            "update": mock_update,
            "parse_csv": mock_parse_csv,
            "parse_json": mock_parse_json,
            "sweep_by_id": mock_sweep_by_id,
            "sweep_tasks": mock_sweep_tasks,
            "migrate_tasks": mock_migrate_tasks,
            "migrate_task_links": mock_migrate_task_links,
            "inspect_side": mock_inspect,
            "migrate": mock_migrate,
            "sleep": mock_sleep,
        }
