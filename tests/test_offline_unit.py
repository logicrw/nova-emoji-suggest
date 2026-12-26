"""Pure-offline unit tests for nova-emoji-suggest (zero external app or dist/ dependencies)."""

from __future__ import annotations

import hashlib
import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PLUGIN_DIR = REPO / "emoji-suggest"
MANIFEST_PATH = PLUGIN_DIR / "manifest.yaml"
DICT_PATH = PLUGIN_DIR / "emoji_dict.tsv"
HOOK_PATH = PLUGIN_DIR / "hook.lua"
ROOT_README = REPO / "README.md"

_ASCII_TOKEN_RE = re.compile(rb"[^ \t\r\n]+")


def parse_emojis_lua_equiv(rhs: bytes) -> list[bytes] | None:
    """Exact byte-level mirror of hook.lua:parse_emojis (avoids locale %S splitting 0xA0)."""
    out = [m.group(0) for m in _ASCII_TOKEN_RE.finditer(rhs) if m.group(0)]
    return out if out else None


def scan_range_lua_equiv(blob: bytes, lo: int, hi: int, word: bytes) -> list[bytes] | None:
    """Exact 1-indexed mirror of hook.lua:scan_range."""
    pos = lo
    n = len(blob)
    hi = min(hi, n)
    while pos <= hi:
        nl0 = blob.find(b"\n", pos - 1)
        nl = nl0 + 1 if nl0 >= 0 else None
        line_end = (nl - 1) if nl is not None else n
        tab0 = blob.find(b"\t", pos - 1)
        tab = tab0 + 1 if tab0 >= 0 else None
        if tab is not None and tab <= line_end:
            k = blob[pos - 1 : tab - 1]
            if k == word:
                return parse_emojis_lua_equiv(blob[tab:line_end])
            if k > word:
                return None
        if nl is None:
            break
        pos = nl + 1
    return None


def lookup_emojis_lua_equiv(blob: bytes, word: object) -> list[bytes] | None:
    """Exact 1-indexed byte binary-search mirror of hook.lua:lookup_emojis."""
    if not isinstance(word, (bytes, bytearray)) or len(word) == 0:
        return None
    w = bytes(word)
    n = len(blob)
    if n == 0:
        return None
    lo, hi = 1, n
    while hi - lo > 512:
        mid = (lo + hi) // 2
        nl0 = blob.find(b"\n", mid - 1)
        nl = nl0 + 1 if nl0 >= 0 else None
        if nl is None or nl >= hi:
            break
        line_start = nl + 1
        next_nl0 = blob.find(b"\n", line_start - 1)
        next_nl = next_nl0 + 1 if next_nl0 >= 0 else None
        line_end = (next_nl - 1) if next_nl is not None else n
        tab0 = blob.find(b"\t", line_start - 1)
        tab = tab0 + 1 if tab0 >= 0 else None
        if tab is None or tab > line_end:
            break
        k = blob[line_start - 1 : tab - 1]
        if k == w:
            return parse_emojis_lua_equiv(blob[tab:line_end])
        if k < w:
            if next_nl is None:
                return None
            lo = next_nl + 1
        else:
            hi = nl - 1
    return scan_range_lua_equiv(blob, lo, hi, w)


class TestManifestAndSeal(unittest.TestCase):
    def test_manifest_files_and_sha256_hashes_match(self) -> None:
        text = MANIFEST_PATH.read_text(encoding="utf-8")
        self.assertIn("id: emoji-suggest", text)
        self.assertIn("type: hook", text)
        self.assertIn("api_version: 2", text)
        self.assertIn("capabilities: [clear_composition]", text)

        in_files = False
        checked = {}
        for line in text.splitlines():
            if line.strip() == "files:":
                in_files = True
                continue
            if in_files:
                if not line.startswith("  "):
                    break
                name, expected_sha = [p.strip() for p in line.split(":", 1)]
                target = PLUGIN_DIR / name
                self.assertTrue(target.is_file(), f"missing manifest file: {name}")
                actual_sha = hashlib.sha256(target.read_bytes()).hexdigest()
                self.assertEqual(actual_sha, expected_sha, f"SHA-256 mismatch for {name}")
                checked[name] = actual_sha
        self.assertEqual(set(checked), {"README.md", "emoji_dict.tsv", "hook.lua"})

    def test_manifest_settings_bounds_match_hook_constants(self) -> None:
        manifest = MANIFEST_PATH.read_text(encoding="utf-8")
        hook = HOOK_PATH.read_text(encoding="utf-8")
        m = re.search(r"max_alts:\s*\{[^}]*min:\s*(\d+),\s*max:\s*(\d+)[^}]*default:\s*(\d+)", manifest)
        self.assertIsNotNone(m, "max_alts setting missing from manifest.yaml")
        assert m is not None
        self.assertEqual((int(m.group(1)), int(m.group(2)), int(m.group(3))), (1, 4, 2))
        self.assertIn("if v < 1 then return 1 end", hook)
        self.assertIn("if v > 4 then return 4 end", hook)


class TestEmojiDictInvariants(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.blob = DICT_PATH.read_bytes()
        cls.entries: list[tuple[bytes, list[bytes]]] = []
        for raw_line in cls.blob.splitlines(keepends=True):
            if raw_line.endswith(b"\n"):
                k, v = raw_line[:-1].split(b"\t", 1)
                cls.entries.append((k, parse_emojis_lua_equiv(v) or []))

    def test_strict_utf8_byte_order_and_format(self) -> None:
        prev = b""
        for idx, raw_line in enumerate(self.blob.splitlines(keepends=True), 1):
            self.assertTrue(raw_line.endswith(b"\n"), f"line {idx} missing LF")
            self.assertNotIn(b"\r", raw_line, f"line {idx} contains CR")
            parts = raw_line[:-1].split(b"\t")
            self.assertEqual(len(parts), 2, f"line {idx} must have exactly 2 columns")
            key, rhs = parts
            self.assertTrue(len(key) > 0, f"line {idx} has empty key")
            self.assertGreater(key, prev, f"line {idx} not strictly ascending in UTF-8 byte order")
            key.decode("utf-8")
            rhs.decode("utf-8")
            tokens = parse_emojis_lua_equiv(rhs)
            self.assertTrue(tokens, f"line {idx} has no emoji tokens")
            prev = key

        readme = ROOT_README.read_text(encoding="utf-8")
        self.assertIn(f"{len(self.entries):,} 条", readme)

    def test_special_utf8_emojis_present_and_uncorrupted(self) -> None:
        # 📠 is UTF-8 F0 9F 93 A0 (contains 0xA0 continuation byte)
        fax = lookup_emojis_lua_equiv(self.blob, "传真".encode())
        self.assertIsNotNone(fax)
        assert fax is not None
        self.assertIn("📠".encode(), fax)

        # ZWJ sequence family emoji
        fam = lookup_emojis_lua_equiv(self.blob, "一家三口".encode())
        self.assertIsNotNone(fam)
        assert fam is not None
        self.assertTrue(any(b"\xe2\x80\x8d" in tok for tok in fam))


class TestBinarySearchAndMalformedInputs(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.blob = DICT_PATH.read_bytes()
        cls.entries = []
        for raw_line in cls.blob.splitlines():
            k, v = raw_line.split(b"\t", 1)
            cls.entries.append((k, parse_emojis_lua_equiv(v)))

    def test_every_single_dict_entry_found_by_binary_search(self) -> None:
        for k, expected in self.entries:
            self.assertEqual(lookup_emojis_lua_equiv(self.blob, k), expected)

    def test_boundary_misses_before_between_and_after(self) -> None:
        first_k = self.entries[0][0]
        last_k = self.entries[-1][0]
        self.assertIsNone(lookup_emojis_lua_equiv(self.blob, b"\x00"))
        self.assertIsNone(lookup_emojis_lua_equiv(self.blob, first_k[:-1]))
        self.assertIsNone(lookup_emojis_lua_equiv(self.blob, last_k + b"z"))
        self.assertIsNone(lookup_emojis_lua_equiv(self.blob, b"\xff\xff"))
        # Missing key between two neighboring entries in the middle of the dict
        mid_k = self.entries[len(self.entries) // 2][0]
        self.assertIsNone(lookup_emojis_lua_equiv(self.blob, mid_k + b"\x01"))

    def test_malformed_and_degenerate_inputs(self) -> None:
        self.assertIsNone(lookup_emojis_lua_equiv(self.blob, b""))
        self.assertIsNone(lookup_emojis_lua_equiv(self.blob, None))
        self.assertIsNone(lookup_emojis_lua_equiv(self.blob, 123))
        self.assertIsNone(lookup_emojis_lua_equiv(b"", b"a"))

        # Single-line blob without trailing newline
        single = "开心\t😄  😊\r".encode()
        self.assertEqual(lookup_emojis_lua_equiv(single, "开心".encode()), ["😄".encode(), "😊".encode()])
        self.assertIsNone(lookup_emojis_lua_equiv(single, "不存在".encode()))

        # Malformed lines without tabs or with empty RHS must not crash
        malformed = b"badline_no_tab\nempty_rhs\t   \nok\t\xf0\x9f\x93\xa0\n"
        self.assertIsNone(lookup_emojis_lua_equiv(malformed, b"badline_no_tab"))
        self.assertIsNone(lookup_emojis_lua_equiv(malformed, b"empty_rhs"))
        self.assertEqual(lookup_emojis_lua_equiv(malformed, b"ok"), ["📠".encode()])


class TestHookLuaStaticInvariants(unittest.TestCase):
    def test_exports_and_redline_guards_present(self) -> None:
        src = HOOK_PATH.read_text(encoding="utf-8")
        for required in (
            "on_filter = function(cands, ctx)",
            "on_key = function(key, ctx)",
            "on_commit = function()",
            'ctx:get_option("ascii_mode")',
            "info.is_table",
            'layout_input:gsub("V", ""):find("%u")',
            "if b.aux or b.typo then return nil end",
            "local MAX_LABELS = 9",
            "local MAX_CACHE = 256",
        ):
            self.assertIn(required, src)

    def test_lua_block_openers_and_ends_balanced(self) -> None:
        src = HOOK_PATH.read_text(encoding="utf-8")
        # Strip line comments and string literals before counting block keywords
        cleaned_lines = []
        for line in src.splitlines():
            line = re.sub(r'"(?:\\.|[^"\\])*"', '""', line)
            line = re.sub(r"'(?:\\.|[^'\\])*'", "''", line)
            line = re.sub(r"--.*$", "", line)
            cleaned_lines.append(line)
        code = "\n".join(cleaned_lines)
        openers = len(re.findall(r"\b(?:function|if|for|while)\b", code))
        # Note: `elseif` contains `if` only as part of `elseif`, excluded by \b word boundary
        ends = len(re.findall(r"\bend\b", code))
        self.assertEqual(openers, ends, f"unbalanced Lua blocks: openers={openers}, ends={ends}")

    def test_nil_safety_guards_on_utf8_len_and_on_key_input(self) -> None:
        src = HOOK_PATH.read_text(encoding="utf-8")
        self.assertIn('utf8.len(last.text or "")', src)
        self.assertNotIn("utf8.len(last.text)", src)
        self.assertIn('local layout_input = info.input or ""', src)
        self.assertIn('layout_input:gsub("V", ""):find("%u")', src)

    def test_e2e_harness_uses_try_finally_and_trash_cleanup(self) -> None:
        src = (REPO / "tests" / "test_emoji_suggest.py").read_text(encoding="utf-8")
        self.assertIn("finally:", src)
        self.assertIn("if initialized and RimeFinalize is not None:", src)
        self.assertIn('"/usr/bin/trash"', src)
        self.assertNotIn("shutil.rmtree(", src)


if __name__ == "__main__":
    unittest.main(verbosity=2)
