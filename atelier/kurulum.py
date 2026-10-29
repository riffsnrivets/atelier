#!/usr/bin/env python3
"""Atelier kurulum yardımcısı (konsol). Pencereli sürümü: kurulum_gui.py (kurulum.bat ikisini de açar).

  python kurulum.py                                    # hangi araçları kullanacağını sorar
  python kurulum.py --araclar codex,claude             # yalnız bunları denetler
  python kurulum.py --araclar claude,codex,agy --proje C:/Proje/kurulum.json --atolye C:/Proje/src
  python kurulum.py ... --uygula                       # eksikleri, her adımda onay alarak kurar
  python kurulum.py --lang en --tools codex,claude --atelier C:/Project --apply     (English)

Ne yapar:
  1. Seçilen araçlara göre zorunlu bileşenleri denetler (Python, git, git kimliği, Node.js/npm, codex,
     claude, agy) ve her eksik için tam komutu verir.
  2. Seçilmeyen araçlar yüzünden boş kalan atölye rollerini (işçi, inceleyici, agy hakemi) söyler.
  3. İstenirse proje profilindeki adımları denetler/çalıştırır (ör. derleyici, kaynak klonlama).
  4. `atelier`/`atolye` komutunu kurar (kur.py), istenirse bir klasörü atölyeye çevirir, hazırsa `atelier check`.
  5. Hangi iş türünün hangi araca gideceğini sorar (yönlendirme) ve atölyenin ayar dosyasına yazar.
  6. Kişiye özel talimatı (KURULUM_TALIMATI.md / SETUP_INSTRUCTIONS.md) yazar; bir yapay zekâ ajanına da verilebilir.
Giriş (login) adımları tarayıcı istediği için hep elle yapılır. API anahtarı hiçbir adımda kullanılmaz.

Proje profili (JSON; Türkçe ya da İngilizce anahtarlar):
  {"ad"|"name": "...", "notlar"|"notes": ["..."], "adimlar"|"steps": [
     {"ad"|"name": "...", "denetim"|"check": {"dosya"|"file": yol} | {"klasor"|"folder": yol} |
                                          {"komut"|"command": [...], "icerir"|"contains": "..."},
      "kur"|"install": "kabuk satırı" | [...], "elle"|"manual": "...", "zorunlu"|"required": true}]}
  Yer tutucular: {PROFIL} profilin klasörü, {ATOLYE} bu araç klasörü, {PYTHON} çalışan Python.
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
sys.path.insert(0, str(ARAC))
import dil  # noqa: E402
import kur  # noqa: E402  (calistir, komut_yaz, komut_klasoru_sec)

ARACLAR = ("claude", "codex", "agy")
ADLAR = {"claude": "Claude Code", "codex": "Codex CLI", "agy": "Antigravity CLI (agy)"}
WIN = os.name == "nt"
m = dil.m

KM = {
    "py": m("Python 3.10+", "Python 3.10+"),
    "py_elle": m("Python 3.10+ kur", "Install Python 3.10+"),
    "terminal": m("kurulumdan sonra terminali yeniden aç", "reopen the terminal after installing"),
    "git_kimlik": m("git kimliği (atölye kurulum commit'i için)", "git identity (for the atelier setup commit)"),
    "git_kimlik_elle": m('git config --global user.name "Ad Soyad" ; git config --global user.email "posta@ornek.com" '
                         "(ya da --ad/--eposta ver)",
                         'git config --global user.name "Your Name" ; git config --global user.email "you@example.com" '
                         "(or pass --name/--email)"),
    "npm": m("Node.js / npm (Codex CLI için)", "Node.js / npm (for Codex CLI)"),
    "once_node": m("önce Node.js kur", "install Node.js first"),
    "codex_giris": m("Codex girişi (ChatGPT aboneliği)", "Codex sign-in (ChatGPT subscription)"),
    "codex_giris_elle": m("`codex login` → ChatGPT hesabınla gir (API anahtarı değil)",
                          "`codex login` → sign in with your ChatGPT account (not an API key)"),
    "claude_elle": m("Claude Code'u kur (claude.com/claude-code), terminali yeniden aç",
                     "Install Claude Code (claude.com/claude-code), reopen the terminal"),
    "claude_okunamadi": m("giriş durumu okunamadı", "could not read sign-in state"),
    "claude_giris": m("Claude girişi (claude.ai aboneliği)", "Claude sign-in (claude.ai subscription)"),
    "claude_giris_elle": m("`claude` çalıştır → /login → claude.ai hesabınla gir (API anahtarı değil)",
                           "run `claude` → /login → sign in with your claude.ai account (not an API key)"),
    "agy_elle": m("Antigravity'yi kur (agy komutu PATH'e eklenmeli), terminali yeniden aç",
                  "Install Antigravity (the agy command must be on PATH), reopen the terminal"),
    "agy_giris": m("Antigravity girişi (Google aboneliği)", "Antigravity sign-in (Google subscription)"),
    "agy_oturum_yok": m("henüz oturum yok", "no session yet"),
    "agy_giris_elle": m("`agy` ile bir kez çalıştırıp Google hesabınla gir; sonra `atelier check`",
                        "run `agy` once and sign in with your Google account; then `atelier check`"),
    "u_inceleyen_yok": m("{arac} işçi olursa inceleyecek araç yok (matris: {matris}). Ayar dosyasında "
                         "inceleme matrisini değiştir ya da bir inceleyici kur.",
                         "If {arac} is a worker, no tool can review it (matrix: {matris}). Change the review "
                         "matrix in the settings file or install a reviewer."),
    "u_hakem": m("agy'nin izin kapısı bilinmeyen komutları Claude'a (haiku) sordurur; Claude yoksa bu komutlar "
                 "reddedilir. agy'ye yalnız dosya yazmayla biten işler ver.",
                 "agy's permission gate asks Claude (haiku) about unknown commands; without Claude they are denied. "
                 "Only give agy jobs that end with writing files."),
    "u_agy": m("Atölyede agy dosya üreten komut çalıştıramıyor (kum havuzu); Blender/derleme gibi işler Codex'e.",
               "In the atelier agy cannot run commands that produce files (sandbox); give Blender/build jobs to Codex."),
    "u_tek": m("Tek araçla çapraz inceleme olmaz; yönetici incelemeyi elle yapar (`atelier decide`).",
               "With a single tool there is no cross-review; the manager reviews by hand (`atelier decide`)."),
    "kurulsun_mu": m("{ad} kurulsun mu? `{komut}` [e/H] ", "Install {ad}? `{komut}` [y/N] "),
    "atlandi": m("    atlandı", "    skipped"),
    "tamam": m("    tamam", "    done"),
    "hata": m("    hata (kod {kod}); komutu elle dene", "    failed (exit {kod}); try the command by hand"),
    "bilinmeyen_arac": m("Bilinmeyen araç: {araclar} (seçenekler: {secenek})", "Unknown tool: {araclar} (options: {secenek})"),
    "hangi_araclar": m("Hangi araçları kullanacaksın? (Claude yönetici olarak önerilir.)",
                       "Which tools will you use? (Claude is recommended as the manager.)"),
    "evet_hayir": m("[E/h]", "[Y/n]"),
    "arac_yok": m("Hiç araç seçilmedi.", "No tool selected."),
    "y_arac_yok": m("--yonlendirme: '{isci}' seçilen araçlarda yok ({secilen})", "--routing: '{isci}' is not among the selected tools ({secilen})"),
    "y_soru": m("Hangi iş hangi araca gitsin? (Enter: öneriyi kabul et; seçenekler: {secenek})",
                "Which task type goes to which tool? (Enter: accept the suggestion; options: {secenek})"),
    "y_agy_not": m("  (agy komut çalıştıramaz)", "  (agy cannot run commands)"),
    "y_secenek": m("    seçenekler: {secenek}", "    options: {secenek}"),
    "t_baslik": m("# Kurulum talimatı", "# Setup instructions"),
    "t_araclar": m("Araçlar: {araclar}. Üretildi: `kurulum.py`. Yeniden denetlemek için aynı komutu çalıştır.",
                   "Tools: {araclar}. Generated by `kurulum.py`. Run the same command again to re-check."),
    "t_ajan": m("Bir yapay zekâ ajanına verilecekse: `KURULUM_AJANI.md`'deki kurallarla bu listeyi sırayla uygulasın.",
                "To hand this to an AI agent: it should work through this list in order, following `SETUP_AGENT.md`."),
    "t_tamam": m("tamam", "done"),
    "t_eksik": m("{n} eksik", "{n} missing"),
    "t_kur": m("kur", "install"),
    "t_elle": m("elle", "manual"),
    "t_rol": m("## Rol uyarıları", "## Role warnings"),
    "t_proje": m("## Proje notları", "## Project notes"),
    "t_yonlendirme": m("## İş yönlendirmesi", "## Task routing"),
    "t_yonlendirme_aciklama": m("`atelier new \"...\" --type <tür>` görevi bu araca verir; değiştirmek için "
                                "`atelier route <tür> <araç>`.",
                                "`atelier new \"...\" --type <type>` gives the task to this tool; to change: "
                                "`atelier route <type> <tool>`."),
    "t_sonra": m("## Sonra", "## Next"),
    "ajan_tamam": m("  ✓ Claude Code alt ajanı: {yol}", "  ✓ Claude Code subagent: {yol}"),
    "ajan_yok": m("  - Claude Code alt ajanı kurulu değil (--uygula ile {yol})", "  - Claude Code subagent not installed (--apply installs {yol})"),
    "ajan_kuruldu": m("  ✓ Claude Code alt ajanı kuruldu: {yol} (Claude Code'da: 'atolye-kurulum ajanıyla kurulumu yap')",
                      "  ✓ Claude Code subagent installed: {yol} (in Claude Code: 'do the setup with the atolye-kurulum agent')"),
    "terminal_not": m("\nNot: yeni kurulan programlar için terminali kapatıp açman gerekebilir; sonra bu komutu yeniden çalıştır.",
                      "\nNote: you may need to reopen the terminal for newly installed programs; then run this command again."),
    "yardimci": m("Atelier kurulum yardımcısı ({arac})", "Atelier setup helper ({arac})"),
    "temel": m("Temel", "Basics"),
    "proje": m("Proje: {ad}", "Project: {ad}"),
    "rol_uyarilari": m("\nRol uyarıları:", "\nRole warnings:"),
    "yonlendirme": m("\nİş yönlendirmesi:", "\nTask routing:"),
    "s_eksik": m("Eksik adımları tamamla (`kur:` satırlarını çalıştır ya da `--uygula`), `elle:` adımlarını yap, "
                 "terminali yeniden açıp `kurulum.py`'yi yeniden çalıştır.",
                 "Complete the missing steps (run the `install:` lines or use `--apply`), do the `manual:` steps, "
                 "reopen the terminal and run `kurulum.py` again."),
    "komut": m("\n✓ `atelier` komutu: {hedef}{ek}", "\n✓ `atelier` command: {hedef}{ek}"),
    "pathte_degil": m("  (! {klasor} PATH'te değil)", "  (! {klasor} is not on PATH)"),
    "y_yazildi": m("✓ yönlendirme yazıldı: {yol}", "✓ routing saved: {yol}"),
    "s_sina": m("`atelier check` (abonelikler + agy izin kapısı)", "`atelier check` (subscriptions + agy permission gate)"),
    "s_ac": m("Atölye klasöründe Claude Code'u aç: yönetici kılavuzu ve `AGENTS.md`'yi okur.",
              "Open Claude Code in the atelier folder: the manager reads the guide and `AGENTS.md`."),
    "talimat": m("\nTalimat: {yol}", "\nInstructions: {yol}"),
    "h_aciklama": m("Atelier kurulum yardımcısı", "Atelier setup helper"),
    "h_araclar": m("virgülle: claude,codex,agy (verilmezse sorulur)", "comma separated: claude,codex,agy (asked if omitted)"),
    "h_proje": m("proje kurulum profili (JSON)", "project setup profile (JSON)"),
    "h_atolye": m("sonunda atölyeye çevrilecek klasör", "folder to turn into an atelier at the end"),
    "h_atolye_dili": m("atölye dili (klasör/dosya adları); varsayılan arayüz dili", "atelier language (folder/file names); default: interface language"),
    "h_derleme": m("atölyenin varsayılan derleme komutu", "the atelier's default build command"),
    "h_ad": m("git kimliği: ad soyad (eksikse)", "git identity: full name (if missing)"),
    "h_eposta": m("git kimliği: e-posta (eksikse)", "git identity: e-mail (if missing)"),
    "h_uygula": m("eksikleri kur (her adımda onay sorar)", "install what is missing (asks at every step)"),
    "h_evet": m("--uygula ile onay sormadan kur", "with --apply, install without asking"),
    "h_talimat": m("yazılacak talimat dosyası", "instructions file to write"),
    "h_yonlendirme": m("iş türü → araç, ör. blender=codex,belge=claude (verilmezse sorulur)",
                       "task type → tool, e.g. blender=codex,docs=claude (asked if omitted)"),
}


class Ceviri(dil.Ceviri):
    def __call__(self, anahtar, **kw):
        kayit = KM.get(anahtar)
        if kayit is None:
            return super().__call__(anahtar, **kw)
        metin = kayit.get(self.dil) or kayit["en"]
        return metin.format(**kw) if kw else metin


t = Ceviri(dil.ilk_dil(dil.argv_dili(), os.environ.get("ATELIER_LANG")))


def dil_sec(kod):
    global t
    t = Ceviri(kod)


class Adim:
    def __init__(self, ad, tamam, bilgi="", kur_komutu=None, elle=None, zorunlu=True):
        self.ad, self.tamam, self.bilgi = ad, tamam, bilgi
        self.kur_komutu = kur_komutu    # otomatik kurulabilecekse: komut listesi ya da kabuk satırı
        self.elle = elle                # yalnızca elle yapılabilecek talimat (giriş vb.)
        self.zorunlu = zorunlu

    def satir(self):
        isaret = "✓" if self.tamam else ("✗" if self.zorunlu else "-")
        s = f"  {isaret} {self.ad}" + (f": {self.bilgi}" if self.bilgi else "")
        if not self.tamam:
            if self.kur_komutu:
                s += f"\n      {t('t_kur')}: {komut_metni(self.kur_komutu)}"
            if self.elle:
                s += f"\n      {t('t_elle')}: {self.elle}"
        return s


def komut_metni(k):
    return k if isinstance(k, str) else " ".join(f'"{p}"' if " " in p else p for p in k)


def var(program):
    return shutil.which(program)


def yol_tazele():
    """Windows'ta yeni kurulan programlar için PATH'i kayıt defterinden yeniden okur (bu süreç içinde)."""
    if not WIN:
        return
    import winreg
    parcalar = []
    for kok, anahtar in ((winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
                         (winreg.HKEY_CURRENT_USER, "Environment")):
        try:
            with winreg.OpenKey(kok, anahtar) as k:
                parcalar.append(os.path.expandvars(winreg.QueryValueEx(k, "Path")[0]))
        except OSError:
            pass
    eski = os.environ.get("PATH", "").split(os.pathsep)
    yeni = [p for p in os.pathsep.join(parcalar).split(os.pathsep) if p]
    os.environ["PATH"] = os.pathsep.join(dict.fromkeys(yeni + eski))


# ---------- denetimler ----------

WINGET = ["--accept-package-agreements", "--accept-source-agreements"]


def temel_adimlar(ad=None, eposta=None):
    adimlar = []
    py_ok = sys.version_info >= (3, 10)
    adimlar.append(Adim(t("py"), py_ok, sys.version.split()[0],
                        kur_komutu=["winget", "install", "-e", "--id", "Python.Python.3.12", *WINGET] if WIN else None,
                        elle=None if WIN else t("py_elle")))
    git = var("git")
    adimlar.append(Adim("git", bool(git), git or "",
                        kur_komutu=["winget", "install", "-e", "--id", "Git.Git", *WINGET] if WIN else None,
                        elle=t("terminal")))
    if git:
        g_ad = kur.calistir(["git", "config", "--global", "user.name"])
        g_ep = kur.calistir(["git", "config", "--global", "user.email"])
        tamam = bool(g_ad and g_ep and not g_ad.startswith("<"))
        komut = None
        if not tamam and ad and eposta:
            komut = [["git", "config", "--global", "user.name", ad], ["git", "config", "--global", "user.email", eposta]]
        adimlar.append(Adim(t("git_kimlik"), tamam, f"{g_ad} <{g_ep}>" if tamam else "",
                            kur_komutu=komut, elle=None if komut else t("git_kimlik_elle")))
    return adimlar


def codex_adimlari():
    adimlar = []
    npm = var("npm")
    adimlar.append(Adim(t("npm"), bool(npm), npm or "",
                        kur_komutu=["winget", "install", "-e", "--id", "OpenJS.NodeJS.LTS", *WINGET] if WIN else None,
                        elle=t("terminal")))
    codex = var("codex")
    adimlar.append(Adim("Codex CLI", bool(codex), codex or "",
                        kur_komutu=[npm, "i", "-g", "@openai/codex"] if npm else None,
                        elle=None if npm else t("once_node")))
    if codex:
        durum = kur.calistir([codex, "login", "status"])
        tamam = "chatgpt" in durum.lower()
        adimlar.append(Adim(t("codex_giris"), tamam, durum.splitlines()[-1] if durum else "", elle=t("codex_giris_elle")))
    return adimlar


def claude_adimlari():
    adimlar = []
    claude = var("claude")
    npm = var("npm")
    adimlar.append(Adim("Claude Code", bool(claude), claude or "",
                        kur_komutu=[npm, "i", "-g", "@anthropic-ai/claude-code"] if npm else None,
                        elle=t("claude_elle")))
    if claude:
        try:
            d = json.loads(kur.calistir([claude, "auth", "status"]))
            tamam = bool(d.get("loggedIn") and d.get("authMethod") == "claude.ai")
            bilgi = f"{d.get('authMethod')} ({d.get('email', '?')})"
        except json.JSONDecodeError:
            tamam, bilgi = False, t("claude_okunamadi")
        adimlar.append(Adim(t("claude_giris"), tamam, bilgi, elle=t("claude_giris_elle")))
    return adimlar


def agy_adimlari():
    adimlar = []
    agy = var("agy")
    adimlar.append(Adim("Antigravity CLI (agy)", bool(agy), agy or "", elle=t("agy_elle")))
    if agy:
        log = sorted((Path.home() / ".gemini" / "antigravity-cli" / "log").glob("cli-*.log"))
        giris = None
        if log:
            eslesme = re.search(r"authMethod=(\w+)", log[-1].read_text(encoding="utf-8", errors="replace"))
            giris = eslesme and eslesme.group(1)
        adimlar.append(Adim(t("agy_giris"), giris == "consumer", giris or t("agy_oturum_yok"), elle=t("agy_giris_elle")))
    return adimlar


ARAC_ADIMLARI = {"claude": claude_adimlari, "codex": codex_adimlari, "agy": agy_adimlari}


def rol_uyarilari(secilen):
    """Atölyenin varsayılan inceleme matrisine göre seçilmeyen araçların bıraktığı boşluklar."""
    matris = {"agy": ["codex", "claude"], "codex": ["claude"], "claude": ["codex"]}
    uyarilar = []
    for isci in secilen:
        if not [i for i in matris[isci] if i in secilen]:
            uyarilar.append(t("u_inceleyen_yok", arac=ADLAR[isci], matris=", ".join(matris[isci])))
    if "agy" in secilen and "claude" not in secilen:
        uyarilar.append(t("u_hakem"))
    if "agy" in secilen:
        uyarilar.append(t("u_agy"))
    if len(secilen) == 1:
        uyarilar.append(t("u_tek"))
    return uyarilar


# ---------- proje profili ----------

PROFIL_ADLARI = {"name": "ad", "notes": "notlar", "steps": "adimlar", "check": "denetim", "install": "kur",
                 "manual": "elle", "required": "zorunlu", "file": "dosya", "folder": "klasor", "command": "komut",
                 "contains": "icerir", "info": "bilgi"}


def proje_adimlari(profil_yolu):
    """Profil biçimi modül açıklamasında. Dönüş: (ad, notlar, adımlar)."""
    profil = json.loads(Path(profil_yolu).read_text(encoding="utf-8"))
    # Yer tutucular: proje başka bilgisayarda başka klasörde olabilir.
    yer = {"{PROFIL}": Path(profil_yolu).resolve().parent.as_posix(), "{ATOLYE}": ARAC.as_posix(),
           "{PYTHON}": Path(sys.executable).as_posix()}

    def doldur(x):
        if isinstance(x, str):
            for k, v in yer.items():
                x = x.replace(k, v)
            return x
        if isinstance(x, list):
            return [doldur(i) for i in x]
        if isinstance(x, dict):
            return {PROFIL_ADLARI.get(k, k): doldur(v) for k, v in x.items()}
        return x

    profil = doldur(profil)
    adimlar = []
    for a in profil.get("adimlar", []):
        den = a.get("denetim", {})
        if "dosya" in den:
            tamam = Path(den["dosya"]).is_file()
        elif "klasor" in den:
            tamam = Path(den["klasor"]).is_dir()
        elif "komut" in den:
            cikti = kur.calistir(den["komut"])
            tamam = not cikti.startswith("<") and (den.get("icerir", "") in cikti)
        else:
            tamam = False
        adimlar.append(Adim(a["ad"], tamam, a.get("bilgi", ""), kur_komutu=a.get("kur"), elle=a.get("elle"),
                            zorunlu=a.get("zorunlu", True)))
    return profil.get("ad", Path(profil_yolu).stem), profil.get("notlar", []), adimlar


def bolumler_hazirla(secilen, profil=None, ad=None, eposta=None):
    """[(başlık, adımlar)], proje notları. Konsol ve pencere aynı listeyi kullanır."""
    bolumler = [(t("temel"), temel_adimlar(ad, eposta))]
    for a in ARACLAR:
        if a in secilen:
            bolumler.append((ADLAR[a], ARAC_ADIMLARI[a]()))
    notlar = []
    if profil:
        p_ad, notlar, adimlar = proje_adimlari(profil)
        bolumler.append((t("proje", ad=p_ad), adimlar))
    return bolumler, notlar


def adim_calistir(adim, yaz=print):
    """Adımın kurulum komutunu çalıştırır, çıktıyı satır satır `yaz`a verir. Dönüş: çıkış kodu."""
    komutlar = adim.kur_komutu if isinstance(adim.kur_komutu, list) and adim.kur_komutu and \
        isinstance(adim.kur_komutu[0], list) else [adim.kur_komutu]
    kod = 0
    for komut in komutlar:
        yaz(f"> {komut_metni(komut)}")
        p = subprocess.Popen(komut, shell=isinstance(komut, str), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             stdin=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace",
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        for satir in p.stdout:
            if satir.strip():
                yaz(satir.rstrip())
        kod = p.wait()
        if kod:
            break
    adim.tamam = kod == 0
    yol_tazele()
    return kod


def uygula(adim, evet):
    """Konsol: onay sorup adımı kurar."""
    if adim.tamam or not adim.kur_komutu:
        return
    metin = komut_metni(adim.kur_komutu) if not isinstance(adim.kur_komutu[0], list) else \
        " && ".join(komut_metni(k) for k in adim.kur_komutu)
    if not evet:
        cevap = input("\n  ? " + t("kurulsun_mu", ad=adim.ad, komut=metin)).strip().lower()
        if cevap not in ("e", "evet", "y", "yes"):
            print(t("atlandi"))
            return
    kod = adim_calistir(adim, lambda s: print("    " + s, flush=True))
    print(t("tamam") if adim.tamam else t("hata", kod=kod))


def arac_sec(args):
    if args.araclar:
        secilen = [a.strip().lower() for a in args.araclar.split(",") if a.strip()]
        bilinmeyen = [a for a in secilen if a not in ARACLAR]
        if bilinmeyen:
            sys.exit(t("bilinmeyen_arac", araclar=", ".join(bilinmeyen), secenek=", ".join(ARACLAR)))
        return secilen
    if not sys.stdin.isatty():
        return list(ARACLAR)
    print(t("hangi_araclar"))
    secilen = [a for a in ARACLAR if input(f"  {ADLAR[a]} {t('evet_hayir')} ").strip().lower()
               not in ("h", "hayir", "hayır", "n", "no")]
    return secilen or sys.exit(t("arac_yok"))


# ---------- yönlendirme ----------

def varsayilan_tablo(secilen, atolye_dil):
    """Varsayılan tablo; seçilmeyen araçların türleri kurulu olana kaydırılır."""
    tablo = {}
    for tur, isci in dil.VARSAYILAN_YONLENDIRME[atolye_dil].items():
        if isci not in secilen:
            sira = ("codex", "claude") if tur in dil.KOMUT_ISTEYEN_TURLER else ("claude", "codex", "agy")
            isci = next((a for a in sira if a in secilen), secilen[0])
        tablo[tur] = isci
    return tablo


def yonlendirme_sec(secilen, args, atolye_dil):
    """`--yonlendirme tür=işçi,...` ya da (etkileşimliyse) tek tek sorarak kullanıcıya seçtirir."""
    tablo = varsayilan_tablo(secilen, atolye_dil)
    if args.yonlendirme:
        for parca in args.yonlendirme.split(","):
            tur, _, isci = parca.partition("=")
            tur, isci = tur.strip(), isci.strip().lower()
            if isci not in secilen:
                sys.exit(t("y_arac_yok", isci=isci, secilen=", ".join(secilen)))
            tablo[tur] = isci
    elif sys.stdin.isatty() and len(secilen) > 1:
        print("\n" + t("y_soru", secenek=", ".join(secilen)))
        for tur in list(tablo):
            not_ = t("y_agy_not") if tur in dil.KOMUT_ISTEYEN_TURLER and "agy" in secilen else ""
            while True:
                cevap = input(f"  {tur:11s} [{tablo[tur]}]{not_} ").strip().lower()
                if not cevap or cevap in secilen:
                    tablo[tur] = cevap or tablo[tur]
                    break
                print(t("y_secenek", secenek=", ".join(secilen)))
    return tablo


def yonlendirme_yaz(atolye, tablo):
    """Tabloyu atölyenin ayar dosyasına işler (diğer ayarlara dokunmaz). Dönüş: dosya yolu."""
    for ad, anahtar, vars_ in (("atelier.json", "routing", "default_worker"), ("ayarlar.json", "yonlendirme", "varsayilan_isci")):
        yol = Path(atolye) / ad
        if yol.exists():
            break
    ay = json.loads(yol.read_text(encoding="utf-8")) if yol.exists() else {}
    ay[anahtar] = tablo
    ilk = next(iter(tablo.values()), "codex")
    ay[vars_] = tablo.get("kod", tablo.get("code", ilk))
    yol.write_text(json.dumps(ay, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return yol


def atolye_kur(klasor, atolye_dil, derleme_komutu=None):
    """Klasörü atölyeye çevirir (dagitici init). Dönüş: (kod, çıktı)."""
    Path(klasor).mkdir(parents=True, exist_ok=True)
    komut = [sys.executable, str(ARAC / "dagitici.py"), "--lang", t.dil, "--root", str(klasor), "init",
             "--atelier-lang", atolye_dil]
    if derleme_komutu:
        komut += ["--build-cmd", derleme_komutu]
    s = subprocess.run(komut, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return s.returncode, (s.stdout + s.stderr).strip()


# ---------- çıktılar ----------

def talimat_adi():
    return "KURULUM_TALIMATI.md" if t.dil == "tr" else "SETUP_INSTRUCTIONS.md"


def talimat_yaz(yol, secilen, bolumler, uyarilar, proje_notlari, sonraki, tablo=None):
    s = [t("t_baslik"), "", t("t_araclar", araclar=", ".join(ADLAR[a] for a in secilen)), t("t_ajan"), ""]
    for baslik, adimlar in bolumler:
        eksik = [a for a in adimlar if not a.tamam]
        s.append(f"## {baslik} — {t('t_tamam') if not eksik else t('t_eksik', n=len(eksik))}")
        s.append("")
        for a in adimlar:
            s.append(f"- [{'x' if a.tamam else ' '}] **{a.ad}**" + (f" — {a.bilgi}" if a.bilgi else ""))
            if not a.tamam and a.kur_komutu:
                s.append(f"  - {t('t_kur')}: `{komut_metni(a.kur_komutu)}`")
            if not a.tamam and a.elle:
                s.append(f"  - {t('t_elle')}: {a.elle}")
        s.append("")
    if uyarilar:
        s += [t("t_rol"), ""] + [f"- {u}" for u in uyarilar] + [""]
    if proje_notlari:
        s += [t("t_proje"), ""] + [f"- {n}" for n in proje_notlari] + [""]
    if tablo:
        s += [t("t_yonlendirme"), "", t("t_yonlendirme_aciklama"), ""]
        s += [f"- {k}: {v}" for k, v in tablo.items()] + [""]
    s += [t("t_sonra"), ""] + [f"1. {x}" for x in sonraki] + [""]
    Path(yol).write_text("\n".join(s), encoding="utf-8")


def ajan_kur(secilen, uygula_mi):
    """Claude seçiliyse kurulum ajanını Claude Code'a alt ajan olarak ekler (~/.claude/agents)."""
    if "claude" not in secilen:
        return None
    kaynak = ARAC / "ajanlar" / "atolye-kurulum.md"
    hedef = Path.home() / ".claude" / "agents" / "atolye-kurulum.md"
    if hedef.exists() and hedef.read_text(encoding="utf-8") == kaynak.read_text(encoding="utf-8"):
        return t("ajan_tamam", yol=hedef)
    if not uygula_mi:
        return t("ajan_yok", yol=hedef)
    hedef.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(kaynak, hedef)
    return t("ajan_kuruldu", yol=hedef)


def ayristirici():
    p = argparse.ArgumentParser(description=t("h_aciklama"))

    metavar_en = {"araclar": "TOOLS", "proje": "FILE", "atolye": "FOLDER", "derleme_komutu": "CMD", "ad": "NAME",
                  "eposta": "EMAIL", "talimat": "FILE", "yonlendirme": "TYPE=TOOL,..."}

    def o(tr, en, **kw):
        adlar = (tr, en) if t.dil == "tr" else (en, tr)
        if t.dil == "en" and kw.get("dest") in metavar_en:
            kw["metavar"] = metavar_en[kw["dest"]]
        p.add_argument(*adlar, **kw)

    p.add_argument("--lang", "--dil", dest="lang", choices=dil.DILLER, help="tr | en")
    o("--araclar", "--tools", dest="araclar", help=t("h_araclar"))
    o("--proje", "--project", dest="proje", help=t("h_proje"))
    o("--atolye", "--atelier", dest="atolye", help=t("h_atolye"))
    o("--atolye-dili", "--atelier-lang", dest="atolye_dili", choices=dil.DILLER, help=t("h_atolye_dili"))
    o("--derleme-komutu", "--build-cmd", dest="derleme_komutu", help=t("h_derleme"))
    o("--ad", "--name", dest="ad", help=t("h_ad"))
    o("--eposta", "--email", dest="eposta", help=t("h_eposta"))
    o("--uygula", "--apply", dest="uygula", action="store_true", help=t("h_uygula"))
    o("--evet", "--yes", dest="evet", action="store_true", help=t("h_evet"))
    o("--talimat", "--instructions", dest="talimat", help=t("h_talimat"))
    o("--yonlendirme", "--routing", dest="yonlendirme", help=t("h_yonlendirme"))
    p.add_argument("--konsol", "--console", action="store_true", help=argparse.SUPPRESS)  # kurulum.bat için
    return p


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    args = ayristirici().parse_args()
    if args.lang:
        dil_sec(args.lang)
    atolye_dil = args.atolye_dili or t.dil
    talimat = args.talimat or talimat_adi()

    secilen = arac_sec(args)
    bolumler, proje_notlari = bolumler_hazirla(secilen, args.proje, args.ad, args.eposta)

    if args.uygula:
        for _, adimlar in bolumler:
            for a in adimlar:
                uygula(a, args.evet)
        print(t("terminal_not"))

    print(t("yardimci", arac=ARAC))
    for baslik, adimlar in bolumler:
        print(f"\n{baslik}:")
        print("\n".join(a.satir() for a in adimlar))
    uyarilar = rol_uyarilari(secilen)
    if uyarilar:
        print(t("rol_uyarilari"))
        print("\n".join(f"  ! {u}" for u in uyarilar))

    tablo = yonlendirme_sec(secilen, args, atolye_dil)
    print(t("yonlendirme"))
    print("\n".join(f"  {k:11s} → {v}" for k, v in tablo.items()))

    ajan = ajan_kur(secilen, args.uygula)
    if ajan:
        print("\n" + ajan)

    zorunlu_eksik = [a for _, adimlar in bolumler for a in adimlar if a.zorunlu and not a.tamam]
    sonraki = []
    if zorunlu_eksik:
        sonraki.append(t("s_eksik"))
    else:
        hedef, pathte = kur.komut_yaz(kur.komut_klasoru_sec(None))
        print(t("komut", hedef=hedef, ek="" if pathte else t("pathte_degil", klasor=hedef.parent)))
        if args.atolye:
            kod, cikti = atolye_kur(args.atolye, atolye_dil, args.derleme_komutu)
            print(cikti)
            if kod == 0:
                print(t("y_yazildi", yol=yonlendirme_yaz(args.atolye, tablo)))
        sonraki.append(t("s_sina"))
        sonraki.append(t("s_ac"))
    talimat_yaz(talimat, secilen, bolumler, uyarilar, proje_notlari, sonraki, tablo)
    print(t("talimat", yol=Path(talimat).resolve()))
    sys.exit(1 if zorunlu_eksik else 0)


if __name__ == "__main__":
    main()
