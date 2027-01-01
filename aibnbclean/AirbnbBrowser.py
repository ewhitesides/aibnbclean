# ruff: noqa: N999

import subprocess
import sys

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Page, sync_playwright


class AirbnbBrowser:
    def __init__(self, headless: bool, user_data_dir: str):
        self.headless = headless
        self.user_data_dir = user_data_dir
        self.playwright = None
        self.context = None

    def _launch_context(self):
        assert self.playwright is not None
        return self.playwright.chromium.launch_persistent_context(
            user_data_dir=self.user_data_dir,
            headless=self.headless,
            args=[
                "--start-maximized",
                "--disable-session-crashed-bubble",
                "--hide-crash-restore-bubble",
                "--disable-infobars",
                "--disable-notifications",
            ],
        )

    def __enter__(self):
        self.playwright = sync_playwright().start()
        try:
            try:
                self.context = self._launch_context()
            except PlaywrightError as e:
                if "Executable doesn't exist" not in str(e):
                    raise
                print("Playwright Chromium binary missing; installing...")
                subprocess.run(
                    [sys.executable, "-m", "playwright", "install", "chromium"],
                    check=True,
                )
                self.context = self._launch_context()
        except Exception:
            self.playwright.stop()
            self.playwright = None
            raise
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if self.context:
            self.context.close()
        if self.playwright:
            self.playwright.stop()

    def get_new_page(self) -> Page:
        # Contexts provide isolation without the overhead of a new browser process
        if not self.context:
            raise RuntimeError(
                "browser context not initialized. Use 'with' statement or call __enter__"
            )
        context = self.context
        return context.new_page()

    def is_logged_in(self) -> bool:
        page = self.get_new_page()
        page.goto("https://www.airbnb.com/hosting")
        logged_in = "login" not in page.url
        page.close()  # Cleanup the specific page/context
        return logged_in

    def login(self):
        page = self.get_new_page()
        page.goto("https://www.airbnb.com/login?redirect_url=%2Fhosting")
        print("login to airbnb in the opened browser window")
        page.wait_for_url("https://www.airbnb.com/hosting", timeout=0)
        print("login successful, closing browser")
        page.close()  # Cleanup the specific page/context
