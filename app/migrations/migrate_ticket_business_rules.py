# #!/usr/bin/env python3

import argparse
import json
from typing import Any

from app.config import settings

from app.glpi.client import (
    init_session,
    kill_session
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

from app.serializer.ticket_business_sanatize_payload import (
    sanitize_payload
)

from app.shared.parse import (
    parse_json
)

from app.shared.migrates_use import (
    labels,
    is_ticket_business_rule,
    ACTION_ITEMTYPE,
    CRITERIA_ITEMTYPE,
    RULE_ITEMTYPE,
    CHILD_EXCLUDED_FIELDS,
    DEFAULT_CHILD_FIELDS,
    DEFAULT_RULE_FIELDS,
    RULE_EXCLUDED_FIELDS,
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
        rule_id,
    )
    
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
        ACTION_ITEMTYPE
    )

    return {
        "rule": rule,
        "criteria": criteria,
        "actions": actions,
    }

def list_ticket_business_rules(
    side: str,
    session_token: str,
    subtype: str,
) -> list[dict[str, Any]]:
    
    rules = list_items(
        side, 
        session_token, 
        RULE_ITEMTYPE
    )
    
    return [
        rule for rule in rules if is_ticket_business_rule(rule, subtype)
    ]

def inspect_side(
    side: str, 
    sample_limit: int, 
    subtype: str
) -> None:

    session_token = init_session(side)

    try:
        
        rules = list_ticket_business_rules(
            side, 
            session_token, 
            subtype
        )
        
        print(f"[{side}] {RULE_ITEMTYPE} sub_type={subtype}: {len(rules)} item(s)")

        for rule in rules[:sample_limit]:
         
            print(f"  - id={rule.get('id')} name={labels(rule)}")

            try:
                
                bundle = fetch_rule_bundle(
                    side, 
                    session_token, 
                    rule
                )
    
            except (PermissionError, LookupError, RuntimeError) as exc:
                print(f"    erro ao ler detalhes da regra: {exc}")
                continue

            print(f"    criteria={len(bundle['criteria'])} actions={len(bundle['actions'])}")
    
    finally:
        kill_session(
            side, 
            session_token
        )

def migrate(args: argparse.Namespace) -> int:
    
    rule_maps = parse_json(settings.GLPI_RULE_FIELD_MAPS.strip())
    child_maps = parse_json(settings.GLPI_RULE_CHILD_FIELD_MAPS.strip())

    created = skipped = errors = 0
    
    source_token = init_session("source")
    target_token = None

    try:
    
        target_token = init_session("target")

        source_rules = list_ticket_business_rules(
            "source", 
            source_token, 
            args.rule_subtype
        )
        
        target_rules = list_ticket_business_rules(
            "target", 
            target_token, 
            args.rule_subtype
        )
        
        target_names = {
            str(rule.get("name") or "").strip().lower() for rule in target_rules
        }

        print(f"Origem: {len(source_rules)} regra(s)")
        print(f"Destino: {len(target_rules)} regra(s)")
        print("Modo: execucao" if args.execute else "Modo: dry-run")

        for source_rule in source_rules:
        
            rule_name = labels(source_rule)
            match_key = str(source_rule.get("name") or "").strip().lower()

            if match_key in target_names and not args.recreate_existing:
                print(f"SKIP   {rule_name}: ja existe no destino")
                skipped += 1
                continue

            new_rule_id = None
        
            try:
                bundle = fetch_rule_bundle(
                    "source", 
                    source_token, 
                    source_rule
                )

                rule_payload = sanitize_payload(
                    bundle["rule"], 
                    DEFAULT_RULE_FIELDS, 
                    RULE_EXCLUDED_FIELDS, 
                    rule_maps
                )
                
                rule_payload["sub_type"] = args.rule_subtype

                children = []
                
                for key, itemtype in (("criteria", CRITERIA_ITEMTYPE), ("actions", ACTION_ITEMTYPE)):
                    
                    for item in bundle[key]:
                        
                        payload = sanitize_payload(
                            item, 
                            DEFAULT_CHILD_FIELDS, 
                            CHILD_EXCLUDED_FIELDS, 
                            child_maps
                        )
                        
                        if payload:
                            children.append((itemtype, payload))

                if args.execute:
                    result = add_item(
                        target_token, 
                        RULE_ITEMTYPE, 
                        rule_payload
                    )
                    
                    new_rule_id = int(result["id"])
                    
                    target_names.add(match_key)

                    for itemtype, payload in children:
                        add_subitem(
                            target_token, 
                            RULE_ITEMTYPE, 
                            new_rule_id, 
                            itemtype, 
                            payload
                        )

                    detail = f"novo id={new_rule_id}"
                
                else:
                    detail = f"rule={json.dumps(rule_payload, ensure_ascii=False)}"
                    target_names.add(match_key)

                criteria_count = sum(
                    itemtype == CRITERIA_ITEMTYPE for itemtype, _ in children
                )
                
                print(
                    f"CREATE {rule_name}: {detail} "
                    f"criteria={criteria_count} actions={len(children) - criteria_count}"
                )
                
                created += 1

            except Exception as exc:
                
                if new_rule_id is None:
                    print(f"ERROR  {rule_name}: {exc}")
                
                else:
                    print(
                        f"ERROR  {rule_name}: regra criada no destino com id={new_rule_id}, "
                        f"mas a gravacao dos criterios e acoes ficou incompleta: {exc}"
                    )
                
                errors += 1

        print(f"Resumo -> created={created} skipped={skipped} errors={errors}")
        
        return 1 if errors else 0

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
    
    parser = argparse.ArgumentParser(
        description="Inspeciona e migra regras de negócio de chamados entre dois GLPIs."
    )
    
    parser.add_argument(
        "--env-file",
        choices=[".env"],
        default=".env",
        help="A configuração é carregada de app/.env pelo settings.py.",
    )

    subparsers = parser.add_subparsers(
        dest="command", 
        required=True
    )
    
    default_subtype = "RuleTicket"

    inspect_parser = subparsers.add_parser(
        "inspect",
        help="Lista as regras e mostra os critérios e ações de uma amostra.",
    )
    
    inspect_parser.add_argument(
        "--side",
        choices=["source", "target", "both"],
        default="both",
        help="Lado a inspecionar. Por padrão, inspeciona origem e destino.",
    )
    
    inspect_parser.add_argument(
        "--sample-limit",
        type=int,
        default=5,
        help="Quantidade de regras a detalhar por lado. Padrão: 5.",
    )
    
    inspect_parser.add_argument(
        "--rule-subtype",
        default=default_subtype,
        help="Subtipo de regra a inspecionar. Padrão: %(default)s.",
    )

    migrate_parser = subparsers.add_parser(
        "migrate",
        help="Simula ou executa a migração das regras, critérios e ações.",
    )
    
    migrate_parser.add_argument(
        "--rule-subtype",
        default=default_subtype,
        help="Subtipo de regra a migrar. Padrão: %(default)s.",
    )
    
    migrate_parser.add_argument(
        "--execute",
        action="store_true",
        help="Grava as alterações no destino. Por padrão, apenas simula.",
    )
    
    migrate_parser.add_argument(
        "--recreate-existing",
        action="store_true",
        help="Permite criar outra regra com o mesmo nome no destino.",
    )

    return parser

def main() -> int:
    
    parser = build_parser()
    args = parser.parse_args()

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
