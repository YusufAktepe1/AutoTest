"""`python -m autotest [pytest seçenekleri]` ile testleri çalıştırır.

Örnekler:
    python -m autotest
    python -m autotest --headed --browser-name firefox
    python -m autotest -k giris
"""
import sys

import pytest


def main() -> int:
    return pytest.main(["tests", *sys.argv[1:]])


if __name__ == "__main__":
    sys.exit(main())
