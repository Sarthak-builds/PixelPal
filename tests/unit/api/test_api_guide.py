"""Guide page and app shell (sidebar, theme toggle). The guide is static text; no data is read."""

import re

from fastapi.testclient import TestClient

STEPS = ["init", "scan", "index", "consolidate", "ask", "correct"]


def test_guide_lists_the_process_steps_in_order_when_page_opens(client: TestClient) -> None:
    html = client.get("/guide").text
    positions = [html.index(f'id="step-{name}"') for name in STEPS]
    assert positions == sorted(positions)


def test_guide_shows_one_command_per_step_when_page_opens(client: TestClient) -> None:
    html = client.get("/guide").text
    commands = re.findall(r"<code>(uv run pp [a-z]+)", html)
    assert commands == [
        f"uv run pp {name}" for name in ("init", "scan", "index", "consolidate", "ask", "review")
    ]


def test_sidebar_marks_current_page_when_on_guide(client: TestClient) -> None:
    html = client.get("/guide").text
    assert re.search(r'href="/guide"[^>]*aria-current="page"', html)


def test_theme_toggle_has_three_choices_when_any_page_opens(client: TestClient) -> None:
    html = client.get("/").text
    assert re.findall(r'data-theme-choice="(system|light|dark)"', html) == [
        "system",
        "light",
        "dark",
    ]


def test_theme_script_loads_before_styles_paint_when_page_opens(client: TestClient) -> None:
    html = client.get("/").text
    # CSP blocks inline scripts, so the early theme script is a file in <head>.
    assert html.index("/static/theme.js") < html.index("/static/app.css")


def test_guide_names_every_pipeline_step_in_order_when_page_opens(client: TestClient) -> None:
    from pixelpal.api.stages import PIPELINE

    html = client.get("/guide").text.partition('class="processing"')[2]
    positions = [html.index(f"<b>{stage.name}</b>") for stage in PIPELINE]
    assert positions == sorted(positions)


def test_jobs_page_shows_step_names_when_page_opens(client: TestClient) -> None:
    assert "Face Grouping" in client.get("/jobs").text
