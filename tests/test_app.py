"""Smoke test of the Streamlit app in demo mode (saved results only, no API calls)."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[1] / "app" / "streamlit_app.py")


def test_app_demo_and_evaluation_render_without_errors():
    at = AppTest.from_file(APP, default_timeout=300).run()
    assert not at.exception, at.exception
    assert any("synthetic" in w.value.lower() for w in at.warning)
    assert at.selectbox[0].value == "doc_01"
    text = " ".join(m.value for m in at.markdown)
    assert "UNCONTROLLED_BP" in text  # doc_01 flag from the rules layer
    at.selectbox[0].select("doc_04").run()
    assert not at.exception
    assert "BMI_OVER_35" in " ".join(m.value for m in at.markdown)
    # live mode is off without secrets (CI has none; a local secrets file may exist)
    if not (Path(APP).parents[1] / ".streamlit" / "secrets.toml").exists():
        assert any("Live mode is off" in i.value for i in at.info)
