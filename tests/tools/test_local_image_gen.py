from plugins.image_gen.local import LocalImageGenProvider


def test_local_image_gen_provider_unconfigured(monkeypatch):
    monkeypatch.delenv("LOCAL_IMAGE_GEN_URL", raising=False)
    monkeypatch.setattr("plugins.image_gen.local._find_mflux_bin", lambda: None)
    provider = LocalImageGenProvider()
    assert provider.is_available() is False
    res = provider.generate("a golden flower")
    assert res["error_type"] == "not_configured"
