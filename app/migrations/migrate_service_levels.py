#!/usr/bin/env python3
import argparse
import json
import os
import time
import uuid

from urllib.error import HTTPError

from typing import Any

from app.config import settings

from app.shared.migrates_use import (
    build_key,
    compute_change_service_level,
    ALL_FIELDS,
    DEFAULT_FIELDS,
    DEFAULT_MATCH_FIELDS,
    DEFAULT_ITEMTYPE,
    SELF_REFERENCE_FIELDS,
    PENDENTE,
    LINK_TYPES,
    SMALLINT
)

from app.shared.perse import (
    parse_json,
    parse_csv,
)

from app.serializer.service_level_sanatize_payload import (
    sanatize_payload
)

from app.glpi.client import (
    init_session,
    kill_session,
)

from app.glpi.write import (
    add_item,
    add_subitem,
    update_item
)

from app.glpi.loader import (
    get_item,
    list_items,
)

def inspect_side(
    side: str, 
    itemtype: str, 
    range_size: int, 
    sample_limit: int
) -> None:
    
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
            session_token,
        )
    
    print(f"[{side}] {itemtype}: {len(items)} item(s)")
    
    fields: set[str] = set()   
    
    for item in items[:sample_limit]:
        
        fields.update(item.keys())
        name = item.get("name") or item.get("completename") or "(sem nome)"
        
        print(f"  - id={item.get("id")} name={name}")
        
    print("  Campos detectados na amostra:")
    print(f"  {', '.join(sorted(fields))}")
        
def list_all_items(
    side: str,
    session_token: str, 
    itemtype: str, 
    range_size: int, 
    include_deleted: bool,
) -> list[dict[str, Any]]:
    
    items = list_items(
        side,
        session_token,
        itemtype, range_size=range_size
    )
    
    if include_deleted:
        items.extend(
            list_items(
                side,
                session_token,
                itemtype,
                range_size=range_size,
                is_deleted=True
            )
        )    
    
    items_by_id = {
        int(item["id"]) : item for item in items
    }    
    
    return list(items_by_id.values())

def migrate(
    args: argparse.Namespace
) -> int:
    
    item_type = args.itemtype
    fields = None if args.fields == ALL_FIELDS else parse_csv(args.fields, DEFAULT_FIELDS)
    match_fields = parse_csv(args.match_fields, DEFAULT_MATCH_FIELDS)
    field_maps = parse_json(settings.GLPI_FIELD_MAPS.strip())
    self_refs = SELF_REFERENCE_FIELDS.get(item_type, [])
    
    source_token = init_session("source")
    target_token = None
    
    
    try:
        
        target_token = init_session("target")
    
        source_items = list_all_items(
            "source", 
            source_token, 
            item_type, 
            args.range_size,
            args.include_deleted
        )
        
        target_items = list_all_items(
            "target", 
            target_token,
            item_type, args.range_size, args.include_deleted
        )
        
        target_index = {
            build_key(item, match_fields) : item for item in target_items
        }
        
        target_by_id = {
            int(item["id"]) : item for item in target_items
        }
        
        id_map: dict[int, int] = {}
        created_ids: set[int] = set()

        created = updated = skipped = linked = 0

        print(f"Itemtype: {item_type}")
        print(f"Origem: {len(source_items)} item(s)")
        print(f"Destino: {len(target_items)} item(s)")
        print(f"Campos migrados: {'todos' if fields is None else ', '.join(fields)}")
        print(f"Chave de comparacao: {', '.join(match_fields)}")
        print("Modo: execucao" if args.execute else "Modo: dry-run")

        for item in source_items:
            source_id = int(item["id"])
            name = item.get("name") or item.get("completename") or f"id={source_id}"
            payload = sanatize_payload(
                item, 
                fields, 
                field_maps, 
                []
            )

            if not payload:
                print(f"SKIP   {name}: sem payload valido")
                skipped += 1
                continue

            match_values = sanatize_payload(
                item, 
                match_fields,
                field_maps,
                []
            )
            
            key = build_key(
                match_values, 
                match_fields
            )
            
            target_item = target_index.get(key)

            if target_item is not None:
                
                target_id = int(target_item["id"])
                id_map[source_id] = target_id

                if not args.update_existing:
                    print(f"SKIP   {name}: ja existe")
                    skipped += 1
                    continue

                changes = compute_change_service_level(
                    payload, 
                    target_item, 
                    match_fields
                )
                
                if not changes:
                    print(f"SKIP   {name}: sem diferencas")
                    skipped += 1
                    continue

                if args.execute:
                    update_item(
                        target_token, 
                        item_type, 
                        target_id, 
                        changes
                    )

                print(f"UPDATE {name}: {json.dumps(changes, ensure_ascii=False)}")
                updated += 1
                continue

            if args.execute:
                result = add_item(
                    target_token, 
                    item_type, 
                    payload
                )
                
                id_map[source_id] = int(result["id"])
                
                print(f"CREATE {name}: novo id={id_map[source_id]}")
            
            else:
                id_map[source_id] = PENDENTE
                print(f"CREATE {name}: {json.dumps(payload, ensure_ascii=False)}")

            created_ids.add(source_id)
            created += 1

        # Resolve pai e template depois de conhecer os IDs de destino.
        for item in source_items:
            
            source_id = int(item["id"])
            target_id = id_map.get(source_id)

            if target_id is None:
                continue
            
            if source_id not in created_ids and not args.update_existing:
                continue

            name = item.get("name") or f"id={source_id}"
            current = target_by_id.get(target_id, {})
            links: dict[str, int] = {}

            for field in self_refs:
            
                if fields is not None and field not in fields:
                    continue

                source_ref = int(item.get(field) or 0)
                if source_ref <= 0:
                    continue

                mapped_id = id_map.get(source_ref)
                if mapped_id is None:
                    print(f"AVISO  {name}: {field}={source_ref} nao esta na origem migrada")
                    continue

                if current.get(field) != mapped_id:
                    links[field] = mapped_id

            if links:
            
                if args.execute:
                    update_item(
                        target_token, 
                        item_type, 
                        target_id, 
                        links
                )

                print(f"LINK   {name}: {json.dumps(links, ensure_ascii=False)}")
                linked += 1

        print(f"Resumo -> created={created} updated={updated} skipped={skipped} linked={linked}")

        if args.with_tasks and item_type == "Project":
            migrate_tasks(source_token, target_token, args, id_map, field_maps)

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
    
def sweep_by_id(
    side: str,
    session_token: str,
    itemtype: str,
    args: argparse.Namespace,
    pause: float,
) -> list[dict[str, Any]]:
    """Varre IDs no lado informado (`source` ou `target`) até atingir um dos limites."""
    items: list[dict[str, Any]] = []
    misses = {403: 0, 404: 0}
    last_hit = 0
    last_checked = 0

    for item_id in range(1, args.task_max_id + 1):
        last_checked = item_id

        try:
            item = get_item(side, session_token, itemtype, item_id)
        except RuntimeError as exc:
            # O cliente preserva o HTTPError original como causa da exceção.
            cause = exc.__cause__
            if not isinstance(cause, HTTPError) or cause.code not in misses:
                raise

            misses[cause.code] += 1
            if item_id - last_hit >= args.task_stop_after:
                break
        else:
            items.append(item)
            last_hit = item_id

        if pause:
            time.sleep(pause)

    print(
        f"Varredura {itemtype} ({side}): ids 1..{last_checked}, "
        f"encontradas={len(items)}, maior id={last_hit}, "
        f"404={misses[404]}, 403 (sem direito)={misses[403]}"
    )
    return items

def sweep_tasks(
    source_token: str,
    args: argparse.Namespace,
) -> list[dict[str, Any]]:
    """Carrega as tarefas do cache ou faz a varredura por ID na origem."""
    
    if os.path.exists(args.task_cache):
        with open(args.task_cache, "r", encoding="utf-8") as handle:
            tasks = json.load(handle)

        print(f"Tarefas: usando {args.task_cache} ({len(tasks)} tarefa(s))")
        return tasks

    tasks = sweep_by_id(
        side="source",
        session_token=source_token,
        itemtype="ProjectTask",
        args=args,
        pause=args.task_pause,
    )

    with open(args.task_cache, "w", encoding="utf-8") as handle:
        json.dump(tasks, handle, ensure_ascii=False, indent=2)

    return tasks

def migrate_tasks(
    source_token: str,
    target_token: str,
    args: argparse.Namespace,
    project_map: dict[int, int],
    field_maps: dict[str, dict[str, Any]],
) -> None:
    
    tasks = sweep_tasks(
        source_token, 
        args
    )
    
    target_tasks = sweep_by_id(
        "target", 
        target_token, 
        "ProjectTask", 
        args, 
        pause=0
    )
    
    target_by_uuid = {
        task["uuid"] : task for task in target_tasks if task.get("uuid")
    }

    # Preserva a base usada para gerar UUIDs em migrações anteriores.
    source_base_url = settings.SOURCE_GLPI_URL.rstrip("/")
    if not source_base_url.endswith("/apirest.php"):
        source_base_url += "/apirest.php"

    task_map: dict[int, int] = {}
    created_ids: set[int] = set()
    created = updated = skipped = linked = 0

    print(f"Tarefas na origem: {len(tasks)} | no destino: {len(target_tasks)}")

    for task in tasks:
    
        source_id = int(task["id"])
        name = task.get("name") or f"id={source_id}"
        source_project_id = int(task.get("projects_id") or 0)
        target_project_id = project_map.get(source_project_id)

        if target_project_id is None:
            print(f"SKIP   tarefa {name}: projeto {source_project_id} fora desta migracao")
            skipped += 1
            continue

        if not task.get("uuid"):
            task_url = f"{source_base_url}/ProjectTask/{task['id']}"
            task["uuid"] = str(uuid.uuid5(uuid.NAMESPACE_URL, task_url))

        payload = sanatize_payload(
            task, 
            None, 
            field_maps, 
            ["projects_id", "projecttasks_id"]
        )
        
        payload["projects_id"] = target_project_id
        
        existing = target_by_uuid.get(task["uuid"])

        if existing is not None:
            
            target_id = int(existing["id"])
            task_map[source_id] = target_id

            if not args.update_existing:
                print(f"SKIP   tarefa {name}: ja existe")
                skipped += 1
                continue

            changes = compute_change_service_level(
                payload, 
                existing, 
                ["uuid"]
            )
            
            if not changes:
                print(f"SKIP   tarefa {name}: sem diferencas")
                skipped += 1
                continue

            if args.execute:
                update_item(target_token, "ProjectTask", target_id, changes)

            print(f"UPDATE tarefa {name}: {', '.join(changes)}")
            updated += 1
            continue

        if args.execute:
            
            result = add_item(
                target_token, 
                "ProjectTask", 
                payload
            )
            
            target_id = int(result["id"])
            print(f"CREATE tarefa {name}: novo id={target_id} projeto={target_project_id}")
        
        else:
            target_id = PENDENTE
            print(f"CREATE tarefa {name}: projeto={target_project_id}")

        task_map[source_id] = target_id
        created_ids.add(source_id)
        created += 1

    # A tarefa pai pode aparecer depois da filha na origem.
    for task in tasks:
        
        source_id = int(task["id"])
        if source_id not in task_map:
            continue
        
        if source_id not in created_ids and not args.update_existing:
            continue

        source_parent_id = int(task.get("projecttasks_id") or 0)
        if source_parent_id <= 0:
            continue

        name = task.get("name") or f"id={source_id}"
        target_parent_id = task_map.get(source_parent_id)
        if target_parent_id is None:
            print(f"AVISO  tarefa {name}: tarefa pai {source_parent_id} nao esta nesta migracao")
            continue

        current = target_by_uuid.get(task["uuid"], {})
        if int(current.get("projecttasks_id") or 0) == target_parent_id:
            continue

        if args.execute:
            update_item(
                target_token,
                "ProjectTask",
                task_map[source_id],
                {"projecttasks_id": target_parent_id},
            )

        print(f"LINK   tarefa {name}: projecttasks_id={target_parent_id}")
        linked += 1

    print(
        f"Resumo tarefas -> created={created} updated={updated} "
        f"skipped={skipped} linked={linked}"
    )

    if args.with_links:
        mapped_tasks = [task for task in tasks if int(task["id"]) in task_map]
        migrate_task_links(
            source_token, 
            target_token, 
            args, 
            mapped_tasks, 
            task_map
        )

def migrate_task_links(
    source_token: str,
    target_token: str,
    args: argparse.Namespace,
    tasks: list[dict[str, Any]],
    task_map: dict[int, int],
) -> None:
    
    itemtype = "ProjectTaskLink"
    
    source_links = list_items(
        "source", 
        source_token, 
        itemtype, 
        range_size=args.range_size
    )
    
    target_links = list_items(
        "target", 
        target_token, 
        itemtype, 
        range_size=args.range_size
    )

    existing = {
        (
            int(link["projecttasks_id_source"]),
            int(link["projecttasks_id_target"]),
            int(link.get("type") or 0),
        )
        for link in target_links
    }
    
    uuid_by_id = {
        int(task["id"]) : task["uuid"] for task in tasks
    }

    created = skipped = uuid_divergente = 0
    print(f"Vinculos na origem: {len(source_links)} | no destino: {len(target_links)}")

    for link in source_links:
    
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

        mapped_source = task_map[source_task]
        mapped_target = task_map[target_task]
        key = (mapped_source, mapped_target, link_type)

        # No dry-run, tarefas novas compartilham o marcador PENDENTE.
        pending = mapped_source == PENDENTE or mapped_target == PENDENTE
        if not pending and key in existing:
            print(f"SKIP   {label}: ja existe no destino")
            skipped += 1
            continue

        source_uuid = uuid_by_id[source_task]
        target_uuid = uuid_by_id[target_task]
        if link.get("source_uuid") != source_uuid or link.get("target_uuid") != target_uuid:
            uuid_divergente += 1

        payload = {
            "projecttasks_id_source": mapped_source,
            "projecttasks_id_target": mapped_target,
            "source_uuid": source_uuid,
            "target_uuid": target_uuid,
            "type": link_type,
            "lag": lag,
            "lead": lead,
        }

        detail = f"{mapped_source} -> {mapped_target} type={link_type}"
        if args.execute:
            result = add_item(
                target_token, 
                itemtype, 
                payload
            )
            
            detail = f"novo id={result.get('id')} | {detail}"

        print(f"CREATE {label}: {detail}")
        
        if not pending:
            existing.add(key)
        
        created += 1

    print(f"Resumo vinculos -> created={created} skipped={skipped}")
    if uuid_divergente:
        print(
            f"AVISO  {uuid_divergente} vinculo(s) da origem com UUID divergente. "
            "Foi usado o UUID da propria tarefa."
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

def main() -> int:
    
    parser = build_parser()
    args = parser.parse_args()

    if args.env_file != ".env":
        parser.error("A configuração atual usa app/.env. Somente o valor padrão de --env-file é aceito.")

    if args.command == "inspect":
        
        sides = ("source", "target") if args.side == "both" else (args.side,)
        for side in sides:
            inspect_side(side, args.itemtype, args.range_size, args.sample_limit)
        
        return 0

    return migrate(args)

if __name__ == "__main__":
    raise SystemExit(main())
