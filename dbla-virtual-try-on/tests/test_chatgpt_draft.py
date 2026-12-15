import pytest

from app.chrome_connection import chrome_path
from app.generators.chatgpt_web import (
    _draft_page,
    _existing_draft_is_ready,
    _fill_composer,
)


def test_draft_waits_for_ordered_uploads_and_is_reusable(tmp_path):
    playwright_api = pytest.importorskip("playwright.sync_api")
    chrome = chrome_path()
    if chrome is None:
        pytest.skip("Chrome is required to test the browser draft")

    with playwright_api.sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=str(chrome), headless=True)
        context = browser.new_context(viewport={"width": 800, "height": 600})
        context.route("https://chatgpt.com/**", lambda route: route.fulfill(content_type="text/html", body="""
            <form>
              <textarea id="prompt-textarea"></textarea>
              <input type="file" accept="image/*">
              <button type="button" data-testid="send-button" disabled>Send</button>
            </form>
            <script>
              let count = 0;
              document.querySelector('input').onchange = ({target}) => {
                const file = target.files[0];
                setTimeout(() => {
                  const chip = document.createElement('span');
                  chip.textContent = file.name;
                  document.querySelector('form').append(chip);
                  if (++count === 2) document.querySelector('button').disabled = false;
                }, 200);
              };
            </script>
        """))
        page = context.new_page()
        page.goto("https://chatgpt.com/")
        page.evaluate("sessionStorage.setItem('dbla-waiting-draft', 'job')")
        assert _draft_page(context, "job") == (page, "waiting")
        files = [tmp_path / name for name in ("001-back.JPG", "002-lace.png")]
        for file in files:
            file.write_bytes(b"fixture")
        prompt = "Keep the neckline.\nUse the reference names exactly."
        result = {"attached": 0}
        _fill_composer(page, prompt, files, result)
        assert result["prepared"] and result["attached"] == 2
        assert page.locator("form span").all_text_contents() == [file.name for file in files]
        page.evaluate("sessionStorage.setItem('dbla-ready-draft', 'job')")
        assert _draft_page(context, "job") == (page, "ready")
        assert _existing_draft_is_ready(page, prompt, files)
        page.locator("form span").last.evaluate("(chip) => chip.remove()")
        assert not _existing_draft_is_ready(page, prompt, files)
        assert _draft_page(context, "another-job")[0] != page
        browser.close()
