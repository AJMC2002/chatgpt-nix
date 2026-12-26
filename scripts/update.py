#!/usr/bin/env python3
"""Refresh Linux pins from OpenAI's stable apt repository; fail before writing on error."""

import base64
import hashlib
import json
import re
import subprocess
from email.parser import Parser
from pathlib import Path

ROOT = "https://persistent.oaistatic.com/codex-app-prod/linux/deb/"
ARCHES = ("amd64", "arm64")


def fetch(path):
    return subprocess.run(
        ["curl", "--fail", "--silent", "--show-error", "--location", "--retry", "3",
         "--connect-timeout", "30", "--max-time", "120", ROOT + path],
        check=True, capture_output=True,
    ).stdout


def verify(data, size, sha256):
    if len(data) != int(size) or hashlib.sha256(data).hexdigest() != sha256:
        raise ValueError("apt index size/SHA256 mismatch")


def latest_package(data, arch):
    packages = []
    for stanza in re.split(r"\n\s*\n", data.decode()):
        fields = Parser().parsestr(stanza)
        if fields.get("Package") != "chatgpt":
            continue
        for key in ("Package", "Version", "Architecture", "Filename", "Size", "SHA256"):
            if len(fields.get_all(key, [])) != 1:
                raise ValueError(f"missing/duplicate apt field: {key}")
        version = fields["Version"]
        if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
            raise ValueError(f"unsupported upstream version: {version}")
        filename = f"pool/main/c/chatgpt/chatgpt_{version}_{arch}.deb"
        if fields["Architecture"] != arch or fields["Filename"] != filename:
            raise ValueError(f"unexpected architecture/filename for {arch}")
        if not re.fullmatch(r"[0-9a-f]{64}", fields["SHA256"]):
            raise ValueError("invalid SHA256")
        if not fields["Size"].isdigit() or int(fields["Size"]) <= 0:
            raise ValueError("invalid artifact size")
        packages.append(dict(fields.items()))
    if not packages:
        raise ValueError(f"no chatgpt package for {arch}")
    versions = [item["Version"] for item in packages]
    if len(versions) != len(set(versions)):
        raise ValueError(f"duplicate versions for {arch}")
    return max(packages, key=lambda item: version_key(item["Version"]))


def version_key(version):
    return tuple(map(int, version.split(".")))


def sri(package):
    return "sha256-" + base64.b64encode(bytes.fromhex(package["SHA256"])).decode()


def replace_once(pattern, replacement, source):
    result, count = re.subn(pattern, lambda _: replacement, source)
    if count != 1:
        raise ValueError(f"expected one package.nix match for {pattern}, got {count}")
    return result


def render(source, packages):
    versions = {package["Version"] for package in packages.values()}
    if len(versions) != 1:
        raise ValueError("amd64 and arm64 versions disagree; wait for upstream publication")
    version = versions.pop()
    current = re.findall(r'    version = "([0-9.]+)";', source)
    if len(current) != 1:
        raise ValueError("expected one current version in package.nix")
    if version_key(version) < version_key(current[0]):
        raise ValueError("refusing an upstream downgrade")
    result = replace_once(r'    version = "[0-9.]+";', f'    version = "{version}";', source)
    result = replace_once(
        r"chatgpt_[0-9.]+_\$\{arch\}\.deb", f"chatgpt_{version}_${{arch}}.deb", result
    )
    for arch in ARCHES:
        result = replace_once(
            rf'    {arch} = "sha256-[A-Za-z0-9+/=]+";',
            f'    {arch} = "{sri(packages[arch])}";',
            result,
        )
    if version == current[0] and result != source:
        raise ValueError("upstream changed an existing version's hashes; review manually")
    return result


def validate_artifact(package):
    # Prefetch into the store so the subsequent build reuses the verified download.
    result = subprocess.run(
        ["nix", "store", "prefetch-file", "--json", "--name",
         Path(package["Filename"]).name, "--expected-hash", sri(package),
         ROOT + package["Filename"]],
        check=True, capture_output=True, text=True,
    )
    artifact = Path(json.loads(result.stdout)["storePath"])
    if artifact.stat().st_size != int(package["Size"]):
        raise ValueError("deb size mismatch")
    metadata = subprocess.run(
        ["dpkg-deb", "--show", "--showformat=${Package}\n${Version}\n${Architecture}\n", str(artifact)],
        check=True, capture_output=True, text=True,
    ).stdout.splitlines()
    if metadata != ["chatgpt", package["Version"], package["Architecture"]]:
        raise ValueError("deb control metadata disagrees with apt index")


def update(path):
    release = Parser().parsestr(fetch("dists/stable/Release").decode())
    checksums = {}
    for line in release["SHA256"].splitlines():
        if line.strip():
            digest, size, name = line.split()
            checksums[name] = (size, digest)
    packages = {}
    for arch in ARCHES:
        name = f"main/binary-{arch}/Packages"
        data = fetch("dists/stable/" + name)
        verify(data, *checksums[name])
        packages[arch] = latest_package(data, arch)
    source = path.read_text()
    updated = render(source, packages)
    version = packages["amd64"]["Version"]
    if updated == source:
        print(f"ChatGPT {version}: pins already current")
        return
    for arch in ARCHES:
        validate_artifact(packages[arch])
        print(f"{arch}: {version} {sri(packages[arch])}")
    path.write_text(updated)


if __name__ == "__main__":
    update(Path(__file__).resolve().parents[1] / "package.nix")
