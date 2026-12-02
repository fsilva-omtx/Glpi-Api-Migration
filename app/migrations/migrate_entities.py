#!/usr/bin/env python3
import argparse
import json
import os
from typing import Any

from app.glpi.glpi_api import (
    GLPIClient,
    get_config,
    is_scalar,
    load_env_file,
    parse_csv,
)


DEFAULT_ITEMTYPE = "Entity"
DEFAULT_FIELDS = [
    "name",
    "comment",
    "is_recursive",
]
EXCLUDED_FIELDS = {
    "id",
    "links",
    "date_mod",
    "date_creation",
    "completename",
    "level",
    "sons_cache",
    "ancestors_cache",
}


def as_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def entity_label(item: dict[str, Any]) -> str:
    return item.get("completename") or item.get("name") or f"id={item.get('id')}"


def sanitize_payload(item: dict[str, Any], fields: list[str], parent_id: int | None) -> dict[str, Any]:
    payload: dict[str, Any] = {}

    for field in fields:
        if field in EXCLUDED_FIELDS or field not in item:
            continue
        value = item[field]
        if is_scalar(value):
            payload[field] = value

    if parent_id is not None:
        payload["entities_id"] = parent_id

    return payload


def compute_changes(source_payload: dict[str, Any], target_item: dict[str, Any]) -> dict[str, Any]:
    changes: dict[str, Any] = {}
    for key, value in source_payload.items():
        if key == "entities_id":
            continue
        if target_item.get(key) != value:
            changes[key] = value
    return changes


def get_env_int(name: str) -> int | None:
    raw = os.getenv(name, "").strip()
    return as_int(raw) if raw else None


def detect_target_root_id(target_items: list[dict[str, Any]]) -> int | None:
    explicit_root = get_env_int("TARGET_ENTITY_ROOT_ID")
    if explicit_root is not None:
        return explicit_root

    roots = [
        item
        for item in target_items
        if as_int(item.get("level")) == 0 or as_int(item.get("entities_id")) in {None, 0}
    ]
    if len(roots) == 1:
        return as_int(roots[0].get("id"))
    return None


def inspect_side(label: str, itemtype: str, range_size: int, sample_limit: int) -> None:
    with GLPIClient(get_config(label.upper(), label)) as client:
        items = client.list_items(itemtype, range_size=range_size)
        print(f"[{label}] {itemtype}: {len(items)} item(s)")

        for item in items[:sample_limit]:
            print(
                "  - "
                f"id={item.get('id')} "
                f"parent={item.get('entities_id')} "
                f"level={item.get('level')} "
                f"name={entity_label(item)}"
            )


def sort_entities(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(
        items,
        key=lambda item: (
            as_int(item.get("level")) if as_int(item.get("level")) is not None else 999999,
            entity_label(item).lower(),
        ),
    )


def migrate(args: argparse.Namespace) -> int:
    fields = parse_csv(args.fields, DEFAULT_FIELDS)

    with GLPIClient(get_config("SOURCE", "source")) as source, GLPIClient(
        get_config("TARGET", "target")
    ) as target:
        source_items = sort_entities(source.list_items(args.itemtype, range_size=args.range_size))
        target_items = target.list_items(args.itemtype, range_size=args.range_size)

        target_root_id = detect_target_root_id(target_items)
        if target_root_id is None:
            raise SystemExit(
                "Nao foi possivel determinar TARGET_ENTITY_ROOT_ID automaticamente. "
                "Defina TARGET_ENTITY_ROOT_ID no arquivo .env."
            )

        target_by_parent_and_name = {
            (as_int(item.get("entities_id")), str(item.get("name")).strip().lower()): item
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
            level = as_int(item.get("level"))
            name = str(item.get("name") or "").strip()
            label = entity_label(item)

            if source_id is None or not name:
                print(f"SKIP   {label}: id ou name invalido")
                skipped += 1
                continue

            if level == 0 and args.skip_root:
                source_to_target_ids[source_id] = target_root_id
                print(f"SKIP   {label}: raiz mapeada para target id={target_root_id}")
                skipped += 1
                continue

            if source_parent_id in source_to_target_ids:
                target_parent_id = source_to_target_ids[source_parent_id]
            elif source_parent_id in {None, 0}:
                target_parent_id = target_root_id
            else:
                print(f"SKIP   {label}: pai source id={source_parent_id} ainda nao mapeado")
                skipped += 1
                continue

            match_key = (target_parent_id, name.lower())
            target_item = target_by_parent_and_name.get(match_key)
            payload = sanitize_payload(item, fields, target_parent_id)

            if target_item:
                source_to_target_ids[source_id] = int(target_item["id"])

                if not args.update_existing:
                    print(f"SKIP   {label}: ja existe no destino")
                    skipped += 1
                    continue

                changes = compute_changes(payload, target_item)
                if not changes:
                    print(f"SKIP   {label}: sem diferencas")
                    skipped += 1
                    continue

                if args.execute:
                    target.update_item(args.itemtype, int(target_item["id"]), changes)
                print(f"UPDATE {label}: {json.dumps(changes, ensure_ascii=False)}")
                updated += 1
                continue

            if args.execute:
                result = target.add_item(args.itemtype, payload)
                new_id = as_int(result.get("id"))
                if new_id is not None:
                    source_to_target_ids[source_id] = new_id
                    target_by_parent_and_name[match_key] = {"id": new_id, **payload}
                print(f"CREATE {label}: novo id={result.get('id')}")
            else:
                print(f"CREATE {label}: {json.dumps(payload, ensure_ascii=False)}")
                source_to_target_ids[source_id] = -source_id
                target_by_parent_and_name[match_key] = {"id": -source_id, **payload}

            created += 1

        print(f"Resumo -> created={created} updated={updated} skipped={skipped}")
        return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Migra entidades entre dois GLPIs via API, preservando a hierarquia."
    )
    parser.add_argument(
        "--env-file",
        default=".env",
        help="Arquivo com credenciais de API. Padrao: .env",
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
        action="store_true",
        default=True,
        help="Nao tenta recriar a entidade raiz da origem. Padrao: ativo.",
    )
    migrate_parser.add_argument("--execute", action="store_true")

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    load_env_file(".env")
    load_env_file(args.env_file)

    if args.command == "inspect":
        if args.side in {"source", "both"}:
            inspect_side("source", args.itemtype, args.range_size, args.sample_limit)
        if args.side in {"target", "both"}:
            inspect_side("target", args.itemtype, args.range_size, args.sample_limit)
        return 0

    if args.command == "migrate":
        return migrate(args)

    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
