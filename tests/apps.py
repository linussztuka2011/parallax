"""Browser tests for the 3D viewer, the library and the web-app example."""
import functools
import tempfile
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright

from smoke import QuietHandler

# Drive handPointer with a stand-in for the camera, so that clicks are repeatable.
POINTER = """async () => {
  const { handPointer } = await import('/lib/hand-pointer.js');
  const on = {}, input = { on: (t, f) => (on[t] ??= []).push(f) };
  const send = (t, ...a) => (on[t] || []).forEach(f => f(...a));
  handPointer(input);
  const centre = id => { const r = document.getElementById(id).getBoundingClientRect();
    return { x: (r.x + r.width / 2) / (innerWidth - 1), y: (r.y + r.height / 2) / (innerHeight - 1) }; };
  const hand = { id: 9, pose: 'pinch', grabbing: true, dx: 0, dy: 0, ...centre('plus') };
  const count = () => document.getElementById('count').textContent;
  const out = [];
  send('grabstart', hand); send('grabend', { ...hand, grabbing: false }, {}); out.push(count());
  send('grabstart', hand); send('grabend', { ...hand, grabbing: false }, { lost: true }); out.push(count());
  send('grabstart', hand); send('grabend', { ...hand, grabbing: false, x: 0.02, y: 0.9 }, {}); out.push(count());
  send('move', { ...hand, grabbing: false, pose: 'two', dy: -0.1, ...centre('list') });
  out.push(document.getElementById('list').scrollTop > 0);
  send('lost', hand); out.push(document.querySelectorAll('.hand-cursor').length);
  return out;
}"""

OBJ = "v 0 0 0\nv 40 0 0\nv 0 40 0\nv 0 0 40\nf 1 3 2\nf 1 2 4\nf 1 4 3\nf 2 3 4\n"


def open_page(browser, url, errors):
    page = browser.new_page(viewport={"width": 1100, "height": 660})
    page.set_default_timeout(60000)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(url, wait_until="load")
    return page


def main():
    root = Path(__file__).resolve().parents[1]
    handler = functools.partial(QuietHandler, directory=str(root))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server, tempfile.TemporaryDirectory() as tmp:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        origin = "http://127.0.0.1:" + str(server.server_port)
        model = Path(tmp, "part.obj")
        model.write_text(OBJ)
        broken = Path(tmp, "broken.glb")
        broken.write_bytes(b"not a model")
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(channel="chrome", headless=True, args=[
                    "--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream",
                    "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
                errors = []

                page = open_page(browser, origin + "/viewer.html", errors)
                page.wait_for_function("window.__viewer?.model")
                page.set_input_files("#file", str(model))
                page.wait_for_function("document.querySelector('#status').textContent === 'part.obj'")
                page.set_input_files("#file", str(broken))
                page.wait_for_function("document.querySelector('#status').textContent.startsWith('Could not open')")
                before = page.evaluate("window.__viewer.stage.quaternion.y")
                page.mouse.move(550, 330)
                page.mouse.down()
                page.mouse.move(750, 330)
                page.mouse.up()
                assert page.evaluate("window.__viewer.stage.quaternion.y") != before
                page.mouse.move(1000, 300)
                page.wait_for_function("window.__viewer.eye.x > 100")
                page.click("#start")
                page.wait_for_function("window.__viewer.input.running")
                page.click("#start")
                page.wait_for_function("!window.__viewer.input.running && !window.__viewer.input.video")
                page.close()
                print("viewer.html OK", flush=True)

                page = open_page(browser, origin + "/examples/web-app.html", errors)
                page.wait_for_function("window.__demo")
                result = page.evaluate(POINTER)
                assert result == ["1", "1", "1", True, 0], result
                page.click("#plus")                       # the real mouse reaches it too
                assert page.text_content("#count") == "2"
                page.click("#start")
                page.wait_for_function("window.__demo.input.running")
                page.close()
                print("examples/web-app.html OK", flush=True)

                assert not errors, errors
                browser.close()
        finally:
            server.shutdown()


if __name__ == "__main__":
    main()
