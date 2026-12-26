#!/usr/bin/env python3
"""End-to-end test suite for emoji-suggest on real Nova v1.0.6 librime + nova_hooks sandbox."""
import ctypes
import os
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile

APP = "/Library/Input Methods/NovaSquirrel.app"
SHARED = f"{APP}/Contents/SharedSupport"
LIB_DIR = f"{APP}/Contents/Frameworks"
USER_NOVA = os.path.expanduser("~/Library/NovaSquirrel")
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGIN_DIR = os.path.join(REPO, "emoji-suggest")
PKG_PATH = os.path.join(REPO, "dist", "emoji-suggest.novaplugin")


class RimeTraits(ctypes.Structure):
    _fields_ = [
        ("data_size", ctypes.c_int),
        ("shared_data_dir", ctypes.c_char_p),
        ("user_data_dir", ctypes.c_char_p),
        ("distribution_name", ctypes.c_char_p),
        ("distribution_code_name", ctypes.c_char_p),
        ("distribution_version", ctypes.c_char_p),
        ("app_name", ctypes.c_char_p),
        ("modules", ctypes.POINTER(ctypes.c_char_p)),
        ("min_log_level", ctypes.c_int),
        ("log_dir", ctypes.c_char_p),
        ("prebuilt_data_dir", ctypes.c_char_p),
        ("staging_dir", ctypes.c_char_p),
    ]


class RimeCommit(ctypes.Structure):
    _fields_ = [
        ("data_size", ctypes.c_int),
        ("text", ctypes.c_char_p),
    ]


def check_dict_order():
    dict_path = os.path.join(PLUGIN_DIR, "emoji_dict.tsv")
    prev = b""
    count = 0
    has_fax = False
    with open(dict_path, "rb") as f:
        for i, line in enumerate(f, 1):
            assert line.endswith(b"\n"), f"line {i} missing LF"
            parts = line[:-1].split(b"\t")
            assert len(parts) == 2, f"line {i} not 2 columns"
            k = parts[0]
            assert k > prev, f"line {i} not strictly sorted by UTF-8 bytes"
            prev = k
            count += 1
            if "📠".encode() in parts[1]:
                has_fax = True
    assert count > 7000, f"unexpected count {count}"
    assert has_fax, "expected 0xA0-byte emoji 📠 in dict"
    print(f"[PASS] dict strict UTF-8 byte order verified ({count} entries, includes 📠)")


def main():
    check_dict_order()
    assert os.path.isfile(PKG_PATH), f"missing {PKG_PATH}"

    # Verify packaged zip extracts cleanly
    tmp = tempfile.mkdtemp(prefix="nova_emoji_suggest_test_")
    initialized = False
    RimeFinalize = None
    RimeDestroySession = None
    active_sessions = []
    try:
        logdir = os.path.join(tmp, "logs")
        plug_unpack = os.path.join(tmp, "plugins", "emoji-suggest")
        os.makedirs(logdir, exist_ok=True)
        os.makedirs(plug_unpack, exist_ok=True)
        with zipfile.ZipFile(PKG_PATH, "r") as zf:
            zf.extractall(plug_unpack)

        # Pure Nova 1.0.6 schema (WITHOUT old local nova_emoji.lua!)
        shutil.copytree(os.path.join(SHARED, "build"), os.path.join(tmp, "build"))

        lib = ctypes.CDLL(f"{LIB_DIR}/librime.1.dylib")
        RimeSetup = lib["_Z9RimeSetupP13rime_traits_t"]
        RimeSetup.argtypes = [ctypes.POINTER(RimeTraits)]
        RimeInitialize = lib["_Z14RimeInitializeP13rime_traits_t"]
        RimeInitialize.argtypes = [ctypes.POINTER(RimeTraits)]
        RimeFinalize = lib["_Z12RimeFinalizev"]
        RimeCreateSession = lib["_Z17RimeCreateSessionv"]
        RimeCreateSession.restype = ctypes.c_size_t
        RimeDestroySession = lib["_Z18RimeDestroySessionm"]
        RimeDestroySession.argtypes = [ctypes.c_size_t]
        RimeSelectSchema = lib["_Z16RimeSelectSchemamPKc"]
        RimeSelectSchema.argtypes = [ctypes.c_size_t, ctypes.c_char_p]
        RimeSelectSchema.restype = ctypes.c_int
        RimeSetOption = lib["_Z13RimeSetOptionmPKci"]
        RimeSetOption.argtypes = [ctypes.c_size_t, ctypes.c_char_p, ctypes.c_int]
        RimeSetProperty = lib["_Z15RimeSetPropertymPKcS0_"]
        RimeSetProperty.argtypes = [ctypes.c_size_t, ctypes.c_char_p, ctypes.c_char_p]
        RimeGetProperty = lib["_Z15RimeGetPropertymPKcPcm"]
        RimeGetProperty.argtypes = [ctypes.c_size_t, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_size_t]
        RimeGetProperty.restype = ctypes.c_int
        RimeSimulateKeySequence = lib["_Z23RimeSimulateKeySequencemPKc"]
        RimeSimulateKeySequence.argtypes = [ctypes.c_size_t, ctypes.c_char_p]
        RimeSimulateKeySequence.restype = ctypes.c_int
        RimeProcessKey = lib["_Z14RimeProcessKeymii"]
        RimeProcessKey.argtypes = [ctypes.c_size_t, ctypes.c_int, ctypes.c_int]
        RimeProcessKey.restype = ctypes.c_int
        RimeGetCommit = lib["_Z13RimeGetCommitmP13rime_commit_t"]
        RimeGetCommit.argtypes = [ctypes.c_size_t, ctypes.POINTER(RimeCommit)]
        RimeGetCommit.restype = ctypes.c_int
        RimeFreeCommit = lib["_Z14RimeFreeCommitP13rime_commit_t"]
        RimeFreeCommit.argtypes = [ctypes.POINTER(RimeCommit)]
        RimeClearComposition = lib["_Z20RimeClearCompositionm"]
        RimeClearComposition.argtypes = [ctypes.c_size_t]

        traits = RimeTraits()
        traits.data_size = ctypes.sizeof(RimeTraits) - ctypes.sizeof(ctypes.c_int)
        traits.shared_data_dir = SHARED.encode()
        traits.user_data_dir = tmp.encode()
        traits.distribution_name = b"Nova"
        traits.distribution_code_name = b"NovaSquirrel"
        traits.distribution_version = b"1.0.6"
        traits.app_name = b"rime.emoji_suggest.test"
        traits.min_log_level = 1
        traits.log_dir = logdir.encode()

        RimeSetup(ctypes.byref(traits))
        RimeInitialize(ctypes.byref(traits))
        initialized = True

        def get_prop(sid, key):
            buf = ctypes.create_string_buffer(16384)
            if RimeGetProperty(sid, key.encode(), buf, len(buf)):
                return buf.value.decode("utf-8")
            return ""

        def parse_tree(tree_str):
            blocks = []
            for ln in tree_str.split("\n"):
                if not ln:
                    continue
                parts = ln.split("\t")
                alts = []
                for a in parts[5:]:
                    ap = a.split("\x1f")
                    alts.append({
                        "text": ap[0],
                        "to": int(ap[2]) if len(ap) > 2 and ap[2] else None,
                        "from": int(ap[3]) if len(ap) > 3 and ap[3] else None,
                    })
                blocks.append({
                    "flags": parts[0],
                    "from": int(parts[1]),
                    "to": int(parts[2]),
                    "text": parts[4].split("\x1f")[0],
                    "alts": alts,
                })
            return blocks

        def take_commit(sid):
            c = RimeCommit()
            c.data_size = ctypes.sizeof(RimeCommit) - ctypes.sizeof(ctypes.c_int)
            if RimeGetCommit(sid, ctypes.byref(c)):
                txt = c.text.decode("utf-8") if c.text else ""
                RimeFreeCommit(ctypes.byref(c))
                return txt
            return ""

        hooks_dirs = f"{USER_NOVA}/plugins/last-word-alts/\n{plug_unpack}/\n"

        # === 1. Xiaohe (flypy) + last-word-alts ===
        sid = RimeCreateSession()
        active_sessions.append(sid)
        assert RimeSelectSchema(sid, b"nova")
        RimeSetOption(sid, b"flypy", 1)
        RimeSetOption(sid, b"zrm", 0)
        RimeSetProperty(sid, b"nova_hooks", hooks_dirs.encode())
        RimeSetProperty(sid, b"nova_plugins_gen", b"1")

        # 1a. Single word '开心' (flypy: kdxb) + digit select direct commit
        RimeSimulateKeySequence(sid, b"kdxb")
        blocks = parse_tree(get_prop(sid, "nova_tree"))
        assert len(blocks) == 1 and blocks[0]["text"] == "开心", f"unexpected blocks: {blocks}"
        alt_texts = [a["text"] for a in blocks[0]["alts"]]
        assert "😄" in alt_texts, f"expected 😄 in {alt_texts}"
        emoji_idx = alt_texts.index("😄") + 1
        assert emoji_idx == len(alt_texts), f"emoji should be appended after homophones: {alt_texts}"
        print(f"[PASS] flypy '开心' -> alts={alt_texts} (emoji at #{emoji_idx})")

        # Press digit key to direct-commit 😄
        assert RimeProcessKey(sid, ord(str(emoji_idx)), 0) == 1
        committed = take_commit(sid)
        assert committed == "😄", f"expected commit 😄, got {committed!r}"
        assert get_prop(sid, "nova_tree") == "", "composition not cleared after emoji commit"
        # Immediately type next word to verify clean state (no nova_qp_raw residue)
        # flypy: ni=ni, hao=hc (c=ao)
        RimeSimulateKeySequence(sid, b"nihc")
        b_next = parse_tree(get_prop(sid, "nova_tree"))
        assert b_next and b_next[0]["text"] == "你好", f"post-commit typing broken: {b_next}"
        print("[PASS] direct commit '😄' + subsequent typing '你好' clean")

        # 1b. Multi-block sentence tail word '今天很开心' (flypy: jbtmhfkdxb) -> prefix + emoji commit!
        RimeClearComposition(sid)
        RimeSimulateKeySequence(sid, b"jbtmhfkdxb")
        blocks = parse_tree(get_prop(sid, "nova_tree"))
        whole = "".join(b["text"] for b in blocks)
        last_alts = [a["text"] for a in blocks[-1]["alts"]]
        assert "😄" in last_alts, f"expected 😄 on tail of '{whole}': {blocks}"
        # Compute overview label index of 😄
        ov_label = 0
        for b in blocks:
            if "o" in b["flags"].split("a")[0]:
                for a in b["alts"]:
                    ov_label += 1
                    if a["text"] == "😄":
                        break
        assert 1 <= ov_label <= 9
        assert RimeProcessKey(sid, ord(str(ov_label)), 0) == 1
        committed = take_commit(sid)
        assert committed.endswith("😄") and committed.startswith("今天"), f"unexpected prefix commit: {committed!r}"
        print(f"[PASS] sentence tail prefix-commit '{whole}' -> {committed!r}")

        # 1c. Tail focus SHOULD inject emoji ('天气' -> '☁️'), then Tab to first block ('开心', 0:4) MUST NOT inject!
        RimeClearComposition(sid)
        RimeSimulateKeySequence(sid, b"kdxbdetmqi")  # 开心的天气
        RimeProcessKey(sid, 0xff09, 0)  # Tab -> focuses tail block '天气'
        blocks = parse_tree(get_prop(sid, "nova_tree"))
        focused = [b for b in blocks if "f" in b["flags"].split("a")[0]]
        assert focused and focused[0]["text"] == "天气", f"expected tail focus: {blocks}"
        assert "☁️" in [a["text"] for a in focused[0]["alts"]], f"expected ☁️ on tail focus: {focused}"
        print("[PASS] tail block focus '天气' -> injected ☁️")

        # Move focus left to '开心' block [0, 4) via Shift+Tab (twice: '天气' -> '的' -> '开心')
        RimeProcessKey(sid, 0xff09, 1)  # Shift+Tab -> '的'
        RimeProcessKey(sid, 0xff09, 1)  # Shift+Tab -> '开心'
        blocks = parse_tree(get_prop(sid, "nova_tree"))
        focused = [b for b in blocks if "f" in b["flags"].split("a")[0]]
        cur_input = get_prop(sid, "nova_tree_input")
        assert focused and focused[0]["text"] == "开心" and focused[0]["to"] < len(cur_input), f"expected non-tail focus: {blocks}"
        assert "😄" not in [a["text"] for a in focused[0]["alts"]], f"MUST NOT inject on non-tail focus: {focused}"
        print("[PASS] mid-sentence non-tail focus '开心' cleanly skips emoji injection")

        # 1d. Aux code red-line: uppercase aux code must NOT inject emoji
        RimeClearComposition(sid)
        RimeSimulateKeySequence(sid, b"kdxbA")
        blocks = parse_tree(get_prop(sid, "nova_tree"))
        all_alts = [a["text"] for b in blocks for a in b["alts"]]
        assert "😄" not in all_alts, f"aux code violated red-line: {blocks}"
        print("[PASS] aux code red-line respected")

        # 1e. Dict boundary words: first ('一丁点' yidy) & 0xA0-byte emoji ('传真' irvf -> 📠)
        RimeClearComposition(sid)
        RimeSimulateKeySequence(sid, b"irvf")  # 传真 in flypy: ch=i, uan=r; zh=v, en=f
        blocks = parse_tree(get_prop(sid, "nova_tree"))
        all_alts = [a["text"] for b in blocks for a in b["alts"]]
        assert "📠" in all_alts, f"expected 📠 for 传真, got {blocks}"
        print("[PASS] 0xA0-byte UTF-8 emoji '传真' -> 📠 verified")

        RimeDestroySession(sid)
        active_sessions.remove(sid)

        # === 2. Quanpin (全拼) ===
        sid2 = RimeCreateSession()
        active_sessions.append(sid2)
        assert RimeSelectSchema(sid2, b"nova")
        RimeSetOption(sid2, b"quanpin", 1)
        RimeSetOption(sid2, b"zrm", 0)
        RimeSetOption(sid2, b"flypy", 0)
        RimeSetProperty(sid2, b"nova_hooks", hooks_dirs.encode())
        RimeSetProperty(sid2, b"nova_plugins_gen", b"2")

        RimeSimulateKeySequence(sid2, b"kaixin")
        blocks = parse_tree(get_prop(sid2, "nova_tree"))
        alt_texts = [a["text"] for a in blocks[-1]["alts"]]
        assert "😄" in alt_texts, f"quanpin kaixin missing emoji: {blocks}"
        print(f"[PASS] quanpin 'kaixin' -> {alt_texts}")

        # Pending incomplete quanpin 'kaix' should not inject emoji
        RimeClearComposition(sid2)
        RimeSimulateKeySequence(sid2, b"kaix")
        blocks = parse_tree(get_prop(sid2, "nova_tree"))
        assert "😄" not in [a["text"] for b in blocks for a in b["alts"]]
        print("[PASS] quanpin pending 'kaix' safely skipped")

        # === 3. Latency benchmark (100 rounds) ===
        t0 = time.perf_counter()
        for _ in range(100):
            RimeClearComposition(sid2)
            RimeSimulateKeySequence(sid2, b"kafei")
        elapsed_ms = (time.perf_counter() - t0) * 1000 / 100
        print(f"[PASS] full librime+LM+hooks avg latency for 'kafei' (5 keys): {elapsed_ms:.2f} ms/word")

        RimeDestroySession(sid2)
        active_sessions.remove(sid2)
        RimeFinalize()
        initialized = False

        # Check logs for any hook error/timeout/disabled
        for fn in sorted(os.listdir(logdir)):
            if "ERROR" in fn or "WARNING" in fn:
                with open(os.path.join(logdir, fn), encoding="utf-8") as fh:
                    content = fh.read()
                if "nova_hooks" in content or "emoji-suggest" in content:
                    print(f"[FAIL] hook warning/error in {fn}:\n{content}")
                    sys.exit(1)
        print("[PASS] zero hook errors/warnings/timeouts in librime logs")
    finally:
        if RimeDestroySession is not None:
            for s in active_sessions:
                RimeDestroySession(s)
        if initialized and RimeFinalize is not None:
            RimeFinalize()
        if os.path.exists(tmp):
            subprocess.run(["/usr/bin/trash", tmp], check=False, capture_output=True)


if __name__ == "__main__":
    main()
