import sys


def test_python_version():
    assert sys.version_info >= (3, 11), "El proyecto requiere Python 3.11 o superior"
