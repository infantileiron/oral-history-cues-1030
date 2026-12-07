import unittest

from app.decide import canonical, determinations, summarize
from app.errors import Conflict


def segment(top=None, version=1):
    return {"version": version,
            "top": None if top is None else {"id": top, "version": version}}


def trial(picks):
    return {key: segment(value) for key, value in picks.items()}


SEED_OLD = trial({"OH-A": "OH-L", "OH-B": "OH-A", "OH-L": "OH-A", "OH-W": None})
SEED_NEW = trial({"OH-A": "OH-L", "OH-B": None, "OH-L": "OH-A", "OH-W": None})


def pair(one, two, version=1):
    return [[one, version], [two, version]]


def review(one, two, decision="duplicate"):
    return {"pair": pair(one, two), "decision": decision}


class ClosingBallotTests(unittest.TestCase):
    def ballot(self, old=SEED_OLD, new=SEED_NEW, reviews=(), late=()):
        return summarize("closing", old, new, list(reviews), list(late))

    def test_same_batch_whoever_has_the_top_confirmed_duplicate_gets_the_vote(self):
        result = self.ballot(reviews=[review("OH-A", "OH-B")])
        self.assertEqual(result["votes"]["old"]["segments"]["OH-B"], 1)
        # New never found OH-B's top at all, so it records zero votes for it.
        self.assertEqual(result["votes"]["new"]["segments"]["OH-B"], 0)
        self.assertEqual(result["votes"]["new"]["segments"]["OH-W"], 0)

    def test_forward_and_reverse_share_one_determination_even_if_both_select_it(self):
        # OH-A and OH-L both pick each other; both get the same pair's vote once.
        result = self.ballot(reviews=[review("OH-A", "OH-L")])
        self.assertEqual(result["votes"]["old"]["segments"]["OH-A"], 1)
        self.assertEqual(result["votes"]["old"]["segments"]["OH-L"], 1)
        # Duplicate review records in both directions collapse to one decision.
        collapsed = determinations([review("OH-A", "OH-L"), review("OH-L", "OH-A")])
        self.assertEqual(collapsed[canonical(pair("OH-A", "OH-L"))], "duplicate")

    def test_not_found_records_zero_not_a_negative(self):
        result = self.ballot(reviews=[review("OH-A", "OH-L")])
        self.assertEqual(result["votes"]["new"]["segments"]["OH-B"], 0)

    def test_independent_pair_is_not_a_vote_and_stays_remaining(self):
        result = self.ballot(reviews=[review("OH-A", "OH-L", "independent")])
        self.assertEqual(result["votes"]["old"]["segments"]["OH-A"], 0)
        remaining = {tuple(map(tuple, entry[0])) for entry in result["remaining_pairs"]}
        self.assertIn(canonical(pair("OH-A", "OH-L")), remaining)

    def test_late_review_still_counts_for_its_trial_version(self):
        on_time = self.ballot(reviews=[])
        late = self.ballot(late=[review("OH-A", "OH-L")])
        self.assertEqual(on_time["votes"]["old"]["total"], 0)
        self.assertEqual(late["votes"]["old"]["segments"]["OH-A"], 1)
        self.assertEqual(late["votes"]["old"]["segments"]["OH-L"], 1)
        self.assertEqual(late["late_reviews"][0][1], "duplicate")

    def test_late_review_on_other_version_is_ignored(self):
        # OH-B reworked to version 2: an OH-A/OH-B(v2) review is not the trialled pair.
        result = self.ballot(late=[{"pair": [["OH-A", 1], ["OH-B", 2]], "decision": "duplicate"}])
        self.assertEqual(result["votes"]["old"]["segments"]["OH-B"], 0)
        self.assertEqual(result["confirmed_pairs"], [])

    def test_retrying_the_batch_does_not_add_votes(self):
        once = self.ballot(reviews=[review("OH-A", "OH-L")])
        twice = self.ballot(reviews=[review("OH-A", "OH-L"), review("OH-A", "OH-L")])
        self.assertEqual(once["votes"], twice["votes"])

    def test_conflicting_determinations_stop_the_ballot(self):
        with self.assertRaisesRegex(Conflict, "conflicting"):
            self.ballot(reviews=[review("OH-A", "OH-L", "duplicate"),
                                 review("OH-A", "OH-L", "independent")])
        with self.assertRaisesRegex(Conflict, "Late review contradicts"):
            self.ballot(reviews=[review("OH-A", "OH-L", "duplicate")],
                        late=[review("OH-A", "OH-L", "independent")])

    def test_switch_only_when_new_leads_votes_and_every_remaining_pair(self):
        # Old selects A-B; new selects A-B too -> tie on that remaining pair, no switch.
        old = trial({"OH-A": "OH-B", "OH-B": "OH-A"})
        new = trial({"OH-A": "OH-B", "OH-B": "OH-A"})
        result = self.ballot(old, new, reviews=[])
        self.assertEqual(result["winner"], "old")
        self.assertFalse(result["switched"])
        self.assertEqual(result["reason"], "new does not lead on votes")

        # New votes ahead and leads (selects it while old does not) on every
        # remaining pair.  Old finds nothing confirmed.  New confirms A-L, and its
        # L-W pick is independent, so L-W remains and only the new ranking selects it.
        old = trial({"OH-A": None, "OH-B": None, "OH-L": None, "OH-W": None})
        new = trial({"OH-A": "OH-L", "OH-B": None, "OH-L": "OH-W", "OH-W": None})
        result = self.ballot(old, new, reviews=[review("OH-A", "OH-L")])
        self.assertEqual(result["votes"]["new"]["total"], 1)
        self.assertEqual(result["votes"]["old"]["total"], 0)
        self.assertEqual(result["winner"], "new")
        self.assertTrue(result["switched"])
        self.assertEqual(result["reason"], "new leads on votes and every remaining pair")
        remaining = {tuple(map(tuple, entry[0])) for entry in result["remaining_pairs"]}
        self.assertIn(canonical(pair("OH-L", "OH-W")), remaining)
        self.assertTrue(all(entry[1] for entry in result["remaining_pairs"]))

    def test_votes_lead_but_one_remaining_pair_not_led_keeps_old(self):
        old = trial({"OH-A": "OH-B", "OH-B": "OH-A"})
        new = trial({"OH-A": "OH-L", "OH-B": "OH-A", "OH-L": "OH-B"})
        result = self.ballot(old, new, reviews=[review("OH-A", "OH-L")])
        self.assertGreater(result["votes"]["new"]["total"], result["votes"]["old"]["total"])
        self.assertEqual(result["winner"], "old")
        self.assertEqual(result["reason"], "new leads on votes but does not lead every remaining pair")


if __name__ == "__main__":
    unittest.main()
