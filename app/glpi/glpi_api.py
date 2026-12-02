#!/usr/bin/env python3
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any


def load_env_file(path: str) -> None:
    if not path or not os.path.exists(path):
        return

    with open(path, "r", encoding="utf-8") as handle:
        for raw_line in handle:
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip("'").strip('"'))


def parse_csv(value: str | None, default: list[str]) -> list[str]:
    if not value:
        return list(default)
    return [item.strip() for item in value.split(",") if item.strip()]


def parse_json_env(name: str) -> dict[str, Any]:
    raw = os.getenv(name, "").strip()
    if not raw:
        return {}
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise SystemExit(f"Variavel {name} contem JSON invalido: {exc}") from exc
    if not isinstance(data, dict):
        raise SystemExit(f"Variavel {name} deve ser um objeto JSON.")
    return data


def normalize_base_url(value: str) -> str:
    value = value.rstrip("/")
    if value.endswith("/apirest.php"):
        return value
    return f"{value}/apirest.php"


def is_scalar(value: Any) -> bool:
    return value is None or isinstance(value, (str, int, float, bool))


@dataclass
class GLPIConfig:
    name: str
    base_url: str
    app_token: str
    user_token: str


class GLPIClient:
    def __init__(self, config: GLPIConfig):
        self.config = config
        self.session_token: str | None = None

    def __enter__(self) -> "GLPIClient":
        self.init_session()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.kill_session()

    def init_session(self) -> None:
        payload = self._request(
            "GET",
            "initSession",
            extra_headers={"Authorization": f"user_token {self.config.user_token}"},
        )
        token = payload.get("session_token")
        if not token:
            raise SystemExit(f"Nao foi possivel iniciar sessao em {self.config.name}.")
        self.session_token = token

    def kill_session(self) -> None:
        if not self.session_token:
            return
        try:
            self._request("GET", "killSession")
        except Exception:
            pass
        self.session_token = None

    def list_items(
        self, itemtype: str, range_size: int = 100, is_deleted: bool = False,
    ) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        offset = 0

        while True:
            query = {
                "range": f"{offset}-{offset + range_size - 1}",
                "expand_dropdowns": "false",
                "get_hateoas": "false",
                "is_deleted": "1" if is_deleted else "0",
            }
            data, headers = self._request_with_headers("GET", f"{itemtype}/", query=query)
            if not isinstance(data, list):
                raise SystemExit(f"Resposta inesperada ao listar {itemtype} em {self.config.name}.")

            items.extend(data)
            content_range = headers.get("Content-Range", "")
            total = self._parse_total(content_range)

            if len(data) < range_size:
                break
            if total is not None and len(items) >= total:
                break
            offset += range_size

        return items

    def get_item(self, itemtype: str, item_id: int) -> dict[str, Any]:
        data = self._request(
            "GET",
            f"{itemtype}/{item_id}",
            query={
                "expand_dropdowns": "false",
                "get_hateoas": "false",
            },
        )
        if not isinstance(data, dict):
            raise SystemExit(f"Resposta inesperada ao ler {itemtype}/{item_id} em {self.config.name}.")
        return data
    
    def try_get_item(self, itemtype: str, item_id: int) -> tuple[int, dict[str, Any] | None]:
        """Le um item por id; 403 (sem direito) e 404 (inexistente) voltam como status."""
        try:
            return 200, self.get_item(itemtype, item_id)
        except SystemExit as exc:
            cause = exc.__cause__
            if isinstance(cause, urllib.error.HTTPError) and cause.code in (403, 404):
                return cause.code, None
            raise

    def list_subitems(self, itemtype: str, item_id: int, subitemtype: str) -> list[dict[str, Any]]:
        data = self._request(
            "GET",
            f"{itemtype}/{item_id}/{subitemtype}",
            query={
                "expand_dropdowns": "false",
                "get_hateoas": "false",
            },
        )
        if not isinstance(data, list):
            raise SystemExit(
                f"Resposta inesperada ao listar {subitemtype} de {itemtype}/{item_id} em {self.config.name}."
            )
        return data

    def add_item(self, itemtype: str, payload: dict[str, Any]) -> dict[str, Any]:
        data = self._request("POST", f"{itemtype}/", payload={"input": payload})
        if not isinstance(data, dict):
            raise SystemExit(f"Resposta inesperada ao criar {itemtype} em {self.config.name}.")
        return data

    def add_subitem(self, itemtype: str, item_id: int, subitemtype: str, payload: dict[str, Any]) -> dict[str, Any]:
        data = self._request(
            "POST",
            f"{itemtype}/{item_id}/{subitemtype}",
            payload={"input": payload},
        )
        if not isinstance(data, dict):
            raise SystemExit(
                f"Resposta inesperada ao criar {subitemtype} em {itemtype}/{item_id} em {self.config.name}."
            )
        return data

    def update_item(self, itemtype: str, item_id: int, payload: dict[str, Any]) -> Any:
        return self._request("PUT", f"{itemtype}/{item_id}", payload={"input": payload})

    def _parse_total(self, content_range: str) -> int | None:
        if "/" not in content_range:
            return None
        total = content_range.rsplit("/", 1)[-1].strip()
        return int(total) if total.isdigit() else None

    def _request(
        self,
        method: str,
        endpoint: str,
        query: dict[str, str] | None = None,
        payload: dict[str, Any] | None = None,
        extra_headers: dict[str, str] | None = None,
    ) -> Any:
        data, _ = self._request_with_headers(method, endpoint, query, payload, extra_headers)
        return data

    def _request_with_headers(
        self,
        method: str,
        endpoint: str,
        query: dict[str, str] | None = None,
        payload: dict[str, Any] | None = None,
        extra_headers: dict[str, str] | None = None,
    ) -> tuple[Any, Any]:
        url = f"{self.config.base_url}/{endpoint.lstrip('/')}"
        if query:
            url = f"{url}?{urllib.parse.urlencode(query)}"

        headers = {"Content-Type": "application/json"}
        if self.config.app_token:
            headers["App-Token"] = self.config.app_token
        if self.session_token:
            headers["Session-Token"] = self.session_token
        if extra_headers:
            headers.update(extra_headers)

        body = json.dumps(payload).encode("utf-8") if payload is not None else None
        request = urllib.request.Request(url, data=body, method=method, headers=headers)

        try:
            with urllib.request.urlopen(request) as response:
                raw = response.read().decode("utf-8").strip()
                if not raw:
                    return {}, response.headers
                return json.loads(raw), response.headers
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace").strip()
            raise SystemExit(
                f"Erro HTTP {exc.code} em {self.config.name} [{method} {endpoint}]: {detail}"
            ) from exc
        except urllib.error.URLError as exc:
            raise SystemExit(f"Erro de conexao em {self.config.name}: {exc}") from exc


def get_config(prefix: str, label: str) -> GLPIConfig:
    base_url = os.getenv(f"{prefix}_GLPI_URL", "").strip()
    user_token = os.getenv(f"{prefix}_GLPI_USER_TOKEN", "").strip()
    app_token = os.getenv(f"{prefix}_GLPI_APP_TOKEN", "").strip()

    missing = [
        name
        for name, value in {
            f"{prefix}_GLPI_URL": base_url,
            f"{prefix}_GLPI_USER_TOKEN": user_token,
        }.items()
        if not value
    ]
    if missing:
        raise SystemExit(f"Faltam variaveis obrigatorias para {label}: {', '.join(missing)}")

    return GLPIConfig(
        name=label,
        base_url=normalize_base_url(base_url),
        app_token=app_token,
        user_token=user_token,
    )
