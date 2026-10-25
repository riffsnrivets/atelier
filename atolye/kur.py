#!/usr/bin/env python3
"""Atölye aracını bu makineye kurar.

  python kur.py                       # denetler, `atolye` komutunu kurar
  python kur.py --atolye C:/Proje     # ayrıca o klasörü atölyeye çevirir
  python kur.py --komut-klasoru D:/bin --fteqcc C:/.../fteqcc64.exe

Yaptıkları:
  1. Python (3.10+) ve git'i denetler.
  2. codex, agy ve claude'u PATH'te bulur; hangisinin abonelikle giriş yaptığını raporlar.
  3. PATH'teki bir klasöre `atolye` komutunu (bu klasördeki dagitici.py'yi çağıran kısa script) yazar.
  4. İstenirse bir klasörü atölyeye çevirir (`atolye kur`) ve oluşturduğu dosyaları git'e commit eder.
Hiçbir aracın ayarını değiştirmez; eksikleri yalnızca raporlar.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ARAC = Path(__file__).resolve().parent
DAGITICI = ARAC / "dagitici.py"


def calistir(komut):
    try:
        s = subprocess.run(komut, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
        return (s.stdout + s.stderr).strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return f"<çalışmadı: {e}>"


def denetle():
    sonuc = []
    iyi = True
    if sys.version_info < (3, 10):
        sonuc.append(f"  ✗ Python {sys.version.split()[0]}: en az 3.10 gerekli")
        iyi = False
    else:
        sonuc.append(f"  ✓ Python {sys.version.split()[0]} ({sys.executable})")
    if shutil.which("git"):
        sonuc.append("  ✓ git (baz'lı görevlerde diff için)")
    else:
        sonuc.append("  ✗ git bulunamadı: baz'lı görevlerin diff'i alınamaz")

    codex = shutil.which("codex")
    if not codex:
        sonuc.append("  - codex bulunamadı (npm i -g @openai/codex, sonra codex login)")
    else:
        durum = calistir([codex, "login", "status"])
        isaret = "✓" if "chatgpt" in durum.lower() else "✗"
        sonuc.append(f"  {isaret} codex: {durum.splitlines()[-1] if durum else '?'}"
                     + ("" if isaret == "✓" else "  → `codex login` ile ChatGPT hesabınla giriş yap"))

    claude = shutil.which("claude")
    if not claude:
        sonuc.append("  - claude bulunamadı (Claude Code; işçi/inceleyici/hakem için)")
    else:
        try:
            d = json.loads(calistir([claude, "auth", "status"]))
            uygun = d.get("loggedIn") and d.get("authMethod") == "claude.ai"
            sonuc.append(f"  {'✓' if uygun else '✗'} claude: {d.get('authMethod')} ({d.get('email', '?')})"
                         + ("" if uygun else "  → `claude` ile claude.ai hesabınla giriş yap"))
        except json.JSONDecodeError:
            sonuc.append("  ? claude: giriş durumu okunamadı")

    agy = shutil.which("agy")
    if not agy:
        sonuc.append("  - agy bulunamadı (Antigravity CLI)")
    else:
        log = sorted((Path.home() / ".gemini" / "antigravity-cli" / "log").glob("cli-*.log"))
        giris = None
        if log:
            m = re.search(r"authMethod=(\w+)", log[-1].read_text(encoding="utf-8", errors="replace"))
            giris = m and m.group(1)
        if giris == "consumer":
            sonuc.append("  ✓ agy: Google hesabı (son oturum authMethod=consumer)")
        else:
            sonuc.append(f"  ? agy: giriş türü {giris or 'bilinmiyor'}; her turda dağıtıcı ayrıca denetler")
    return iyi, sonuc


def komut_klasoru_sec(acik):
    if acik:
        return Path(acik)
    yollar = [Path(p).resolve() for p in os.environ.get("PATH", "").split(os.pathsep) if p]
    for aday in (Path.home() / ".local" / "bin", Path.home() / "bin"):
        if aday.resolve() in yollar:
            return aday
    return Path.home() / ".local" / "bin"


def cmd_yolu(yol):
    """cmd .bat/.cmd dosyasını yerel kod sayfasıyla okur; ASCII olmayan yollar için 8.3 kısa ad."""
    yol = str(yol)
    if yol.isascii():
        return yol
    import ctypes
    tampon = ctypes.create_unicode_buffer(32768)
    if ctypes.windll.kernel32.GetShortPathNameW(yol, tampon, len(tampon)) and tampon.value.isascii():
        return tampon.value
    return yol  # kısa ad yok; aşağıda "oem" kodlamasıyla yazılır


def komut_yaz(klasor):
    klasor.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        hedef = klasor / "atolye.cmd"
        satir = f'@"{cmd_yolu(sys.executable)}" "{cmd_yolu(DAGITICI)}" %*\r\n'
        try:
            hedef.write_bytes(satir.encode("oem"))
        except UnicodeEncodeError:
            sys.exit(f"Yol cmd kod sayfasında yazılamıyor; aracı ASCII bir yola taşı: {DAGITICI}")
        # Git Bash (VS Code terminali olabilir) .cmd'yi uzantısız adla bulamaz; ona ayrı sh script'i.
        sh = klasor / "atolye"
        sh.write_text(f'#!/bin/sh\nexec "{Path(sys.executable).as_posix()}" "{DAGITICI.as_posix()}" "$@"\n',
                      encoding="utf-8", newline="\n")
    else:
        hedef = klasor / "atolye"
        hedef.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{DAGITICI}" "$@"\n', encoding="utf-8")
        hedef.chmod(0o755)
    yollar = [Path(p).resolve() for p in os.environ.get("PATH", "").split(os.pathsep) if p]
    return hedef, klasor.resolve() in yollar


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description="Atölye aracını kurar")
    p.add_argument("--atolye", help="Atölyeye çevrilecek klasör")
    p.add_argument("--fteqcc", help="Atölye için QuakeC derleyicisinin yolu")
    p.add_argument("--komut-klasoru", help="`atolye` komutunun yazılacağı klasör (PATH'te olmalı)")
    p.add_argument("--commit-yok", action="store_true", help="Atölye kurulumundan sonra git commit yapma")
    p.add_argument("--sina", action="store_true", help="Sonunda `atolye sina` çalıştır (abonelikler + agy izin kapısı, ~1-2 dk)")
    args = p.parse_args()

    print(f"Atölye aracı: {ARAC}\n\nDenetim:")
    iyi, sonuc = denetle()
    print("\n".join(sonuc))
    if not iyi:
        sys.exit("\nKurulum durdu: eksik zorunlu bileşen var.")

    hedef, pathte = komut_yaz(komut_klasoru_sec(args.komut_klasoru))
    print(f"\nKomut: {hedef}", flush=True)
    if not pathte:
        print(f"  ! {hedef.parent} PATH'te değil. Ekle ya da tam yolla çağır.")

    if args.atolye:
        komut = [sys.executable, str(DAGITICI), "--kok", args.atolye, "kur"]
        if args.fteqcc:
            komut += ["--fteqcc", args.fteqcc]
        if args.commit_yok:
            komut.append("--commit-yok")
        Path(args.atolye).mkdir(parents=True, exist_ok=True)
        print(flush=True)
        subprocess.run(komut, check=True)
    if args.sina:
        print(flush=True)
        subprocess.run([sys.executable, str(DAGITICI), "sina"])
    else:
        print("\nÖneri: `atolye sina` ile abonelikleri ve agy izin kapısını sına.")
    print(f"\nHazır. Kılavuz: {ARAC / 'KILAVUZ.md'}")


if __name__ == "__main__":
    main()
