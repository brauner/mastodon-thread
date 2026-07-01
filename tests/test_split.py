#!/usr/bin/env python3
"""Offline unit tests for the mastodon-thread splitter (no network).

Run: python3 tests/test_split.py
"""

import importlib.machinery
import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, os.pardir, "mastodon-thread")

# The script has no .py extension, so load it via an explicit source loader.
_loader = importlib.machinery.SourceFileLoader("mastodon_thread", SCRIPT)
_spec = importlib.util.spec_from_loader("mastodon_thread", _loader)
mt = importlib.util.module_from_spec(_spec)
_loader.exec_module(mt)


def invariant(posts, limit, cpu):
    for p in posts:
        n = mt.weighted_len(p, cpu)
        assert n <= limit, f"post is {n} chars > limit {limit}: {p!r}"


def test_single_post_no_numbering():
    text = "Just a short toot that fits comfortably in one post."
    posts = mt.split_text(text, 500, 23, "prefix-bracket")
    assert posts == [text], posts
    assert not posts[0].startswith("["), "single post must not be numbered"


def test_long_paragraph_word_boundaries():
    text = ("word " * 200).strip()
    limit = 50
    posts = mt.split_text(text, limit, 23, "prefix-bracket")
    assert len(posts) > 1
    invariant(posts, limit, 23)
    assert posts[0].startswith("[1/")
    assert posts[-1].startswith(f"[{len(posts)}/{len(posts)}]")
    # never split a word: every body token is a whole "word"
    for p in posts:
        body = p.split("] ", 1)[1]
        assert all(tok == "word" for tok in body.split()), body


def test_many_paragraphs():
    text = "\n\n".join(f"Paragraph number {i} has a little content." for i in range(30))
    limit = 120
    posts = mt.split_text(text, limit, 23, "prefix-bracket")
    invariant(posts, limit, 23)
    assert len(posts) >= 2


def test_giant_unbreakable_token_hard_split():
    text = "x" * 400
    limit = 50
    posts = mt.split_text(text, limit, 23, "prefix-bracket")
    invariant(posts, limit, 23)
    # rejoin the bodies -> original token preserved
    joined = "".join(p.split("] ", 1)[1] for p in posts)
    assert joined == text
    assert mt.has_oversized_token(text, limit - 6, 23)


def test_url_counts_as_fixed_width():
    url = "http://example.com/" + "a" * 300
    text = "see " + url
    limit = 50
    posts = mt.split_text(text, limit, 23, "prefix-bracket")
    # "see " + 23-char URL cost fits one post despite the raw length
    assert len(posts) == 1, posts
    assert posts == [text]
    assert mt.weighted_len(text, 23) <= limit


def test_boundary_exact_limit():
    text = "a" * 50
    posts = mt.split_text(text, 50, 23, "prefix-bracket")
    assert posts == [text]  # exactly at the limit -> one unnumbered post
    invariant(posts, 50, 23)


def test_numbering_width_crosses_ten():
    # Force >= 10 posts so the counter width grows from 1 to 2 digits.
    text = ("token " * 300).strip()
    limit = 40
    posts = mt.split_text(text, limit, 23, "prefix-bracket")
    assert len(posts) >= 10
    invariant(posts, limit, 23)  # reserve must account for 2-digit counters
    m = len(posts)
    assert posts[0] == f"[1/{m}] " + posts[0].split("] ", 1)[1]


def test_all_number_formats_respect_limit():
    text = ("alpha beta gamma delta " * 40).strip()
    limit = 60
    for fmt in mt.NUMBER_FORMATS:
        posts = mt.split_text(text, limit, 23, fmt)
        invariant(posts, limit, 23)
        assert len(posts) > 1, fmt


def test_no_number_still_splits():
    text = ("chunk " * 100).strip()
    limit = 40
    posts = mt.split_text(text, limit, 23, None)
    assert len(posts) > 1
    invariant(posts, limit, 23)
    for p in posts:
        assert not p.startswith("["), "numbering should be disabled"


def main():
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    failed = 0
    for t in tests:
        try:
            t()
            print(f"ok   {t.__name__}")
        except AssertionError as e:
            failed += 1
            print(f"FAIL {t.__name__}: {e}")
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
