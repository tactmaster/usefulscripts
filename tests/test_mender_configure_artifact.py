"""
Tests for mender/mender-configure-artifact.sh.

Most tests run the script against a fake ``mender-artifact`` that records
its arguments, so they check exactly what the script asks mender-artifact
to build. One test uses the real mender-artifact and openssl, and is
skipped when they are not installed.
"""

import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import List, Optional

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT = REPO_ROOT / "mender" / "mender-configure-artifact.sh"

FAKE_MENDER_ARTIFACT = """#!{python}
import json, sys
with open({log!r}, "a") as f:
    f.write(json.dumps(sys.argv[1:]) + "\\n")
"""

pytestmark = pytest.mark.skipif(
    shutil.which("sh") is None or shutil.which("jq") is None,
    reason="sh and jq are required",
)


class Harness:
    def __init__(self, tmp_path: Path) -> None:
        self.dir = tmp_path
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        self.log = tmp_path / "calls.log"
        fake = bin_dir / "mender-artifact"
        fake.write_text(
            FAKE_MENDER_ARTIFACT.format(python=sys.executable, log=str(self.log))
        )
        fake.chmod(0o755)
        self.path = f"{bin_dir}:{Path(shutil.which('jq')).parent}:/usr/bin:/bin"
        self.key = tmp_path / "private.pem"
        self.key.write_text("not a real key; the fake does not read it\n")

    def config(self, data: object, name: str = "config.json") -> Path:
        p = self.dir / name
        p.write_text(json.dumps(data))
        return p

    def run(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["sh", str(SCRIPT), *args],
            cwd=self.dir,
            env={"PATH": self.path},
            capture_output=True,
            text=True,
        )

    def calls(self) -> List[List[str]]:
        if not self.log.exists():
            return []
        return [json.loads(line) for line in self.log.read_text().splitlines()]


def _value(args: List[str], flag: str) -> Optional[str]:
    return args[args.index(flag) + 1] if flag in args else None


def _values(args: List[str], flag: str) -> List[str]:
    return [args[i + 1] for i, a in enumerate(args) if a == flag]


@pytest.fixture
def h(tmp_path: Path) -> Harness:
    return Harness(tmp_path)


def test_builds_server_equivalent_signed_artifact(h: Harness) -> None:
    cfg = h.config({"timezone": "Europe/Oslo", "app.port": "8080"})
    r = h.run(
        "-c", str(cfg), "-t", "raspberrypi4", "-t", "qemux86-64",
        "-k", str(h.key), "-n", "cfg-1", "-o", "out.mender",
    )
    assert r.returncode == 0, r.stderr
    assert "wrote out.mender" in r.stdout

    (args,) = h.calls()
    assert args[:4] == ["--compression", "none", "write", "module-image"]
    assert _value(args, "-T") == "mender-configure"
    assert _value(args, "-n") == "cfg-1"
    assert _values(args, "--compatible-types") == ["raspberrypi4", "qemux86-64"]
    assert _value(args, "-m") == str(cfg)
    assert _value(args, "-k") == str(h.key)
    assert _value(args, "-o") == "out.mender"
    # Same provides/clears as the server-generated artifact, no defaults.
    assert _value(args, "--provides") == "data-partition.mender-configure.version:cfg-1"
    assert _value(args, "--clears-provides") == "data-partition.mender-configure.*"
    assert "--no-default-software-version" in args
    assert "--no-default-clears-provides" in args
    assert "-f" not in args  # no payload files


def test_default_name_and_output(h: Harness) -> None:
    cfg = h.config({"a": "b"})
    r = h.run("-c", str(cfg), "-t", "dev", "-k", str(h.key))
    assert r.returncode == 0, r.stderr
    (args,) = h.calls()
    name = _value(args, "-n")
    assert name is not None and name.startswith("configure-")
    assert _value(args, "-o") == f"{name}.mender"


def test_verify_with_public_key(h: Harness) -> None:
    cfg = h.config({"a": "b"})
    r = h.run("-c", str(cfg), "-t", "dev", "-k", str(h.key), "-o", "x.mender",
              "-K", "pub.pem")
    assert r.returncode == 0, r.stderr
    calls = h.calls()
    assert len(calls) == 2
    assert calls[1] == ["validate", "-k", "pub.pem", "x.mender"]


@pytest.mark.parametrize(
    "data",
    [
        {"nested": {"a": "b"}},
        {"number": 1},
        {"flag": True},
        {"list": ["a"]},
        ["not", "an", "object"],
        "string",
    ],
)
def test_rejects_non_flat_string_config(h: Harness, data: object) -> None:
    cfg = h.config(data)
    r = h.run("-c", str(cfg), "-t", "dev", "-k", str(h.key))
    assert r.returncode == 1
    assert "flat JSON object with string values" in r.stderr
    assert h.calls() == []


def test_rejects_invalid_json(h: Harness) -> None:
    cfg = h.dir / "config.json"
    cfg.write_text("{not json")
    r = h.run("-c", str(cfg), "-t", "dev", "-k", str(h.key))
    assert r.returncode == 1
    assert h.calls() == []


@pytest.mark.parametrize("drop", ["-c", "-t"])
def test_missing_required_option(h: Harness, drop: str) -> None:
    cfg = h.config({"a": "b"})
    opts = {"-c": str(cfg), "-t": "dev", "-k": str(h.key)}
    del opts[drop]
    args = [x for kv in opts.items() for x in kv]
    r = h.run(*args)
    assert r.returncode == 2
    assert "Usage:" in r.stderr
    assert h.calls() == []


def test_unsigned_without_key(h: Harness) -> None:
    cfg = h.config({"a": "b"})
    r = h.run("-c", str(cfg), "-t", "dev", "-n", "cfg-u", "-o", "u.mender")
    assert r.returncode == 0, r.stderr
    assert "UNSIGNED" in r.stderr
    (args,) = h.calls()
    assert "-k" not in args
    assert _value(args, "-T") == "mender-configure"
    assert _value(args, "--provides") == "data-partition.mender-configure.version:cfg-u"
    assert _value(args, "-o") == "u.mender"


def test_signed_has_no_warning(h: Harness) -> None:
    cfg = h.config({"a": "b"})
    r = h.run("-c", str(cfg), "-t", "dev", "-k", str(h.key))
    assert r.returncode == 0, r.stderr
    assert "UNSIGNED" not in r.stderr


def test_public_key_check_needs_private_key(h: Harness) -> None:
    cfg = h.config({"a": "b"})
    r = h.run("-c", str(cfg), "-t", "dev", "-K", "pub.pem")
    assert r.returncode == 2
    assert "-K needs -k" in r.stderr
    assert h.calls() == []


def test_missing_files(h: Harness) -> None:
    cfg = h.config({"a": "b"})
    r = h.run("-c", "nope.json", "-t", "dev", "-k", str(h.key))
    assert r.returncode == 1 and "cannot read nope.json" in r.stderr
    r = h.run("-c", str(cfg), "-t", "dev", "-k", "nokey.pem")
    assert r.returncode == 1 and "cannot read nokey.pem" in r.stderr
    assert h.calls() == []


@pytest.mark.skipif(
    shutil.which("mender-artifact") is None or shutil.which("openssl") is None,
    reason="real mender-artifact and openssl are required",
)
def test_real_mender_artifact(tmp_path: Path) -> None:
    def openssl(*args: str) -> None:
        subprocess.run(["openssl", *args], check=True, capture_output=True)

    for name in ("key", "other"):
        openssl("genpkey", "-algorithm", "EC", "-pkeyopt",
                "ec_paramgen_curve:P-256", "-out", str(tmp_path / f"{name}.pem"))
        openssl("pkey", "-in", str(tmp_path / f"{name}.pem"), "-pubout",
                "-out", str(tmp_path / f"{name}.pub"))
    cfg = tmp_path / "config.json"
    cfg.write_text(json.dumps({"timezone": "Europe/Oslo"}))
    out = tmp_path / "cfg.mender"

    r = subprocess.run(
        ["sh", str(SCRIPT), "-c", str(cfg), "-t", "dev", "-k",
         str(tmp_path / "key.pem"), "-n", "cfg-real", "-o", str(out),
         "-K", str(tmp_path / "key.pub")],
        capture_output=True, text=True,
    )
    assert r.returncode == 0, r.stderr

    read = subprocess.run(["mender-artifact", "read", str(out)],
                          capture_output=True, text=True, check=True).stdout
    assert "Type: mender-configure" in read
    assert "data-partition.mender-configure.version: cfg-real" in read
    assert "Clears Provides: [data-partition.mender-configure.*]" in read
    assert '"timezone": "Europe/Oslo"' in read

    wrong = subprocess.run(
        ["mender-artifact", "validate", "-k", str(tmp_path / "other.pub"), str(out)],
        capture_output=True, text=True,
    )
    assert wrong.returncode != 0

    unsigned = tmp_path / "unsigned.mender"
    r = subprocess.run(
        ["sh", str(SCRIPT), "-c", str(cfg), "-t", "dev", "-n", "cfg-u",
         "-o", str(unsigned)],
        capture_output=True, text=True,
    )
    assert r.returncode == 0, r.stderr
    read = subprocess.run(["mender-artifact", "read", str(unsigned)],
                          capture_output=True, text=True, check=True).stdout
    assert "Signature: no signature" in read
    assert "data-partition.mender-configure.version: cfg-u" in read
