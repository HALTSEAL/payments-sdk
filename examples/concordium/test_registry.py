"""Synthetic inputs only. No external connection or ADK install required."""
import copy
import hashlib
from unittest import TestCase, mock

import registry as reg


class RegistryExamples(TestCase):
    def test_offline(self):
        with mock.patch.object(reg, "read_json", side_effect=AssertionError("network")):
            for token, start in ((2306, True), (2314, True), (2304, False)):
                self.assertIs(reg.may_start(token, reg.read_record(token)), start)

    def test_replay_cannot_change_the_reference(self):
        changed = reg.read_record(2314)
        changed["issue_fields"].append("unexpected")
        changed["card_digest"] = "different"
        self.assertFalse(reg.may_start(2314, changed))
        self.assertTrue(reg.may_start(2314, reg.read_record(2314)))
        self.assertEqual(reg.read_record(2314)["issue_fields"], [])

    def test_absent_record(self):
        self.assertFalse(reg.may_start(2314, None))

    def test_revocation_does_not_need_an_owner_change(self):
        # Local counterfactual only. No live registration changed in this test.
        current = reg.read_record(2314)
        changed = dict(current, status="Revoked")
        self.assertEqual(changed["owner_digest"], current["owner_digest"])
        self.assertFalse(reg.may_start(2314, changed))

    def test_wrong_record_and_bad_hash(self):
        self.assertFalse(reg.may_start(2314, reg.read_record(2306)))
        original = reg.read_record(2314)
        for field in ("card_digest", "owner_digest", "uri_digest", "badge"):
            with self.subTest(field=field):
                self.assertFalse(reg.may_start(2314, {**original, field: "different"}))

    def test_no_saved_fallback(self):
        with mock.patch.object(reg, "read_json", side_effect=TimeoutError) as read:
            with self.assertRaisesRegex(RuntimeError, "2314.*TimeoutError"):
                reg.read_record(2314, live=True)
            # A peer request can be cancelled before it starts. Neither URL is retried.
            self.assertIn(read.call_count, (1, 2))
            self.assertEqual(len({call.args[0] for call in read.call_args_list}), read.call_count)

    def test_incomplete_response(self):
        with mock.patch.object(reg, "read_json", return_value=None):
            with self.assertRaisesRegex(RuntimeError, "2314"):
                reg.read_record(2314, live=True)

    def test_service_disagreement(self):
        shared = dict(owner_account="example", agent_uri="example", status="Active",
                      metadata_hash_hex="a" * 64)
        badge = dict(token_id=2314, token_address="example", network="testnet",
                     http_status=200, checks=dict.fromkeys(reg.REQUIRED, True),
                     expected=dict(chain=reg.CHAIN, contracts=reg.CONTRACTS),
                     on_chain=shared, card_sha256="a" * 64, agent_uri="example",
                     badge_valid=True, issues=[])
        badge["checks"]["status_active"] = True
        index = dict(network="testnet", agent=dict(shared, network="testnet", token_id=2314))
        self.assertEqual(reg.project(badge, index)["owner_digest"],
                         hashlib.sha256(b"example").hexdigest())
        for key, value in (("network", "mainnet"), ("token_id", 2306),
                           ("status", "Revoked"), ("owner_account", "other"),
                           ("metadata_hash_hex", "b" * 64)):
            changed = copy.deepcopy(index)
            changed["agent"][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                reg.project(badge, changed)
        for key in reg.REQUIRED:
            changed = copy.deepcopy(badge)
            changed["checks"][key] = False
            with self.subTest(key=key), self.assertRaises(ValueError):
                reg.project(changed, index)
