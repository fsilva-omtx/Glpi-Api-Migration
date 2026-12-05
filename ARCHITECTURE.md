# Arquitetura do `app/` (migração GLPI por API)

> **Estado:** Reorganização das camadas concluída.

## Visão geral

```
┌──────────────────────────────┐
│ COMANDOS        app/commands │  linha de comando: escolhe a migração e repassa as opções
└──────────────┬───────────────┘
               ▼
┌──────────────────────────────┐
│ MIGRAÇÕES     app/migrations │  um caso de uso por recurso: lê, compara, grava, resume
└──────────────┬───────────────┘
               ▼
┌──────────────────────────────┐
│ REGRAS PURAS  app/shared     │  funções puras e constantes (sem rede, arquivo ou ambiente)
│               app/serializer │  montagem do payload de cada recurso
└──────────────┬───────────────┘
               ▼
┌──────────────────────────────┐
│ INFRAESTRUTURA app/glpi      │  client (HTTP e sessão), loader (leitura), write (gravação)
│                app/config    │  settings: lê o app/.env
└──────────────────────────────┘

Fora do código: container/ (stack opcional de um GLPI destino) e dados/ (estado local, fora do Git).
```

### Regras de dependência

- Cada camada só importa as de baixo.
- `app/shared` e `app/serializer` não importam rede, arquivos nem `settings`.
- `app/glpi/client.py` é o único módulo que faz HTTP.
- `app/glpi/write.py` grava **somente no destino** (`SIDE = "target"`): a origem é só lida.
- As credenciais vêm do `settings` (`app/.env`); nenhum outro módulo lê o ambiente.

## Camadas

### Comandos (`app/commands/__main__.py`)

Ponto de entrada único: `python3 -m app.commands <recurso> [opções]`. Escolhe o módulo de
`app/migrations` e repassa as opções. Recursos: `entity`, `generica`, `projetos`,
`rule --subtipo RuleMailCollector|RuleTicket`, `ticket` e `inspecao <recurso>`.

### Migrações (`app/migrations/`)

Um módulo por recurso, cada um com `migrate`, `build_parser` e `main` (e `inspect_side`, exceto em `migrate_tickets.py`):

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

### Regras puras (`app/shared/`, `app/serializer/`)

| Módulo | Conteúdo |
|---|---|
| `shared/migrates_use.py` | Constantes por migração (`ENTITY_*`, `SLA_*`, `MAIL_RULE_SUBTYPE`, `TICKET_RULE_SUBTYPE`...), `labels`, `compute_changes_entities`, `detect_target_root_id`, `sort_entities`, `build_key`, `compute_change_service_level`, filtros de subtipo |
| `shared/normalize.py` | `as_int` |
| `shared/parse.py` | `parse_csv`, `parse_json`, `parse_total` |
| `shared/validation.py` | `is_calar` (valor escalar) |
| `serializer/*_sanatize_payload.py` | Payload de cada recurso (campos, exclusões, de-para) |

### Infraestrutura (`app/glpi/`, `app/config/`)

| Módulo | Conteúdo |
|---|---|
| `glpi/client.py` | `send_request` (URL, App-Token, Session-Token, timeout), `init_session`, `kill_session` |
| `glpi/loader.py` | `list_items` (paginação), `get_item`, `list_subitems` |
| `glpi/write.py` | `add_item`, `add_subitem`, `update_item`, sempre no destino |
| `config/settings.py` | Lê o `app/.env` (`SOURCE_*`, `TARGET_*`, mapas de campos) |

## Tratamento de erros

| Situação | Exceção (client) | Quem trata |
|---|---|---|
| HTTP 403 | `PermissionError` | A varredura de tarefas conta como "sem direito" e continua; o `inspect` mostra o erro |
| HTTP 404 | `LookupError` | A varredura conta como inexistente e continua |
| Outros erros HTTP e de conexão | `RuntimeError` | A migração registra `ERROR` no item (regras) ou interrompe |
| URL ou token ausente | `ValueError` / `RuntimeError` | Interrompe antes de qualquer chamada |

## Estado local (`dados/`)

De-para de tickets, cache da varredura de tarefas e saídas das execuções. Fica só na
máquina de quem executa e está no `.gitignore`.
