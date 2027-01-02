{
  autoPatchelfHook,
  coreutils,
  fetchurl,
  lib,
  makeWrapper,
  nspr,
  nss,
  python3,
  stdenvNoCC,
  xz,
  alsa-lib,
  at-spi2-atk,
  at-spi2-core,
  atk,
  cairo,
  cups,
  dbus,
  expat,
  gdk-pixbuf,
  glib,
  gtk3,
  libdrm,
  libgbm,
  libglvnd,
  libnotify,
  libusb1,
  libx11,
  libxcb,
  libxcomposite,
  libxdamage,
  libxext,
  libxfixes,
  libxkbcommon,
  libxrandr,
  pango,
  qt5,
  qt6,
  systemd,
  tpm2-tss,
  xdg-utils,
}: let
  arch =
    {
      x86_64-linux = "amd64";
      aarch64-linux = "arm64";
    }.${
      stdenvNoCC.hostPlatform.system
    };
  hashes = {
    amd64 = "sha256-NRQA3yY88sfuNZC4qz+c8Nu9gbzc9mUGlEERRDm13Nk=";
    arm64 = "sha256-0JdX5eFmw6b7CtmsooBRnWwnrtGKMYn2rzA/SZq/MGc=";
  };
in
  stdenvNoCC.mkDerivation {
    pname = "chatgpt";
    version = "26.1218.151242";

    src = fetchurl {
      url = "https://persistent.oaistatic.com/codex-app-prod/linux/deb/pool/main/c/chatgpt/chatgpt_26.1218.151242_${arch}.deb";
      hash = hashes.${arch};
    };

    nativeBuildInputs = [
      autoPatchelfHook
      makeWrapper
      python3
      xz
    ];

    buildInputs = [
      alsa-lib
      at-spi2-atk
      at-spi2-core
      atk
      cairo
      cups
      dbus
      expat
      gdk-pixbuf
      glib
      gtk3
      libdrm
      libgbm
      libglvnd
      libnotify
      libusb1
      libx11
      libxcb
      libxcomposite
      libxdamage
      libxext
      libxfixes
      libxkbcommon
      libxrandr
      nspr
      nss
      pango
      qt6.qtbase
      systemd
      tpm2-tss
    ];

    dontWrapQtApps = true;
    preFixup = ''
      addAutoPatchelfSearchPath ${qt5.qtbase.out}/lib
    '';

    # Bundled musl prebuilds aren't used by the glibc Linux app.
    autoPatchelfIgnoreMissingDeps = ["libc.musl-x86_64.so.1" "libc.musl-aarch64.so.1"];

    unpackPhase = ''
      runHook preUnpack
      ar x "$src"
      runHook postUnpack
    '';

    installPhase = ''
      mkdir -p "$out"
      tar -xJf data.tar.xz -C "$out" \
        ./usr/lib/chatgpt ./usr/share/applications/chatgpt.desktop ./usr/share/pixmaps/chatgpt.png
      mv "$out/usr/lib" "$out/lib"
      mv "$out/usr/share" "$out/share"
      rmdir "$out/usr"
      chmod u+w "$out/lib/chatgpt/resources/app.asar"
      python3 ${./patch-asar.py} "$out/lib/chatgpt/resources/app.asar"
      substituteInPlace "$out/share/applications/chatgpt.desktop" \
        --replace-fail 'Exec=chatgpt %U' "Exec=$out/bin/chatgpt %U"
      makeWrapper "$out/lib/chatgpt/ChatGPT" "$out/bin/chatgpt" \
        --chdir "$out/lib/chatgpt" \
        --prefix PATH : ${lib.makeBinPath [coreutils xdg-utils]}
    '';

    meta = {
      description = "ChatGPT desktop application by OpenAI";
      homepage = "https://chatgpt.com/";
      license = lib.licenses.unfree;
      mainProgram = "chatgpt";
      platforms = ["x86_64-linux" "aarch64-linux"];
    };
  }
