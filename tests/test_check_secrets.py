"""Sample values are assembled at run time so this file does not trip the scanner."""

import pytest

import check_secrets


@pytest.mark.parametrize(("line", "kind"), [
    ("-----BEGIN RSA " + "PRIVATE KEY-----", "private key"),
    ("key = sk-or-" + "v1-" + "a" * 40, "OpenRouter key"),
    ("channel_secret = " + '"' + "A1" * 16 + '"', "assigned secret"),
    ("id " + "1-1017-" + "00230-70-8", "Thai citizen ID"),
])
def test_detects(line, kind):
    assert (1, kind) in check_secrets.findings(line)


@pytest.mark.parametrize("line", [
    "secret = os.environ['LINE_CHANNEL_SECRET']",
    'channel_secret = b"test-channel-secret"',
    "id 1101700230700",  # wrong check digit
    "d23441a48e516b6c34aea4fa41551a30e30af803",
])
def test_ignores(line):
    assert check_secrets.findings(line) == []
