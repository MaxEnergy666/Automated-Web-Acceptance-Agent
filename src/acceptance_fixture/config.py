import os
import re
import stat
from pathlib import Path

from sqlalchemy import URL, Engine, create_engine

ROLE_DATABASES = {
    "fixture_app": "fixture_p2",
    "fixture_seed": "fixture_p2",
    "fixture_check": "fixture_p2",
    "harness_record": "harness_p2",
}


def state_dir() -> Path:
    fallback = Path.home() / ".local" / "state" / "website-acceptance" / "p2"
    return Path(os.environ.get("ACCEPTANCE_STATE_DIR", fallback)).expanduser()


def connect(role: str) -> Engine:
    if role not in ROLE_DATABASES:
        raise ValueError("Unknown project database role")
    directory = state_dir()
    try:
        info = directory.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise RuntimeError("Project state directory must be private and owned by the current user")
        secret_path = directory / role
        secret_info = secret_path.lstat()
        if not stat.S_ISREG(secret_info.st_mode) or secret_info.st_uid != os.getuid():
            raise RuntimeError("Database credential must be a regular file owned by the current user")
        with secret_path.open(encoding="ascii") as file:
            password = file.read(130).strip()
    except FileNotFoundError:
        raise RuntimeError("Start the project database first using scripts/start-db.sh") from None
    if not re.fullmatch(r"[0-9a-f]{32,128}", password):
        raise RuntimeError("Invalid local project credential file")
    return create_engine(
        URL.create(
            "mysql+pymysql",
            username=role,
            password=password,
            host="127.0.0.1",
            port=int(os.environ.get("ACCEPTANCE_MYSQL_PORT", "3308")),
            database=ROLE_DATABASES[role],
            query={"charset": "utf8mb4"},
        ),
        connect_args={"connect_timeout": 5, "read_timeout": 5, "write_timeout": 5},
        pool_pre_ping=True,
        hide_parameters=True,
    )
