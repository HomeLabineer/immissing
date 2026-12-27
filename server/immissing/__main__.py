"""Start immissing, or reset the admin password.

    python -m immissing                  run the panel and the checks (port 8090)
    python -m immissing reset-password   set a new admin password
    python -m immissing diagnostics      print a report for a GitHub issue, without private details
"""

from __future__ import annotations

import getpass
import logging
import os
import sys
from pathlib import Path


def serve() -> None:
    import uvicorn

    from .app import create_app

    logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO").upper(), format="%(asctime)s %(levelname)s %(message)s")
    # One line per request to Immich every 15 minutes is noise
    logging.getLogger("httpx").setLevel(logging.WARNING)
    port = int(os.environ.get("PORT", "8090"))
    uvicorn.run(create_app(), host="0.0.0.0", port=port, log_level="warning", proxy_headers=True)


def reset_password() -> int:
    from .auth import MIN_PASSWORD, Auth
    from .store import Store

    store = Store(Path(os.environ.get("IMMISSING_DATA_DIR", "/data")) / "immissing.db")
    auth = Auth(store)
    if auth.setup_needed:
        print("No login exists yet. Open the panel and use the setup code from the log.")
        return 1
    first = getpass.getpass(f"New password (at least {MIN_PASSWORD} characters): ")
    if len(first) < MIN_PASSWORD:
        print("Too short. Nothing changed.")
        return 1
    if getpass.getpass("Same password again: ") != first:
        print("They don't match. Nothing changed.")
        return 1
    auth.set_password(first)
    print("Password changed. Everyone was signed out.")
    return 0


def main() -> int:
    os.umask(0o077)  # everything in /data readable by this user only
    command = sys.argv[1] if len(sys.argv) > 1 else "serve"
    if command == "serve":
        serve()
        return 0
    if command == "reset-password":
        return reset_password()
    if command == "diagnostics":
        from .app import AppState, Config

        print(AppState(Config.from_env()).diagnostics(with_log=False), end="")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
