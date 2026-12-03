import os
from dotenv import load_dotenv
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv( BASE_DIR / ".env")

SOURCE_GLPI_URL = os.getenv("SOURCE_GLPI_URL", "")
SOURCE_GLPI_APP_TOKEN = os.getenv("SOURCE_GLPI_APP_TOKEN", "")
SOURCE_GLPI_USER_TOKEN = os.getenv("SOURCE_GLPI_USER_TOKEN", "")

TARGET_GLPI_URL = os.getenv("TARGET_GLPI_URL", "")
TARGET_ENTITY_ROOT_ID = os.getenv("TARGET_ENTITY_ROOT_ID", "")
TARGET_GLPI_APP_TOKEN = os.getenv("TARGET_GLPI_APP_TOKEN", "")
TARGET_GLPI_USER_TOKEN = os.getenv("TARGET_GLPI_USER_TOKEN", "")

GLPI_FIELD_MAPS = os.getenv("GLPI_FIELD_MAPS", "")
GLPI_RULE_FIELD_MAPS = os.getenv("GLPI_RULE_FIELD_MAPS", "")
GLPI_RULE_CHILD_FIELD_MAPS = os.getenv("GLPI_RULE_CHILD_FIELD_MAPS", "")
