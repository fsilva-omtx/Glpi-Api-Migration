import argparse
import os
import sys

def main() -> int:

    parser = argparse.ArgumentParser(
        prog="python3 -m app.commands",
        description="Escolha a migração ou a inspeção que deseja executar.",
        allow_abbrev=False,
    )

    commands = parser.add_subparsers(dest="command", required=True)

    inspect_parser = commands.add_parser("inspecao", help="Inspeciona um recurso do GLPI.")
    
    resources = inspect_parser.add_subparsers(dest="resource", required=True)

    for group in (commands, resources):
    
        group.add_parser("entity", add_help=False, help="Entidades.")
        group.add_parser("generica", add_help=False, help="SLA e outros tipos de registro.")
        group.add_parser("projetos", add_help=False, help="Projetos, tarefas e vínculos.")

        rule_parser = group.add_parser("rule", help="Regras de e-mail ou de chamados.")
        rule_parser.add_argument(
            "--subtipo",
            choices=["RuleMailCollector", "RuleTicket"],
            required=True,
        )

    commands.add_parser("ticket", add_help=False, help="Chamados.")

    args, options = parser.parse_known_args()
    inspecting = args.command == "inspecao"
    resource = args.resource if inspecting else args.command
    action = "inspect" if inspecting else "migrate"

    if resource == "entity":
        module = "migrate_entities"
        arguments = [action, *options]

    elif resource == "generica": 
        module = "migrate_service_levels"
        arguments = [action, *options]

    elif resource == "projetos":
        module = "migrate_service_levels"
        arguments = [action, "--itemtype", "Project"]
        if not inspecting:
               arguments.extend(["--fields", "all"])
        arguments.extend(options)

    elif resource == "rule":
        modules = {
            "RuleMailCollector": "migrate_mail_receiver_rules",
            "RuleTicket": "migrate_ticket_business_rules",
        }
        module = modules[args.subtipo]
        arguments = [action, "--rule-subtype", args.subtipo, *options]

    else:  # ticket já recebe as opções diretamente, sem o argumento "migrate".
        module = "migrate_tickets"
        arguments = options

    os.execv(
        sys.executable,
        [sys.executable, "-m", f"app.migrations.{module}", *arguments],
    )


if __name__ == "__main__":
    main()