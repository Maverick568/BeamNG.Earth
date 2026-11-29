import json, os, pathlib, re, shutil, subprocess, sys, tempfile
ROOT = pathlib.Path.cwd()
DATA = pathlib.Path(__file__).resolve().parent
DEV = "d96fadb38517cf831f059715d0872beeb1d450cf"
PRS = json.loads((DATA / "inputs.json").read_text())["prs"]
RES = json.loads((DATA / "resolutions.json").read_text())
def run(*args, **kw):
    print("+", " ".join(args), flush=True)
    return subprocess.run(args, check=True, **kw)
def out(*args):
    return subprocess.check_output(args, text=True).strip()
def resolve():
    for name in out("git", "diff", "--name-only", "--diff-filter=U").splitlines():
        p = pathlib.Path(name)
        s = p.read_text()
        def fix(m):
            a,b=m.group(1),m.group(2)
            matches=[r for r in RES if r["path"] == name and r["a"] == a and r["b"] == b]
            if len(matches) == 0:
                print("UNRESOLVED_FILE", name, flush=True)
                print(m.group(0), flush=True)
                raise RuntimeError("Unreviewed conflict")
            return matches[0]["resolved"]
        s=re.sub(r"^<<<<<<< .*\n(.*?)^=======\n(.*?)^>>>>>>> .*\n",fix,s,flags=re.M|re.S)
        if re.search(r"^(<<<<<<<|=======|>>>>>>>)",s,re.M):
            raise RuntimeError(name)
        p.write_text(s)
        run("git","add",name)
def merge(ref):
    p=subprocess.run(["git","merge","--no-commit","--no-ff",ref])
    if p.returncode:
        if not out("git","diff","--name-only","--diff-filter=U"):
            raise RuntimeError("Merge failed without resolvable conflicts")
        resolve()
    run("git","diff","--check","--cached")
def validate(n):
    changed=out("git","diff","--name-only",DEV,"HEAD").splitlines()
    tests=[pathlib.Path(p).stem for p in changed if p.startswith("server/tests/test_") and p.endswith(".py")]
    tests=sorted(set(tests+["test_blockworker","test_worldprops","test_experimental"]))
    run(sys.executable,"tools/run_tests.py",*tests,"--par","3","--timeout","300","--logs",f"build/integration-tests/{n}")
    run(sys.executable,"tools/run_lua_tests.py","test_settings","test_trees")
run("git","config","user.name","Codex")
run("git","config","user.email","codex@users.noreply.github.com")
candidates=[]
for p in PRS:
    n,sha=p["n"],p["sha"]
    run("git","checkout","--detach",DEV)
    merge(sha)
    run("git","commit","-m",f"Merge PR #{n} with dev d96fadb; retain upstream and feature behavior")
    validate(n)
    branch=f"codex/resolved-pr-{n}-20261129"
    run("git","branch",branch)
    candidates.append(out("git","rev-parse","HEAD"))
run("git","checkout","--detach",DEV)
for sha in candidates:
    merge(sha)
    run("git","commit","-m","Combine validated PR changes")
s=pathlib.Path("server/mapdata.py").read_text()
patch=json.loads((DATA/"osmfix.json").read_text())
assert s.count(patch["before"]) == 1
pathlib.Path("server/mapdata.py").write_text(s.replace(patch["before"],patch["after"]))
shutil.copyfile(DATA/"regression.py","server/tests/test_osm_rejoin.py")
run("git","add","server/mapdata.py","server/tests/test_osm_rejoin.py")
run("git","commit","-m","Rebuild prejoined synthetic OSM roads before appending current data")
run(sys.executable,"tools/run_tests.py","test_osm_rejoin","test_osmtagsjoin","test_mapgeom","test_mapdata","test_worldprops","test_blockworker","--par","3","--timeout","300","--logs","build/integration-tests/combined")
run(sys.executable,"tools/run_lua_tests.py")
run("git","branch","codex/combined-dev-20261129")
bundle = pathlib.Path(os.environ["RUNNER_TEMP"]) / "validated-bundle"
bundle.mkdir(exist_ok=True)
refs = [f"refs/heads/codex/resolved-pr-{p['n']}-20261129" for p in PRS] + ["refs/heads/codex/combined-dev-20261129"]
run("git","bundle","create",str(bundle/"integration.bundle"),*refs,"^"+DEV)
(bundle/"heads.json").write_text(json.dumps({ref: out("git","rev-parse",ref) for ref in refs}, indent=2))
print("COMBINED_HEAD",out("git","rev-parse","HEAD"),flush=True)

source = pathlib.Path(os.environ["RUNNER_TEMP"]) / "validated-source"
source.mkdir(exist_ok=True)
run("git","archive","--format=tar","-o",str(source/"source.tar"),"HEAD")
