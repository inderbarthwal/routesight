import argparse
from pathlib import Path

from . import evaluate
from .generate import generate


def main():
    parser = argparse.ArgumentParser(description="RouteSight transit-map benchmark")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("generate","validate","run","report","demo"):
        sub = commands.add_parser(name)
        sub.add_argument("--out",type=Path,default=Path("out"))
        if name in ("generate","demo"):
            sub.add_argument("--n",type=int,default=60,help="Number of base maps")
            sub.add_argument("--seed",type=int,default=42)
        if name=="run":
            sub.add_argument("--agents",default="oracle,random,majority")
    args = parser.parse_args()
    try:
        if args.command in ("generate","demo"):
            generate(args.out,args.n,args.seed)
        if args.command in ("validate","demo"):
            evaluate.validate(args.out)
        if args.command in ("run","demo"):
            names = getattr(args,"agents","oracle,random,majority")
            evaluate.run(args.out,[a.strip() for a in names.split(",")])
        if args.command in ("report","demo"):
            evaluate.report(args.out)
    except (OSError, ValueError, KeyError, RuntimeError) as exc:
        parser.exit(1,f"RouteSight: {exc}\n")


if __name__ == "__main__":
    main()
