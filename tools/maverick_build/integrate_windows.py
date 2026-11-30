"""Reproduce the reviewed merge for the Windows build of 8eceb785."""
import hashlib
import json
from pathlib import Path
import re
import subprocess

dev = "8eceb78584e82fb13bdca34d748700db60ecfdb3"
heads = {
    1362: "413790f72959e79a80806a56087a334ab5e7ead9",
    1485: "47b6765380af315094cd979fcb7372d3c6b9098a",
    1486: "2eb0977a25f27ffc8215bf0b572fe9f2c1110e97",
    1519: "abff1d3d45e761f48b49e9c4355bd3bb4e3ff32e",
}
expected_tree = "7aaea442f61226181ded7af5e8cac0bc4a734b57"
assets = Path(__file__).resolve().parent
resolutions = json.loads((assets / "resolutions.json").read_text(encoding="utf-8"))
conflict = re.compile(r"^<<<<<<< [^\n]*\n(.*?)^=======\n(.*?)^>>>>>>> [^\n]*\n", re.M | re.S)

def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()

def resolve(hunk):
    left, right = hunk.groups()
    key = hashlib.sha256((left + "\0" + right).encode()).hexdigest()[:16]
    replacement = resolutions[key]
    return {"@A": left, "@B": right, "@AB": left + right}.get(replacement, replacement)

git("config", "core.autocrlf", "false")
git("config", "user.email", "build@users.noreply.github.com")
git("config", "user.name", "Windows build")
git("remote", "add", "upstream-build", "https://github.com/TecnaGamer/BeamNG.Earth.git")
git("config", "remote.upstream-build.promisor", "true")
git("config", "remote.upstream-build.partialclonefilter", "blob:none")
git("fetch", "--no-tags", "--depth=350", "--filter=blob:none", "upstream-build", dev, *heads.values())
git("checkout", "--detach", dev)
for number, sha in heads.items():
    result = subprocess.run(["git", "merge", "--no-commit", "--no-ff", sha])
    if result.returncode:
        files = git("diff", "--name-only", "--diff-filter=U").splitlines()
        if not files:
            result.check_returncode()
        for name in files:
            path = Path(name)
            merged, count = conflict.subn(resolve, path.read_text(encoding="utf-8"))
            if not count:
                raise ValueError(f"Unexpected conflict in {name}")
            path.write_bytes(merged.encode("utf-8"))
            git("add", "--", name)
    git("commit", "-m", f"Include PR #{number}")
git("apply", "--index", str(assets / "compatibility.patch"))
actual = git("write-tree")
if actual != expected_tree:
    raise RuntimeError(f"Integrated tree {actual} differs from reviewed tree {expected_tree}")
print(f"Verified source tree {actual}")
