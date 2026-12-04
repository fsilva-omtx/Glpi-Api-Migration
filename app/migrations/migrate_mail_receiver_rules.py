#!/usr/bin/env python3
import argparse
import json
from typing import Any

from app.config import settings

from app.glpi.client import (
    init_session, 
    kill_session,
)

from app.glpi.loader import (
    get_item,
    list_items,
    list_subitems,
)

from app.glpi.write import (
    add_item,
    add_subitem,
)

from app.serializer.mail_receiver_sanatize_payload import (
    sanatize_payload,
)

from app.shared.migrates_use import (
    labels,
    is_mail_receiver_rule,
    RULE_ITEMTYPE,
    MAIL_RULE_SUBTYPE as RULE_SUBTYPE,
    RULE_EXCLUDED_FIELDS,
    DEFAULT_RULE_FIELDS,
    DEFAULT_CHILD_FIELDS,
    CHILD_EXCLUDED_FIELDS,
    CRITERIA_ITEMTYPE,
    ACTION_ITEMTYPE,
)

from app.shared.parse import (
    parse_json
)

def fetch_rule_bundle(
    side: str, 
    session_token: str,
    rule: dict[str, Any],
) -> dict[str, Any]:
    
    rule_id = int(rule["id"])
    
    rule = get_item(
        side, 
        session_token,
        RULE_ITEMTYPE,
        rule_id
    )
    
    criteria = list_subitems(
        side,
        session_token,
        RULE_ITEMTYPE, 
        rule_id, 
        CRITERIA_ITEMTYPE
    )
    
    actions = list_subitems(
        side, 
        session_token,
        RULE_ITEMTYPE, 
        rule_id, 
        ACTION_ITEMTYPE
    )
    
    return {
        "rule": rule,
        "criteria": criteria,
        "actions": actions,
    }

def list_mail_receiver_rules(
    side: str,
    session_token: str, 
    subtype: str
) -> list[dict[str, Any]]:
    
    rules = list_items(
        side,
        session_token,
        RULE_ITEMTYPE
    ) 
    
    return [
        rule for rule in rules if is_mail_receiver_rule(rule, subtype)
    ]

def inspect_side(
    side: str, 
    sample_limit: int, 
    subtype: str
) -> None:
    
    session_token = init_session(side)
    
    try:
        
        rules = list_mail_receiver_rules(
            side,
            session_token, 
            subtype
        )
        
        print(
            f"[{side}] {RULE_ITEMTYPE} sub_type={subtype}: {len(rules)} item(s)"
        )
        
        for rule in rules[:sample_limit]:
            
            rule_id = int(rule["id"])
    
            print(f"  - id={rule_id} name={labels(rule)}")
            
            try:
                
                criteria = list_subitems(
                    side,
                    session_token,
                    RULE_ITEMTYPE,
                    rule_id,
                    CRITERIA_ITEMTYPE,
                )
                
                actions = list_subitems(
                    side,
                    session_token,
                    RULE_ITEMTYPE,
                    rule_id,
                    ACTION_ITEMTYPE,
                )
                
            except (PermissionError, LookupError, RuntimeError) as exc:
                print(f"    erro ao ler subitens: {exc}")
                continue

            print(f"    criterias={len(criteria)} actions={len(actions)}")

    finally:
        kill_session(
            side,
            session_token
        )

def migrate(
    args: argparse.Namespace
) -> int:
    
    rule_maps = parse_json(settings.GLPI_RULE_FIELD_MAPS.strip())
    child_maps = parse_json(settings.GLPI_RULE_CHILD_FIELD_MAPS.strip())

    created = 0
    skipped = 0
    errors = 0

    source_token = init_session("source")
    target_token = None

    try:
        
        target_token = init_session("target")
        
        source_rules = list_mail_receiver_rules(
            "source", 
            source_token,
            args.rule_subtype
        )
        
        target_rules = list_mail_receiver_rules(
            "target",
            target_token,
            args.rule_subtype
        )
        
        target_names = {
            str(rule.get("name")).strip().lower() for rule in target_rules
        }
        
        print(f"Origem: {len(source_rules)} regra(s)")
        print(f"Destino: {len(target_rules)} regra(s)")
        print("Modo: execucao" if args.execute else "Modo: dry-run")
        
        for source_rule in source_rules:
            
            rule_name = labels(source_rule)
            match_key = str(source_rule.get("name")).strip().lower()
            
            if match_key in target_names and not args.recreate_existing:
                print(f"SKIP  --  {rule_name}: ja existe no destino")
                skipped += 1
                continue
            
            try:
                
                bundle = fetch_rule_bundle(
                    "source",
                    source_token,
                    source_rule
                )
                
                rule_payload = sanatize_payload(
                    bundle["rule"],
                    DEFAULT_RULE_FIELDS,
                    RULE_EXCLUDED_FIELDS,
                    rule_maps
                )
                
                rule_payload["sub_type"] = args.rule_subtype
                
                criteria = [
                    sanatize_payload(
                        item,
                        DEFAULT_CHILD_FIELDS,
                        CHILD_EXCLUDED_FIELDS,
                        child_maps,
                    )
                    for item in bundle["criteria"]
                ]
                
                actions = [
                    sanatize_payload(
                        item,
                        DEFAULT_CHILD_FIELDS,
                        CHILD_EXCLUDED_FIELDS,
                        child_maps
                    )
                    for item in bundle["actions"]
                ]
                
                if args.execute:
                    
                    result = add_item(
                        target_token,
                        RULE_ITEMTYPE,
                        rule_payload,
                    )
                    
                    rule_id = int(result["id"])
                    
                    for payload in criteria:
                        if payload:
                            add_subitem(
                                target_token,
                                RULE_ITEMTYPE,
                                rule_id,
                                CRITERIA_ITEMTYPE,
                                payload,
                            )
                            
                    for payload in actions:
                        if payload:
                            add_subitem(
                                target_token,
                                RULE_ITEMTYPE,
                                rule_id,
                                ACTION_ITEMTYPE,
                                payload,
                            ) 
                            
                    detail = f"novo id={rule_id}"
                
                else:
                    detail = f"rule={json.dumps(
                        rule_payload,
                        ensure_ascii=False,    
                    )}"
                
                print(
                    f"CREATE {rule_name}: {detail} "
                    f"criteria={len(criteria)} "
                    f"actions={len(actions)}"
                )
                
                created += 1
                
            except Exception as exc:
                print(f"ERROR  {rule_name} : {exc}")
                errors += 1
        
    finally:
        
        kill_session(
            "target",
            target_token
        )
        
        kill_session(
            "source",
            source_token
        )

    print(f"Resumo -> created={created} skipped={skipped} errors={errors}")
    return 1 if errors else 0

def build_parser() -> argparse.ArgumentParser:
    
    parser = argparse.ArgumentParser(
        description="Migra regras de atribuicao de ticket criado por coletor de e-mail."
    )
    
    parser.add_argument(
        "--env-file",
        default=".env",
        help="Arquivo com credenciais de API. Padrao: .env",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    inspect_parser = subparsers.add_parser("inspect", help="Inspeciona as regras nas APIs.")
    
    inspect_parser.add_argument(
        "--side",
        choices=["source", "target", "both"],
        default="both",
    )
    
    inspect_parser.add_argument("--sample-limit", type=int, default=5)
    inspect_parser.add_argument("--rule-subtype", default=RULE_SUBTYPE)

    migrate_parser = subparsers.add_parser("migrate", help="Migra regras entre APIs.")
    
    migrate_parser.add_argument("--rule-subtype", default=RULE_SUBTYPE)
    migrate_parser.add_argument("--execute", action="store_true")
    migrate_parser.add_argument("--recreate-existing", action="store_true")

    return parser

def main() -> int:
    
    parser = build_parser()
    args = parser.parse_args()

    if args.env_file != ".env":
        parser.error("O settings.py atual usa app/.env e não aceita um arquivo alternativo.")
        
    if args.command == "inspect":
        
        sides = ("source", "target") if args.side == "both" else (args.side,)
        
        for side in sides:
            inspect_side(
                side, 
                args.sample_limit, 
                args.rule_subtype
            )
            
        return 0

    return migrate(args)

if __name__ == "__main__":
    raise SystemExit(main())
