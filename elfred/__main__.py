"""python -m elfred [serve|sweep|report|ask "question"]"""
import sys

from .core import Workshop


def main(argv):
    cmd = argv[1] if len(argv) > 1 else "serve"
    ws = Workshop()
    if cmd == "serve":
        from .server import serve
        serve(ws)
    elif cmd == "sweep":
        print(f"filed {ws.sweep('command line')} letter(s)")
    elif cmd == "report":
        ws.sweep("morning report")
        r = ws.report() or {}
        print(r.get("script", "(no script)"))
    elif cmd == "ask":
        print(ws.ask(" ".join(argv[2:])))
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
