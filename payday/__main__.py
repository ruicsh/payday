import argparse
import sys
from pathlib import Path

from payday.command_line_interface import main as payday_main
from payday.config import ConfigDict, generate_template, load_config
from payday.tax_years import DEFAULT_TAX_YEAR

CONTRACTS_DIR = Path("contracts")


def list_contracts() -> list[Path]:
    """List the saved contract config files, sorted by path.

    Returns:
        Paths of the ``*.json`` files in ``CONTRACTS_DIR``, or an empty
        list when that directory does not exist or is not a directory.
    """

    if not CONTRACTS_DIR.is_dir():
        return []
    return sorted(CONTRACTS_DIR.glob("*.json"))


def select_contract() -> ConfigDict | None:
    """Prompt the user to select a saved contract config.

    The contracts are printed numbered from 1, with option 0 for
    manual entry. Blank input and option 0 both mean manual entry.
    Invalid choices are reported and re-prompted.

    Returns:
        The selected contract's validated config, or ``None`` when
        there are no contracts, when the input is blank, or when
        manual entry (0) is selected.

    Raises:
        SystemExit: With status 1 when the selected contract's config
            is invalid; the ``ValueError`` from ``load_config`` is
            printed before exiting.
    """

    contracts = list_contracts()
    if not contracts:
        return None

    print("Contracts:")
    for i, path in enumerate(contracts, start=1):
        print(f"  [{i}] {path.stem}")
    print("  [0] Manual entry")

    while True:
        raw = input(f"\nSelect a contract [0-{len(contracts)}]: ").strip()
        if raw == "":
            return None
        try:
            choice = int(raw)
        except ValueError:
            print(f"Invalid choice: {raw}")
            continue
        if choice == 0:
            return None
        if 1 <= choice <= len(contracts):
            try:
                return load_config(str(contracts[choice - 1]))
            except ValueError as e:
                print(f"Error: {e}")
                sys.exit(1)
        print(f"Invalid choice: {raw}")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse the command-line arguments.

    ``--config`` names the config file to load, and ``--init``
    optionally names the template config file to generate (defaulting
    to ``payday.json`` when given without a value).

    Args:
        argv: Argument list to parse, or ``None`` to parse
            ``sys.argv``.

    Returns:
        The parsed arguments, with ``config`` and ``init`` attributes.
    """

    parser = argparse.ArgumentParser(description=f"Payday - UK Salary Calculator {DEFAULT_TAX_YEAR.label}")
    parser.add_argument(
        "--config",
        type=str,
        default=None,
        help="Path to payday.json config file",
    )
    parser.add_argument(
        "--init",
        nargs="?",
        const="payday.json",
        default=None,
        help="Generate a template config file [default: payday.json]",
    )
    return parser.parse_args(argv)


def main() -> None:
    """Run the payday command-line entry point.

    With ``--init``, a template config is generated and the program
    exits 0. With ``--config``, that file is loaded; an invalid or
    missing config is reported and the program exits 1. Otherwise a
    contract is selected interactively. The resulting config (or
    ``None`` for manual entry) is passed to the payday calculator.
    """

    args = parse_args()

    if args.init:
        generate_template(args.init)
        sys.exit(0)

    config = None
    if args.config:
        try:
            cfg = load_config(args.config)
        except ValueError as e:
            print(f"Error: {e}")
            sys.exit(1)
        if cfg is None:
            print(f"Error: Config file not found: {args.config}")
            sys.exit(1)
        config = cfg
    else:
        config = select_contract()

    payday_main(config)


if __name__ == "__main__":
    main()
