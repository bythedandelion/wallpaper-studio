import json

from wallpaper_studio import config


def test_roundtrip_and_location():
    s = config.Settings(target_key="uhd", engine_id="bicubic", sharpen_enabled=True, pad_color="#102030")
    p = config.save(s)
    assert p == config.config_path()
    loaded, warn = config.load()
    assert warn is None and loaded == s
    assert loaded.pad_rgb() == (16, 32, 48) and loaded.target().size == (3840, 2160)
    assert loaded.sharpen() is not None


def test_corrupt_config_falls_back():
    p = config.config_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("{no és json", encoding="utf-8")
    s, warn = config.load()
    assert s == config.Settings() and warn


def test_out_of_range_values_sanitized():
    p = config.config_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    bad = {"target_key": "8k", "custom_width": 99999, "engine_id": "x", "color_policy": "cmyk",
           "pad_color": "verd", "sharpen_percent": 999, "camp_desconegut": 1}
    p.write_text(json.dumps({"settings": bad}), encoding="utf-8")
    s, _ = config.load()
    assert s == config.Settings()


def test_no_paths_stored():
    config.save(config.Settings())
    txt = config.config_path().read_text(encoding="utf-8")
    assert ":\\\\" not in txt and "/" not in txt.replace("\\/", "")
