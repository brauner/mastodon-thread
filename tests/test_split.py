#!/usr/bin/env python3
"""Offline unit tests for mastodon-thread (no network).

Run: python3 tests/test_split.py    (or: python3 -m unittest discover tests)

unittest assertions are ordinary method calls, so unlike bare `assert`
statements the suite is not silently stripped by `python3 -O`.
"""

import importlib.machinery
import importlib.util
import os
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, os.pardir, "mastodon-thread")

# The script has no .py extension, so load it via an explicit source loader.
_loader = importlib.machinery.SourceFileLoader("mastodon_thread", SCRIPT)
_spec = importlib.util.spec_from_loader("mastodon_thread", _loader)
mt = importlib.util.module_from_spec(_spec)
_loader.exec_module(mt)

FAMILY = "\U0001F469‍\U0001F469‍\U0001F467‍\U0001F466"  # ZWJ emoji


class SplitTests(unittest.TestCase):

    def assert_within(self, posts, limit, cpu):
        for p in posts:
            self.assertLessEqual(
                mt.weighted_len(p, cpu), limit,
                f"post is over the limit: {p!r}")

    def test_single_post_no_numbering(self):
        text = "Just a short toot that fits comfortably in one post."
        posts = mt.split_text(text, 500, 23, "prefix-bracket")
        self.assertEqual(posts, [text])
        self.assertFalse(posts[0].startswith("["),
                         "single post must not be numbered")

    def test_long_paragraph_word_boundaries(self):
        text = ("word " * 200).strip()
        limit = 50
        posts = mt.split_text(text, limit, 23, "prefix-bracket")
        self.assertGreater(len(posts), 1)
        self.assert_within(posts, limit, 23)
        self.assertTrue(posts[0].startswith("[1/"))
        self.assertTrue(posts[-1].startswith(f"[{len(posts)}/{len(posts)}]"))
        for p in posts:  # never split a word: every body token is "word"
            body = p.split("] ", 1)[1]
            self.assertTrue(all(tok == "word" for tok in body.split()), body)

    def test_many_paragraphs(self):
        text = "\n\n".join(
            f"Paragraph number {i} has a little content." for i in range(30))
        posts = mt.split_text(text, 120, 23, "prefix-bracket")
        self.assert_within(posts, 120, 23)
        self.assertGreaterEqual(len(posts), 2)

    def test_giant_unbreakable_token_hard_split(self):
        text = "x" * 400
        limit = 50
        posts = mt.split_text(text, limit, 23, "prefix-bracket")
        self.assert_within(posts, limit, 23)
        joined = "".join(p.split("] ", 1)[1] for p in posts)
        self.assertEqual(joined, text)  # rejoin -> original token preserved
        self.assertTrue(mt.has_oversized_token(text, limit - 6, 23))

    def test_url_counts_as_fixed_width(self):
        url = "http://example.com/" + "a" * 300
        text = "see " + url
        posts = mt.split_text(text, 50, 23, "prefix-bracket")
        self.assertEqual(posts, [text])  # 4 + 23 fits despite the raw length
        self.assertLessEqual(mt.weighted_len(text, 23), 50)

    def test_boundary_exact_limit(self):
        # Plain text is counted exactly, so the margin does not apply and a
        # post at exactly the limit stays a single unnumbered post.
        text = "a" * 50
        posts = mt.split_text(text, 50, 23, "prefix-bracket")
        self.assertEqual(posts, [text])

    def test_margin_applies_only_with_urls(self):
        # With a URL present, the margin shaves the packing limit.
        base = "b" * 26
        text = base + " https://ex.example"    # weighted 26 + 1 + 23 = 50
        self.assertEqual(mt.weighted_len(text, 23), 50)
        posts = mt.split_text(text, 50, 23, None, margin=3)
        self.assertGreater(len(posts), 1)      # margin forces a split
        posts = mt.split_text(text, 50, 23, None, margin=0)
        self.assertEqual(posts, [text])        # explicit margin 0 packs full

    def test_numbering_width_crosses_ten(self):
        text = ("token " * 300).strip()
        limit = 40
        posts = mt.split_text(text, limit, 23, "prefix-bracket")
        self.assertGreaterEqual(len(posts), 10)
        self.assert_within(posts, limit, 23)  # reserve covers 2-digit counters
        m = len(posts)
        self.assertEqual(posts[0], f"[1/{m}] " + posts[0].split("] ", 1)[1])

    def test_all_number_formats_respect_limit(self):
        text = ("alpha beta gamma delta " * 40).strip()
        for fmt in mt.NUMBER_FORMATS:
            posts = mt.split_text(text, 60, 23, fmt)
            self.assert_within(posts, 60, 23)
            self.assertGreater(len(posts), 1, fmt)

    def test_no_number_still_splits(self):
        text = ("chunk " * 100).strip()
        posts = mt.split_text(text, 40, 23, None)
        self.assertGreater(len(posts), 1)
        self.assert_within(posts, 40, 23)
        for p in posts:
            self.assertFalse(p.startswith("["), "numbering should be disabled")

    def test_single_body_never_numbered(self):
        # Raw text is over the limit, but paragraph normalization (blank-line
        # runs collapse to one) shrinks it below: must NOT come out as [1/1].
        text = "x" * 250 + "\n" * 12 + "y" * 239
        self.assertGreater(mt.weighted_len(text, 23), 500)
        posts = mt.split_text(text, 500, 23, "prefix-bracket")
        self.assertEqual(len(posts), 1)
        self.assertFalse(posts[0].startswith("[1/1]"))

    def test_too_small_limit_raises(self):
        with self.assertRaises(ValueError):
            mt.split_text("hello world " * 50, 7, 23, "prefix-bracket")


class CountingTests(unittest.TestCase):
    """weighted_len must match -- or over-count, never under-count -- what a
    Mastodon server counts."""

    TABLE = [
        # URLs cost 23; trailing punctuation stays literal text.
        ("see https://example.com.", len("see ") + 23 + 1),
        ("(see https://example.com)", len("(see ") + 23 + 1),
        ("url https://example.com!!!", len("url ") + 23 + 3),
        ("short https://a.io end", len("short ") + 23 + len(" end")),
        # Balanced-paren URLs: the trailing ')' is counted literally
        # (over-count by 1 vs the server -- the safe direction).
        ("https://en.wikipedia.org/wiki/Foo_(bar) x", 23 + 1 + 2),
        # A bare scheme is not a link.
        ("https:// is a scheme", len("https:// is a scheme")),
        # Remote mention: domain free, sentence-ending '.' still costs 1.
        ("ping @user@example.com.", len("ping @user") + 1),
        ("@user@example.com rocks", len("@user rocks")),
        # No mention when '@' follows a word char (matches the server).
        ("x@user@host.example", len("x@user@host.example")),
        # Non-ASCII username is not a remote mention (matches the server).
        ("@café@host.example x", len("@café@host.example x")),
        # Local mentions get no discount.
        ("hi @user hi", len("hi @user hi")),
        ("just plain text", len("just plain text")),
    ]

    def test_table(self):
        for text, expected in self.TABLE:
            self.assertEqual(mt.weighted_len(text, 23), expected, repr(text))

    def test_short_urls_still_cost_23(self):
        self.assertEqual(mt.weighted_len("https://a.io", 23), 23)


class ClusterTests(unittest.TestCase):

    def test_hard_split_keeps_zwj_sequence_intact(self):
        token = "x" * 38 + FAMILY + "y" * 30
        pieces = mt.split_hard(token, 42, 23)
        self.assertEqual("".join(pieces), token)
        self.assertTrue(any(FAMILY in p for p in pieces),
                        "ZWJ emoji sequence was severed across pieces")

    def test_hard_split_keeps_flag_pairs_intact(self):
        flag = "\U0001F1E9\U0001F1EA"  # DE
        token = "x" * 41 + flag + "y" * 10
        pieces = mt.split_hard(token, 42, 23)
        self.assertEqual("".join(pieces), token)
        self.assertTrue(any(flag in p for p in pieces))

    def test_combining_mark_not_detached(self):
        token = "x" * 41 + "é" + "y" * 10   # e + COMBINING ACUTE
        pieces = mt.split_hard(token, 42, 23)
        self.assertEqual("".join(pieces), token)
        for p in pieces:
            self.assertFalse(p.startswith("́"))


class KeyTests(unittest.TestCase):

    def test_key_depends_on_body(self):
        a = mt.idempotency_key("i", "public", None, 1, "[1/4] body", "")
        b = mt.idempotency_key("i", "public", None, 1, "(1/4) body", "")
        self.assertNotEqual(a, b, "a changed body must change the key")

    def test_key_stable_for_same_request(self):
        a = mt.idempotency_key("i", "public", "en", 2, "body", "")
        b = mt.idempotency_key("i", "public", "en", 2, "body", "")
        self.assertEqual(a, b)


class JournalTests(unittest.TestCase):

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.dir.cleanup()

    def _state(self, ikey, nonce="", posted=None, completed=None):
        st = {"version": 1, "input_key": ikey, "created": time.time(),
              "instance": "i", "visibility": "public",
              "reply_visibility": "public", "language": None,
              "nonce": nonce, "posts": ["a", "b"], "posted": posted or {}}
        if completed:
            st["completed"] = completed
        return st

    def test_roundtrip_and_scan(self):
        ikey = mt.input_key("i", "public", "public", None, "text")
        path = mt.journal_path(self.dir.name, ikey, "")
        mt.journal_write(path, self._state(ikey, posted={"1": {"id": "1", "url": "u"}}))
        found = mt.journal_scan(self.dir.name, ikey)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0][0], path)
        self.assertEqual(found[0][1]["posted"]["1"]["id"], "1")

    def test_scan_ignores_other_inputs_and_garbage(self):
        ikey = mt.input_key("i", "public", "public", None, "text")
        other = mt.input_key("i", "public", "public", None, "different")
        mt.journal_write(mt.journal_path(self.dir.name, other, ""),
                         self._state(other))
        with open(os.path.join(self.dir.name, f"{ikey[:16]}-junk.json"), "w") as f:
            f.write("not json")
        self.assertEqual(mt.journal_scan(self.dir.name, ikey), [])

    def test_force_new_runs_get_distinct_files(self):
        ikey = mt.input_key("i", "public", "public", None, "text")
        p1 = mt.journal_path(self.dir.name, ikey, "1000.0")
        p2 = mt.journal_path(self.dir.name, ikey, "2000.0")
        self.assertNotEqual(p1, p2)
        mt.journal_write(p1, self._state(ikey, nonce="1000.0"))
        mt.journal_write(p2, self._state(ikey, nonce="2000.0",
                                         completed=time.time()))
        found = mt.journal_scan(self.dir.name, ikey)
        self.assertEqual(len(found), 2)
        incomplete = [s for _, s in found if not s.get("completed")]
        self.assertEqual(len(incomplete), 1)
        self.assertEqual(incomplete[0]["nonce"], "1000.0")

    def test_journal_file_is_private(self):
        ikey = mt.input_key("i", "public", "public", None, "text")
        path = mt.journal_path(self.dir.name, ikey, "")
        mt.journal_write(path, self._state(ikey))
        self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)


class RegexEdgeTests(unittest.TestCase):

    def test_split_invariant_fuzz(self):
        import random
        rng = random.Random(7)
        for _ in range(200):
            words = []
            for _ in range(rng.randint(1, 300)):
                r = rng.random()
                if r < 0.05:
                    words.append("https://ex.am/" + "a" * rng.randint(1, 40)
                                 + rng.choice(["", ".", ",", ")"]))
                elif r < 0.08:
                    words.append("@u_x@ex.am" + rng.choice(["", "."]))
                else:
                    words.append("w" * rng.randint(1, 30))
            text = " ".join(words)
            limit = rng.choice([30, 40, 50, 100, 500])
            fmt = rng.choice(mt.NUMBER_FORMATS + [None])
            try:
                posts = mt.split_text(text, limit, 23, fmt)
            except ValueError:
                continue
            for p in posts:
                self.assertLessEqual(mt.weighted_len(p, 23), limit,
                                     f"limit={limit} fmt={fmt}: {p!r}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
