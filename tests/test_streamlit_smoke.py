from streamlit.testing.v1 import AppTest


def test_streamlit_overview_executes_without_exception():
    app = AppTest.from_file("dashboard/app.py", default_timeout=30).run()
    assert not app.exception, [item.message for item in app.exception]
    assert any("Geopolitical Knowledge Engine" in item.value for item in app.title)


def test_streamlit_knowledge_graph_page_executes_without_exception():
    app = AppTest.from_file(
        "dashboard/pages/01_knowledge_graph.py", default_timeout=30
    ).run()
    assert not app.exception, [item.message for item in app.exception]
    assert any("Knowledge Graph Explorer" in item.value for item in app.title)


def test_streamlit_analysis_status_page_executes_without_exception():
    app = AppTest.from_file(
        "dashboard/pages/02_analysis_status.py", default_timeout=30
    ).run()
    assert not app.exception, [item.message for item in app.exception]
    assert any("LLM Analysis Status" in item.value for item in app.title)
