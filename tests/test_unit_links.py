"""Unit tests for link code generation logic."""

import string

import pytest

from app.routers.links_router import ALPHABET, _generate_code


class TestGenerateCode:
    def test_default_length(self):
        code = _generate_code()
        assert len(code) == 6

    def test_custom_length(self):
        for length in (4, 8, 12):
            code = _generate_code(length)
            assert len(code) == length

    def test_characters_in_alphabet(self):
        for _ in range(50):
            code = _generate_code()
            for ch in code:
                assert ch in ALPHABET

    def test_alphabet_composition(self):
        assert set(string.ascii_letters + string.digits) == set(ALPHABET)

    def test_uniqueness_statistical(self):
        """Generate many codes and check they are mostly unique (statistical)."""
        codes = {_generate_code() for _ in range(500)}
        # With 62^6 ≈ 56 billion possible codes, 500 should all be unique
        assert len(codes) == 500

    def test_zero_length(self):
        code = _generate_code(0)
        assert code == ""
