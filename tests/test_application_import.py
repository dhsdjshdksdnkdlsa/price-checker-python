def test_application_modules_import() -> None:
    import app.main

    assert callable(app.main.main)
