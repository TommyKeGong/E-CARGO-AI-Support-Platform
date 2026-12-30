"""Optional real-browser acceptance of built local assets. Requires installed Playwright/Chromium.

No external network, website, model, document or account. Build folders passed explicitly.
"""
import argparse
import contextlib
import functools
import http.server
import json
import pathlib
import threading

from playwright.sync_api import sync_playwright


class StaticHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *_args):
        pass

    def do_GET(self):
        if self.path.split("?")[0] == "/api/health":
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"status":"ok"}')
            return
        if self.path.split("?")[0] in ("/connect-your-ai", "/connect-your-ai/",
                                       "/advisor-demo", "/advisor-workspace"):
            self.path = "/index.html"
        super().do_GET()


@contextlib.contextmanager
def serve(path):
    handler = functools.partial(StaticHandler, directory=str(path))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def trial(args):
    with serve(args.candidate) as candidate, serve(args.default) as default,             serve(args.cloudflare) as cloudflare, serve(args.advisor) as advisor, sync_playwright() as p:
        browser = p.chromium.launch(executable_path=args.chromium, headless=True,
                                    args=["--disable-dev-shm-usage"])
        context = browser.new_context(viewport={"width": 1440, "height": 920},
                                      device_scale_factor=1, reduced_motion="reduce")
        external = []
        errors = []
        allowed = (candidate, default, cloudflare, advisor)
        def allow_only_local(route):
            if any(route.request.url.startswith(u + "/") for u in allowed):
                route.continue_()
            else:
                external.append(route.request.url.split(":", 1)[0])
                route.abort()
        context.route("**/*", allow_only_local)
        page = context.new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(candidate + "/")
        page.get_by_role("link", name="Connect your AI (opens setup preview in a new tab)").wait_for()
        page.locator("textarea").fill("Unsent fictional research question")
        with page.expect_popup() as event:
            page.get_by_role("link", name="Connect your AI (opens setup preview in a new tab)").click()
        guide = event.value
        guide.on("pageerror", lambda e: errors.append(str(e)))
        guide.get_by_role("heading", name="Connect your AI").wait_for()
        assert guide.url == candidate + "/connect-your-ai"
        assert page.locator("textarea").input_value() == "Unsent fictional research question"
        assert guide.get_by_text("Fictional test verified", exact=True).is_visible()
        assert guide.get_by_text("Not available yet", exact=True).is_visible()
        assert guide.get_by_text("No E-CARGO model API key", exact=True).is_visible()
        assert guide.locator("form,input,textarea").count() == 0
        guide.get_by_role("link", name="Read local setup guide").wait_for()
        assert guide.get_by_role("link", name="Read local setup guide").get_attribute("href").endswith("mcp-reviewed-fictional-host.md#portable-reviewed-owner-bundle-december-30")
        assert guide.get_by_role("link", name="View remote requirements").get_attribute("href").endswith("mcp-first-connection.md#before-inviting-someone-in-chatgpt-or-claude")
        guide.screenshot(path=str(args.out / "onboarding-desktop-light.png"), full_page=True)
        guide.get_by_role("button", name="Switch to dark mode").click()
        assert guide.locator("main").get_attribute("data-theme") == "dark"
        guide.reload()
        guide.get_by_role("heading", name="Connect your AI").wait_for()
        assert guide.locator("main").get_attribute("data-theme") == "dark"
        guide.screenshot(path=str(args.out / "onboarding-desktop-dark.png"), full_page=True)
        guide.get_by_role("button", name="Switch to light mode").click()
        guide.set_viewport_size({"width": 390, "height": 844})
        assert guide.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        assert guide.locator(".mcp-options").evaluate("(node) => getComputedStyle(node).gridTemplateColumns.split(' ').length") == 1
        guide.screenshot(path=str(args.out / "onboarding-mobile-light.png"), full_page=True)
        guide_requests = []
        guide.on("request", lambda req: guide_requests.append(req.url))
        guide.goto(candidate + "/connect-your-ai/")
        guide.get_by_role("heading", name="Connect your AI").wait_for()
        assert not any("/api/" in url for url in guide_requests)
        checks = ["explicit preview navigation", "draft preserved in original tab", "statuses",
                  "no form/input", "local guide", "remote requirements", "dark theme persists",
                  "390px mobile no overflow", "trailing-slash route with no API requests"]
        for base in (default, cloudflare):
            page.goto(base + "/")
            page.get_by_role("heading", name="Explore E-CARGO and RBC research").wait_for()
            assert page.get_by_role("link", name="Connect your AI (opens setup preview in a new tab)").count() == 0
            page.goto(base + "/connect-your-ai")
            page.get_by_role("heading", name="Explore E-CARGO and RBC research").wait_for()
            assert page.get_by_role("heading", name="Connect your AI").count() == 0
            checks.append("MCP absent from ordinary build home and pathname")
        page.goto(advisor + "/")
        page.get_by_role("link", name="Solution Advisor", exact=True).wait_for()
        assert page.get_by_role("link", name="View examples", exact=True).is_visible()
        assert page.get_by_role("link", name="Connect your AI (opens setup preview in a new tab)").count() == 0
        checks.append("separate Advisor mode preserved")
        assert not external and not errors
        checks.append("no external requests or page errors")
        browser.close()
    return {"checks": checks, "passed": len(checks), "external_requests": len(external),
            "page_errors": len(errors), "scope": "locally served static builds and fictional health stub; no live site or authenticated host"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("candidate", "default", "cloudflare", "advisor", "out"):
        parser.add_argument("--" + name, type=pathlib.Path, required=True)
    parser.add_argument("--chromium", required=True)
    arguments = parser.parse_args()
    arguments.out.mkdir(parents=True, exist_ok=True)
    result = trial(arguments)
    (arguments.out / "browser-observed.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
