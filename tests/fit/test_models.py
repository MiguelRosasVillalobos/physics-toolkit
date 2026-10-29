from phystools.fit.models import (
    DEFAULT_PRESET,
    PRESET_MODELS,
)

def test_default_preset_exists():
    assert (
        DEFAULT_PRESET
        in PRESET_MODELS
    )

def test_custom_model_exists():
    assert (
        "custom"
        in PRESET_MODELS
    )

def test_presets_have_expression():
    for preset in (
        PRESET_MODELS.values()
    ):
        assert "expression" in preset
        assert isinstance(
            preset["expression"],
            str,
        )
