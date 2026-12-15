"""Reproduce the two self-hosted HQ dependencies from verified npm archives."""
import argparse
import base64
import hashlib
import io
import tarfile
from pathlib import Path
from urllib.request import urlopen

OUT = Path(__file__).resolve().parents[1] / "assets/hq/vendor"
PACKAGES = {
    "three/-/three-0.180.0.tgz": (
        "o+qycAMZrh+TsE01GqWUxUIKR1AL0S8pq7zDkYOQw8GqfX8b8VoCKYUoHbhiX5j+7hr8XsuHDVU6+gkQJQKg9w==",
        {"build/three.core.min.js": "three.core.min.js",
         "build/three.module.min.js": "three.module.min.js", "LICENSE": "three-LICENSE.txt"}),
    "@fontsource-variable/inter/-/inter-5.2.8.tgz": (
        "kOfP2D+ykbcX/P3IFnokOhVRNoTozo5/JxhAIVYLpea/UBmCQ/YWPBfWIDuBImXX/15KH+eKh4xpEUyS2sQQGQ==",
        {"files/inter-latin-wght-normal.woff2": "inter.woff2", "LICENSE": "inter-OFL.txt"}),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Compare without writing files")
    args = parser.parse_args()
    for package, (digest, members) in PACKAGES.items():
        with urlopen("https://registry.npmjs.org/" + package, timeout=60) as response:
            data = response.read()
        if hashlib.sha512(data).digest() != base64.b64decode(digest):
            raise SystemExit(f"Unexpected archive digest for {package}")
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
            for member, dest in members.items():
                content = archive.extractfile("package/" + member).read()
                path = OUT / dest
                if args.check:
                    if path.read_bytes() != content:
                        raise SystemExit(f"Vendor drift in {dest}")
                else:
                    OUT.mkdir(exist_ok=True, parents=True)
                    path.write_bytes(content)
                print(dest, hashlib.sha256(content).hexdigest())


if __name__ == "__main__":
    main()
