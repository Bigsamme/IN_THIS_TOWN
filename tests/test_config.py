from engine.config import eevee_engine_id, find_blender, load_config


def test_eevee_engine_id_by_version():
    assert eevee_engine_id((4, 1, 0)) == "BLENDER_EEVEE"
    assert eevee_engine_id((4, 2, 3)) == "BLENDER_EEVEE_NEXT"
    assert eevee_engine_id((4, 5, 0)) == "BLENDER_EEVEE_NEXT"
    assert eevee_engine_id((5, 0, 0)) == "BLENDER_EEVEE"
    assert eevee_engine_id((5, 3, 0)) == "BLENDER_EEVEE"


def test_config_core_values():
    cfg = load_config()
    assert (cfg["video"]["width"], cfg["video"]["height"]) == (1080, 1920)
    assert cfg["video"]["fps"] in (24, 30)
    assert 1.2 <= cfg["voice"]["speed"] <= 1.3
    assert 0.75 <= cfg["voice"]["twist_pause_s"] <= 1.0
    c = cfg["captions"]
    assert c["safe_bottom_frac"] >= 0.20 and c["safe_right_frac"] >= 0.15
    assert c["center_y_frac"] <= 1 - c["safe_bottom_frac"]


def test_find_blender():
    info = find_blender()
    assert info.version >= (4, 2, 0)
    assert info.path.exists()
