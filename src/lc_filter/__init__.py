"""LC Filter command-line entry point."""


def main() -> int:
    from .eda.__main__ import main as eda_main

    return eda_main()
