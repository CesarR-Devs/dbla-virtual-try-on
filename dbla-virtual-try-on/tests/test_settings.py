import pytest

from app.settings import OUTPUT_DIR_NAME, load_settings


def test_loads_the_inbox_from_yaml(tmp_path):
    cfg = tmp_path / "settings.yaml"
    cfg.write_text('inbox: "G:/My Drive/Dresses By Linda and Agnes/DBLA-Studio"\n',
                   encoding="utf-8")
    assert load_settings(cfg).inbox.name == "DBLA-Studio"


def test_output_is_the_aprobadas_subfolder_of_the_inbox(tmp_path):
    cfg = tmp_path / "settings.yaml"
    cfg.write_text(f'inbox: "{tmp_path.as_posix()}/in"\n', encoding="utf-8")
    assert load_settings(cfg).output == tmp_path / "in" / OUTPUT_DIR_NAME


def test_missing_settings_file_is_an_error_naming_the_example(tmp_path):
    with pytest.raises(FileNotFoundError, match="settings.example.yaml"):
        load_settings(tmp_path / "nope.yaml")


def test_existing_profile_path_does_not_open_a_separate_browser(tmp_path):
    cfg = tmp_path / "settings.yaml"
    legacy = f'inbox: inbox\nchatgpt_chrome_profile: "{tmp_path.as_posix()}"\n'
    cfg.write_text(legacy, encoding="utf-8")
    assert load_settings(cfg).chatgpt_chrome_profile is None
    cfg.write_text(legacy + "use_dedicated_chrome: true\n", encoding="utf-8")
    assert load_settings(cfg).chatgpt_chrome_profile == tmp_path
