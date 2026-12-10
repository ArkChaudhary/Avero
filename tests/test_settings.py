from config.settings import settings


def test_application_name():
    assert settings.app_name == "Avero"


def test_environment_exists():
    assert settings.environment in {
        "development",
        "testing",
        "production",
    }


def test_database_url_exists():
    assert settings.database_url