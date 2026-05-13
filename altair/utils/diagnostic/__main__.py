import sys

from altair.utils._diagnostic import print_diagnostic_info


def main() -> int:
    print_diagnostic_info()
    return 0


if __name__ == "__main__":
    sys.exit(main())
