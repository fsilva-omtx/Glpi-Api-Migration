import argparse
import json

from app.config import settings
from app.glpi.loader import list_items
from app.glpi.client import (
    init_session, 
    kill_session
)
from app.glpi.write import (
    add_item, 
    update_item
)
from app.serializer.entity_sanitize_payload import sanatize_payload
from app.shared.migrates_use import (
    ROOT_ENTITY_ID,
    ENTITY_DEFAULT_ITEMTYPE as DEFAULT_ITEMTYPE,
    ENTITY_DEFAULT_FIELDS as DEFAULT_FIELDS,
    compute_changes_entities,
    detect_target_root_id,
    labels,
    sort_entities,
)
from app.shared.normalize import as_int
from app.shared.parse import parse_csv

def inspect_side(
    side: str, 
    itemtype: str, 
    range_size: int, 
    sample_limit: int
) -> None:
    """Lista as entidades de um lado e mostra uma amostra."""
    
    session_token = init_session(side)
    
    try:
        items = list_items(
            side, 
            session_token, 
            itemtype, 
            range_size=range_size
        )
        
    finally:
        kill_session(
            side, 
            session_token
        )

    print(f"[{side}] {itemtype}: {len(items)} item(s)")
    for item in items[:sample_limit]:
        print(
            "  - "
            f"id={item.get('id')} "
            f"parent={item.get('entities_id')} "
            f"level={item.get('level')} "
            f"name={labels(item)}"
        )


def migrate(args: argparse.Namespace) -> int:
    """Migra as entidades da origem para o destino, preservando a hierarquia."""
    
    fields = parse_csv(
        args.fields, 
        DEFAULT_FIELDS
    )

    source_token = init_session("source")
    target_token = None
    
    try:
        
        target_token = init_session("target")

        source_items = sort_entities(
            list_items(
                "source", 
                source_token, 
                args.itemtype, 
                range_size=args.range_size
            )
        )
        
        target_items = list_items(
            "target", 
            target_token, 
            args.itemtype, 
            range_size=args.range_size
        )

        target_root_id = detect_target_root_id(target_items, as_int(settings.TARGET_ENTITY_ROOT_ID))
        if target_root_id is None:
            raise RuntimeError(
                "Nao foi possivel determinar a raiz do destino. "
                "Defina TARGET_ENTITY_ROOT_ID no arquivo .env."
            )

        target_by_parent_and_name = {
            (as_int(item.get("entities_id")), str(item.get("name") or "").strip().lower()): item
            for item in target_items
        }
        
        source_to_target_ids: dict[int, int] = {}

        created = 0
        updated = 0
        skipped = 0

        print(f"Itemtype: {args.itemtype}")
        print(f"Origem: {len(source_items)} item(s)")
        print(f"Destino: {len(target_items)} item(s)")
        print(f"Campos migrados: {', '.join(fields)}")
        print(f"TARGET_ENTITY_ROOT_ID: {target_root_id}")
        print("Modo: execucao" if args.execute else "Modo: dry-run")

        for item in source_items:
            
            source_id = as_int(item.get("id"))
            source_parent_id = as_int(item.get("entities_id"))
            name = str(item.get("name") or "").strip()
            label = labels(item)

            if source_id is None or not name:
                print(f"SKIP   {label}: id ou name invalido")
                skipped += 1
                continue

            if args.skip_root and source_id == ROOT_ENTITY_ID:
                source_to_target_ids[source_id] = target_root_id
                print(f"SKIP   {label}: raiz mapeada para target id={target_root_id}")
                skipped += 1
                continue

            if source_parent_id in source_to_target_ids:
                target_parent_id = source_to_target_ids[source_parent_id]
                
            elif source_parent_id in {None, ROOT_ENTITY_ID}:
                target_parent_id = target_root_id
                
            else:
                print(f"SKIP   {label}: pai source id={source_parent_id} ainda nao mapeado")
                skipped += 1
                continue

            match_key = (target_parent_id, name.lower())
            target_item = target_by_parent_and_name.get(match_key)
            payload = sanatize_payload(item, fields, target_parent_id)

            if target_item:
                
                target_id = int(target_item["id"])
                source_to_target_ids[source_id] = target_id

                if not args.update_existing:
                    print(f"SKIP   {label}: ja existe no destino")
                    skipped += 1
                    continue

                changes = compute_changes_entities(
                    payload, 
                    target_item
                )
                
                if not changes:
                    print(f"SKIP   {label}: sem diferencas")
                    skipped += 1
                    continue

                if args.execute:
                    update_item(
                        target_token, 
                        args.itemtype, 
                        target_id, 
                        changes
                    )

                print(f"UPDATE {label}: {json.dumps(changes, ensure_ascii=False)}")
                
                updated += 1
                
                continue

            if args.execute:
                result = add_item(target_token, args.itemtype, payload)
                new_id = as_int(result.get("id"))
                print(f"CREATE {label}: novo id={result.get('id')}")
                
            else:
                # Id provisório do dry-run: negativo e único (o id 0 da raiz vira -1).
                new_id = -(source_id + 1)
                print(f"CREATE {label}: {json.dumps(payload, ensure_ascii=False)}")

            if new_id is not None:
                source_to_target_ids[source_id] = new_id
                target_by_parent_and_name[match_key] = {"id": new_id, **payload}
            created += 1

        print(f"Resumo -> created={created} updated={updated} skipped={skipped}")
        
    finally:
        kill_session("target", target_token)
        kill_session("source", source_token)

    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Migra entidades entre dois GLPIs via API, preservando a hierarquia."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    inspect_parser = subparsers.add_parser("inspect", help="Inspeciona as entidades nas APIs.")
    inspect_parser.add_argument("--itemtype", default=DEFAULT_ITEMTYPE)
    inspect_parser.add_argument("--range-size", type=int, default=100)
    inspect_parser.add_argument("--sample-limit", type=int, default=10)
    inspect_parser.add_argument(
        "--side",
        choices=["source", "target", "both"],
        default="both",
    )

    migrate_parser = subparsers.add_parser("migrate", help="Migra entidades entre APIs.")
    migrate_parser.add_argument("--itemtype", default=DEFAULT_ITEMTYPE)
    migrate_parser.add_argument("--range-size", type=int, default=100)
    migrate_parser.add_argument("--fields", help="CSV de campos para migrar.")
    migrate_parser.add_argument("--update-existing", action="store_true")
    migrate_parser.add_argument(
        "--skip-root",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Mapeia a raiz da origem para a raiz do destino em vez de recria-la. "
        "Use --no-skip-root para recriar a raiz como entidade filha.",
    )
    migrate_parser.add_argument("--execute", action="store_true")

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()


    if args.command == "inspect":
        
        if args.side in {"source", "both"}:
            inspect_side(
                "source", 
                args.itemtype, 
                args.range_size, 
                args.sample_limit
            )
            
        if args.side in {"target", "both"}:
            inspect_side(
                "target", 
                args.itemtype, 
                args.range_size, 
                args.sample_limit
            )
            
        return 0

    if args.command == "migrate":
        exit_code = migrate(args)
        return exit_code

    parser.print_help()
    return 1


if __name__ == "__main__":
    exit_code = main()
    raise SystemExit(exit_code)
