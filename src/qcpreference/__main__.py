"""唯一入口：python -m qcpreference [doctor|batch|replay]。"""
from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
