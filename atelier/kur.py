#!/usr/bin/env python3
"""Atelier aracını bu makineye kurar (komut + denetim). Adım adım kurulum için: kurulum.bat / kurulum.py.

  python kur.py                       # denetler, `atelier` ve `atolye` komutlarını kurar
  python kur.py --atolye C:/Proje     # ayrıca o klasörü atölyeye çevirir
  python kur.py --komut-klasoru D:/bin --derleme-komutu "npm run build"
  python kur.py --lang en --atelier C:/Project      (English)

Yaptıkları:
  1. Python (3.10+) ve git'i denetler.
  2. codex, agy ve claude'u PATH'te bulur; hangisinin abonelikle giriş yaptığını raporlar.
  3. PATH'teki bir klasöre `atelier` ve `atolye` komutlarını (dagitici.py'yi çağıran kısa script) yazar.
  4. İstenirse bir klasörü atölyeye çevirir (`atelier init`) ve oluşturduğu dosyaları git'e commit eder.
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
KOMUT_ADLARI = ("atelier", "atolye")
sys.path.insert(0, str(ARAC))
import dil  # noqa: E402

m = dil.m
KM = {
    "calismadi": m("<çalışmadı: {e}>", "<did not run: {e}>"),
    "py_eski": m("  ✗ Python {s}: en az 3.10 gerekli", "  ✗ Python {s}: 3.10 or newer required"),
    "git_var": m("  ✓ git (baz'lı görevlerde diff için)", "  ✓ git (for diffs in tasks with a base)"),
    "git_yok": m("  ✗ git bulunamadı: baz'lı görevlerin diff'i alınamaz", "  ✗ git not found: no diffs for tasks with a base"),
    "codex_yok": m("  - codex bulunamadı (npm i -g @openai/codex, sonra codex login)",
                   "  - codex not found (npm i -g @openai/codex, then codex login)"),
    "codex_giris": m("  → `codex login` ile ChatGPT hesabınla giriş yap", "  → sign in with your ChatGPT account: `codex login`"),
    "claude_yok": m("  - claude bulunamadı (Claude Code; işçi/inceleyici/hakem için)",
                    "  - claude not found (Claude Code; for worker/reviewer/referee)"),
    "claude_giris": m("  → `claude` ile claude.ai hesabınla giriş yap", "  → sign in with your claude.ai account: `claude`"),
    "claude_okunamadi": m("  ? claude: giriş durumu okunamadı", "  ? claude: could not read sign-in state"),
    "agy_yok": m("  - agy bulunamadı (Antigravity CLI)", "  - agy not found (Antigravity CLI)"),
    "agy_tamam": m("  ✓ agy: Google hesabı (son oturum authMethod=consumer)", "  ✓ agy: Google account (last session authMethod=consumer)"),
    "agy_bilinmiyor": m("  ? agy: giriş türü {g}; her turda dağıtıcı ayrıca denetler",
                        "  ? agy: sign-in type {g}; the dispatcher also checks it every round"),
    "bilinmiyor": m("bilinmiyor", "unknown"),
    "ascii_yok": m("Yol cmd kod sayfasında yazılamıyor; aracı ASCII bir yola taşı: {yol}",
                   "The path cannot be written in the cmd code page; move the tool to an ASCII path: {yol}"),
    "arac": m("Atelier aracı: {arac}\n\nDenetim:", "Atelier tool: {arac}\n\nChecks:"),
    "durdu": m("\nKurulum durdu: eksik zorunlu bileşen var.", "\nSetup stopped: a required component is missing."),
    "komut": m("\nKomutlar: {yollar}", "\nCommands: {yollar}"),
    "pathte_degil": m("  ! {klasor} PATH'te değil. Ekle ya da tam yolla çağır.", "  ! {klasor} is not on PATH. Add it or call the full path."),
    "oneri": m("\nÖneri: `atelier check` ile abonelikleri ve agy izin kapısını sına.",
               "\nTip: run `atelier check` to test subscriptions and the agy permission gate."),
    "hazir": m("\nHazır. Kılavuz: {yol}", "\nReady. Guide: {yol}"),
    "h_aciklama": m("Atelier aracını kurar", "Installs the Atelier tool"),
    "h_atolye": m("atölyeye çevrilecek klasör", "folder to turn into an atelier"),
    "h_derleme": m("atölyenin varsayılan derleme komutu", "the atelier's default build command"),
    "h_fteqcc": m("QuakeC derleyicisinin yolu (hazır ayar)", "path to the QuakeC compiler (preset)"),
    "h_klasor": m("komutların yazılacağı klasör (PATH'te olmalı)", "folder for the commands (should be on PATH)"),
    "h_commit": m("atölye kurulumundan sonra git commit yapma", "do not git commit after setting up the atelier"),
    "h_sina": m("sonunda `atelier check` çalıştır (~1-2 dk)", "run `atelier check` at the end (~1-2 min)"),
}


class Ceviri(dil.Ceviri):
    def __call__(self, anahtar, **kw):
        metin = KM[anahtar].get(self.dil) or KM[anahtar]["en"]
        return metin.format(**kw) if kw else metin


t = Ceviri(dil.ilk_dil(dil.argv_dili(), os.environ.get("ATELIER_LANG")))


def calistir(komut):
    try:
        s = subprocess.run(komut, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return (s.stdout + s.stderr).strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return t("calismadi", e=e)


def denetle():
    sonuc = []
    iyi = True
    if sys.version_info < (3, 10):
        sonuc.append(t("py_eski", s=sys.version.split()[0]))
        iyi = False
    else:
        sonuc.append(f"  ✓ Python {sys.version.split()[0]} ({sys.executable})")
    sonuc.append(t("git_var") if shutil.which("git") else t("git_yok"))

    codex = shutil.which("codex")
    if not codex:
        sonuc.append(t("codex_yok"))
    else:
        durum = calistir([codex, "login", "status"])
        isaret = "✓" if "chatgpt" in durum.lower() else "✗"
        sonuc.append(f"  {isaret} codex: {durum.splitlines()[-1] if durum else '?'}"
                     + ("" if isaret == "✓" else t("codex_giris")))

    claude = shutil.which("claude")
    if not claude:
        sonuc.append(t("claude_yok"))
    else:
        try:
            d = json.loads(calistir([claude, "auth", "status"]))
            uygun = d.get("loggedIn") and d.get("authMethod") == "claude.ai"
            sonuc.append(f"  {'✓' if uygun else '✗'} claude: {d.get('authMethod')} ({d.get('email', '?')})"
                         + ("" if uygun else t("claude_giris")))
        except json.JSONDecodeError:
            sonuc.append(t("claude_okunamadi"))

    agy = shutil.which("agy")
    if not agy:
        sonuc.append(t("agy_yok"))
    else:
        log = sorted((Path.home() / ".gemini" / "antigravity-cli" / "log").glob("cli-*.log"))
        giris = None
        if log:
            eslesme = re.search(r"authMethod=(\w+)", log[-1].read_text(encoding="utf-8", errors="replace"))
            giris = eslesme and eslesme.group(1)
        sonuc.append(t("agy_tamam") if giris == "consumer" else t("agy_bilinmiyor", g=giris or t("bilinmiyor")))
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
    """`atelier` ve `atolye` komutlarını yazar. Dönüş: (ilk komutun yolu, klasör PATH'te mi)."""
    klasor.mkdir(parents=True, exist_ok=True)
    hedefler = []
    for ad in KOMUT_ADLARI:
        if os.name == "nt":
            hedef = klasor / f"{ad}.cmd"
            satir = f'@"{cmd_yolu(sys.executable)}" "{cmd_yolu(DAGITICI)}" %*\r\n'
            try:
                hedef.write_bytes(satir.encode("oem"))
            except UnicodeEncodeError:
                sys.exit(t("ascii_yok", yol=DAGITICI))
            # Git Bash (VS Code terminali olabilir) .cmd'yi uzantısız adla bulamaz; ona ayrı sh script'i.
            (klasor / ad).write_text(f'#!/bin/sh\nexec "{Path(sys.executable).as_posix()}" "{DAGITICI.as_posix()}" "$@"\n',
                                     encoding="utf-8", newline="\n")
        else:
            hedef = klasor / ad
            hedef.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{DAGITICI}" "$@"\n', encoding="utf-8")
            hedef.chmod(0o755)
        hedefler.append(hedef)
    yollar = [Path(p).resolve() for p in os.environ.get("PATH", "").split(os.pathsep) if p]
    return hedefler[0], klasor.resolve() in yollar


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=t("h_aciklama"))
    p.add_argument("--lang", "--dil", dest="lang", choices=dil.DILLER)
    p.add_argument("--atolye", "--atelier", dest="atolye", help=t("h_atolye"))
    p.add_argument("--derleme-komutu", "--build-cmd", dest="derleme_komutu", help=t("h_derleme"))
    p.add_argument("--fteqcc", help=t("h_fteqcc"))
    p.add_argument("--komut-klasoru", "--command-dir", dest="komut_klasoru", help=t("h_klasor"))
    p.add_argument("--commit-yok", "--no-commit", dest="commit_yok", action="store_true", help=t("h_commit"))
    p.add_argument("--sina", "--check", dest="sina", action="store_true", help=t("h_sina"))
    args = p.parse_args()

    print(t("arac", arac=ARAC))
    iyi, sonuc = denetle()
    print("\n".join(sonuc))
    if not iyi:
        sys.exit(t("durdu"))

    hedef, pathte = komut_yaz(komut_klasoru_sec(args.komut_klasoru))
    print(t("komut", yollar=", ".join(str(hedef.with_name(hedef.name.replace("atelier", ad))) for ad in KOMUT_ADLARI)),
          flush=True)
    if not pathte:
        print(t("pathte_degil", klasor=hedef.parent))

    dil_arg = ["--lang", t.dil]
    if args.atolye:
        komut = [sys.executable, str(DAGITICI), *dil_arg, "--root", args.atolye, "init"]
        if args.derleme_komutu:
            komut += ["--build-cmd", args.derleme_komutu]
        if args.fteqcc:
            komut += ["--fteqcc", args.fteqcc]
        if args.commit_yok:
            komut.append("--no-commit")
        Path(args.atolye).mkdir(parents=True, exist_ok=True)
        print(flush=True)
        subprocess.run(komut, check=True)
    if args.sina:
        print(flush=True)
        subprocess.run([sys.executable, str(DAGITICI), *dil_arg, "check"])
    else:
        print(t("oneri"))
    print(t("hazir", yol=ARAC / ("KILAVUZ.md" if t.dil == "tr" else "GUIDE.md")))


if __name__ == "__main__":
    main()
