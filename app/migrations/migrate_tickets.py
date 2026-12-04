# import argparse
# import json
# import os
# from typing import Any

# from GLPI.app.glpi.client import (
#     GLPIClient,
#     get_config,
# )

# DEFAULT_LIMIT = 50
# TICKET_READALL = 1024  # direito "Ver todos" em Chamados
# EXCLUDED_FIELDS = {"id", "links", "date_mod", "users_id_lastupdater"}
# # Campos que usam o de-para de outra chave do GLPI_FIELD_MAPS.
# MAP_ALIASES = {
#     "users_id_recipient": "users_id",
#     "slas_id_ttr": "slas_id",
#     "slas_id_tto": "slas_id",
#     "olas_id_ttr": "olas_id",
#     "olas_id_tto": "olas_id",
#     "slalevels_id_ttr": "slalevels_id",
#     "olalevels_id_ttr": "olalevels_id",
# }
# # Ticket_User.type e Group_Ticket.type -> chave de _actors (CommonITILActor).
# ACTOR_TYPES = {1: "requester", 2: "assign", 3: "observer"}
# ACTOR_SOURCES = (
#     ("Ticket_User", "User", "users_id"),
#     ("Group_Ticket", "Group", "groups_id"),
# )
# # Na criacao: sem e-mail, sem regra de negocio e sem trocar quem abriu o ticket.
# CREATE_FLAGS = {"_disablenotif": True, "_skip_rules": True, "_skip_auto_assign": True}
# UPDATE_FLAGS = {"_disablenotif": True, "_skip_rules": True}

# class FieldMapper:
    
#     def __init__(self, field_maps: dict[str, dict[str, Any]]):
#         self.field_maps = field_maps
#         self.missing: dict[str, set[Any]] = {}
        
#     def map(self, field: str, value: Any) -> Any:
#         key = MAP_ALIASES.get(field, field)
#         if not key.endswith("_id") or value in (None, 0, "0", ""):
#             return value
#         mapping = self.field_maps.get(key, {})
#         if str(value) in mapping:
#             return mapping[str(value)]
#         self.missing.setdefault(key, set()).add(value)
#         return value
        
# def load_depara(path: str) -> dict[int, int]:
#     if not os.path.exists(path):
#         return {}
#     with open(path, "r", encoding="utf-8") as handle:
#         return {int(key): int(value) for key, value in json.load(handle).items()}
    
# def save_depara(path: str, depara: dict[int, int]) -> None:
#     tmp_path = f"{path}.tmp"
#     with open(tmp_path, "w", encoding="utf-8") as handle:
#         json.dump({str(key): value for key, value in sorted(depara.items())}, handle, indent=2)
#     os.replace(tmp_path, path)
    
# def fetch_tickets(
#     client: GLPIClient, args: argparse.Namespace
# ) -> tuple[list[dict[str, Any]], int | None]:
#     tickets: list[dict[str, Any]] = []
#     total = None
#     offset = args.start

#     while len(tickets) < args.limit:
#         size = min(args.range_size, args.limit - len(tickets))
#         query = {
#             "range": f"{offset}-{offset + size - 1}",
#             "sort": "id",
#             "order": args.order,
#             "expand_dropdowns": "false",
#             "get_hateoas": "false",
#         }
#         data, headers = client._request_with_headers("GET", "Ticket/", query=query)
#         if not isinstance(data, list):
#             raise SystemExit("Resposta inesperada ao listar Ticket na origem.")
#         tickets.extend(data)
#         total = client._parse_total(headers.get("Content-Range", ""))
#         if len(data) < size:
#             break
#         offset += size

#     return tickets, total
    
# def fetch_actors(
#     client: GLPIClient, ticket_id: int, mapper: FieldMapper
# ) -> dict[str, list[dict[str, Any]]]:
#     actors: dict[str, list[dict[str, Any]]] = {kind: [] for kind in ACTOR_TYPES.values()}
#     for subitemtype, itemtype, field in ACTOR_SOURCES:
#         for row in client.list_subitems("Ticket", ticket_id, subitemtype):
#             kind = ACTOR_TYPES.get(int(row.get("type") or 0))
#             if kind is None:
#                 continue
#             actor: dict[str, Any] = {
#                 "itemtype": itemtype,
#                 "items_id": mapper.map(field, int(row.get(field) or 0)),
#             }
#             if itemtype == "User":
#                 actor["use_notification"] = int(row.get("use_notification") or 0)
#                 actor["alternative_email"] = row.get("alternative_email") or ""
#             actors[kind].append(actor)
#     return actors    

# # def migrate(args: argparse.Namespace) -> int:
# #     mapper = FieldMapper(parse_json_env("GLPI_FIELD_MAPS"))
# #     depara = load_depara(args.depara_file)
# #     created = 0
# #     updated = 0
# #     skipped = 0

# #     with GLPIClient(get_config("SOURCE", "source")) as source, GLPIClient(
# #         get_config("TARGET", "target")
# #     ) as target:
# #         profile = source._request("GET", "getActiveProfile")["active_profile"]
# #         if not int(profile.get("ticket") or 0) & TICKET_READALL:
# #             print(
# #                 f"AVISO  perfil {profile.get('name')} sem 'Ver todos' em Chamados: "
# #                 "a origem so lista parte dos tickets"
# #             )

# #         tickets, total = fetch_tickets(source, args)
# #         print(f"Origem: {total if total is not None else '?'} ticket(s) visiveis")
# #         print(
# #             f"Lote: {len(tickets)} ticket(s) a partir da posicao {args.start}, "
# #             f"ordem por id {args.order}"
# #         )
# #         print(f"Ja migrados no de-para: {len(depara)} ({args.depara_file})")
# #         print("Modo: execucao" if args.execute else "Modo: dry-run")

# #         for ticket in tickets:
# #             source_id = int(ticket["id"])
# #             label = f"#{source_id} {ticket.get('name') or '(sem titulo)'}"
# #             payload = {
# #                 field: mapper.map(field, value)
# #                 for field, value in ticket.items()
# #                 if field not in EXCLUDED_FIELDS and is_scalar(value)
# #             }

# #             if source_id in depara:
# #                 target_id = depara[source_id]
# #                 if not args.update_existing:
# #                     print(f"SKIP   {label}: ja migrado como #{target_id}")
# #                     skipped += 1
# #                     continue
# #                 current = target.get_item("Ticket", target_id)
# #                 changes = {key: value for key, value in payload.items() if current.get(key) != value}
# #                 if not changes:
# #                     print(f"SKIP   {label}: sem diferencas")
# #                     skipped += 1
# #                     continue
# #                 if args.execute:
# #                     target.update_item("Ticket", target_id, {**changes, **UPDATE_FLAGS})
# #                 print(f"UPDATE {label}: {', '.join(changes)}")
# #                 updated += 1
# #                 continue

# #             actors = fetch_actors(source, source_id, mapper)
# #             actor_summary = " ".join(f"{kind}={len(items)}" for kind, items in actors.items())
# #             if args.execute:
# #                 result = target.add_item("Ticket", {**payload, "_actors": actors, **CREATE_FLAGS})
# #                 depara[source_id] = int(result["id"])
# #                 save_depara(args.depara_file, depara)
# #                 print(
# #                     f"CREATE {label}: novo #{result.get('id')} "
# #                     f"status={ticket.get('status')} {actor_summary}"
# #                 )
# #             else:
# #                 print(f"CREATE {label}: status={ticket.get('status')} {actor_summary}")
# #             created += 1

# #         print(f"Resumo -> created={created} updated={updated} skipped={skipped}")
# #         if mapper.missing:
# #             print("Ids copiados sem de-para no GLPI_FIELD_MAPS (confira se sao os mesmos no destino):")
# #             for key, values in sorted(mapper.missing.items()):
# #                 print(f"  {key}: {sorted(values, key=str)}")
# #         return 0

# def build_parser() -> argparse.ArgumentParser:
#     parser = argparse.ArgumentParser(
#         description="Migra tickets entre dois GLPIs via API, em lotes."
#     )
#     parser.add_argument(
#         "--env-file",
#         default=".env",
#         help="Arquivo com credenciais de API. Padrao: .env",
#     )
#     parser.add_argument(
#         "--limit",
#         type=int,
#         default=DEFAULT_LIMIT,
#         help="Quantos tickets buscar neste lote. Padrao: 50.",
#     )
#     parser.add_argument(
#         "--start",
#         type=int,
#         default=0,
#         help="Posicao inicial na lista da origem (0 = primeiro). Ex.: 50 pega o segundo lote.",
#     )
#     parser.add_argument(
#         "--order",
#         choices=["DESC", "ASC"],
#         default="DESC",
#         help="Ordem por id: DESC = mais recentes primeiro (padrao), ASC = mais antigos.",
#     )
#     parser.add_argument("--range-size", type=int, default=50, help="Tickets por requisicao.")
#     parser.add_argument(
#         "--depara-file",
#         default="tickets_depara.json",
#         help="Arquivo id origem -> id destino; evita criar o mesmo ticket duas vezes.",
#     )
#     parser.add_argument("--update-existing", action="store_true")
#     parser.add_argument("--execute", action="store_true")
#     return parser

# # def main() -> int:
# #     args = build_parser().parse_args()
# #     if args.limit < 1 or args.start < 0 or args.range_size < 1:
# #         raise SystemExit("--limit e --range-size precisam ser >= 1, e --start >= 0.")
# #     load_env_file(".env")
# #     load_env_file(args.env_file)
# #     return migrate(args)


# # if __name__ == "__main__":
# #     raise SystemExit(main())
