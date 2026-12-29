from neotrix import config


def test_project_dotenv_overrides_stale_process_value(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text("GROQ_API_KEY=project-key\nGROQ_MODEL='project-model'\n", encoding="utf-8")
    monkeypatch.setattr(config, "PROJECT_ROOT", tmp_path)
    monkeypatch.setenv("GROQ_API_KEY", "stale-windows-key")
    monkeypatch.setenv("GROQ_MODEL", "stale-windows-model")

    config._load_project_env()

    assert config.os.environ["GROQ_API_KEY"] == "project-key"
    assert config.os.environ["GROQ_MODEL"] == "project-model"
