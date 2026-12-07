# Arquitetura do backend

> **Estado:** backend reorganizado em `backend/`. A base HTTP e o health check estão
> funcionais; contratos, controllers e services de migração ainda serão implementados.
> A execução de migrações pela API ainda **não** está disponível.

## Visão geral

Dois caminhos convivem no backend:

**Atual (terminal) — implementado e testado:**

```text
Terminal → app.commands → migrations → client GLPI
```

**Previsto (HTTP) — apenas estrutura inicial:**

```text
HTTP → controller + schema → service → subprocesso
     → app.commands → migrations → client GLPI
```

Todo o código Python fica em `backend/`:

```text
backend/
├── config/      settings.py (configuração central), urls.py, api.py (health check)
├── api/         controllers/, services/, schemas/ (estrutura inicial)
├── app/         commands/, migrations/, serializer/, shared/, glpi/
├── tests/       testes pytest
├── .env         configuração local (não versionada)
├── .env.example
├── manage.py
└── requirements.txt
```

Fora do backend: `container/` (stack opcional de um GLPI destino) e `dados/` (estado
local, fora do Git).

### O que existe hoje

| Componente | Estado |
|---|---|
| `backend/config/api.py` + `GET /api/v1/health` | Funcional |
| `GET /api/v1/docs` | Funcional (documentação gerada pelo django-ninja) |
| `backend/api/controllers/`, `services/`, `schemas/` | Estrutura criada; sem contratos, endpoints ou execução de migração |
| Migração por terminal (`app.commands`) | Funcional e coberta por testes |
| Migração pela API | **Não implementada** |

## Regras de dependência

- Cada camada só importa as de baixo.
- `backend/app/shared` e `backend/app/serializer` não importam rede, arquivos nem
  `settings`.
- `backend/app/glpi/client.py` é o único módulo que realiza requisições HTTP aos GLPIs.
  Os controllers da nova API recebem requisições HTTP, mas não falam diretamente com os
  GLPIs.
- `backend/app/glpi/write.py` grava **somente no destino** (`SIDE = "target"`): a origem
  é só lida.
- As credenciais vêm de `backend/config/settings.py` (`backend/.env`); nenhum outro
  módulo lê o ambiente.

## Camadas

### API HTTP (`backend/config/api.py`, `backend/api/`)

Estrutura criada, com apenas o health check funcional:

| Item | Conteúdo |
|---|---|
| `config/api.py` | Instância do `NinjaAPI` e `GET /health` |
| `config/urls.py` | Monta a API em `/api/v1/`; documentação em `/api/v1/docs` |
| `api/controllers/` | Receberão as requisições da nova API (sem implementação) |
| `api/schemas/` | Contratos de entrada e saída (sem implementação) |
| `api/services/` | Orquestração das migrações; iniciará subprocessos (sem implementação) |
| `api/views.py`, `models.py`, `admin.py` | Esqueleto padrão do Django; não implementam a migração |

Não existe endpoint de migração. A API não importa as migrações diretamente.

### Comandos (`backend/app/commands/__main__.py`)

Ponto de entrada único do caminho atual: dentro de `backend/`,
`python -m app.commands <recurso> [opções]`. Escolhe o módulo de `backend/app/migrations`
e repassa as opções. Recursos: `entity`, `generica`, `projetos`,
`rule --subtipo RuleMailCollector|RuleTicket`, `ticket` e `inspecao <recurso>`.

### Migrações (`backend/app/migrations/`)

Um módulo por recurso, cada um com `migrate`, `build_parser` e `main` (e `inspect_side`,
exceto em `migrate_tickets.py`):

| Módulo | Recurso |
|---|---|
| `migrate_entities.py` | `Entity`, com hierarquia (raiz mapeada pelo id 0) |
| `migrate_service_levels.py` | `SLA`, `Project`, `ProjectTask` (varredura por id) e `ProjectTaskLink` |
| `migrate_mail_receiver_rules.py` | `Rule` `RuleMailCollector` + critérios + ações |
| `migrate_ticket_business_rules.py` | `Rule` `RuleTicket` + critérios + ações |
| `migrate_tickets.py` | `Ticket` + atores, em lotes, com de-para em `dados/` |

Cada `migrate` abre as sessões de origem e destino, lê com o loader, compara com as regras
puras, grava com o write (só com `--execute`), imprime as operações e o resumo, e encerra
as sessões num `finally`. O `migrate_tickets.py` também chama o `send_request` do client
direto em dois pontos: na listagem de tickets ordenada por id e na leitura do perfil ativo
(`getActiveProfile`).

### Regras puras (`backend/app/shared/`, `backend/app/serializer/`)

| Módulo | Conteúdo |
|---|---|
| `shared/migrates_use.py` | Constantes por migração (`ENTITY_*`, `SLA_*`, `MAIL_RULE_SUBTYPE`, `TICKET_RULE_SUBTYPE`...), `labels`, `compute_changes_entities`, `detect_target_root_id`, `sort_entities`, `build_key`, `compute_change_service_level`, filtros de subtipo |
| `shared/normalize.py` | `as_int` |
| `shared/parse.py` | `parse_csv`, `parse_json`, `parse_total` |
| `shared/validation.py` | `is_calar` (valor escalar) |
| `serializer/*_sanatize_payload.py` | Payload de cada recurso (campos, exclusões, de-para) |

### Infraestrutura (`backend/app/glpi/`, `backend/config/`)

| Módulo | Conteúdo |
|---|---|
| `glpi/client.py` | `send_request` (URL, App-Token, Session-Token, timeout), `init_session`, `kill_session` |
| `glpi/loader.py` | `list_items` (paginação), `get_item`, `list_subitems` |
| `glpi/write.py` | `add_item`, `add_subitem`, `update_item`, sempre no destino |
| `config/settings.py` | Configuração central; lê `backend/.env` (`SOURCE_*`, `TARGET_*`, mapas de campos) |

## Configuração

`backend/config/settings.py` é a configuração central do backend e lê `backend/.env`,
o arquivo único de configuração. Os comandos devem ser executados dentro de `backend/`.
A `SECRET_KEY` do Django vem de `DJANGO_SECRET_KEY`; o `backend/.env.example` traz a
variável vazia e não há chave no código.

## Integração dos comandos (planejado)

O service da API iniciará subprocessos (`python -m app.commands ...`) porque o ponto de
entrada existente usa `os.execv`, que substitui o processo atual. A API não importará as
migrações diretamente.

## Credenciais pela API (planejado)

O fornecimento de credenciais será por execução, por exemplo no ambiente do subprocesso,
sem alterar o ambiente global do servidor e sem gravar credenciais em logs.

## Banco de dados

Funcionar sem banco é o objetivo. O `backend/config/settings.py` atual ainda contém
SQLite (`db.sqlite3`) e os componentes padrão do Django (auth, sessions, admin etc.);
isso é herança do esqueleto do Django e não deve ser tratado como dependência da
migração.

## Tratamento de erros

| Situação | Exceção (client) | Quem trata |
|---|---|---|
| HTTP 403 | `PermissionError` | A varredura de tarefas conta como "sem direito" e continua; o `inspect` mostra o erro |
| HTTP 404 | `LookupError` | A varredura conta como inexistente e continua |
| Outros erros HTTP e de conexão | `RuntimeError` | A migração registra `ERROR` no item (regras) ou interrompe |
| URL ou token ausente | `ValueError` / `RuntimeError` | Interrompe antes de qualquer chamada |

## Estado local (`dados/`)

De-para de tickets, cache da varredura de tarefas e saídas das execuções. Fica só na
máquina de quem executa e está fora do Git.

Executando em `backend/`, `dados/` significa `backend/dados/`; a pasta existente na raiz
do repositório é `../dados/`. Os padrões do código são relativos ao diretório de execução.

## Testes

Os testes ficam em `backend/tests/` e espelham as camadas. Dentro de `backend/`, rode:

```bash
python -m pytest tests
```
