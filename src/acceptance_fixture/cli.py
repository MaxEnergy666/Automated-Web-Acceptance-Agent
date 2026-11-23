import argparse
import json
from dataclasses import asdict
from pathlib import Path

from .conditions import Fault


def port_number(value: str) -> int:
    try:
        result = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("Port must be an integer") from None
    if not 1 <= result <= 65535:
        raise argparse.ArgumentTypeError("Port must be between 1 and 65535")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Run and prepare the local acceptance fixture.")
    commands = parser.add_subparsers(dest="command", required=True)
    serve = commands.add_parser("serve", help="Start the fixture on this machine only")
    serve.add_argument("--port", type=port_number, default=8072, metavar="PORT")
    serve.add_argument("--observations", type=Path, help="Append private paired-submit observations")
    seed = commands.add_parser("prepare", help="Create a synthetic run or reset the specified one")
    seed.add_argument("--run-id", help="Existing run UUID to reset; omit for a new run")
    seed.add_argument("--fault", type=Fault, choices=list(Fault), help="Fault for a new run")
    seed.add_argument("--observe-pair", action="store_true", default=None,
                      help="Enable the bounded duplicate-submission observation")
    read = commands.add_parser("snapshot", help="Read a run's facts independently")
    read.add_argument("run_id")
    args = parser.parse_args()

    if args.command == "serve":
        import uvicorn

        from .config import connect
        from .storage import FixtureStore
        from .web import create_app

        engine = connect("fixture_app")
        try:
            uvicorn.run(
                create_app(FixtureStore(engine), observations=args.observations),
                host="127.0.0.1", port=args.port,
            )
        finally:
            engine.dispose()
    elif args.command == "prepare":
        from .control import prepare

        try:
            session = prepare(args.run_id, fault=args.fault, observe_pair=args.observe_pair)
        except ValueError as error:
            seed.error(str(error))
        print(json.dumps(asdict(session), ensure_ascii=False))
    else:
        from .control import snapshot

        print(json.dumps(snapshot(args.run_id), ensure_ascii=False))


if __name__ == "__main__":
    main()
