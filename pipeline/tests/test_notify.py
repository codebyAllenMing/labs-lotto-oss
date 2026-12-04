"""LINE 推播：設定檔解析、未設定時不推、訊息內容（用 lotto_test 資料）。不會真的連 LINE。"""

from labs_lotto import notify


def test_load_env(tmp_path):
    p = tmp_path / "line.env"
    p.write_text("# c\nLINE_CHANNEL_ACCESS_TOKEN=abc\nLINE_USER_ID=U123\n")
    assert notify.load_env(p) == {"token": "abc", "user": "U123"}
    p.write_text("LINE_CHANNEL_ACCESS_TOKEN=\nLINE_USER_ID=U1\n")
    assert notify.load_env(p) is None
    assert notify.load_env(tmp_path / "missing.env") is None


def test_not_configured_in_tests():
    assert not notify.configured()
    assert notify.push(["hi"]) is False


def test_push_sends_json(tmp_path, monkeypatch):
    sent = {}

    class R:
        status = 200
        def __enter__(self): return self
        def __exit__(self, *a): return False

    def fake_urlopen(req, timeout):
        sent["auth"] = req.headers["Authorization"]
        sent["body"] = req.data
        return R()

    monkeypatch.setattr(notify.urllib.request, "urlopen", fake_urlopen)
    assert notify.push(["a", "b"], env={"token": "T", "user": "U1"})
    assert sent["auth"] == "Bearer T"
    assert b'"to": "U1"' in sent["body"] and b'"text": "b"' in sent["body"]


def test_money():
    assert notify._money(250_000_000) == "2.5 億"
    assert notify._money(100_000_000) == "1 億"
    assert notify._money(69_274_888) == "6,927 萬"
    assert notify._money(400) == "400 元"
