# #!/usr/bin/env python3
# import argparse
# import json
# from typing import Any

# from GLPI.app.glpi.client import (
#     GLPIClient,
#     get_config,
# )


# RULE_ITEMTYPE = "Rule"
# RULE_SUBTYPE = "RuleTicket"
# CRITERIA_ITEMTYPE = "RuleCriteria"
# ACTION_ITEMTYPE = "RuleAction"

# RULE_EXCLUDED_FIELDS = {
#     "id",
#     "links",
#     "date_mod",
#     "date_creation",
#     "sub_type",
# }
# CHILD_EXCLUDED_FIELDS = {
#     "id",
#     "links",
#     "date_mod",
#     "date_creation",
#     "rules_id",
# }

# DEFAULT_RULE_FIELDS = [
#     "name",
#     "match",
#     "is_active",
#     "is_recursive",
#     "comment",
#     "condition",
#     "entities_id",
#     "ranking",
# ]
# DEFAULT_CHILD_FIELDS = [
#     "criteria",
#     "condition",
#     "pattern",
#     "field",
#     "action_type",
#     "value",
# ]


# def label(item: dict[str, Any]) -> str:
#     return item.get("name") or f"id={item.get('id')}"


# # def sanitize_payload(
# #     item: dict[str, Any],
# #     fields: list[str],
# #     excluded: set[str],
# #     field_maps: dict[str, dict[str, Any]],
# # ) -> dict[str, Any]:
# #     payload: dict[str, Any] = {}
# #     for field in fields:
# #         if field in excluded or field not in item:
# #             continue
# #         value = item[field]
# #         mapping = field_maps.get(field, {})
# #         if mapping and value is not None and str(value) in mapping:
# #             value = mapping[str(value)]
# #         if is_scalar(value):
# #             payload[field] = value
# #     return payload


# def fetch_rule_bundle(client: GLPIClient, rule: dict[str, Any]) -> dict[str, Any]:
#     rule_id = int(rule["id"])
#     criteria = client.list_subitems(RULE_ITEMTYPE, rule_id, CRITERIA_ITEMTYPE)
#     actions = client.list_subitems(RULE_ITEMTYPE, rule_id, ACTION_ITEMTYPE)
#     return {
#         "rule": client.get_item(RULE_ITEMTYPE, rule_id),
#         "criteria": criteria,
#         "actions": actions,
#     }


# def is_ticket_business_rule(rule: dict[str, Any], subtype: str) -> bool:
#     value = str(rule.get("sub_type") or "").strip().lower()
#     return value == subtype.strip().lower()


# def list_ticket_business_rules(client: GLPIClient, subtype: str) -> list[dict[str, Any]]:
#     rules = client.list_items(RULE_ITEMTYPE)
#     return [rule for rule in rules if is_ticket_business_rule(rule, subtype)]


# def inspect_side(label_name: str, sample_limit: int, subtype: str) -> None:
#     with GLPIClient(get_config(label_name.upper(), label_name)) as client:
#         rules = list_ticket_business_rules(client, subtype)
#         print(f"[{label_name}] {RULE_ITEMTYPE} sub_type={subtype}: {len(rules)} item(s)")
#         for rule in rules[:sample_limit]:
#             print(f"  - id={rule.get('id')} name={label(rule)}")
#             try:
#                 bundle = fetch_rule_bundle(client, rule)
#                 print(
#                     f"    criterias={len(bundle['criteria'])} actions={len(bundle['actions'])}"
#                 )
#             except SystemExit as exc:
#                 print(f"    erro ao ler subitens: {exc}")


# # def migrate(args: argparse.Namespace) -> int:
# #     rule_maps = parse_json_env("GLPI_RULE_FIELD_MAPS")
# #     child_maps = parse_json_env("GLPI_RULE_CHILD_FIELD_MAPS")

# #     with GLPIClient(get_config("SOURCE", "source")) as source, GLPIClient(
# #         get_config("TARGET", "target")
# #     ) as target:
# #         source_rules = list_ticket_business_rules(source, args.rule_subtype)
# #         target_rules = list_ticket_business_rules(target, args.rule_subtype)
# #         target_by_name = {str(rule.get("name")).strip().lower(): rule for rule in target_rules}

# #         created = 0
# #         skipped = 0
# #         errors = 0

# #         print(f"Origem: {len(source_rules)} regra(s)")
# #         print(f"Destino: {len(target_rules)} regra(s)")
# #         print("Modo: execucao" if args.execute else "Modo: dry-run")

# #         for source_rule in source_rules:
# #             rule_name = label(source_rule)
# #             match_key = str(source_rule.get("name")).strip().lower()

# #             if match_key in target_by_name and not args.recreate_existing:
# #                 print(f"SKIP   {rule_name}: ja existe no destino")
# #                 skipped += 1
# #                 continue

# #             try:
# #                 bundle = fetch_rule_bundle(source, source_rule)
# #                 rule_payload = sanitize_payload(
# #                     bundle["rule"],
# #                     DEFAULT_RULE_FIELDS,
# #                     RULE_EXCLUDED_FIELDS,
# #                     rule_maps,
# #                 )
# #                 rule_payload["sub_type"] = args.rule_subtype
# #                 criteria_payloads = [
# #                     sanitize_payload(item, DEFAULT_CHILD_FIELDS, CHILD_EXCLUDED_FIELDS, child_maps)
# #                     for item in bundle["criteria"]
# #                 ]
# #                 action_payloads = [
# #                     sanitize_payload(item, DEFAULT_CHILD_FIELDS, CHILD_EXCLUDED_FIELDS, child_maps)
# #                     for item in bundle["actions"]
# #                 ]

# #                 if not args.execute:
# #                     print(
# #                         f"CREATE {rule_name}: "
# #                         f"rule={json.dumps(rule_payload, ensure_ascii=False)} "
# #                         f"criteria={len(criteria_payloads)} actions={len(action_payloads)}"
# #                     )
# #                     created += 1
# #                     continue

# #                 result = target.add_item(RULE_ITEMTYPE, rule_payload)
# #                 new_rule_id = int(result["id"])

# #                 for payload in criteria_payloads:
# #                     if payload:
# #                         target.add_subitem(RULE_ITEMTYPE, new_rule_id, CRITERIA_ITEMTYPE, payload)

# #                 for payload in action_payloads:
# #                     if payload:
# #                         target.add_subitem(RULE_ITEMTYPE, new_rule_id, ACTION_ITEMTYPE, payload)

# #                 print(
# #                     f"CREATE {rule_name}: novo id={new_rule_id}, "
# #                     f"criteria={len(criteria_payloads)}, actions={len(action_payloads)}"
# #                 )
# #                 created += 1
# #             except Exception as exc:
# #                 print(f"ERROR  {rule_name}: {exc}")
# #                 errors += 1

# #         print(f"Resumo -> created={created} skipped={skipped} errors={errors}")
# #         return 1 if errors else 0


# def build_parser() -> argparse.ArgumentParser:
#     parser = argparse.ArgumentParser(
#         description="Migra business rules for tickets entre dois GLPIs."
#     )
#     parser.add_argument(
#         "--env-file",
#         default=".env",
#         help="Arquivo com credenciais de API. Padrao: .env",
#     )

#     subparsers = parser.add_subparsers(dest="command", required=True)

#     inspect_parser = subparsers.add_parser("inspect", help="Inspeciona as regras nas APIs.")
#     inspect_parser.add_argument(
#         "--side",
#         choices=["source", "target", "both"],
#         default="both",
#     )
#     inspect_parser.add_argument("--sample-limit", type=int, default=5)
#     inspect_parser.add_argument("--rule-subtype", default=RULE_SUBTYPE)

#     migrate_parser = subparsers.add_parser("migrate", help="Migra regras entre APIs.")
#     migrate_parser.add_argument("--rule-subtype", default=RULE_SUBTYPE)
#     migrate_parser.add_argument("--execute", action="store_true")
#     migrate_parser.add_argument("--recreate-existing", action="store_true")

#     return parser


# # def main() -> int:
# #     parser = build_parser()
# #     args = parser.parse_args()
# #     load_env_file(".env")
# #     load_env_file(args.env_file)

# #     if args.command == "inspect":
# #         if args.side in {"source", "both"}:
# #             inspect_side("source", args.sample_limit, args.rule_subtype)
# #         if args.side in {"target", "both"}:
# #             inspect_side("target", args.sample_limit, args.rule_subtype)
# #         return 0

# #     if args.command == "migrate":
# #         return migrate(args)

# #     parser.print_help()
# #     return 1


# # if __name__ == "__main__":
# #     raise SystemExit(main())
