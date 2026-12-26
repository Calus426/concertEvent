"""Run: python -m unittest discover -s tests"""
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from common import load_settings, load_venues  # noqa: E402
from estimate_end_time import apply_estimates  # noqa: E402
from merge_events import merge  # noqa: E402
from validate_events import check_candidate, page_text, text_mentions, verify_sources  # noqa: E402

SETTINGS = load_settings()
VENUES = load_venues()
TODAY = date(2027, 1, 10)


def cand(**kw):
    base = {"name": "Some Artist World Tour", "name_zh": None, "category": "concert",
            "venue_id": "unifi-arena", "date": "2027-02-14", "door_time": None,
            "start_time": "20:00", "end_time": None, "status": "scheduled", "sold_out": None,
            "expected_attendance": None, "is_knockout": None, "notes_zh": None,
            "source_urls": ["https://tickets.example.my/event/1"]}
    base.update(kw)
    return base


class EstimateTests(unittest.TestCase):
    def test_concert_estimate(self):
        e = apply_estimates(cand(), SETTINGS)
        self.assertEqual(e["end_earliest"], "2027-02-14T22:30+08:00")
        self.assertEqual(e["end_latest"], "2027-02-14T23:30+08:00")
        self.assertEqual(e["pickup_start"], "2027-02-14T22:00+08:00")
        self.assertEqual(e["pickup_end"], "2027-02-15T00:00+08:00")

    def test_stadium_concert_is_major(self):
        e = apply_estimates(cand(venue_id="national-stadium"), SETTINGS)
        self.assertEqual(e["end_method"], "estimate:major_concert")
        self.assertEqual(e["end_latest"], "2027-02-15T00:00+08:00")

    def test_official_end_after_midnight(self):
        e = apply_estimates(cand(start_time="21:00", end_time="00:30"), SETTINGS)
        self.assertEqual(e["end_method"], "official")
        self.assertEqual(e["end_earliest"], "2027-02-15T00:30+08:00")

    def test_unknown_start_gives_no_estimate(self):
        e = apply_estimates(cand(start_time=None), SETTINGS)
        self.assertIsNone(e["end_earliest"])
        self.assertIsNone(e["pickup_start"])
        self.assertEqual(e["end_method"], "unknown")

    def test_knockout_football_longer(self):
        e = apply_estimates(cand(category="football", is_knockout=True, start_time="20:00"), SETTINGS)
        self.assertEqual(e["end_latest"], "2027-02-14T22:50+08:00")


class CandidateTests(unittest.TestCase):
    def test_good(self):
        self.assertEqual(check_candidate(cand(), VENUES, TODAY, 180), [])

    def test_bad_values(self):
        errs = check_candidate(cand(date="2027-13-01", start_time="8pm", venue_id="mitec",
                                    source_urls=["javascript:alert(1)"]), VENUES, TODAY, 180)
        self.assertEqual(len(errs), 4)

    def test_past_date_rejected(self):
        self.assertTrue(check_candidate(cand(date="2026-12-01"), VENUES, TODAY, 180))


class VerifyTests(unittest.TestCase):
    venue = VENUES["unifi-arena"]

    def test_date_formats(self):
        d = date(2027, 2, 14)
        for s in ["14 Feb 2027", "February 14th", "13 & 14 February", "14-15 Feb",
                  "14/02/2027", '"startDate":"2027-02-14T20:00"', "2月14日"]:
            self.assertTrue(text_mentions(page_text(f"<p>Axiata Arena {s}</p>"), self.venue, d)[1], s)
        self.assertFalse(text_mentions("axiata arena 4 feb 2027", self.venue, d)[1])

    def test_json_ld_is_kept(self):
        html = ('<script>junk 2027-05-08</script><script type="application/ld+json">'
                '{"startDate":"2027-05-08T20:00","location":{"name":"Unifi Arena Bukit Jalil"}}</script>')
        self.assertEqual(text_mentions(page_text(html), self.venue, date(2027, 5, 8)), (True, True))
        self.assertFalse(text_mentions(page_text("<script>2027-05-08 unifi arena</script>"),
                                       self.venue, date(2027, 5, 8))[1])

    def test_find_image_skips_logos_and_album_art(self):
        from validate_events import find_image
        page = '<meta property="og:image" content="{}">'
        self.assertEqual(find_image(page.format("/img/poster.jpg"), "https://t.my/e/1"),
                         "https://t.my/img/poster.jpg")
        self.assertIsNone(find_image(page.format("/static/favicon.png"), "https://t.my/e/1"))
        self.assertIsNone(find_image(page.format(
            "https://is1-ssl.mzstatic.com/image/thumb/x/800x800bb.jpg"), "https://www.shazam.com/e"))

    def test_verified(self):
        html = "<html><h1>Concert</h1><p>14 February 2027 at Axiata Arena, Bukit Jalil</p></html>"
        self.assertEqual(verify_sources(cand(), self.venue, lambda u: html), "verified")

    def test_wrong_page_rejected(self):
        self.assertIsNone(verify_sources(cand(), self.venue, lambda u: "<p>nothing here</p>"))

    def test_unreachable_needs_two_domains(self):
        self.assertIsNone(verify_sources(cand(), self.venue, lambda u: None))
        two = cand(source_urls=["https://a.my/x", "https://www.b.com/y"])
        self.assertEqual(verify_sources(two, self.venue, lambda u: None), "multi_source")


class MergeTests(unittest.TestCase):
    def accepted(self, **kw):
        c = cand(**kw)
        c["verification"] = "verified"
        return c

    def test_new_and_update_without_duplicates(self):
        events, ch = merge([], [self.accepted()], "t1", TODAY)
        self.assertEqual(len(events), 1)
        self.assertEqual(ch[0]["type"], "new")
        events, ch = merge(events, [self.accepted(name="SOME ARTIST World Tour 2027",
                                                  start_time="20:30")], "t2", TODAY)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["start_time"], "20:30")
        self.assertEqual(ch[0]["type"], "changed")

    def test_null_does_not_erase_known_value(self):
        events, _ = merge([], [self.accepted(end_time="23:00")], "t1", TODAY)
        events, ch = merge(events, [self.accepted(end_time=None)], "t2", TODAY)
        self.assertEqual(events[0]["end_time"], "23:00")
        self.assertEqual(ch, [])

    def test_not_found_is_not_deleted(self):
        events, _ = merge([], [self.accepted()], "t1", TODAY)
        events, _ = merge(events, [], "t2", TODAY)
        self.assertEqual(len(events), 1)

    def test_cancellation(self):
        events, _ = merge([], [self.accepted()], "t1", TODAY)
        events, _ = merge(events, [self.accepted(status="cancelled")], "t2", TODAY)
        self.assertEqual(events[0]["status"], "cancelled")

    def test_two_events_same_day_stay_separate(self):
        events, _ = merge([], [self.accepted(), self.accepted(name="Big Expo", start_time="10:00",
                                                              category="exhibition")], "t1", TODAY)
        self.assertEqual(len(events), 2)

    def test_demo_removed_and_old_pruned(self):
        old = {"id": "x", "name": "old", "venue_id": "unifi-arena", "date": "2026-10-01"}
        demo = {"id": "d", "demo": True, "name": "demo", "venue_id": "unifi-arena", "date": "2027-02-01"}
        events, _ = merge([old, demo], [], "t", TODAY)
        self.assertEqual(events, [])


if __name__ == "__main__":
    unittest.main()
