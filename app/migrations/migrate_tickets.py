import argparse
import json
import os
from typing import Any

from app.config import settings

from app.glpi.client import (
    init_session, 
    kill_session,
    send_request
)

from app.glpi.loader import (
    get_item,
    list_subitems,
)

from app.glpi.write import (
    add_item,
    update_item
)

from app.shared.migrates_use import (
    ACTOR_TYPES,
    MAP_ALIASES,
    CREATE_FLAGS,
    EXCLUDED_FIELDS,
    TICKET_READALL,
    UPDATE_FLAGS,
    DEFAULT_LIMIT
)

from app.shared.parse import (
    parse_total,
    parse_json
)

from app.shared.validation import (
    is_calar
)

def map_field(
    field: str,
    value: Any,
    field_maps: dict[str, dict[str, Any]],
    aliases: dict[str, str],
) -> tuple[Any, str | None]:
    """Retorna o valor traduzido e, se faltar um de-para, o nome do campo."""
    
    key = aliases.get(field, field)

    if not key.endswith("_id") or value in (None, 0, "0", ""):
        return value, None

    mapping = field_maps.get(key, {})
    source_id = str(value)

    if source_id in mapping:
        return mapping[source_id], None

    return value, key

def load_depara(
    path: str
) -> dict[int, int]:
    """Carrega o mapa de IDs de origem para destino. Arquivo ausente retorna mapa vazio."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
            
    except FileNotFoundError:
        return {}

    return {
        int(source_id) : int(target_id) for source_id, target_id in data.items()
    }
    
def save_depara(
    path: str, 
    depara: dict[int, int]
) -> None:
    """Salva o de-para de tickets, ordenado pelo ID de origem."""

    tmp_path = f"{path}.tmp"

    data = {
        str(source_id) : target_id for source_id, target_id in sorted(depara.items())
    }

    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(
            data, 
            handle, 
            ensure_ascii=False, 
            indent=2
        )

    os.replace(tmp_path, path)
    
def fetch_tickets(
    source_token: str,
    args: argparse.Namespace,
) -> tuple[list[dict[str, Any]], int | None]:
    """Busca um lote de chamados da origem e devolve o total visível, quando informado."""
    
    tickets: list[dict[str, Any]] = []
    total = None
    offset = args.start

    while len(tickets) < args.limit:
        
        size = min(args.range_size, args.limit - len(tickets))

        data, headers = send_request(
            "source",
            "GET",
            "Ticket/",
            session_token=source_token,
            query={
                "range": f"{offset}-{offset + size - 1}",
                "sort": "id",
                "order": args.order,
                "expand_dropdowns": "false",
                "get_hateoas": "false",
            },
        )

        if not isinstance(data, list):
            raise RuntimeError("Resposta inesperada ao listar chamados na origem.")

        page_total = parse_total(headers.get("Content-Range", ""))
        if page_total is not None:
            total = page_total

        if not data:
            break

        tickets.extend(data[:size])
        offset += len(data)

        if total is not None and offset >= total:
            break
        
        if total is None and len(data) < size:
            break

    return tickets, total
    
def fetch_actors(
    source_token: str,
    ticket_id: int,
    field_maps: dict[str, dict[str, Any]],
    missing: dict[str, set[Any]],
) -> dict[str, list[dict[str, Any]]]:
    """Busca os atores do chamado e registra os IDs sem de-para em missing."""
    
    actors: dict[str, list[dict[str, Any]]] = {kind: [] for kind in ACTOR_TYPES.values()}
    actor_sources = (
        ("Ticket_User", "User", "users_id"),
        ("Group_Ticket", "Group", "groups_id"),
    )

    for subitemtype, itemtype, field in actor_sources:
        
        rows = list_subitems(
            "source", 
            source_token, 
            "Ticket", 
            ticket_id, 
            subitemtype
        )

        for row in rows:
            
            kind = ACTOR_TYPES.get(int(row.get("type") or 0))
            
            if kind is None:
                continue

            source_id = int(row.get(field) or 0)
            
            target_id, missing_field = map_field(
                field, 
                source_id, 
                field_maps, 
                MAP_ALIASES
            )

            if missing_field is not None:
                missing.setdefault(missing_field, set()).add(source_id)

            actor = {
                "itemtype": itemtype, 
                "items_id": target_id
            }

            if itemtype == "User":
                actor["use_notification"] = int(row.get("use_notification") or 0)
                actor["alternative_email"] = row.get("alternative_email") or ""

            actors[kind].append(actor)

    return actors

def migrate(args: argparse.Namespace) -> int:
    
    field_maps = parse_json(settings.GLPI_FIELD_MAPS.strip())
    depara = load_depara(args.depara_file)
    missing: dict[str, set[Any]] = {}
    created = updated = skipped = 0

    source_token = init_session("source")
    target_token = None

    try:
        
        target_token = init_session("target")

        profile_data, _ = send_request(
            "source", 
            "GET", 
            "getActiveProfile", 
            session_token=source_token
        )
        
        profile = profile_data["active_profile"]
        
        if not (int(profile.get("ticket") or 0) & TICKET_READALL):
            print(
                f"AVISO  perfil {profile.get('name')} sem 'Ver todos' em Chamados: "
                "a origem so lista parte dos tickets"
            )

        tickets, total = fetch_tickets(
            source_token, 
            args
        )
        
        print(f"Origem: {total if total is not None else '?'} ticket(s) visiveis")
        print(
            f"Lote: {len(tickets)} ticket(s) a partir da posicao {args.start}, "
            f"ordem por id {args.order}"
        )
        print(f"Ja migrados no de-para: {len(depara)} ({args.depara_file})")
        print("Modo: execucao" if args.execute else "Modo: dry-run")

        for ticket in tickets:
        
            source_id = int(ticket["id"])
            label = f"#{source_id} {ticket.get('name') or '(sem titulo)'}"
            payload: dict[str, Any] = {}

            for field, value in ticket.items():
                
                if field in EXCLUDED_FIELDS or not is_calar(value):
                    continue

                mapped_value, missing_field = map_field(
                    field, 
                    value, 
                    field_maps, 
                    MAP_ALIASES
                )
                
                payload[field] = mapped_value

                if missing_field is not None:
                    missing.setdefault(missing_field, set()).add(value)

            if source_id in depara:
                
                target_id = depara[source_id]

                if not args.update_existing:
                    print(f"SKIP   {label}: ja migrado como #{target_id}")
                    skipped += 1
                    continue

                current = get_item(
                    "target", 
                    target_token, 
                    "Ticket", 
                    target_id
                )
                
                changes = {
                    field: value
                    for field, value in payload.items()
                    if current.get(field) != value
                }

                if not changes:
                    print(f"SKIP   {label}: sem diferencas")
                    skipped += 1
                    continue

                if args.execute:
                    update_item(
                        target_token, 
                        "Ticket", 
                        target_id, 
                        {**changes, **UPDATE_FLAGS}
                    )

                print(f"UPDATE {label}: {', '.join(changes)}")
                updated += 1
                continue

            actors = fetch_actors(
                source_token, 
                source_id, 
                field_maps, 
                missing
            )
            
            actor_summary = " ".join(f"{kind}={len(items)}" for kind, items in actors.items())
            
            detail = f"status={ticket.get('status')} {actor_summary}"

            if args.execute:
                result = add_item(
                    target_token, 
                    "Ticket", 
                    {**payload, "_actors": actors, **CREATE_FLAGS}
                )
                
                target_id = int(result["id"])
                
                depara[source_id] = target_id
                
                save_depara(args.depara_file, depara)
                
                detail = f"novo #{target_id} {detail}"

            print(f"CREATE {label}: {detail}")
            created += 1

        print(f"Resumo -> created={created} updated={updated} skipped={skipped}")

        if missing:
            print("IDs copiados sem de-para em GLPI_FIELD_MAPS:")
            for field, values in sorted(missing.items()):
                print(f"  {field}: {sorted(values, key=str)}")

        return 0

    finally:
        
        kill_session(
            "target", 
            target_token
        )
        
        kill_session(
            "source", 
            source_token
        )

def build_parser() -> argparse.ArgumentParser:
    
    parser = argparse.ArgumentParser(description="Migra tickets entre dois GLPIs via API, em lotes.")
    
    parser.add_argument(
        "--limit", 
        type=int, 
        default=DEFAULT_LIMIT, 
        help="Quantos tickets buscar neste lote."
    )
    
    parser.add_argument(
        "--start", 
        type=int, 
        default=0, 
        help="Posicao inicial na lista da origem (0 = primeiro)."
    )
    
    parser.add_argument(
        "--order", 
        choices=["DESC", "ASC"], 
        default="DESC", 
        help="Ordem por id."
    )
    
    parser.add_argument(
        "--range-size", 
        type=int, 
        default=50,
        help="Tickets por requisicao."
    )
    
    parser.add_argument(
        "--depara-file", 
        default="dados/tickets_depara.json", 
        help="Arquivo id origem -> id destino."
    )
    
    parser.add_argument(
        "--update-existing", 
        action="store_true"
    )
    
    parser.add_argument(
        "--execute", 
        action="store_true"
    )
    
    return parser

def main() -> int:
    
    parser = build_parser()
    args = parser.parse_args()

    if args.limit < 1 or args.start < 0 or args.range_size < 1:
        parser.error("--limit e --range-size precisam ser >= 1, e --start >= 0.")

    exit_code = migrate(args)
    
    return exit_code


if __name__ == "__main__":
    
    exit_code = main()
    raise SystemExit(exit_code)
