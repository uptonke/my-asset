"""CI-only isolated revert rehearsal of the V100 candidate, not live rollback."""
import argparse
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory


def git(*args,cwd=None):
    return subprocess.check_output(["git",*args],cwd=cwd,text=True,
                                   stderr=subprocess.STDOUT).strip()


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--base",required=True)
    p.add_argument("--head",required=True)
    a=p.parse_args()
    if not all(re.fullmatch("[0-9a-f]{40}",x) for x in (a.base,a.head)):
        raise SystemExit("ROLLBACK_SHA")
    if git("rev-list","--parents","-n","1",a.head).split()!=[a.head,a.base]:
        raise SystemExit("ROLLBACK_NOT_SINGLE_COMMIT")
    baseline=git("rev-parse",a.base+"^{tree}")
    with TemporaryDirectory(prefix="aos-rollback-") as d:
        work=Path(d)/"checkout"
        git("worktree","add","--detach",str(work),a.head)
        try:
            if git("status","--porcelain",cwd=work):
                raise SystemExit("ROLLBACK_DIRTY")
            git("revert","--no-commit",a.head,cwd=work)
            if git("write-tree",cwd=work)!=baseline:
                raise SystemExit("ROLLBACK_TREE_MISMATCH")
            if git("diff","--name-only",cwd=work):
                raise SystemExit("ROLLBACK_UNSTAGED")
        finally:
            git("worktree","remove","--force",str(work))
    print("AOS_V100_ISOLATED_REVERT_TREE_PASS",a.head,baseline)


if __name__=="__main__":
    main()
