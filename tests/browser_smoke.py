"""Run against a disposable running instance; creates a test account and project."""

import os
from pathlib import Path
from uuid import uuid4

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]


def run():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            channel=None if os.getenv("CHROME_PATH") else "chrome",
            executable_path=os.getenv("CHROME_PATH"),
        )
        page = browser.new_page(viewport={"width": 1350, "height": 900})
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto("http://127.0.0.1:5173")
        page.get_by_role("link", name="Create an account").click()
        email = f"smoke-{uuid4().hex[:10]}@example.com"
        page.get_by_label("Full name").fill("Test Operator")
        page.get_by_label("Email address").fill(email)
        page.get_by_label("Password", exact=True).fill("test-long-passphrase")
        page.get_by_role("button", name="Create account").click()
        expect(page.get_by_role("heading", name="Dashboard")).to_be_visible()
        page.get_by_role("link", name="Connect database").click()
        page.get_by_role("button", name="SQLite", exact=True).click()
        page.get_by_label("Connection name").fill("Campus sample")
        page.get_by_label("SQLite file under configured source folder").fill(
            "education/education.sqlite"
        )
        page.get_by_role("button", name="Test connection", exact=True).click()
        expect(page.get_by_text("Connection successful.")).to_be_visible()
        page.get_by_role("button", name="Save connection").click()
        page.get_by_role("button", name="Schema & import").click()
        page.get_by_role("checkbox", name="students", exact=True).check()
        page.get_by_role("button", name="Import selection").click()
        expect(page.get_by_text("Snapshot saved.")).to_be_visible()
        page.get_by_role("link", name="Documents", exact=True).click()
        page.locator('input[type="file"]').set_input_files(
            [
                ROOT / "sample_data/education" / ("source-brief." + ext)
                for ext in ("pdf", "docx")
            ]
        )
        expect(page.get_by_text("2 files")).to_be_visible(timeout=30000)
        expect(page.locator(".source-row .completed")).to_have_count(2)
        page.get_by_role("button", name="Preview", exact=True).first.click()
        expect(page.locator(".preview")).to_contain_text("CS101")
        page.locator(".source-row").filter(has_text="source-brief.pdf").get_by_role(
            "button", name="Preview"
        ).click()
        page.get_by_role("button", name="Original", exact=True).click()
        expect(page.get_by_alt_text("First page of the PDF")).to_be_visible()
        page.get_by_role("link", name="Activity logs").click()
        expect(page.locator(".event")).to_have_count(3)
        page.get_by_role("link", name="Workspaces", exact=True).click()
        page.get_by_label("Workspace name").fill("Second workspace")
        page.get_by_role("button", name="Create", exact=True).click()
        expect(
            page.get_by_label("Active workspace").locator("option:checked")
        ).to_have_text("Second workspace")
        page.get_by_role("link", name="Dashboard").click()
        expect(page.locator(".metric strong")).to_have_text(["0", "0", "0", "0"])
        page.get_by_role("link", name="Settings", exact=True).click()
        page.get_by_label("Records per table").fill("42")
        page.get_by_role("button", name="Save defaults").click()
        expect(page.get_by_text("Processing defaults saved.")).to_be_visible()
        page.get_by_role("button", name="Toggle theme").click()
        page.reload()
        expect(page.get_by_label("Records per table")).to_have_value("42")
        expect(page.locator("html")).to_have_attribute("data-theme", "light")
        page.set_viewport_size({"width": 390, "height": 844})
        page.get_by_role("button", name="Toggle sidebar").click()
        page.get_by_role("link", name="Dashboard").click()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.get_by_role("button", name="Toggle sidebar").click()
        page.get_by_role("button", name="Sign out").click()
        expect(page.get_by_role("button", name="Sign in")).to_be_visible()
        page.get_by_label("Email address").fill(email)
        page.get_by_label("Password", exact=True).fill("test-long-passphrase")
        page.get_by_role("button", name="Sign in").click()
        expect(page.get_by_role("heading", name="Dashboard")).to_be_visible()
        assert not errors, errors
        browser.close()
        print(
            "Browser workflow passed: registration, connection, schema, import, upload, preview, activity, workspace isolation, settings, responsive layout, logout and login."
        )


if __name__ == "__main__":
    run()
