"""
Locust load test for URL Shortener.

Run with:
    locust -f tests/locustfile.py --headless -u 50 -r 10 -t 30s \
           --host http://localhost:8000 --html tests/load_test_report.html
"""

import random
import string

from locust import HttpUser, between, task


def _random_url() -> str:
    slug = "".join(random.choices(string.ascii_lowercase, k=12))
    return f"https://example.com/{slug}"


class LinkCreator(HttpUser):
    """Simulates users creating short links."""

    wait_time = between(0.1, 0.5)
    weight = 3

    @task
    def create_link(self):
        self.client.post(
            "/links/shorten",
            json={"original_url": _random_url()},
            name="POST /links/shorten",
        )


class LinkReader(HttpUser):
    """Simulates users following short links (redirect)."""

    wait_time = between(0.1, 0.3)
    weight = 7
    short_codes: list[str] = []

    def on_start(self):
        # Create a few links to read later
        for _ in range(5):
            resp = self.client.post(
                "/links/shorten",
                json={"original_url": _random_url()},
                name="POST /links/shorten [setup]",
            )
            if resp.status_code == 201:
                self.short_codes.append(resp.json()["short_code"])

    @task(5)
    def redirect_link(self):
        if not self.short_codes:
            return
        code = random.choice(self.short_codes)
        self.client.get(
            f"/{code}",
            name="GET /{short_code} (redirect)",
            allow_redirects=False,
        )

    @task(2)
    def get_stats(self):
        if not self.short_codes:
            return
        code = random.choice(self.short_codes)
        self.client.get(
            f"/links/{code}/stats",
            name="GET /links/{short_code}/stats",
        )

    @task(1)
    def search_link(self):
        self.client.get(
            "/links/search",
            params={"original_url": _random_url()},
            name="GET /links/search",
        )
