#!/usr/bin/env python3
"""Atölye kurulum yardımcısı: yeni bir bilgisayarı adım adım hazırlar.

  python kurulum.py                                   # hangi araçları kullanacağını sorar
  python kurulum.py --araclar codex,claude            # yalnız bunları denetler
  python kurulum.py --araclar claude,codex,agy --proje C:/Proje/kurulum.json --atolye C:/Proje/src
  python kurulum.py ... --uygula                      # eksikleri, her adımda onay alarak kurar

Ne yapar:
  1. Seçilen araçlara göre zorunlu bileşenleri denetler (Python, git, git kimliği, Node.js/npm, codex,
     claude, agy) ve her eksik için tam komutu verir.
  2. Seçilmeyen araçlar yüzünden boş kalan atölye rollerini (işçi, inceleyici, agy hakemi) söyler.
  3. İstenirse proje profilindeki adımları denetler/çalıştırır (ör. derleyici, kaynak klonlama).
  4. `atolye` komutunu kurar (kur.py), istenirse bir klasörü atölyeye çevirir, hazırsa `atolye sina`.
  5. Hangi iş türünün hangi araca gideceğini sorar (yönlendirme) ve atölyenin ayarlar.json'una yazar.
  6. Kişiye özel talimatı `KURULUM_TALIMATI.md` olarak yazar (bir yapay zekâ ajanına da verilebilir).
Giriş (login) adımları tarayıcı istediği için hep elle yapılır. API anahtarı hiçbir adımda kullanılmaz.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ARAC = Path(__file__).resolve().parent
sys.path.insert(0, str(ARAC))
import kur  # noqa: E402  (calistir, komut_yaz, komut_klasoru_sec)
from dagitici import VARSAYILAN_AYARLAR  # noqa: E402  (varsayılan iş türü → işçi tablosu)

ARACLAR = ("claude", "codex", "agy")
ADLAR = {"claude": "Claude Code", "codex": "Codex CLI", "agy": "Antigravity CLI (agy)"}
WIN = os.name == "nt"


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
                s += f"\n      kur: {komut_metni(self.kur_komutu)}"
            if self.elle:
                s += f"\n      elle: {self.elle}"
        return s


def komut_metni(k):
    return k if isinstance(k, str) else " ".join(f'"{p}"' if " " in p else p for p in k)


def var(program):
    return shutil.which(program)


# ---------- denetimler ----------

def temel_adimlar(args):
    adimlar = []
    py_ok = sys.version_info >= (3, 10)
    adimlar.append(Adim("Python 3.10+", py_ok, sys.version.split()[0],
                        kur_komutu=["winget", "install", "-e", "--id", "Python.Python.3.12"] if WIN else None,
                        elle=None if WIN else "Python 3.10+ kur"))
    git = var("git")
    adimlar.append(Adim("git", bool(git), git or "",
                        kur_komutu=["winget", "install", "-e", "--id", "Git.Git"] if WIN else None,
                        elle="kurulumdan sonra terminali yeniden aç"))
    if git:
        ad = kur.calistir(["git", "config", "--global", "user.name"])
        ep = kur.calistir(["git", "config", "--global", "user.email"])
        tamam = bool(ad and ep and "<çalışmadı" not in ad)
        komut = None
        if not tamam and args.ad and args.eposta:
            komut = f'git config --global user.name "{args.ad}" && git config --global user.email "{args.eposta}"'
        adimlar.append(Adim("git kimliği (atölye kurulum commit'i için)", tamam, f"{ad} <{ep}>" if tamam else "",
                            kur_komutu=komut,
                            elle=None if komut else 'git config --global user.name "Ad Soyad" ; '
                                                    'git config --global user.email "posta@ornek.com" '
                                                    '(ya da --ad/--eposta ver)'))
    return adimlar


def codex_adimlari():
    adimlar = []
    npm = var("npm")
    adimlar.append(Adim("Node.js / npm (Codex CLI için)", bool(npm), npm or "",
                        kur_komutu=["winget", "install", "-e", "--id", "OpenJS.NodeJS.LTS"] if WIN else None,
                        elle="kurulumdan sonra terminali yeniden aç"))
    codex = var("codex")
    adimlar.append(Adim("Codex CLI", bool(codex), codex or "",
                        kur_komutu=["npm", "i", "-g", "@openai/codex"] if npm else None,
                        elle=None if npm else "önce Node.js kur"))
    if codex:
        durum = kur.calistir([codex, "login", "status"])
        tamam = "chatgpt" in durum.lower()
        adimlar.append(Adim("Codex girişi (ChatGPT aboneliği)", tamam, durum.splitlines()[-1] if durum else "",
                            elle="`codex login` → ChatGPT hesabınla gir (API anahtarı değil)"))
    return adimlar


def claude_adimlari():
    adimlar = []
    claude = var("claude")
    adimlar.append(Adim("Claude Code", bool(claude), claude or "",
                        elle="Claude Code'u kur (claude.com/claude-code), terminali yeniden aç"))
    if claude:
        try:
            d = json.loads(kur.calistir([claude, "auth", "status"]))
            tamam = bool(d.get("loggedIn") and d.get("authMethod") == "claude.ai")
            bilgi = f"{d.get('authMethod')} ({d.get('email', '?')})"
        except json.JSONDecodeError:
            tamam, bilgi = False, "giriş durumu okunamadı"
        adimlar.append(Adim("Claude girişi (claude.ai aboneliği)", tamam, bilgi,
                            elle="`claude` çalıştır → /login → claude.ai hesabınla gir (API anahtarı değil)"))
    return adimlar


def agy_adimlari():
    adimlar = []
    agy = var("agy")
    adimlar.append(Adim("Antigravity CLI (agy)", bool(agy), agy or "",
                        elle="Antigravity'yi kur (agy komutu PATH'e eklenmeli), terminali yeniden aç"))
    if agy:
        log = sorted((Path.home() / ".gemini" / "antigravity-cli" / "log").glob("cli-*.log"))
        giris = None
        if log:
            import re
            m = re.search(r"authMethod=(\w+)", log[-1].read_text(encoding="utf-8", errors="replace"))
            giris = m and m.group(1)
        adimlar.append(Adim("Antigravity girişi (Google aboneliği)", giris == "consumer", giris or "henüz oturum yok",
                            elle="`agy` ile bir kez çalıştırıp Google hesabınla gir; sonra `atolye sina`"))
    return adimlar


def rol_uyarilari(secilen):
    """Atölyenin varsayılan inceleme matrisine göre seçilmeyen araçların bıraktığı boşluklar."""
    matris = {"agy": ["codex", "claude"], "codex": ["claude"], "claude": ["codex"]}
    uyarilar = []
    for isci in secilen:
        inceleyenler = [i for i in matris[isci] if i in secilen]
        if not inceleyenler:
            uyarilar.append(f"{ADLAR[isci]} işçi olursa inceleyecek araç yok (matris: {', '.join(matris[isci])}). "
                            f"`ayarlar.json` → `inceleme_matrisi`'ni değiştir ya da bir inceleyici kur.")
    if "agy" in secilen and "claude" not in secilen:
        uyarilar.append("agy'nin izin kapısı bilinmeyen komutları Claude'a (haiku) sordurur; Claude yoksa bu komutlar "
                        "reddedilir. agy'ye yalnız dosya yazmayla biten işler ver.")
    if "agy" in secilen:
        uyarilar.append("Atölyede agy dosya üreten komut çalıştıramıyor (kum havuzu); Blender/derleme gibi işler Codex'e.")
    if len(secilen) == 1:
        uyarilar.append("Tek araçla çapraz inceleme olmaz; yönetici incelemeyi elle yapar (`atolye karar`).")
    return uyarilar


# ---------- proje profili ----------

def proje_adimlari(profil_yolu):
    """Profil (JSON): {"ad": "...", "adimlar": [{"ad", "denetim": {"dosya": yol} | {"klasor": yol} |
    {"komut": [...], "icerir": "..."}, "kur": "kabuk satırı" | [...], "elle": "...", "zorunlu": true}]}"""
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
            return {k: doldur(v) for k, v in x.items()}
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
            tamam = "<çalışmadı" not in cikti and (den.get("icerir", "") in cikti)
        else:
            tamam = False
        adimlar.append(Adim(a["ad"], tamam, a.get("bilgi", ""), kur_komutu=a.get("kur"), elle=a.get("elle"),
                            zorunlu=a.get("zorunlu", True)))
    return profil.get("ad", Path(profil_yolu).stem), profil.get("notlar", []), adimlar


# ---------- uygulama ----------

def uygula(adim, evet):
    if adim.tamam or not adim.kur_komutu:
        return
    metin = komut_metni(adim.kur_komutu)
    if not evet:
        cevap = input(f"\n  ? {adim.ad} kurulsun mu? `{metin}` [e/H] ").strip().lower()
        if cevap not in ("e", "evet", "y", "yes"):
            print("    atlandı")
            return
    print(f"  > {metin}", flush=True)
    kabuk = isinstance(adim.kur_komutu, str)
    r = subprocess.run(adim.kur_komutu, shell=kabuk)
    adim.tamam = r.returncode == 0
    print("    tamam" if adim.tamam else f"    hata (kod {r.returncode}); komutu elle dene")


def arac_sec(args):
    if args.araclar:
        secilen = [a.strip().lower() for a in args.araclar.split(",") if a.strip()]
        bilinmeyen = [a for a in secilen if a not in ARACLAR]
        if bilinmeyen:
            sys.exit(f"Bilinmeyen araç: {', '.join(bilinmeyen)} (seçenekler: {', '.join(ARACLAR)})")
        return secilen
    if not sys.stdin.isatty():
        return list(ARACLAR)
    print("Hangi araçları kullanacaksın? (Claude yönetici olarak önerilir.)")
    secilen = [a for a in ARACLAR if input(f"  {ADLAR[a]} [E/h] ").strip().lower() not in ("h", "hayir", "hayır", "n", "no")]
    return secilen or sys.exit("Hiç araç seçilmedi.")


# agy atölyede komutla dosya üretemez: bu türler ona önerilmez (kullanıcı yine de seçebilir).
KOMUT_ISTEYEN = {"kod", "blender", "derleme", "test"}


def yonlendirme_sec(secilen, args):
    """İş türü → işçi tablosu: varsayılandan başlar, seçilmeyen araçların türlerini kurulu olana kaydırır,
    `--yonlendirme tür=işçi,...` ya da (etkileşimliyse) tek tek sorarak kullanıcıya seçtirir."""
    tablo = {}
    for tur, isci in VARSAYILAN_AYARLAR["yonlendirme"].items():
        if isci not in secilen:
            sira = ("codex", "claude") if tur in KOMUT_ISTEYEN else ("claude", "codex", "agy")
            isci = next((a for a in sira if a in secilen), secilen[0])
        tablo[tur] = isci
    if args.yonlendirme:
        for parca in args.yonlendirme.split(","):
            tur, _, isci = parca.partition("=")
            tur, isci = tur.strip(), isci.strip().lower()
            if isci not in secilen:
                sys.exit(f"--yonlendirme: '{isci}' seçilen araçlarda yok ({', '.join(secilen)})")
            tablo[tur] = isci
    elif sys.stdin.isatty() and len(secilen) > 1:
        print("\nHangi iş hangi araca gitsin? (Enter: öneriyi kabul et; seçenekler: " + ", ".join(secilen) + ")")
        for tur in list(tablo):
            not_ = "  (agy komut çalıştıramaz)" if tur in KOMUT_ISTEYEN and "agy" in secilen else ""
            while True:
                cevap = input(f"  {tur:11s} [{tablo[tur]}]{not_} ").strip().lower()
                if not cevap or cevap in secilen:
                    tablo[tur] = cevap or tablo[tur]
                    break
                print(f"    seçenekler: {', '.join(secilen)}")
    return tablo


def yonlendirme_yaz(atolye, tablo):
    """Tabloyu atölyenin ayarlar.json'una işler (diğer ayarlara dokunmaz)."""
    yol = Path(atolye) / "ayarlar.json"
    ay = json.loads(yol.read_text(encoding="utf-8")) if yol.exists() else {}
    ay["yonlendirme"] = tablo
    ay["varsayilan_isci"] = tablo.get("kod", ay.get("varsayilan_isci", "codex"))
    yol.write_text(json.dumps(ay, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def talimat_yaz(yol, secilen, bolumler, uyarilar, proje_notlari, sonraki, tablo=None):
    s = ["# Kurulum talimatı", "",
         f"Araçlar: {', '.join(ADLAR[a] for a in secilen)}. Üretildi: `kurulum.py`. Yeniden denetlemek için aynı komutu çalıştır.",
         "Bir yapay zekâ ajanına verilecekse: `KURULUM_AJANI.md`'deki kurallarla bu listeyi sırayla uygulasın.", ""]
    for baslik, adimlar in bolumler:
        eksik = [a for a in adimlar if not a.tamam]
        s.append(f"## {baslik} — {'tamam' if not eksik else f'{len(eksik)} eksik'}")
        s.append("")
        for a in adimlar:
            s.append(f"- [{'x' if a.tamam else ' '}] **{a.ad}**" + (f" — {a.bilgi}" if a.bilgi else ""))
            if not a.tamam and a.kur_komutu:
                s.append(f"  - kur: `{komut_metni(a.kur_komutu)}`")
            if not a.tamam and a.elle:
                s.append(f"  - elle: {a.elle}")
        s.append("")
    if uyarilar:
        s += ["## Rol uyarıları", ""] + [f"- {u}" for u in uyarilar] + [""]
    if proje_notlari:
        s += ["## Proje notları", ""] + [f"- {n}" for n in proje_notlari] + [""]
    if tablo:
        s += ["## İş yönlendirmesi", "", "`atolye yeni \"...\" --tur <tür>` görevi bu araca verir; "
              "değiştirmek için `atolye yonlendirme <tür> <araç>`.", ""]
        s += [f"- {t}: {i}" for t, i in tablo.items()] + [""]
    s += ["## Sonra", ""] + [f"1. {x}" for x in sonraki] + [""]
    Path(yol).write_text("\n".join(s), encoding="utf-8")


def ajan_kur(secilen, uygula_mi):
    """Claude seçiliyse kurulum ajanını Claude Code'a alt ajan olarak ekler (~/.claude/agents)."""
    if "claude" not in secilen:
        return None
    kaynak = ARAC / "ajanlar" / "atolye-kurulum.md"
    hedef = Path.home() / ".claude" / "agents" / "atolye-kurulum.md"
    if hedef.exists() and hedef.read_text(encoding="utf-8") == kaynak.read_text(encoding="utf-8"):
        return f"  ✓ Claude Code alt ajanı: {hedef}"
    if not uygula_mi:
        return f"  - Claude Code alt ajanı kurulu değil (--uygula ile {hedef})"
    hedef.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(kaynak, hedef)
    return f"  ✓ Claude Code alt ajanı kuruldu: {hedef} (Claude Code'da: 'atolye-kurulum ajanıyla kurulumu yap')"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description="Atölye kurulum yardımcısı")
    p.add_argument("--araclar", help="virgülle: claude,codex,agy (verilmezse sorulur)")
    p.add_argument("--proje", help="proje kurulum profili (JSON), ör. derleyici ve kaynak klonlama adımları")
    p.add_argument("--atolye", help="sonunda atölyeye çevrilecek klasör")
    p.add_argument("--ad", help="git kimliği: ad soyad (eksikse)")
    p.add_argument("--eposta", help="git kimliği: e-posta (eksikse)")
    p.add_argument("--uygula", action="store_true", help="eksikleri kur (her adımda onay sorar)")
    p.add_argument("--evet", action="store_true", help="--uygula ile onay sormadan kur")
    p.add_argument("--yonlendirme", help="iş türü → araç, ör. blender=codex,belge=claude (verilmezse sorulur)")
    p.add_argument("--talimat", default="KURULUM_TALIMATI.md", help="yazılacak talimat dosyası")
    args = p.parse_args()

    secilen = arac_sec(args)
    bolumler = [("Temel", temel_adimlar(args))]
    for a, f in (("claude", claude_adimlari), ("codex", codex_adimlari), ("agy", agy_adimlari)):
        if a in secilen:
            bolumler.append((ADLAR[a], f()))
    proje_notlari = []
    if args.proje:
        ad, proje_notlari, adimlar = proje_adimlari(args.proje)
        bolumler.append((f"Proje: {ad}", adimlar))

    if args.uygula:
        for _, adimlar in bolumler:
            for a in adimlar:
                uygula(a, args.evet)
        print("\nNot: yeni kurulan programlar için terminali kapatıp açman gerekebilir; sonra bu komutu yeniden çalıştır.")

    print(f"Atölye kurulum yardımcısı ({ARAC})")
    for baslik, adimlar in bolumler:
        print(f"\n{baslik}:")
        print("\n".join(a.satir() for a in adimlar))
    uyarilar = rol_uyarilari(secilen)
    if uyarilar:
        print("\nRol uyarıları:")
        print("\n".join(f"  ! {u}" for u in uyarilar))

    tablo = yonlendirme_sec(secilen, args)
    print("\nİş yönlendirmesi:")
    print("\n".join(f"  {t:11s} → {i}" for t, i in tablo.items()))

    ajan = ajan_kur(secilen, args.uygula)
    if ajan:
        print("\n" + ajan)

    zorunlu_eksik = [a for _, adimlar in bolumler for a in adimlar if a.zorunlu and not a.tamam]
    sonraki = []
    if zorunlu_eksik:
        sonraki.append("Eksik adımları tamamla (`kur:` satırlarını çalıştır ya da `--uygula`), `elle:` adımlarını yap, "
                       "terminali yeniden açıp `kurulum.py`'yi yeniden çalıştır.")
    else:
        hedef, pathte = kur.komut_yaz(kur.komut_klasoru_sec(None))
        print(f"\n✓ `atolye` komutu: {hedef}" + ("" if pathte else f"  (! {hedef.parent} PATH'te değil)"))
        if args.atolye:
            Path(args.atolye).mkdir(parents=True, exist_ok=True)
            subprocess.run([sys.executable, str(ARAC / "dagitici.py"), "--kok", args.atolye, "kur"])
            yonlendirme_yaz(args.atolye, tablo)
            print(f"✓ yönlendirme yazıldı: {Path(args.atolye) / 'ayarlar.json'}")
        sonraki.append("`atolye sina` (abonelikler + agy izin kapısı)")
        sonraki.append("Atölye klasöründe Claude Code'u aç: yönetici `ATOLYE_KILAVUZU.md` ve `AGENTS.md`'yi okur.")
    talimat_yaz(args.talimat, secilen, bolumler, uyarilar, proje_notlari, sonraki, tablo)
    print(f"\nTalimat: {Path(args.talimat).resolve()}")
    sys.exit(1 if zorunlu_eksik else 0)


if __name__ == "__main__":
    main()
