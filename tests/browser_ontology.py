"""Chrome workflow against a disposable running local application; starts with real imported sources."""

import os
from pathlib import Path
from uuid import uuid4
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]


def run():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            channel=None if os.getenv("CHROME_PATH") else "chrome",
            executable_path=os.getenv("CHROME_PATH"),
        )
        page = browser.new_page(viewport={"width": 1440, "height": 960})
        errors = []
        page.on("pageerror", lambda err: errors.append(str(err)))
        api = "http://127.0.0.1:5173/api"
        req = page.context.request
        assert req.post(
            api + "/auth/register",
            data={
                "email": uuid4().hex + "@example.com",
                "name": "Studio reviewer",
                "password": "studio-passphrase",
            },
        ).ok
        wid = req.get(api + "/workspaces").json()[0]["id"]
        base = api + "/workspaces/" + wid
        source = req.post(
            base + "/connections",
            data={
                "name": "Order database",
                "kind": "sqlite",
                "path": "ecommerce/ecommerce.sqlite",
            },
        ).json()
        assert (
            req.post(
                base + "/connections/" + source["id"] + "/import",
                data={"tables": ["orders", "products"]},
            ).json()["status"]
            == "completed"
        )
        raw = (ROOT / "sample_data/ecommerce/order-policy.md").read_bytes()
        assert (
            req.post(
                base + "/documents",
                multipart={
                    "files": {
                        "name": "order-policy.md",
                        "mimeType": "text/markdown",
                        "buffer": raw,
                    }
                },
            ).json()[0]["status"]
            == "completed"
        )
        page.goto("http://127.0.0.1:5173/studio")
        page.get_by_role("button", name="New ontology").click()
        page.get_by_label("Ontology name").fill("Commerce semantics")
        page.get_by_role("checkbox", name="Order database").check()
        page.get_by_role("checkbox", name="order-policy.md").check()
        page.get_by_label("Workload questions", exact=False).fill(
            "How is order volume calculated?"
        )
        page.get_by_role("button", name="Start generation").click()
        page.get_by_label("Search semantics").fill("Ordered units")
        page.get_by_role("button", name="Order volume", exact=False).first.click()
        expect(page.locator(".inspector")).to_contain_text("Ordered units")
        expect(page.locator(".inspector")).to_contain_text("Order volume rule")
        page.get_by_role("button", name="Validation", exact=True).click()
        expect(page.get_by_text("Structure valid", exact=True)).to_be_visible()
        page.get_by_role("button", name="Check RDF projection").click()
        expect(
            page.get_by_text("RDF projection conforms to SHACL shapes.")
        ).to_be_visible(timeout=15000)
        page.get_by_role("button", name="Versions", exact=True).click()
        page.get_by_role("checkbox", name="I reviewed", exact=False).check()
        page.get_by_role("button", name="Publish version").click()
        expect(page.get_by_role("heading", name="ontology_v0")).to_be_visible()
        with page.expect_download() as event:
            page.get_by_role("link", name="TTL", exact=True).click()
        assert event.value.suggested_filename.endswith(".ttl")
        page.get_by_role("button", name="Create draft").click()
        page.get_by_role("button", name="Content", exact=True).click()
        page.get_by_label("Search semantics").fill("Ordered units")
        page.get_by_role("button", name="Order volume", exact=False).first.click()
        page.get_by_role("button", name="Approve", exact=True).click()
        expect(page.get_by_text("Review saved.")).to_be_visible()
        page.get_by_role("button", name="Versions", exact=True).click()
        page.get_by_role("button", name="Submit candidate").click()
        page.get_by_role("checkbox", name="I reviewed", exact=False).check()
        page.get_by_role("button", name="Publish version").click()
        expect(page.get_by_role("heading", name="ontology_v1")).to_be_visible()
        page.get_by_role("button", name="Compare", exact=True).click()
        expect(page.locator("pre")).to_contain_text("modified")
        page.get_by_role("button", name="ontology_v0", exact=False).click()
        page.once("dialog", lambda d: d.accept())
        page.get_by_role("button", name="Activate this version").click()
        expect(page.get_by_text("Active version updated.")).to_be_visible()
        page.get_by_role("link", name="Validation Center").click()
        expect(page.get_by_role("heading", name="Validation findings")).to_be_visible()
        page.get_by_role("link", name="Ontology Explorer").click()
        expect(page.locator(".cy-host canvas").first).to_be_visible()
        for mode in [
            "Concept graph",
            "Source mapping",
            "Evidence graph",
            "Semantic graph",
        ]:
            page.get_by_role("button", name=mode, exact=True).click()
            expect(page.get_by_role("heading", name=mode, exact=True)).to_be_visible()
        page.get_by_label("Find a node").fill("Order volume")
        page.get_by_role("button", name="Order volume · Term", exact=True).click()
        expect(page.locator(".inspector")).to_contain_text("Ordered units")
        page.get_by_role("link", name="Ontology Editor").click()
        page.get_by_label("Record name").fill("Reviewed definition")
        page.get_by_label("Definition", exact=True).fill(
            "Reviewer-authored definition for the test."
        )
        page.locator(".ref-picker button").first.click()
        page.get_by_role("button", name="Save to draft").click()
        expect(page.get_by_role("heading", name="Draft review")).to_be_visible()
        page.get_by_role("link", name="Query Playground").click()
        page.get_by_label("Question", exact=True).fill("What is order volume?")
        page.get_by_text("Grounding options").click()
        page.get_by_label("Allow proposed interpretations").check()
        page.get_by_role("button", name="Run question").click()
        expect(page.get_by_text("Order volume — 5", exact=True)).to_be_visible(
            timeout=18000
        )
        page.get_by_text("Task feedback · 0").click()
        page.get_by_role("button", name="Save feedback").click()
        expect(page.get_by_text("Feedback recorded.", exact=True)).to_be_visible()
        page.get_by_role("button", name="SPARQL", exact=True).click()
        page.get_by_role("button", name="Execute query").click()
        expect(page.locator(".result-table td").first).to_be_visible()
        page.get_by_role("button", name="Cypher", exact=True).click()
        expect(page.get_by_role("button", name="Execute query")).to_be_disabled()
        page.get_by_role("link", name="Task trajectories").click()
        expect(page.get_by_text("completed", exact=False).first).to_be_visible()
        page.get_by_role("link", name="MCP Integration", exact=True).click()
        page.get_by_role("button", name="Tool playground").click()
        page.get_by_label("Search query", exact=True).fill("Order volume")
        page.get_by_role("button", name="Invoke tool").click()
        expect(page.locator("pre")).to_contain_text("Order volume", timeout=15000)
        page.get_by_role("link", name="Evolution Center").click()
        page.get_by_role("button", name="Start evolution").click()
        expect(
            page.get_by_role("heading", name="Freeze evaluation conditions")
        ).to_be_visible()
        assert not errors, errors
        browser.close()
        print(
            "Ontology Studio browser workflow passed, including version history, graph exploration, draft editing, live queries, feedback and SPARQL."
        )


if __name__ == "__main__":
    run()
