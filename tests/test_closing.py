import unittest

from app.domain.contracts import POLICY, OTHER_POLICY
from tests.support import CatalogCase, PUBLISHER


class ClosingOperationTests(CatalogCase):
    def setUp(self):
        super().setUp()
        self.seed()

    def payload(self, reviews=()):
        return {"batch": "closing-fixture", "batch_clips": ["OH-A", "OH-B", "OH-L", "OH-W"],
                "batch_version": 1, "rankings": {"old": POLICY, "new": OTHER_POLICY},
                "reviews": list(reviews)}

    def operate(self, payload, key="close-1"):
        generation = self.catalog.status()["generation"]
        return self.catalog.edit(PUBLISHER, "operate", {
            "command": "close-ranking", "expected_generation": generation, "payload": payload}, key)

    def pair(self, one, two):
        return {"pair": [[one, 1], [two, 1]], "decision": "duplicate"}

    def test_closing_ranking_is_a_known_operation(self):
        server = self.catalog.profile()
        self.assertIn("close-ranking", server["operations"])

    def test_ballot_reports_both_rankings_without_bumping_generation(self):
        result = self.operate(self.payload([self.pair("OH-A", "OH-L")]))
        votes = result["response"]["votes"]
        self.assertEqual(set(votes), {"old", "new"})
        self.assertEqual(votes["old"]["segments"]["OH-A"], 1)
        self.assertEqual(votes["old"]["segments"]["OH-W"], 0)
        self.assertEqual(result["generation"], self.catalog.status()["generation"])

    def test_retrying_the_original_batch_adds_no_votes(self):
        payload = self.payload([self.pair("OH-A", "OH-L")])
        first = self.operate(payload, "close-a")
        again = self.operate(payload, "close-b")
        self.assertEqual(first["response"]["votes"], again["response"]["votes"])
        self.assertEqual(first["response"]["winner"], again["response"]["winner"])

    def test_same_key_replays_the_original_response(self):
        payload = self.payload([self.pair("OH-A", "OH-L")])
        first = self.operate(payload, "close-shared")
        replay = self.operate(payload, "close-shared")
        self.assertEqual(first, replay)

    def test_late_review_is_attributed_to_the_trial_version(self):
        on_time = self.operate(self.payload())
        late = self.operate({**self.payload(), "late_reviews": [self.pair("OH-A", "OH-L")]}, "close-late")
        self.assertEqual(late["response"]["votes"]["old"]["segments"]["OH-A"], 1)
        self.assertEqual(late["response"]["late_reviews"][0][1], "duplicate")
        self.assertEqual(on_time["response"]["late_reviews"], [])

    def test_unknown_batch_clip_is_rejected(self):
        payload = {**self.payload(), "batch_clips": ["OH-A", "OH-Z"]}
        with self.assertRaises(Exception):
            self.operate(payload, "close-missing")


if __name__ == "__main__":
    unittest.main()
