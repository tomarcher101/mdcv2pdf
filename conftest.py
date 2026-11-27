from pathlib import Path


def pytest_addoption(parser):
    parser.addoption("--cv", type=Path, help="Markdown CV to test as well as the sample fixture")
