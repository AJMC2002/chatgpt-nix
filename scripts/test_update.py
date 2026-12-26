import hashlib
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import update


def index(arch="amd64", version="26.1218.51550"):
    return (
        f"Package: chatgpt\nVersion: {version}\nArchitecture: {arch}\n"
        f"Filename: pool/main/c/chatgpt/chatgpt_{version}_{arch}.deb\n"
        f"Size: 123\nSHA256: {'a' * 64}\nDescription: ChatGPT\n continuation\n"
    ).encode()


class UpdateTests(unittest.TestCase):
    def setUp(self):
        self.source = (Path(__file__).resolve().parents[1] / "package.nix").read_text()
        # Keep fixtures independent of the repository's current upstream version.
        self.source = update.replace_once(
            r'    version = "[0-9.]+";', '    version = "26.1200.1";', self.source
        )
        self.source = update.replace_once(
            r"chatgpt_[0-9.]+_\$\{arch\}\.deb", "chatgpt_26.1200.1_${arch}.deb", self.source
        )
        self.packages = {arch: update.latest_package(index(arch), arch) for arch in update.ARCHES}

    def test_latest_numeric_version_and_continuation(self):
        data = index(version="26.9.999") + b"\n" + index(version="26.10.1")
        self.assertEqual(update.latest_package(data, "amd64")["Version"], "26.10.1")

    def test_rejects_bad_metadata(self):
        for old, new in [
            (b"Architecture: amd64", b"Architecture: arm64"),
            (b"pool/main/c/chatgpt/", b"../../"),
            (b"26.1218.51550", b"26.1;bad"),
            (b"Size: 123", b"Size: -1"),
            (b"SHA256: " + b"a" * 64, b"SHA256: bad"),
            (b"Version: ", b"Version: duplicate\nVersion: "),
        ]:
            with self.subTest(new=new), self.assertRaises(ValueError):
                update.latest_package(index().replace(old, new), "amd64")
        with self.assertRaises(ValueError):
            update.latest_package(index() + b"\n" + index(), "amd64")
        with self.assertRaises(ValueError):
            update.latest_package(b"Package: other\n", "amd64")

    def test_release_checksums_and_sizes(self):
        data = index()
        digest = hashlib.sha256(data).hexdigest()
        update.verify(data, str(len(data)), digest)
        for size, checksum in [(len(data) + 1, digest), (len(data), "0" * 64)]:
            with self.assertRaises(ValueError):
                update.verify(data, size, checksum)

    def test_render_and_noop(self):
        result = update.render(self.source, self.packages)
        self.assertIn('version = "26.1218.51550";', result)
        self.assertIn("chatgpt_26.1218.51550_${arch}.deb", result)
        for arch in update.ARCHES:
            self.assertIn(f'{arch} = "{update.sri(self.packages[arch])}";', result)
        self.assertEqual(update.render(result, self.packages), result)
        self.assertEqual(len(self.source.splitlines()), len(result.splitlines()))

    def test_rejects_partial_publication_downgrade_and_hash_drift(self):
        self.packages["arm64"]["Version"] = "26.1217.1"
        with self.assertRaises(ValueError):
            update.render(self.source, self.packages)
        self.packages["amd64"]["Version"] = "26.1199.1"
        self.packages["arm64"]["Version"] = "26.1199.1"
        with self.assertRaises(ValueError):
            update.render(self.source, self.packages)
        self.packages["amd64"]["Version"] = "26.1200.1"
        self.packages["arm64"]["Version"] = "26.1200.1"
        with self.assertRaises(ValueError):
            update.render(self.source, self.packages)

    def test_rejects_package_layout_drift(self):
        with self.assertRaises(ValueError):
            update.render(self.source.replace("    arm64 =", "    changed ="), self.packages)

    def test_artifact_metadata_and_size(self):
        package = self.packages["amd64"]
        with tempfile.TemporaryDirectory() as directory:
            artifact = Path(directory) / "chatgpt.deb"
            artifact.write_bytes(b"x" * int(package["Size"]))
            prefetch = subprocess.CompletedProcess([], 0, json.dumps({"storePath": str(artifact)}))
            good = "chatgpt\n26.1218.51550\namd64\n"
            for metadata in (good, good.replace("amd64", "arm64"), good.replace("51550", "1")):
                with patch.object(update.subprocess, "run", side_effect=[
                    prefetch, subprocess.CompletedProcess([], 0, metadata)
                ]) as run:
                    if metadata == good:
                        update.validate_artifact(package)
                    else:
                        with self.assertRaises(ValueError):
                            update.validate_artifact(package)
                    self.assertIn(update.sri(package), run.call_args_list[0].args[0])
                    self.assertTrue(run.call_args_list[0].kwargs["check"])
            artifact.write_bytes(b"truncated")
            with patch.object(update.subprocess, "run", return_value=prefetch), self.assertRaises(ValueError):
                update.validate_artifact(package)

    def test_no_write_if_second_artifact_fails(self):
        indexes = {f"dists/stable/main/binary-{arch}/Packages": index(arch) for arch in update.ARCHES}
        release = "SHA256:\n" + "".join(
            f" {hashlib.sha256(data).hexdigest()} {len(data)} {name.removeprefix('dists/stable/')}\n"
            for name, data in indexes.items()
        )
        responses = {"dists/stable/Release": release.encode(), **indexes}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "package.nix"
            path.write_text(self.source)
            with patch.object(update, "fetch", side_effect=responses.__getitem__), patch.object(
                update, "validate_artifact", side_effect=[None, ValueError("bad arm64 deb")]
            ), patch("builtins.print"), self.assertRaises(ValueError):
                update.update(path)
            self.assertEqual(path.read_text(), self.source)


if __name__ == "__main__":
    unittest.main()
