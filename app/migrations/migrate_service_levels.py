#!/usr/bin/env python3
import argparse
import json
import os
import time
import uuid
from typing import Any

from GLPI.app.glpi.client import (
    GLPIClient,
    get_config,
)


DEFAULT_ITEMTYPE = "SLA"
DEFAULT_FIELDS = [
    "name",
    "entities_id",
    "is_recursive",
    "comment",
    "number_time",
    "definition_time",
    "end_of_working_day",
    "calendars_id",
    "type",
]

DEFAULT_MATCH_FIELDS = ["name", "entities_id"]
ALL_FIELDS = "all"
EXCLUDED_FIELDS = {
    "id",
    "links",
    "date_mod",
    "completename",
    "level",
    "items_id",
    "itemtype",
}

SELF_REFERENCE_FIELDS = {
    "Project": ["projects_id", "projecttemplates_id"],
}

PENDENTE = -1

def sanitize_payload(
    item: dict[str, Any],
    fields: list[str] | None,
    field_maps: dict[str, dict[str, Any]],
    skip_fields: list[str],
) -> dict[str, Any]:
    payload: dict[str, Any] = {}

    # for field in item.keys() if fields is None else fields:
    #     if field in EXCLUDED_FIELDS or field in skip_fields or field not in item:
    #         continue
    #     value = item[field]
    #     mapping = field_maps.get(field, {})
    #     if mapping and value is not None and str(value) in mapping:
    #         value = mapping[str(value)]
    #     if is_scalar(value):
    #         payload[field] = value

    return payload

def build_key(item: dict[str, Any], match_fields: list[str]) -> tuple[Any, ...]:
    return tuple(item.get(field) for field in match_fields)

def compute_changes(
    source_payload: dict[str, Any],
    target_item: dict[str, Any],
    match_fields: list[str],
) -> dict[str, Any]:
    changes: dict[str, Any] = {}
    for key, value in source_payload.items():
        if key in match_fields:
            continue
        if target_item.get(key) != value:
            changes[key] = value
    return changes


def inspect_side(label: str, itemtype: str, range_size: int, sample_limit: int) -> None:
    with GLPIClient(get_config(label.upper(), label)) as client:
        items = client.list_items(itemtype, range_size=range_size)
        print(f"[{label}] {itemtype}: {len(items)} item(s)")

        fields: set[str] = set()
        for item in items[:sample_limit]:
            fields.update(item.keys())
            name = item.get("name") or item.get("completename") or "(sem nome)"
            print(f"  - id={item.get('id')} name={name}")

        print("  Campos detectados na amostra:")
        print(f"  {', '.join(sorted(fields))}")

def list_all_items(
    client: GLPIClient, itemtype: str, range_size: int, include_deleted: bool,
) -> list[dict[str, Any]]:
    items = client.list_items(itemtype, range_size=range_size)
    if include_deleted:
        items += client.list_items(itemtype, range_size=range_size, is_deleted=True)
    # Itemtype sem lixeira ignora o filtro e devolveria os mesmos ids de novo.
    return list({int(item["id"]): item for item in items}.values())

# def migrate(args: argparse.Namespace) -> int:
#     if args.fields == ALL_FIELDS:
#         fields = None
#     else:
#         fields = parse_csv(args.fields, DEFAULT_FIELDS)
#     match_fields = parse_csv(args.match_fields, DEFAULT_MATCH_FIELDS)
#     field_maps = parse_json_env("GLPI_FIELD_MAPS")
#     self_refs = SELF_REFERENCE_FIELDS.get(args.itemtype, [])

#     with GLPIClient(get_config("SOURCE", "source")) as source, GLPIClient(
#         get_config("TARGET", "target")
#     ) as target:
#         source_items = list_all_items(
#             source, args.itemtype, args.range_size, args.include_deleted
#         )
#         target_items = list_all_items(
#             target, args.itemtype, args.range_size, args.include_deleted
#         )
#         target_index = {build_key(item, match_fields): item for item in target_items}
#         target_by_id = {int(item["id"]): item for item in target_items}
#         id_map: dict[int, int] = {}
#         created_ids: set[int] = set()

#         created = 0
#         updated = 0
#         skipped = 0
#         linked = 0

#         print(f"Itemtype: {args.itemtype}")
#         print(f"Origem: {len(source_items)} item(s)")
#         print(f"Destino: {len(target_items)} item(s)")
#         print(f"Campos migrados: {'todos' if fields is None else ', '.join(fields)}")
#         print(f"Chave de comparacao: {', '.join(match_fields)}")
#         print("Modo: execucao" if args.execute else "Modo: dry-run")

#         for item in source_items:
#             name = item.get("name") or item.get("completename") or f"id={item.get('id')}"
#             key = build_key(item, match_fields)
#             payload = sanitize_payload(item, fields, field_maps, self_refs)
#             target_item = target_index.get(key)

#             if not payload:
#                 print(f"SKIP   {name}: sem payload valido")
#                 skipped += 1
#                 continue

#             if target_item:
#                 id_map[int(item["id"])] = int(target_item["id"])
#                 if not args.update_existing:
#                     print(f"SKIP   {name}: ja existe")
#                     skipped += 1
#                     continue

#                 changes = compute_changes(payload, target_item, match_fields)
#                 if not changes:
#                     print(f"SKIP   {name}: sem diferencas")
#                     skipped += 1
#                     continue

#                 if args.execute:
#                     target.update_item(args.itemtype, int(target_item["id"]), changes)
#                 print(f"UPDATE {name}: {json.dumps(changes, ensure_ascii=False)}")
#                 updated += 1
#                 continue

#             if args.execute:
#                 result = target.add_item(args.itemtype, payload)
#                 id_map[int(item["id"])] = int(result["id"])
#                 print(f"CREATE {name}: novo id={result.get('id')}")
#             else:
#                 id_map[int(item["id"])] = PENDENTE
#                 print(f"CREATE {name}: {json.dumps(payload, ensure_ascii=False)}")
#             created_ids.add(int(item["id"]))
#             created += 1

#         # Segunda passada: pai e template, ja com os ids do destino.
#         for item in source_items:
#             target_id = id_map.get(int(item["id"]))
#             if target_id is None:
#                 continue
#             if int(item["id"]) not in created_ids and not args.update_existing:
#                 continue
#             name = item.get("name") or f"id={item.get('id')}"
#             current = target_by_id.get(target_id, {})
#             links: dict[str, Any] = {}
#             for field in self_refs:
#                 if fields is not None and field not in fields:
#                     continue
#                 source_ref = int(item.get(field) or 0)
#                 if source_ref <= 0:
#                     continue
#                 if source_ref not in id_map:
#                     print(f"AVISO  {name}: {field}={source_ref} nao esta na origem migrada")
#                     continue
#                 if current.get(field) != id_map[source_ref]:
#                     links[field] = id_map[source_ref]
#             if not links:
#                 continue
#             if args.execute:
#                 target.update_item(args.itemtype, target_id, links)
#             print(f"LINK   {name}: {json.dumps(links, ensure_ascii=False)}")
#             linked += 1

#         print(
#             f"Resumo -> created={created} updated={updated} "
#             f"skipped={skipped} linked={linked}"
#         )
#         if args.with_tasks and args.itemtype == "Project":
#             migrate_tasks(source, target, args, id_map, field_maps)
#         return 0
    
def sweep_by_id(
    client: GLPIClient,
    itemtype: str,
    args: argparse.Namespace,
    pause: float,
    side: str,
) -> list[dict[str, Any]]:
    # A listagem de ProjectTask (colecao e /Project/{id}/ProjectTask) so traz as
    # tarefas em que o usuario da sessao esta na equipe (Search::addDefaultWhere).
    # Por id o GLPI devolve todas, nos dois lados.
    items: list[dict[str, Any]] = []
    misses = {403: 0, 404: 0}
    last_hit = 0
    item_id = 0
    while item_id < args.task_max_id:
        item_id += 1
        status, data = client.try_get_item(itemtype, item_id)
        if data is not None:
            items.append(data)
            last_hit = item_id
        else:
            misses[status] += 1
            if item_id - last_hit >= args.task_stop_after:
                break
        if pause:
            time.sleep(pause)

    print(
        f"Varredura {itemtype} ({side}): ids 1..{item_id}, encontradas={len(items)}, "
        f"maior id={last_hit}, 404={misses[404]}, 403 (sem direito)={misses[403]}"
    )
    return items
    
def sweep_tasks(source: GLPIClient, args: argparse.Namespace) -> list[dict[str, Any]]:
    # Neste GLPI a colecao /ProjectTask/ e /Project/{id}/ProjectTask vem vazias;
    # so o GET por id funciona. A varredura fica salva para nao repetir.
    if os.path.exists(args.task_cache):
        with open(args.task_cache, "r", encoding="utf-8") as handle:
            tasks = json.load(handle)
        print(f"Tarefas: usando {args.task_cache} ({len(tasks)} tarefa(s)); apague para varrer de novo")
        return tasks
    
    tasks = sweep_by_id(source, "ProjectTask", args, args.task_pause, "origem")
    
    with open(args.task_cache, "w", encoding="utf-8") as handle:
        json.dump(tasks, handle, ensure_ascii=False, indent=2)
    return tasks

def migrate_tasks(
    source: GLPIClient,
    target: GLPIClient,
    args: argparse.Namespace,
    project_map: dict[int, int],
    field_maps: dict[str, dict[str, Any]],
) -> None:
    tasks = sweep_tasks(source, args)
    target_tasks = sweep_by_id(target, "ProjectTask", args, 0, "destino")
    target_by_uuid = {t["uuid"]: t for t in target_tasks if t.get("uuid")}
    task_map: dict[int, int] = {}
    created_ids: set[int] = set()
    created = updated = skipped = linked = 0
    print(f"Tarefas na origem: {len(tasks)} | no destino: {len(target_tasks)}")

    for task in tasks:
        name = task.get("name") or f"id={task.get('id')}"
        project_id = project_map.get(int(task.get("projects_id") or 0))
        if project_id is None:
            print(f"SKIP   tarefa {name}: projeto {task.get('projects_id')} fora desta migracao")
            skipped += 1
            continue
        if not task.get("uuid"):
            # uuid estavel por tarefa de origem: e a chave para nao duplicar ao rodar de novo.
            task["uuid"] = str(
                uuid.uuid5(uuid.NAMESPACE_URL, f"{source.config.base_url}/ProjectTask/{task['id']}")
            )
        payload = sanitize_payload(task, None, field_maps, ["projects_id", "projecttasks_id"])
        payload["projects_id"] = project_id
        existing = target_by_uuid.get(task["uuid"])

        if existing:
            task_map[int(task["id"])] = int(existing["id"])
            if not args.update_existing:
                print(f"SKIP   tarefa {name}: ja existe")
                skipped += 1
                continue
            changes = compute_changes(payload, existing, ["uuid"])
            if not changes:
                print(f"SKIP   tarefa {name}: sem diferencas")
                skipped += 1
                continue
            if args.execute:
                target.update_item("ProjectTask", int(existing["id"]), changes)
            print(f"UPDATE tarefa {name}: {', '.join(changes)}")
            updated += 1
            continue

        if args.execute:
            result = target.add_item("ProjectTask", payload)
            task_map[int(task["id"])] = int(result["id"])
            print(f"CREATE tarefa {name}: novo id={result.get('id')} projeto={project_id}")
        else:
            task_map[int(task["id"])] = PENDENTE
            print(f"CREATE tarefa {name}: projeto={project_id}")
        created_ids.add(int(task["id"]))
        created += 1

    # Segunda passada: tarefa pai, ja com os ids do destino.
    for task in tasks:
        target_id = task_map.get(int(task["id"]))
        if target_id is None:
            continue
        if int(task["id"]) not in created_ids and not args.update_existing:
            continue
        parent = int(task.get("projecttasks_id") or 0)
        if parent <= 0:
            continue
        name = task.get("name") or f"id={task.get('id')}"
        if parent not in task_map:
            print(f"AVISO  tarefa {name}: tarefa pai {parent} nao esta nesta migracao")
            continue
        if target_by_uuid.get(task["uuid"], {}).get("projecttasks_id") == task_map[parent]:
            continue
        if args.execute:
            target.update_item("ProjectTask", target_id, {"projecttasks_id": task_map[parent]})
        print(f"LINK   tarefa {name}: projecttasks_id={task_map[parent]}")
        linked += 1

    print(
        f"Resumo tarefas -> created={created} updated={updated} "
        f"skipped={skipped} linked={linked}"
    )
    print(
        f"Resumo tarefas -> created={created} updated={updated} "
        f"skipped={skipped} linked={linked}"
    )

    if args.with_links:
        migrate_task_links(source, target, args, tasks, task_map)
    
LINK_TYPES = {0, 1, 2, 3}
SMALLINT = 32767

def migrate_task_links(
    source: GLPIClient,
    target: GLPIClient,
    args: argparse.Namespace,
    tasks: list[dict[str, Any]],
    task_map: dict[int, int],
) -> None:
    # A colecao /ProjectTaskLink/ pode ser listada normalmente (ao contrario de /ProjectTask/).
    links = source.list_items("ProjectTaskLink", range_size=args.range_size)
    target_links = target.list_items("ProjectTaskLink", range_size=args.range_size)
    existing = {
        (int(link["projecttasks_id_source"]), int(link["projecttasks_id_target"]), int(link.get("type") or 0))
        for link in target_links
    }
    # O Gantt liga a seta pelo uuid: o vinculo leva o uuid da propria tarefa.
    uuid_by_id = {int(task["id"]): task["uuid"] for task in tasks}
    created = skipped = 0
    uuid_divergente = 0
    print(f"Vinculos na origem: {len(links)} | no destino: {len(target_links)}")

    for link in links:
        source_task = int(link.get("projecttasks_id_source") or 0)
        target_task = int(link.get("projecttasks_id_target") or 0)
        label = f"vinculo {link.get('id')} ({source_task} -> {target_task})"
        if source_task not in task_map or target_task not in task_map:
            print(f"SKIP   {label}: tarefa fora desta migracao")
            skipped += 1
            continue

        link_type = int(link.get("type") or 0)
        lag = int(link.get("lag") or 0)
        lead = int(link.get("lead") or 0)
        if link_type not in LINK_TYPES or abs(lag) > SMALLINT or abs(lead) > SMALLINT:
            print(f"SKIP   {label}: type/lag/lead fora do que o GLPI aceita")
            skipped += 1
            continue

        key = (task_map[source_task], task_map[target_task], link_type)
        # No dry-run, tarefa que seria criada ainda nao tem id: nao da para comparar.
        pending = PENDENTE in key[:2]
        if not pending and key in existing:
            print(f"SKIP   {label}: ja existe no destino")
            skipped += 1
            continue

        if (link.get("source_uuid") != uuid_by_id[source_task]
                or link.get("target_uuid") != uuid_by_id[target_task]):
            uuid_divergente += 1

        payload = {
            "projecttasks_id_source": task_map[source_task],
            "source_uuid": uuid_by_id[source_task],
            "projecttasks_id_target": task_map[target_task],
            "target_uuid": uuid_by_id[target_task],
            "type": link_type,
            "lag": lag,
            "lead": lead,
        }
        if args.execute:
            result = target.add_item("ProjectTaskLink", payload)
            print(f"CREATE {label}: novo id={result.get('id')} -> {key[0]} -> {key[1]} type={link_type}")
        else:
            print(f"CREATE {label}: -> {key[0]} -> {key[1]} type={link_type}")
        if not pending:
            existing.add(key)
        created += 1

    print(f"Resumo vinculos -> created={created} skipped={skipped}")
    if uuid_divergente:
        print(
            f"AVISO  {uuid_divergente} vinculo(s) da origem com uuid diferente do da tarefa; "
            "foi usado o uuid da tarefa"
        )

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Migra Service Levels entre dois GLPIs via API."
    )
    parser.add_argument(
        "--env-file",
        default=".env",
        help="Arquivo com credenciais de API. Padrao: .env",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    inspect_parser = subparsers.add_parser("inspect", help="Inspeciona os registros nas APIs.")
    inspect_parser.add_argument("--itemtype", default=DEFAULT_ITEMTYPE)
    inspect_parser.add_argument("--range-size", type=int, default=100)
    inspect_parser.add_argument("--sample-limit", type=int, default=5)
    inspect_parser.add_argument(
        "--side",
        choices=["source", "target", "both"],
        default="both",
    )

    migrate_parser = subparsers.add_parser("migrate", help="Migra registros entre APIs.")
    migrate_parser.add_argument("--itemtype", default=DEFAULT_ITEMTYPE)
    migrate_parser.add_argument("--range-size", type=int, default=100)
    migrate_parser.add_argument(
        "--fields",
        help="CSV de campos para migrar, ou 'all' para todos os campos do item.",
    )
    migrate_parser.add_argument("--match-fields", help="CSV de campos para comparar duplicidade.")
    migrate_parser.add_argument("--update-existing", action="store_true")
    migrate_parser.add_argument("--execute", action="store_true")

    migrate_parser.add_argument(
        "--include-deleted",
        action="store_true",
        help="Tambem le e migra os itens da lixeira (is_deleted=1).",
    )
    
    migrate_parser.add_argument(
        "--with-tasks",
        action="store_true",
        help="Com --itemtype Project, tambem migra as tarefas (ProjectTask).",
    )
    migrate_parser.add_argument("--task-max-id", type=int, default=3000)
    migrate_parser.add_argument(
        "--task-stop-after",
        type=int,
        default=200,
        help="Para a varredura apos N ids seguidos sem tarefa.",
    )
    migrate_parser.add_argument("--task-pause", type=float, default=0.1)
    migrate_parser.add_argument("--task-cache", default="tarefas_origem.json")
    migrate_parser.add_argument(
        "--with-links",
        action="store_true",
        help="Com --with-tasks, tambem migra as dependencias entre tarefas (ProjectTaskLink).",
    )

    return parser

# def main() -> int:
#     parser = build_parser()
#     args = parser.parse_args()
#     load_env_file(".env")
#     load_env_file(args.env_file)

#     if args.command == "inspect":
#         if args.side in {"source", "both"}:
#             inspect_side("source", args.itemtype, args.range_size, args.sample_limit)
#         if args.side in {"target", "both"}:
#             inspect_side("target", args.itemtype, args.range_size, args.sample_limit)
#         return 0

#     if args.command == "migrate":
#         return migrate(args)

#     parser.print_help()
#     return 1


# if __name__ == "__main__":
#     raise SystemExit(main())
