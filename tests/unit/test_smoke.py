import importlib


def test_app_package_imports() -> None:
    assert importlib.import_module("app") is not None


def test_application_can_be_created() -> None:
    assert importlib.import_module("app.main").app is not None
