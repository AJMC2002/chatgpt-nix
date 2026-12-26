# ChatGPT desktop for Nix

[![LinkedIn](https://img.shields.io/badge/LinkedIn-0A66C2?style=flat-square)](https://www.linkedin.com/in/le-moski)
[![Donate](https://img.shields.io/badge/Donate-C2410C?style=flat-square)](https://github.com/AJMC2002/AJMC2002/blob/main/DONATE.md)
[![More projects](https://img.shields.io/badge/More_projects-333?style=flat-square&logo=github)](https://github.com/AJMC2002?tab=repositories)
[![License](https://img.shields.io/badge/License-MIT-555?style=flat-square)](LICENSE)

Packages OpenAI's official ChatGPT desktop app for x86_64/aarch64 Linux and Apple-silicon macOS. Linux uses version-pinned `.deb` files from [OpenAI's Linux downloads](https://learn.chatgpt.com/docs/linux/linux-app); macOS uses the existing `nixpkgs#chatgpt` package. Intel macOS is not supported.

```sh
nix run github:AJMC2002/chatgpt-nix
```

For NixOS, add the flake as an input, then install its output:

```nix
inputs.chatgpt.url = "github:AJMC2002/chatgpt-nix";

# In a NixOS module with inputs and pkgs in scope:
environment.systemPackages = [
  inputs.chatgpt.packages.${pkgs.stdenv.hostPlatform.system}.default
];
```

The Linux package installs `bin/chatgpt`, the vendor's `chatgpt.desktop` under `share/applications`, and its icon under `share/pixmaps`. Desktop environments should add it to their application launcher; refresh the launcher or start a new session if it does not appear immediately. A desktop *shortcut* in `~/Desktop` is not created automatically.

Nix pins the vendor binary by SHA-256 in `package.nix`. The Linux build uses `patch-asar.py` to make bundled plugin copies writable and bypass a `process.report` probe that crashes the bundled runtime on NixOS. Patches preserve byte lengths and fail the build if the expected source patterns change. The app itself is proprietary OpenAI software; this repository contains only packaging code and does not redistribute the binary. NixOS is not an officially supported Linux distribution for the app, so runtime behavior may differ from OpenAI's supported distributions.

## Updating Linux

The **Update ChatGPT** GitHub Actions workflow runs daily at 07:23 UTC and can be run manually on `main` from the Actions tab (or `gh workflow run update.yml`). It:

1. Reads the official stable apt `Release` and both `Packages` indexes over HTTPS, verifies index sizes/SHA-256, and requires matching latest amd64/arm64 versions.
2. Prefetches both `.deb` files with their advertised SHA-256 and checks their sizes and Debian package/version/architecture metadata before changing any pins. Downgrades, same-version hash changes, and unexpected metadata/layouts fail closed.
3. Runs updater tests, evaluates both Linux derivations, and builds on native x86_64 and ARM64 GitHub-hosted runners. No changes to `flake.lock` are allowed.
4. Only after both builds succeed, atomically pushes the pin commit and `v<VERSION>` tag, then creates a GitHub release without binary attachments. It publishes directly in the same workflow: pushes made with `GITHUB_TOKEN` do **not** trigger a second release workflow. Only the publishing job has `contents: write` permission; no PAT is needed.

Unchanged scheduled checks skip builds/publication. A manual run always builds and can finish a release if its tag was pushed but the GitHub release API failed. Recovery accepts a tag from an earlier commit on `main` only if the diff since that tag is limited to `README.md` and `.github/workflows/`. Existing tags are never moved; if `main` advances during validation, rerun on the new revision. Repository rules must permit the publishing job to push to `main` and create tags. Workflow failures require maintainer review, especially when upstream changes the strict ASAR patch patterns.

To update and check locally (requires Nix with flakes, curl, Python 3 and `dpkg-deb`):

```sh
nix shell --inputs-from . nixpkgs#python3 nixpkgs#dpkg -c python3 scripts/update.py
nix shell --inputs-from . nixpkgs#python3 -c python3 -m unittest discover -s scripts -p 'test_*.py' -v
nix eval --raw .#packages.x86_64-linux.default.drvPath
nix eval --raw .#packages.aarch64-linux.default.drvPath
NIXPKGS_ALLOW_UNFREE=1 nix build --impure --no-link .#default
```

The updater trusts the official HTTPS endpoint and its checksums; it does not verify apt signatures independently. CI checks packaging, not GUI/login or Local Work behavior. macOS continues to use the locked nixpkgs package and is not updated or built by this workflow.
