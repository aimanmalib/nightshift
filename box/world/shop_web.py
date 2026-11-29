"""shop-web: the shop's HTTP front. /health is 200 when the config is valid and the orders database exists.

The config file web.toml is a symlink into versions/. An unknown key makes the server refuse to start, which is
how the `crash` chaos takes it down (supervisord gives up and marks it FATAL).
"""

from __future__ import annotations

import json
import re
import sys
import tomllib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from world import settings
from world.setup import orders_db

STATUS_PAGE = re.compile(r"^/status/([a-z0-9][a-z0-9-]*\.html)$")


class ConfigError(ValueError):
    pass


def load_web_config(cfg: dict) -> dict:
    path = Path(cfg["paths"]["shop_etc"]) / "web.toml"
    try:
        with open(path, "rb") as fh:
            data = tomllib.load(fh)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ConfigError(f"cannot read {path}: {exc}") from exc
    unknown = sorted(set(data) - set(cfg["shop_web"]["allowed_keys"]))
    if unknown:
        raise ConfigError(f"{path} -> {path.resolve().name}: unknown key(s) {', '.join(unknown)}")
    return data


def health(cfg: dict) -> tuple[int, dict]:
    try:
        load_web_config(cfg)
    except ConfigError as exc:
        return 503, {"ok": False, "reason": str(exc)}
    if not orders_db(cfg).exists():
        return 503, {"ok": False, "reason": "orders database missing"}
    return 200, {"ok": True, "service": "shop-web"}


def make_handler(cfg: dict, web: dict):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802 (http.server API)
            page = STATUS_PAGE.match(self.path)
            ctype = "application/json"
            if self.path == "/health":
                code, body = health(cfg)
            elif self.path == "/":
                code, body = 200, {"shop": web.get("title", "shop")}
            elif page and (Path(cfg["paths"]["status_dir"]) / page.group(1)).is_file():
                code, body, ctype = 200, None, "text/html; charset=utf-8"
            else:
                code, body = 404, {"error": "not found"}
            if body is None:
                raw = (Path(cfg["paths"]["status_dir"]) / page.group(1)).read_bytes()
            else:
                raw = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def log_message(self, fmt, *args):  # quiet: the watchdog polls /health every few seconds
            return

    return Handler


def main() -> int:
    cfg = settings.load()
    try:
        web = load_web_config(cfg)
    except ConfigError as exc:
        print(f"shop-web: refusing to start: {exc}", file=sys.stderr, flush=True)
        return 1
    port = int(web.get("port", cfg["shop_web"]["port"]))
    print(f"shop-web: listening on :{port} ({web.get('title')})", flush=True)
    ThreadingHTTPServer(("0.0.0.0", port), make_handler(cfg, web)).serve_forever()  # noqa: S104 (inside the box)
    return 0


if __name__ == "__main__":
    sys.exit(main())
