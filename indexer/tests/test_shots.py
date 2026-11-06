"""Screenshots in Catalyst Stratus: storing, the signed page link, serving and clearing."""
import io
import json
import unittest
from unittest import mock

import support

app_module = support.load_app()
shots = app_module.shots

BUCKET = "https://conduit-shots-development.zohostratus.com"
PNG = b"\x89PNG\r\n\x1a\nfakeimage"


class FakeStratus:
    """An in-memory bucket behind requests.put / requests.get as shots.py calls them."""

    def __init__(self):
        self.objects = {}
        self.deleted = []
        self.puts = []

    def key(self, url):
        return url[len(BUCKET) + 1:]

    def put(self, url, data=None, json=None, headers=None, params=None, timeout=None):
        if url.startswith(BUCKET):
            self.puts.append((self.key(url), dict(headers or {})))
            self.objects[self.key(url)] = (data, (headers or {}).get("Content-Type"))
            return support.Response(200)
        # Catalyst delete API
        self.deleted.append({"url": url, "params": params, "json": json, "headers": dict(headers or {})})
        return support.Response(200, {"status": "success"})

    def get(self, url, headers=None, timeout=None):
        k = self.key(url)
        if k not in self.objects:
            return support.Response(404)
        resp = support.Response(200)
        resp.content, ctype = self.objects[k]
        resp.headers = {"Content-Type": ctype}
        return resp


class ShotsTest(support.TestCase):
    def setUp(self):
        super().setUp()
        self.store = FakeStratus()
        for name in ("put", "get"):
            p = mock.patch.object(shots.requests, name, getattr(self.store, name))
            p.start()
            self.addCleanup(p.stop)
        self.cfg = {"url": BUCKET, "token": lambda: "tok", "ttl_days": 90, "project_id": "123"}

    def test_image_type(self):
        self.assertEqual(shots.image_type("a.PNG"), "image/png")
        self.assertEqual(shots.image_type("photo", "image/jpeg"), "image/jpeg")
        self.assertIsNone(shots.image_type("notes.txt", "text/plain"))
        self.assertIsNone(shots.image_type("page.svg", "image/svg+xml"))

    def test_safe_name(self):
        self.assertEqual(shots.safe_name("C:\\Users\\me\\Screen Shot #1.png"), "Screen-Shot-1.png")
        self.assertEqual(shots.safe_name("<>|"), "screenshot")

    def test_link_token_round_trip_and_tamper(self):
        token = shots.link_token("s3cret", "o123-handlers", "4567")
        self.assertEqual(shots.read_token("s3cret", token), (shots.folder("o123-handlers"), "4567"))
        self.assertIsNone(shots.read_token("other", token))
        fold, rec, sig = token.split(".")
        self.assertIsNone(shots.read_token("s3cret", f"{fold}.4568.{sig}"))
        self.assertIsNone(shots.read_token("s3cret", "../etc"))

    def test_add_lists_and_fetches(self):
        count = shots.add(self.cfg, "o1-handlers", "99", [("a.png", "image/png", PNG)])
        self.assertEqual(count, 1)
        count = shots.add(self.cfg, "o1-handlers", "99", [("b.jpg", "image/jpeg", b"jpeg")])
        self.assertEqual(count, 2)
        fold = shots.folder("o1-handlers")
        items = shots.listing(self.cfg, fold, "99")
        self.assertEqual([i["name"] for i in items], ["a.png", "b.jpg"])
        self.assertEqual(shots.fetch(self.cfg, fold, "99", 2)[0], b"jpeg")
        self.assertIsNone(shots.fetch(self.cfg, fold, "99", 3))
        self.assertEqual(json.loads(self.store.objects[f"{fold}/tickets.json"][0]), ["99"])
        # every object gets a time to live, and the project name never shows in a key
        _, headers = self.store.puts[0]
        self.assertEqual(headers["expires-after"], str(90 * 86400))
        self.assertTrue(all("handlers" not in k for k in self.store.objects))

    def test_add_stops_at_the_limit(self):
        files = [(f"{n}.png", "image/png", PNG) for n in range(shots.MAX_PER_TICKET + 5)]
        self.assertEqual(shots.add(self.cfg, "o1-x", "1", files), shots.MAX_PER_TICKET)

    def test_add_rejects_a_bad_record_id(self):
        with self.assertRaises(ValueError):
            shots.add(self.cfg, "o1-x", "../1", [("a.png", "image/png", PNG)])

    def test_clear_deletes_every_key(self):
        shots.add(self.cfg, "o1-x", "1", [("a.png", "image/png", PNG)])
        shots.add(self.cfg, "o1-x", "2", [("b.png", "image/png", PNG)])
        self.assertTrue(shots.clear(self.cfg, "o1-x"))
        sent = self.store.deleted[0]
        keys = {o["key"] for o in sent["json"]["objects"]}
        fold = shots.folder("o1-x")
        self.assertIn(f"{fold}/1/1-a.png", keys)
        self.assertIn(f"{fold}/2/list.json", keys)
        self.assertIn(f"{fold}/tickets.json", keys)
        self.assertEqual(sent["params"], {"bucket_name": "conduit-shots"})
        self.assertEqual(sent["headers"]["Environment"], "Development")
        self.assertIn("/project/123/", sent["url"])

    def test_clear_without_a_project_id_waits_for_expiry(self):
        self.cfg["project_id"] = ""
        shots.add(self.cfg, "o1-x", "1", [("a.png", "image/png", PNG)])
        self.assertFalse(shots.clear(self.cfg, "o1-x"))
        self.assertEqual(self.store.deleted, [])


class ShotsEndpointTest(ShotsTest):
    def setUp(self):
        super().setUp()
        p = mock.patch.dict(app_module.SHOTS, self.cfg)
        p.start()
        self.addCleanup(p.stop)
        self.client = app_module.app.test_client()

    def upload(self, files, secret=support.SECRET, namespace="handlers", record_id="77"):
        data = {"namespace": namespace, "record_id": record_id}
        # Flux sends every image under the same field name
        data["files"] = [(io.BytesIO(body), name) for name, body in files]
        return self.client.post("/shots/add", data=data, content_type="multipart/form-data",
                                headers={"X-Conduit-Secret": secret})

    def test_needs_the_secret(self):
        self.assertEqual(self.upload([("a.png", PNG)], secret="wrong").status_code, 401)

    def test_off_without_a_bucket(self):
        with mock.patch.dict(app_module.SHOTS, {"url": ""}):
            self.assertEqual(self.upload([("a.png", PNG)]).status_code, 503)

    def test_rejects_non_images_and_bad_input(self):
        self.assertEqual(self.upload([("notes.txt", b"hello")]).status_code, 400)
        self.assertEqual(self.upload([("a.png", PNG)], namespace="Bad Name").status_code, 400)
        self.assertEqual(self.upload([("a.png", PNG)], record_id="12a").status_code, 400)

    def test_upload_then_view(self):
        resp = self.upload([("one.png", PNG), ("two.txt", b"x")])
        self.assertEqual(resp.status_code, 200)
        body = resp.get_json()
        self.assertEqual(body["count"], 1)
        self.assertEqual(body["skipped"], ["two.txt"])
        path = body["url"].split("://", 1)[1].split("/", 1)[1]
        page = self.client.get("/" + path)
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"one.png", page.data)
        image = self.client.get("/" + path + "/1")
        self.assertEqual(image.status_code, 200)
        self.assertEqual(image.data, PNG)
        self.assertEqual(image.mimetype, "image/png")
        self.assertEqual(self.client.get("/" + path + "/2").status_code, 404)

    def test_names_are_escaped_on_the_page(self):
        body = self.upload([('<script>x</script>.png', PNG)]).get_json()
        path = body["url"].split("://", 1)[1].split("/", 1)[1]
        page = self.client.get("/" + path).data
        self.assertNotIn(b"<script>x", page)

    def test_a_changed_link_is_refused(self):
        body = self.upload([("one.png", PNG)]).get_json()
        token = body["url"].rsplit("/", 1)[1]
        fold, rec, sig = token.split(".")
        self.assertEqual(self.client.get(f"/shots/{fold}.78.{sig}").status_code, 404)

    def test_sweeping_tickets_deletes_the_screenshots(self):
        self.upload([("one.png", PNG)])
        with mock.patch.object(app_module.tickets, "forget", return_value=True):
            resp = self.client.post("/tickets/clear", json={"namespace": "handlers"},
                                    headers={"X-Conduit-Secret": support.SECRET})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(self.store.deleted), 1)

    def test_health_reports_screenshots(self):
        self.assertEqual(self.client.get("/").get_json()["screenshots"], "on")


if __name__ == "__main__":
    unittest.main()
