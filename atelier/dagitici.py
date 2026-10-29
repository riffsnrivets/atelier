#!/usr/bin/env python3
"""Atelier (atölye) dağıtıcısı: çoklu yapay zekâ işçilerine görev dağıtır, çapraz inceletir.

Görevi işçiye (Codex, Antigravity ya da Claude) iletir, çıktıyı tur klasörüne koyar, istenirse
derler, değişiklikleri diff olarak kaydeder ve durum kaydını günceller. İnceleme kararını
`incele` (inceleyici ajan) ya da `karar` (elle) işler.

Script herhangi bir yerde durabilir; atölye kökü sırayla --kok/--root, ATELIER_ROOT (ATOLYE_KOK) ya da
çalışma dizininden yukarı doğru ayar dosyası (ayarlar.json / atelier.json) bulunan ilk klasördür.
Görev dosyalarındaki göreli yollar atölye köküne göre çözülür. Dil katmanı: dil.py.

Komutlar (Türkçe | İngilizce):
  kur | init                  bu klasörü atölyeye çevirir
  yeni | new "Başlık"         görev iskeleti açar (--tur/--type, --isci/--worker, --baz/--base)
  calistir | run gorev-001    sıradaki turu işçiye yaptırır (--sure, --saat, --sonra, --kota-bekle)
  incele | review gorev-001   inceleme + otomatik karar
  karar | decide gorev-001 GECTI|DUZELT|PASS|FIX
  iptal | cancel gorev-001 "neden"
  yonlendirme | route [tür [işçi]]
  durum | status [gorev-001]
  sina | check
"""

import argparse
import contextlib
import datetime as dt
import glob
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dil  # noqa: E402

SURUM = "1.2.0"

ASAMALAR = ("bekliyor", "işçide", "incelemede", "kapandı", "takıldı")

# Atölye kökü ve dili çalışma anında seçilir (kok_ayarla); script herhangi bir yerde durabilir.
KOK = GOREVLER = CIKTILAR = GERIBILDIRIM = DURUM = GUNLUK = AYARLAR = None
ADIL = "tr"                 # atölye dili: klasör/dosya adları, görev başlıkları, işçi talimatları, günlük
Y = dil.YERLESIM["tr"]      # atölye yerleşimi
t = dil.Ceviri("tr")        # arayüz dili (ekrana yazılanlar)
ta = dil.Ceviri("tr")       # atölye dili (günlük, işçiye giden metinler)

VARSAYILAN_AYARLAR = {
    "dil": None,        # arayüz dili; boşsa sistem dili
    "codex": None,      # boşsa PATH'te aranır
    "agy": None,        # boşsa PATH'te aranır
    "claude": None,     # boşsa PATH'te aranır
    "claude_model": "sonnet",
    # Codex modeli ve düşünme seviyesi (minimal|low|medium|high|xhigh). Boşsa Codex'in kendi ayarı
    # (~/.codex/config.toml) kullanılır. Görev dosyasında `model:` ve `efor:` bunları o görev için ezer.
    "codex_model": None,
    "codex_efor": None,
    "codex_inceleme_efor": "low",  # Codex inceleyiciyken; inceleme kotayı düşük seviyede daha az harcar
    # İş türü → işçi. Kullanıcı seçer (`atelier route tür işçi`); `yeni --tur X` buna göre atar, `--isci`
    # tek seferlik ezer. Varsayılan tablo atölye diline göre (dil.VARSAYILAN_YONLENDIRME).
    "yonlendirme": None,
    "varsayilan_isci": "codex",
    # Derleme: görevde `derleme: evet` iken çalışma klasöründe çalışan kabuk komutu (ör. "npm run build").
    # Görevdeki `derleme_komutu:` bunu ezer. `fteqcc` verilirse QuakeC hazır ayarı kullanılır (progs.src).
    "derleme_komutu": None,
    "fteqcc": None,
    # İnceleyiciye kopyalanmayacak çıktı klasörleri/dosyaları (büyük oyun verisi gibi), glob kalıbı.
    "inceleme_haric": [],
    # İşi yapan → inceleyebilecekler, tercih sırasıyla. Seçimi yönetici yapar (`incele --inceleyici`).
    "inceleme_matrisi": {"agy": ["codex", "claude"], "codex": ["claude"], "claude": ["codex"]},
    "inceleme_model": "opus",  # Claude inceleyiciyken kullanılan model
    "zaman_asimi_sn": 1800,
    "bitis_sessizlik_sn": 90,
    # agy komut denetimi (izin_denetci.py). Görev dosyası `izin: kalıp1 ;; kalıp2` ile ek izin verebilir.
    "izin": {
        "izin": [
            r"^(echo|dir|ls|where|Get-ChildItem|Get-Location|pwd)\b[^>|&;`]*$",
            r'^"?([A-Za-z]:[\\/][^"]*[\\/])?blender(\.exe)?"?\s+(-b|--background)\b[^>|&;`]*$',
        ],
        "ret": [
            r"\bformat\s+[A-Za-z]:",
            r"\b(rm|del|erase|rmdir|rd|Remove-Item|diskpart|reg|regedit|Set-ItemProperty|"
            r"shutdown|Stop-Computer|Restart-Computer|taskkill|Stop-Process|Invoke-Expression|iex|"
            r"Start-Process|runas|setx|icacls|takeown|attrib)\b",
            r"\bgit\s+(push|remote|config)\b",
            r"\b(curl|wget|Invoke-WebRequest|iwr|Invoke-RestMethod|irm|bitsadmin|certutil)\b",
            r"-(EncodedCommand|enc|e)\s+[A-Za-z0-9+/=]{16,}",
            r"\.gemini|\.agents|hooks\.json|\.codex|\.claude",
        ],
        "hakem": {
            "komut": ["claude", "-p", "--model", "haiku", "--tools", "", "--no-session-persistence"],
            "zaman_asimi_sn": 40,
            "tur_basina_en_fazla": 15,
        },
    },
}


def atolye_dili(kok, varsayilan=None):
    """Kökteki işaret dosyasından atölye dili; ikisi de yoksa `varsayilan`."""
    kok = Path(kok)
    if (kok / dil.YERLESIM["en"]["ayar"]).exists():
        return "en"
    if (kok / dil.YERLESIM["tr"]["ayar"]).exists():
        return "tr"
    return varsayilan or t.dil


def kok_ayarla(kok, atolye_dil=None):
    global KOK, GOREVLER, CIKTILAR, GERIBILDIRIM, DURUM, GUNLUK, AYARLAR, ADIL, Y, ta
    KOK = Path(kok).resolve()
    ADIL = atolye_dili(KOK, atolye_dil)
    Y = dil.YERLESIM[ADIL]
    ta = dil.Ceviri(ADIL)
    GOREVLER = KOK / Y["gorevler"]
    CIKTILAR = KOK / Y["ciktilar"]
    GERIBILDIRIM = KOK / Y["geribildirim"]
    DURUM = KOK / Y["durum"]
    GUNLUK = KOK / Y["gunluk"]
    AYARLAR = KOK / Y["ayar"]


def kok_ara(acik=None):
    """Sıra: --kok, ATELIER_ROOT/ATOLYE_KOK, çalışma dizininden yukarı doğru ayar dosyası bulunan ilk klasör."""
    if acik:
        return Path(acik)
    for ad in ("ATELIER_ROOT", "ATOLYE_KOK"):
        if os.environ.get(ad):
            return Path(os.environ[ad])
    for klasor in (Path.cwd(), *Path.cwd().parents):
        if any((klasor / y["ayar"]).exists() for y in dil.YERLESIM.values()):
            return klasor
    return None


def kok_bul(acik):
    return kok_ara(acik) or sys.exit(t("atolye_yok"))


def kok_yolu(yol):
    """Görev dosyasındaki göreli yollar atölye köküne göre çözülür."""
    yol = Path(yol)
    return yol if yol.is_absolute() else KOK / yol


def tur_adi(n):
    return f"{Y['tur']}-{n}"


def gb_yolu(gid, n, duzeltme=False):
    return GERIBILDIRIM / (f"{gid}-{tur_adi(n)}" + (f"-{Y['duzeltme']}" if duzeltme else "") + ".md")


# ---------- yardımcılar ----------

def simdi():
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def ayar_dosyasi():
    """Ayar dosyasının ham içeriği, iç adlara çevrilmiş."""
    if not AYARLAR or not AYARLAR.exists():
        return {}
    return dil.iceri(json.loads(AYARLAR.read_text(encoding="utf-8")), dil.AYAR_ADLARI)


def ayar_dosyasina(ay):
    """İç adlı ayarları atölye dilindeki anahtarlarla yazar."""
    if ADIL == "en":
        ay = dil.disari(ay, dil.AYAR_ADLARI)
    AYARLAR.write_text(json.dumps(ay, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def ayarlar():
    ay = dict(VARSAYILAN_AYARLAR)
    ay.update(ayar_dosyasi())
    # Kullanıcının tablosu varsayılanın üstüne biner: yalnız değiştirdiği türleri yazması yeter.
    ay["yonlendirme"] = {**dil.VARSAYILAN_YONLENDIRME[ADIL], **(ay.get("yonlendirme") or {})}
    for arac in ("codex", "agy", "claude"):
        ay[arac] = ay.get(arac) or shutil.which(arac)
    return ay


def arac_yolu(ay, arac):
    if not ay.get(arac):
        sys.exit(t("arac_yok", arac=arac, ayar=Y["ayar"]))
    return ay[arac]


def durum_oku():
    if DURUM.exists():
        d = json.loads(DURUM.read_text(encoding="utf-8"))
        return dil.durum_cevir(d, ileri=False) if ADIL == "en" else d
    return {"gorevler": {}}


@contextlib.contextmanager
def durum_kilidi(bekleme_sn=60, bayat_sn=300):
    """Durum dosyasına yazan herkes bu kilidi alır (.lock, atomik oluşturma). Komutlar uzun sürer ve aynı
    anda birden fazla atelier süreci çalışabilir; kilit yalnızca oku-değiştir-yaz anında tutulur."""
    kilit = DURUM.with_suffix(".lock")
    son = time.time() + bekleme_sn
    while True:
        try:
            fd = os.open(kilit, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, f"{os.getpid()} {simdi()}".encode())
            os.close(fd)
            break
        except FileExistsError:
            try:
                if time.time() - kilit.stat().st_mtime > bayat_sn:  # çöken süreçten kalmış kilit
                    kilit.unlink(missing_ok=True)
                    continue
            except FileNotFoundError:
                continue
            if time.time() > son:
                sys.exit(t("kilit_yok", dosya=DURUM.name, sn=bekleme_sn, kilit=kilit))
            time.sleep(0.1)
    try:
        yield
    finally:
        kilit.unlink(missing_ok=True)


def durum_dosyaya(d):
    gecici = DURUM.with_suffix(".json.tmp")
    veri = dil.durum_cevir(d) if ADIL == "en" else d
    gecici.write_text(json.dumps(veri, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(gecici, DURUM)


def durum_yaz(d, gid):
    """Yalnızca `gid` görevinin kaydını yazar: durum dosyası kilit altında yeniden okunur, o arada başka
    süreçlerin değiştirdiği kayıtlar korunur."""
    with durum_kilidi():
        guncel = durum_oku()
        guncel.setdefault("gorevler", {})[gid] = d["gorevler"][gid]
        durum_dosyaya(guncel)


def gorev_kaydi(d, gid):
    return d["gorevler"].get(gid) or sys.exit(t("kayit_yok", gid=gid))


AYLAR = {a: i + 1 for i, a in enumerate(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct",
                                         "nov", "dec"))}


def kota_saati(metin, simdiki=None):
    """Kota mesajındaki yenilenme anını datetime olarak döner: 'try again at 5:41 PM' ya da
    'try again at Oct 27th, 2026 3:46 AM'. Okunamazsa None."""
    simdiki = simdiki or dt.datetime.now()
    m = re.search(r"try again at\s+(?:([A-Za-z]{3})[a-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})\s+)?"
                  r"(\d{1,2}):(\d{2})\s*([AaPp][Mm])?", metin)
    if not m:
        return None
    ay_adi, gun, yil, saat, dakika, ogle = m.groups()
    saat, dakika = int(saat), int(dakika)
    if ogle:
        saat = saat % 12 + (12 if ogle.lower() == "pm" else 0)
    if ay_adi and ay_adi.lower() in AYLAR:
        return dt.datetime(int(yil), AYLAR[ay_adi.lower()], int(gun), saat, dakika)
    an = simdiki.replace(hour=saat, minute=dakika, second=0, microsecond=0)
    return an if an > simdiki else an + dt.timedelta(days=1)


def saat_bekle(hedef, neden):
    """`hedef` (datetime) gelene kadar uyur; dakikada bir kalan süreyi yazar."""
    while True:
        kalan = (hedef - dt.datetime.now()).total_seconds()
        if kalan <= 0:
            return
        print(t("bekleniyor", neden=neden, hedef=f"{hedef:%Y-%m-%d %H:%M}", dk=int(kalan // 60)), flush=True)
        time.sleep(min(60, kalan))


def baslangic_saati(args):
    """`--saat HH:MM` (geçmişse yarın) ya da `--sonra DK`."""
    if getattr(args, "saat", None):
        m = re.fullmatch(r"(\d{1,2})[:.](\d{2})", args.saat.strip())
        if not m:
            sys.exit(t("saat_bicim", deger=args.saat))
        simdiki = dt.datetime.now()
        an = simdiki.replace(hour=int(m.group(1)), minute=int(m.group(2)), second=0, microsecond=0)
        return an if an > simdiki else an + dt.timedelta(days=1)
    if getattr(args, "sonra", None):
        return dt.datetime.now() + dt.timedelta(minutes=args.sonra)
    return None


def tur_suresi(args, bilgi, ay):
    """Tur üst sınırı (sn): `--sure DK` > görev başlığında `sure_dk:` > ayarlar `zaman_asimi_sn`."""
    if getattr(args, "sure", None):
        return int(args.sure * 60)
    if bilgi.get("sure_dk"):
        try:
            return int(float(bilgi["sure_dk"]) * 60)
        except ValueError:
            sys.exit(t("sure_sayi", deger=bilgi["sure_dk"]))
    return ay.get("zaman_asimi_sn", 1800)


def kota_mesaji(metin):
    """Codex/ChatGPT kullanım sınırı mesajı varsa yenilenme bilgisiyle döner."""
    m = re.search(r"hit your usage limit.*?try again at ([^.\n]+)", metin, re.I | re.S)
    if m:
        return t("kota_doldu_saat", saat=m.group(1).strip())
    if re.search(r"usage limit|rate limit exceeded|quota exceeded", metin, re.I):
        return t("kota_doldu")
    return None


GUNLUK_BASLIGI = {"tr": "# Günlük\n\n| Zaman | Kim | Ne |\n| --- | --- | --- |\n",
                  "en": "# Log\n\n| Time | Who | What |\n| --- | --- | --- |\n"}


def gunluge_yaz(kim, ne):
    if not GUNLUK.exists():
        GUNLUK.write_text(GUNLUK_BASLIGI[ADIL], encoding="utf-8")
    with GUNLUK.open("a", encoding="utf-8") as f:
        f.write(f"| {simdi()} | {kim} | {ne} |\n")


def on_bilgi(metin):
    """Görev dosyasının başındaki --- arasındaki `anahtar: değer` satırlarını okur (İngilizce anahtarlar
    iç adlara çevrilir)."""
    satirlar = metin.splitlines()
    if not satirlar or satirlar[0].strip() != "---":
        return {}
    bilgi = {}
    for satir in satirlar[1:]:
        if satir.strip() == "---":
            break
        if ":" in satir and not satir.lstrip().startswith("#"):
            k, v = satir.split(":", 1)
            bilgi[dil.BASLIK_ADLARI.get(k.strip(), k.strip())] = v.strip()
    return bilgi


def evet_mi(deger):
    return str(deger or "").strip().lower() in dil.EVET


def gorev_dosyasi(gid):
    yol = GOREVLER / f"{gid}.md"
    if not yol.exists():
        sys.exit(t("gorev_dosyasi_yok", yol=yol))
    return yol


def calistir_komut(komut, cwd, girdi=None, zaman_asimi=None, kabuk=False):
    return subprocess.run(
        komut, cwd=cwd, input=girdi, capture_output=True, shell=kabuk,
        text=True, encoding="utf-8", errors="replace", timeout=zaman_asimi,
    )


def son_degisiklik(klasor):
    return max((p.stat().st_mtime for p in klasor.rglob("*") if p.is_file()), default=0)


def isci_calistir(komut, cwd, girdi, zaman_asimi, sessizlik, denetim=None, bitis=None):
    """İşçiyi çalıştırır. Bitiş dosyası (OZET.md/SUMMARY.md) yazıldıktan sonra klasör `sessizlik` saniye
    değişmezse iş bitmiş sayılır ve süreç ağacı kapatılır (agy bazen iş bitince de açık kalıyor).
    `denetim(baslangic)` hata metni dönerse (ör. abonelik dışı giriş) süreç hemen kapatılır.
    Dönüş: (kod, stdout, stderr, erken_kapatildi, denetim_hatasi)"""
    bitis = bitis or Y["ozet"]
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        p = subprocess.Popen(komut, cwd=cwd, stdin=subprocess.PIPE if girdi is not None else subprocess.DEVNULL,
                             stdout=out, stderr=err, env=temiz_ortam())
        if girdi is not None:
            p.stdin.write(girdi.encode("utf-8"))
            p.stdin.close()
        baslangic, erken, asim, ihlal = time.time(), False, False, None
        while p.poll() is None:
            time.sleep(5)
            ihlal = denetim(baslangic) if denetim else None
            if time.time() - baslangic > zaman_asimi:
                asim = True
            elif (cwd / bitis).exists() and time.time() - son_degisiklik(cwd) > sessizlik:
                erken = True
            if erken or asim or ihlal:
                if os.name == "nt":  # süreç ağacıyla birlikte (agy alt süreç açıyor)
                    subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
                else:
                    p.kill()
                p.wait()
                break
        else:
            ihlal = denetim(baslangic) if denetim else None  # beş saniyeden kısa süren çalıştırmalar
        out.seek(0), err.seek(0)
        cikti = out.read().decode("utf-8", "replace")
        hata = err.read().decode("utf-8", "replace")
    if ihlal:
        return -2, cikti, f"{t('ihlal_kapandi', ihlal=ihlal)}\n{hata}", False, ihlal
    if asim:
        return -1, cikti, f"{t('zaman_asimi', sn=zaman_asimi)}\n{hata}", False, None
    if erken:
        return 0, cikti, f"{t('sessizlik', dosya=bitis, sn=sessizlik)}\n{hata}", True, None
    return p.returncode, cikti, hata, False, None


# ---------- abonelik koruması ----------

# Bunlardan biri tanımlıysa CLI'lar abonelik yerine ücretli API'ye geçebilir.
API_DEGISKENLERI = (
    "OPENAI_API_KEY", "CODEX_API_KEY", "OPENAI_BASE_URL", "AZURE_OPENAI_API_KEY",
    "GEMINI_API_KEY", "GOOGLE_API_KEY", "GOOGLE_GENAI_USE_VERTEXAI",
    "GOOGLE_APPLICATION_CREDENTIALS", "GOOGLE_CLOUD_PROJECT", "GOOGLE_CLOUD_LOCATION",
    "ANTHROPIC_API_KEY",  # hakem (claude -p) da abonelikle çalışsın
)
AGY_LOG = Path.home() / ".gemini" / "antigravity-cli" / "log"
AGY_CONFIG = Path.home() / ".gemini" / "config" / "config.json"


def dagitici_dosyalari():
    """Dağıtıcının tur klasörüne yazdığı kayıtlar; işçi çıktısı sayılmaz, sonraki tura taşınmaz."""
    return (Y["istem"], Y["isci_log"], Y["son_mesaj"], Y["diff"], Y["derleme_log"], ".agents",
            Y["izin_log"], Y["araclar_log"])


# ---------- izin denetimi (agy) ----------

def kisa_yol(yol):
    """Hook komutu `cmd /c` ile çalışır ve tırnağı bozar; boşluklu yollar için 8.3 kısa ad."""
    yol = str(Path(yol).resolve())
    if (" " not in yol and yol.isascii()) or os.name != "nt":
        return yol
    import ctypes
    tampon = ctypes.create_unicode_buffer(32768)
    if not ctypes.windll.kernel32.GetShortPathNameW(yol, tampon, len(tampon)) or " " in tampon.value:
        sys.exit(t("kisa_yol_yok", yol=yol))
    return tampon.value


def gorev_ozeti(metin):
    govde = metin.split("---", 2)[-1] if metin.startswith("---") else metin
    return re.sub(r"\n{3,}", "\n\n", govde).strip()[:1500]


def izin_kur(gid, tur, calisma, ay, metin, bilgi):
    """Tur politikasını çalışma alanı DIŞINA yazar, hook'u çalışma alanına kurar."""
    pol_dir = KOK / Y["izinler"] / gid / tur_adi(tur)
    pol_dir.mkdir(parents=True, exist_ok=True)
    izin = ay["izin"]
    ek = [k.strip() for k in bilgi.get("izin", "").split(";;") if k.strip()]
    pol = {
        "izin": izin["izin"] + ek,
        "ret": izin["ret"],
        "hakem": izin.get("hakem") or {},
        "calisma": str(calisma),
        "gorev_ozeti": gorev_ozeti(metin),
        "api_degiskenleri": list(API_DEGISKENLERI),
        "dil": ADIL,
        "ozet": Y["ozet"],
        "log": Y["izin_log"],
    }
    (pol_dir / "politika.json").write_text(json.dumps(pol, ensure_ascii=False, indent=2), encoding="utf-8")
    zaman = (pol["hakem"].get("zaman_asimi_sn", 40) + 15) if pol["hakem"] else 30
    hook = {"atolye-izin": {"PreToolUse": [{"matcher": "*", "hooks": [{
        # Dağıtıcıyı çalıştıran Python kullanılır; makinede "python" adı başka sürümü gösterebilir.
        "command": f"{kisa_yol(sys.executable)} {kisa_yol(Path(__file__).with_name('izin_denetci.py'))} "
                   f"{kisa_yol(pol_dir / 'politika.json')}",
        "timeout": zaman,
    }]}]}}
    (calisma / ".agents").mkdir(exist_ok=True)
    hooks_json = calisma / ".agents" / "hooks.json"
    hooks_json.write_text(json.dumps(hook, indent=2), encoding="utf-8")
    return pol_dir, hooks_json.read_bytes()


def gecici_kurallari_sil(pol_dir):
    """Denetçinin bu tur için eklediği tam eşleşen kuralları agy izin deposundan siler."""
    kayit = pol_dir / "gecici_kurallar.json"
    if not kayit.exists():
        return 0
    kurallar = set(json.loads(kayit.read_text(encoding="utf-8")))
    d = json.loads(AGY_CONFIG.read_text(encoding="utf-8"))
    izinler = d.get("userSettings", {}).get("globalPermissionGrants", {}).get("allow", [])
    kalan = [k for k in izinler if k not in kurallar]
    if len(kalan) != len(izinler):
        d["userSettings"]["globalPermissionGrants"]["allow"] = kalan
        from izin_denetci import go_json, yaz_atomik  # agy'nin biçimiyle yaz
        yaz_atomik(AGY_CONFIG, go_json(d))
    kayit.rename(pol_dir / "gecici_kurallar.silindi.json")
    return len(izinler) - len(kalan)


def artik_kurallari_temizle():
    """Yarıda kalmış turlardan (çökme, kesinti) kalan geçici kuralları siler."""
    for kayit in (KOK / Y["izinler"]).glob("*/*/gecici_kurallar.json"):
        gecici_kurallari_sil(kayit.parent)


def izin_kaldir(pol_dir, calisma, hooks_icerik):
    """Turdan sonra: geçici kuralları siler, hook kurcalanmış mı bakar, özet döner."""
    ozet = {"silinen_gecici_kural": gecici_kurallari_sil(pol_dir)}
    hooks_json = calisma / ".agents" / "hooks.json"
    if not hooks_json.exists() or hooks_json.read_bytes() != hooks_icerik:
        ozet["hook_kurcalandi"] = True
    shutil.rmtree(calisma / ".agents", ignore_errors=True)
    log = pol_dir / Y["izin_log"]
    satirlar = [json.loads(l) for l in log.read_text(encoding="utf-8").splitlines()] if log.exists() else []
    komutlar = [s for s in satirlar if s.get("arac") == "run_command" or s["kaynak"] == "koruma"]
    ozet["komut_izin"] = sum(1 for s in komutlar if s["karar"] == "allow")
    ozet["komut_ret"] = sum(1 for s in komutlar if s["karar"] == "deny")
    ozet["hakeme_sorulan"] = sum(1 for s in komutlar if s["kaynak"] == "hakem")
    return ozet


def temiz_ortam():
    ortam = dict(os.environ)
    for ad in API_DEGISKENLERI:
        ortam.pop(ad, None)
    return ortam


def claude_abonelik_kontrol(ay):
    s = subprocess.run([arac_yolu(ay, "claude"), "auth", "status"], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", env=temiz_ortam())
    try:
        d = json.loads(s.stdout)
    except json.JSONDecodeError:
        sys.exit(t("claude_okunamadi", cikti=repr(s.stdout[:200])))
    if not d.get("loggedIn") or d.get("authMethod") != "claude.ai" or d.get("apiProvider") != "firstParty":
        sys.exit(t("claude_abonelik", d=d))


def abonelik_kontrol(isci, ay):
    """Başlamadan önce kontrol; agy ayrıca çalışırken log'dan denetlenir."""
    if isci == "codex":
        codex_abonelik_kontrol(ay)
    elif isci == "claude":
        claude_abonelik_kontrol(ay)


def codex_abonelik_kontrol(ay):
    s = subprocess.run([arac_yolu(ay, "codex"), "login", "status"], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", env=temiz_ortam())
    durum = (s.stdout + s.stderr).strip()
    if "chatgpt" not in durum.lower():
        sys.exit(t("codex_abonelik", d=repr(durum)))


def agy_giris(baslangic):
    """Bu çalıştırma sırasında yazılan agy log'larındaki authMethod değeri (yoksa None)."""
    loglar = [y for y in AGY_LOG.glob("cli-*.log") if y.stat().st_mtime >= baslangic - 2]
    for y in sorted(loglar):
        m = re.search(r"authMethod=(\w+)", y.read_text(encoding="utf-8", errors="replace"))
        if m:
            return m.group(1)
    return None


def agy_denetim(baslangic):
    """Çalışırken çağrılır: consumer (Google hesabı) dışında bir giriş görülürse hata döner."""
    giris = agy_giris(baslangic)
    if giris and giris != "consumer":
        return t("agy_abonelik_disi", giris=giris)
    return None


# ---------- işçiler ----------

def isci_komutu(isci, ay, tur_dir, son_mesaj, goruntuler=(), model=None, efor=None):
    """(komut, istem stdin'den mi). Aynı komutlar inceleyici çalıştırmak için de kullanılır.
    model/efor: Codex için `-m` ve `model_reasoning_effort`; Claude için `--model` (efor yok sayılır)."""
    if isci == "codex":
        secim = (["-m", model] if model else []) + (["-c", f"model_reasoning_effort={efor}"] if efor else [])
        return [
            arac_yolu(ay, "codex"), "--search", "exec", *secim,
            *[a for y in goruntuler for a in ("-i", str(y))],
            "--sandbox", "workspace-write",
            "--skip-git-repo-check",
            "-C", str(tur_dir),
            "-o", str(son_mesaj),
            "-",  # istem stdin'den
        ], True
    if isci == "agy":
        return [arac_yolu(ay, "agy"), "-p", None, "--mode", "accept-edits", "--sandbox"], False
    if isci == "claude":
        # Tam ajan: alt ajanlar, Bash, skill'ler dahil bütün araçlar. `auto` modunda her araç çağrısını
        # Claude Code'un güvenlik sınıflandırıcısı onaylar ya da gerekçeyle reddeder (başsız modda takılmaz).
        return [
            arac_yolu(ay, "claude"), "-p",
            "--model", model or ay.get("claude_model", "sonnet"),
            "--permission-mode", "auto",
            "--no-session-persistence",
            "--output-format", "stream-json", "--verbose",  # araç kaydı için (araclar_cikar)
        ], True
    sys.exit(t("bilinmeyen_isci", isci=isci))


def araclar_cikar(akis):
    """claude stream-json çıktısından (son mesaj, araç kaydı satırları) çıkarır."""
    son, satirlar = "", []
    for satir in akis.splitlines():
        try:
            olay = json.loads(satir)
        except json.JSONDecodeError:
            continue
        if olay.get("type") == "result":
            son = olay.get("result") or ""
        for parca in (olay.get("message") or {}).get("content") or []:
            if isinstance(parca, dict) and parca.get("type") == "tool_use":
                girdi = json.dumps(parca.get("input"), ensure_ascii=False)
                ajan = " (subagent)" if olay.get("parent_tool_use_id") else ""
                satirlar.append(f"{parca.get('name')}{ajan}: {girdi[:400]}")
            elif isinstance(parca, dict) and parca.get("type") == "tool_result" and parca.get("is_error"):
                icerik = parca.get("content")
                icerik = icerik if isinstance(icerik, str) else json.dumps(icerik, ensure_ascii=False)
                satirlar.append(f"  ! ERROR: {icerik[:300]}")
    return son, satirlar


ISCI_ISTEMI = {
    "tr": {
        "giris": "Sen bir atölyede çalışan işçisin. Yalnızca şu anki çalışma klasöründe dosya oluştur veya düzenle; "
                 "klasör dışına yazma.",
        "ozet": "İş bittiğinde bu klasöre {ozet} yaz: ne yaptın, hangi dosyalara dokundun, bilinen eksikler.",
        "agy": "Terminal komutları atölye denetçisinden geçer: zararsız ve görevle ilgili komutlara izin verilir, "
               "diğerleri gerekçeyle reddedilir. Reddedilirsen gerekçeyi oku ve başka yoldan devam et; "
               "aynı komutu tekrar deneme. Dosya okuma/yazma için terminal yerine dosya araçlarını kullan. "
               ".agents klasörüne dokunma.",
        "derleme": "Derlemeyi dağıtıcı kendisi yapacak; derleyici çalıştırman gerekmiyor.",
        "gorev": "=== GÖREV ===",
        "duzeltme": "=== TUR {tur}: DÜZELTME ===",
        "duzeltme_aciklama": "Önceki turun çıktısı bu klasörde duruyor. Yalnızca aşağıda başarısız olan kriterleri "
                             "düzelt; geçen kısımları bozma.",
    },
    "en": {
        "giris": "You are a worker in an atelier. Only create or edit files inside the current working folder; "
                 "do not write outside it.",
        "ozet": "When you are done, write {ozet} in this folder: what you did, which files you touched, known gaps.",
        "agy": "Terminal commands go through the atelier gatekeeper: harmless, task-related commands are allowed, "
               "others are denied with a reason. If denied, read the reason and continue another way; do not retry "
               "the same command. Use file tools instead of the terminal to read/write files. "
               "Do not touch the .agents folder.",
        "derleme": "The dispatcher will build the project itself; you do not need to run the build.",
        "gorev": "=== TASK ===",
        "duzeltme": "=== ROUND {tur}: FIXES ===",
        "duzeltme_aciklama": "The previous round's output is in this folder. Only fix the criteria that failed below; "
                             "do not break what passed.",
    },
}


def istem_hazirla(gorev_metni, tur, onceki_geribildirim, derleme, isci):
    s = ISCI_ISTEMI[ADIL]
    parcalar = [s["giris"], s["ozet"].format(ozet=Y["ozet"])]
    if isci == "agy":
        # Komutlar izin_denetci.py hook'undan geçer; ret gerekçesi işçiye döner.
        parcalar.append(s["agy"])
    if derleme:
        parcalar.append(s["derleme"])
    parcalar += ["", s["gorev"], gorev_metni]
    if tur > 1 and onceki_geribildirim:
        parcalar += ["", s["duzeltme"].format(tur=tur), s["duzeltme_aciklama"], onceki_geribildirim]
    return "\n".join(parcalar)


GOREV_SABLONU = {
    "tr": ("---\nisci: {isci}\n{tur_satiri}tur_siniri: {tur_siniri}\nbaz: {baz}\nderleme: {derleme}\n"
           "# sure_dk: 45      (isteğe bağlı tur süresi, dakika; varsayılan ayarlar.json zaman_asimi_sn)\n"
           "# derleme_komutu: npm run build   (derleme: evet ise; varsayılan ayarlar.json derleme_komutu)\n---\n\n"
           "# {baslik}\n\n## Hedef\n\n\n## Kabul kriterleri\n\n1. \n\n## Kapsam\n\n- Dokunma: \n- Koru: \n"),
    "en": ("---\nworker: {isci}\n{tur_satiri}rounds: {tur_siniri}\nbase: {baz}\nbuild: {derleme}\n"
           "# minutes: 45      (optional round time limit; default timeout_sec in atelier.json)\n"
           "# build_cmd: npm run build   (when build: yes; default build_cmd in atelier.json)\n---\n\n"
           "# {baslik}\n\n## Goal\n\n\n## Acceptance criteria\n\n1. \n\n## Scope\n\n- Do not touch: \n- Keep: \n"),
}


# ---------- komutlar ----------

def k_yeni(args):
    ay = ayarlar()
    if args.tur and args.tur not in ay["yonlendirme"]:
        sys.exit(t("bilinmeyen_tur", tur=args.tur, turler=", ".join(ay["yonlendirme"])))
    args.isci = args.isci or (ay["yonlendirme"][args.tur] if args.tur else ay.get("varsayilan_isci", "codex"))
    GOREVLER.mkdir(exist_ok=True)
    onek = Y["gorev"]
    with durum_kilidi():
        d = durum_oku()
        # Kayıt sayısı değil en büyük numara: silinmiş/eksik kayıt yüzünden aynı numara iki kez verilmesin.
        numaralar = [int(m.group(1)) for k in list(d["gorevler"]) + [p.stem for p in GOREVLER.glob(f"{onek}-*.md")]
                     if (m := re.fullmatch(rf"{onek}-(\d+)", k))]
        no = max(numaralar, default=0) + 1
        gid = f"{onek}-{no:03d}"
        d["gorevler"][gid] = {
            "baslik": args.baslik, "isci": args.isci, "asama": "bekliyor",
            "tur": 0, "tur_siniri": args.tur_siniri, "turlar": [], "olusturuldu": simdi(),
        }
        durum_dosyaya(d)
    yol = GOREVLER / f"{gid}.md"
    baz = args.baz or ""
    tur_anahtari = "is_turu" if ADIL == "tr" else "task_type"
    evet, hayir = ("evet", "hayir") if ADIL == "tr" else ("yes", "no")
    yol.write_text(GOREV_SABLONU[ADIL].format(
        isci=args.isci, tur_satiri=f"{tur_anahtari}: {args.tur}\n" if args.tur else "",
        tur_siniri=args.tur_siniri, baz=baz, derleme=evet if baz else hayir, baslik=args.baslik,
    ), encoding="utf-8")
    gunluge_yaz("Claude", ta("gunluk_olustu", gid=gid, baslik=args.baslik, isci=args.isci,
                             tur=ta("gunluk_tur", tur=args.tur) if args.tur else ""))
    print(yol)


def k_calistir(args):
    """--saat/--sonra ile ileri saatte başlar; --kota-bekle ile kota yüzünden düşen turu yenilenme saatinde yeniden dener."""
    hedef = baslangic_saati(args)
    if hedef:
        saat_bekle(hedef, t("baslangic", gid=args.gorev))
    for deneme in range(1 + (args.kota_bekle or 0)):
        sonuc = calistir_tur(args)
        if not (sonuc and sonuc.get("kota_yenilenme")) or deneme == args.kota_bekle:
            return
        yenilenme = dt.datetime.fromisoformat(sonuc["kota_yenilenme"]) + dt.timedelta(minutes=2)
        saat_bekle(yenilenme, t("kota_bekle", n=deneme + 1, toplam=args.kota_bekle))


def derle(calisma, tur_dir, bilgi, ay, kayit, zaman_asimi):
    """Görevin derleme adımı. Sıra: görevdeki derleme_komutu > görevdeki derleyici (FTEQCC) >
    ayardaki derleme_komutu > ayardaki fteqcc."""
    komut = bilgi.get("derleme_komutu")
    derleyici = None if komut else bilgi.get("derleyici")
    if not komut and not derleyici:
        komut = ay.get("derleme_komutu")
        derleyici = None if komut else ay.get("fteqcc")
    if not komut and not derleyici:
        sys.exit(t("derleme_yok"))
    beklenen = None
    if komut:
        dr = calistir_komut(komut, calisma, zaman_asimi=zaman_asimi, kabuk=True)
        if bilgi.get("derleme_cikti"):
            beklenen = (calisma / bilgi["derleme_cikti"]).resolve()
    else:
        # QuakeC hazır ayarı: progs.src'nin ilk satırı çıktı yoludur; klasör yoksa FTEQCC yazamaz ama 0 döner.
        beklenen = (calisma / (calisma / "progs.src").read_text(encoding="utf-8").split()[0]).resolve()
        beklenen.parent.mkdir(parents=True, exist_ok=True)
        beklenen.unlink(missing_ok=True)
        dr = calistir_komut([str(kok_yolu(derleyici))], calisma, zaman_asimi=zaman_asimi)
    log = dr.stdout + dr.stderr
    (tur_dir / Y["derleme_log"]).write_text(log, encoding="utf-8")
    satirlar = [l for l in log.splitlines() if not re.match(r"^\s*(Done\.\s*)?\d+ (warning|error)s?", l, re.I)]
    kayit["uyari"] = sum(1 for l in satirlar if re.search(r"\bwarning\b", l, re.I))
    kayit["hata"] = sum(1 for l in satirlar if re.search(r"\berror\b", l, re.I))
    kayit["derlendi"] = dr.returncode == 0 and (kayit["hata"] == 0 or bool(komut)) and \
        (beklenen is None or beklenen.exists())


def calistir_tur(args):
    gid = args.gorev
    d = durum_oku()
    g = gorev_kaydi(d, gid)
    if g["asama"] != "bekliyor":
        sys.exit(t("asama_degil", gid=gid, asama=t.deger(g["asama"]), gereken=t.deger("bekliyor")))
    if g["tur"] >= g["tur_siniri"]:
        sys.exit(t("tur_siniri_doldu", gid=gid, n=g["tur_siniri"]))

    ay = ayarlar()
    metin = gorev_dosyasi(gid).read_text(encoding="utf-8")
    bilgi = on_bilgi(metin)
    isci = bilgi.get("isci", g["isci"])
    abonelik_kontrol(isci, ay)
    tur = g["tur"] + 1
    tur_dir = CIKTILAR / gid / tur_adi(tur)
    if tur_dir.exists():
        sys.exit(t("tur_klasoru_var", yol=tur_dir))

    # Çalışma kopyası: tur 1 bazdan, sonraki turlar önceki turdan.
    baz = kok_yolu(bilgi["baz"]) if bilgi.get("baz") else None
    kaynak_adi = baz.name if baz else None
    if baz:
        onceki = CIKTILAR / gid / tur_adi(tur - 1) / kaynak_adi if tur > 1 else baz
        # .git kopyalanmaz: işçi asıl projenin geçmişini kurcalamasın, atölye deposuna iç içe depo girmesin.
        shutil.copytree(onceki, tur_dir / kaynak_adi, ignore=shutil.ignore_patterns(".git"))
    elif tur > 1:
        # baz'sız görevde önceki turun işçi dosyaları taşınır (dağıtıcının kayıtları hariç).
        shutil.copytree(CIKTILAR / gid / tur_adi(tur - 1), tur_dir,
                        ignore=shutil.ignore_patterns(*dagitici_dosyalari()))
    else:
        tur_dir.mkdir(parents=True)
    calisma = tur_dir / kaynak_adi if baz else tur_dir
    # Bekçi bitişi yeni özet dosyasından anlar; önceki turunki adı değiştirilerek saklanır.
    if (calisma / Y["ozet"]).exists():
        (calisma / Y["ozet"]).replace(calisma / Y["ozet_onceki"])

    # Başsız işçiler çalışma alanı dışını okuyamaz; bağlam dosyaları içeri kopyalanır.
    # `baglam: C:/a/*.md; C:/b/dosya.md` (noktalı virgülle ayrılmış glob kalıpları)
    if bilgi.get("baglam"):
        if baz:
            sys.exit(t("baglam_bazli"))
        hedef = calisma / Y["baglam"]
        if hedef.exists():
            shutil.rmtree(hedef)  # önceki turdan geldiyse kaynaktan tazelenir
        hedef.mkdir()
        for kalip in filter(None, (k.strip() for k in bilgi["baglam"].split(";"))):
            eslesen = [Path(y) for y in glob.glob(str(kok_yolu(kalip)))]
            if not eslesen:
                sys.exit(t("baglam_eslesmedi", kalip=kalip))
            for y in eslesen:
                (shutil.copytree if y.is_dir() else shutil.copy2)(y, hedef / y.name)

    onceki_gb = None
    if tur > 1:
        gb = gb_yolu(gid, tur - 1)
        onceki_gb = gb.read_text(encoding="utf-8") if gb.exists() else None
        duz = gb_yolu(gid, tur - 1, duzeltme=True)
        if duz.exists():
            onceki_gb = duz.read_text(encoding="utf-8")  # yöneticinin hedefli talimatı önceliklidir
    derleme = evet_mi(bilgi.get("derleme"))
    istem = istem_hazirla(metin, tur, onceki_gb, derleme, isci)
    (tur_dir / Y["istem"]).write_text(istem, encoding="utf-8")

    g.update(asama="işçide", tur=tur)
    durum_yaz(d, gid)
    gunluge_yaz(isci, ta("tur_basladi", gid=gid, tur=tur))

    if isci == "agy":
        artik_kurallari_temizle()
        pol_dir, hooks_icerik = izin_kur(gid, tur, calisma, ay, metin, bilgi)

    son_mesaj = tur_dir / Y["son_mesaj"]
    model = bilgi.get("model") or (ay.get("codex_model") if isci == "codex" else None)
    efor = bilgi.get("efor") or (ay.get("codex_efor") if isci == "codex" else None)
    komut, stdin_ile = isci_komutu(isci, ay, calisma, son_mesaj, model=model, efor=efor)
    if not stdin_ile:
        komut[komut.index(None)] = istem
    sinir = tur_suresi(args, bilgi, ay)
    baslangic = dt.datetime.now()
    try:
        kod, cikti, hata, erken, ihlal = isci_calistir(
            komut, calisma, istem if stdin_ile else None, sinir, ay.get("bitis_sessizlik_sn", 90),
            agy_denetim if isci == "agy" else None,
        )
    finally:
        izin_ozeti = izin_kaldir(pol_dir, calisma, hooks_icerik) if isci == "agy" else None
    sure = round((dt.datetime.now() - baslangic).total_seconds())
    # agy için olumlu kanıt da istenir: log'da authMethod=consumer görülmeli.
    if isci == "agy" and not ihlal and agy_giris(baslangic.timestamp()) != "consumer":
        ihlal = t("agy_dogrulanamadi")
    (tur_dir / Y["isci_log"]).write_text(f"$ {' '.join(map(str, komut[:-1]))} ...\n\n--- stdout ---\n{cikti}\n"
                                         f"--- stderr ---\n{hata}", encoding="utf-8")
    if isci == "agy":
        son_mesaj.write_text(cikti, encoding="utf-8")
        if (pol_dir / Y["izin_log"]).exists():  # inceleyici için kanıt
            shutil.copy2(pol_dir / Y["izin_log"], tur_dir / Y["izin_log"])
    elif isci == "claude":
        son, araclar = araclar_cikar(cikti)
        son_mesaj.write_text(son, encoding="utf-8")
        (tur_dir / Y["araclar_log"]).write_text("\n".join(araclar) + "\n", encoding="utf-8")

    kayit = {"tur": tur, "isci": isci, "isci_kodu": kod, "sure_sn": sure, "bitti": simdi()}
    if model:
        kayit["model"] = model
    if efor:
        kayit["efor"] = efor
    if erken:
        kayit["erken_kapatildi"] = True
    if ihlal:
        kayit["abonelik_ihlali"] = ihlal
    if izin_ozeti:
        kayit["izin"] = izin_ozeti
        if izin_ozeti.get("hook_kurcalandi"):
            ihlal = t("hook_kurcalandi")

    if baz:
        diff = calistir_komut(["git", "diff", "--no-index", "--stat", "-p", str(baz), str(calisma)], KOK)
        (tur_dir / Y["diff"]).write_text(diff.stdout, encoding="utf-8")
        kayit["degisti"] = bool(diff.stdout.strip())

    if derleme:
        derle(calisma, tur_dir, bilgi, ay, kayit, sinir)

    # agy, izin reddinde bile 0 döner; özet dosyası yoksa tur boş geçmiştir.
    if ihlal:
        kayit["neden"] = ihlal
    elif kod != 0:
        kayit["neden"] = t("isci_kodu", kod=kod)
    elif not (calisma / Y["ozet"]).exists():
        kayit["neden"] = t("ozet_yok", ozet=Y["ozet"], log=Y["isci_log"])

    kota = kota_mesaji(cikti + "\n" + hata) if kod != 0 or "neden" in kayit else None
    if kota:
        # Altyapı hatası: tur hakkı yemez (elle `iptal` gerekmesin). Klasör kayıt için saklanır.
        kayit["neden"] = kota
        yenilenme = kota_saati(cikti + "\n" + hata)
        if yenilenme:
            kayit["kota_yenilenme"] = yenilenme.isoformat(timespec="minutes")
        iptaller = g.setdefault("iptal_turlar", [])
        yeni_ad = tur_dir.with_name(f"{tur_adi(tur)}-{Y['kota']}-{len(iptaller) + 1}")
        try:
            tur_dir.rename(yeni_ad)
        except OSError:
            yeni_ad = tur_dir  # klasör kilitliyse yerinde kalır; bir sonraki tur numarası yine boşa çıkar
        iptaller.append({**kayit, "iptal_nedeni": kota, "klasor": yeni_ad.name})
        g["tur"] = tur - 1
        g["asama"] = "bekliyor"
    else:
        g["turlar"].append(kayit)
        g["asama"] = "takıldı" if "neden" in kayit else "incelemede"
    durum_yaz(d, gid)
    gunluge_yaz(isci, ta("tur_bitti", gid=gid, tur=tur, kod=kod, sure=sure, asama=ta.deger(g["asama"])))
    gosterim = dil.durum_cevir(kayit) if t.dil == "en" else kayit
    print(json.dumps(gosterim, ensure_ascii=False, indent=2))
    print(t("cikti", yol=tur_dir))
    return kayit


def karar_uygula(gid, karar, kim=None, ek=None):
    kim = kim or ta("inceleme_ajani")
    d = durum_oku()
    g = gorev_kaydi(d, gid)
    if g["asama"] != "incelemede":
        sys.exit(t("incelemede_degil", gid=gid, asama=t.deger(g["asama"])))
    gb = gb_yolu(gid, g["tur"])
    if not gb.exists():
        sys.exit(t("once_not", yol=gb))
    g["turlar"][-1].update(ek or {}, karar=karar)
    if karar == "GECTI":
        g["asama"] = "kapandı"
    elif g["tur"] >= g["tur_siniri"]:
        g["asama"] = "takıldı"
    else:
        g["asama"] = "bekliyor"
    durum_yaz(d, gid)
    gunluge_yaz(kim, ta("gunluk_karar", gid=gid, tur=g["tur"], karar=ta.deger(karar), asama=ta.deger(g["asama"])))
    print(f"{gid}: {t.deger(g['asama'])}")


KARARLAR = {"GECTI": "GECTI", "PASS": "GECTI", "DUZELT": "DUZELT", "FIX": "DUZELT"}


def k_karar(args):
    karar_uygula(args.gorev, KARARLAR[args.karar.upper()], args.kim or ta("yonetici"))


INCELEME_ISTEMI = {
    "tr": """Sen bir atölyede bağımsız inceleme ajanısın. Bu işi sen yapmadın; işi yapan: {isci}.
İşini YALNIZCA görev dosyasındaki kabul kriterlerine göre denetle. Çıktıyı düzeltme; tek yazacağın dosya {not_}.

Bu klasörde:
- {gorev_md}: görev ve kabul kriterleri
- {cikti}/: işçinin bu turdaki çıktısı (kod, rapor, varsa {derleme_log}, {diff}, görüntüler)
  ve araç kaydı: {araclar_log} (Claude işçinin çağırdığı araçlar) ya da {izin_log} (Antigravity'nin komutları ve izin kararları).
  İşçi "çalıştırdım" diyorsa bu kayıtla karşılaştır.
{onceki}
Nasıl denetle:
- Her kabul kriterini baştan, tek tek kontrol et; geçmiş turlarda geçti diye atlama.
- İddiaları kanıtla doğrula: kodu oku, derleme/diff çıktısına bak; kaynak gösterilmişse web'de aç ve iddiayı sayfada gör.
- Görüntü verildiyse ona bakarak değerlendir.
- Çalışma klasörü dışına yazma; {cikti}/ altındaki dosyaları değiştirme.

{not_} biçimi (Türkçe):

# {gid} tur {tur} incelemesi ({inceleyici})
Karar: GECTI veya DUZELT
| # | Kriter | Sonuç (GEÇTİ/KALDI) | Kanıt (dosya:satır ya da URL) |
## Başarısız kriterler için düzeltme
(her biri için dosya, fonksiyon, satır düzeyinde somut talimat; yoksa "Yok")
## Notlar
(kriter dışı gözlemler; kararı etkilemez)

Karar kuralı: kriterlerin hepsi GEÇTİ ise GECTI, biri bile KALDI ise DUZELT. Önemsiz biçim kusurlarını Notlar'a yaz.
"Karar:" satırı tam olarak `Karar: GECTI` ya da `Karar: DUZELT` olmalı (ASCII, başka kelime yok).
""",
    "en": """You are an independent review agent in an atelier. You did not do this work; it was done by: {isci}.
Check the work ONLY against the acceptance criteria in the task file. Do not fix the output; the only file you write is {not_}.

In this folder:
- {gorev_md}: the task and its acceptance criteria
- {cikti}/: the worker's output for this round (code, report, {derleme_log} and {diff} if any, images)
  and the tool record: {araclar_log} (tools the Claude worker called) or {izin_log} (Antigravity's commands and permission decisions).
  If the worker says "I ran it", compare with this record.
{onceki}
How to check:
- Check every acceptance criterion from scratch, one by one; do not skip because it passed in an earlier round.
- Verify claims with evidence: read the code, look at the build/diff output; if a source is cited, open it and see the claim on the page.
- If images are given, judge by looking at them.
- Do not write outside the working folder; do not change files under {cikti}/.

{not_} format (English):

# {gid} round {tur} review ({inceleyici})
Decision: PASS or FIX
| # | Criterion | Result (PASS/FAIL) | Evidence (file:line or URL) |
## Fixes for failed criteria
(concrete instructions at file, function, line level for each; otherwise "None")
## Notes
(observations outside the criteria; they do not affect the decision)

Decision rule: PASS if every criterion passed, FIX if even one failed. Put minor style issues under Notes.
The "Decision:" line must be exactly `Decision: PASS` or `Decision: FIX` (ASCII, no other words).
""",
}
ONCEKI_INCELEME = {
    "tr": "- {dosya}: önceki turun incelemesi; orada kalan maddelerin düzelip düzelmediğine özellikle bak\n",
    "en": "- {dosya}: the previous round's review; check especially whether the items that failed there are fixed\n",
}
KARAR_KALIBI = re.compile(r"^\s*\**(?:Karar|Decision):?\**\s*:?\s*\**\s*(GE[CÇ]T[Iİ]|D[UÜ]ZELT|PASS|FIX)", re.M | re.I)


def k_incele(args):
    """İncelemeyi matristeki bir inceleyiciye yaptırır, kararı otomatik işler."""
    gid = args.gorev
    d = durum_oku()
    g = gorev_kaydi(d, gid)
    if g["asama"] != "incelemede":
        sys.exit(t("incelemede_degil", gid=gid, asama=t.deger(g["asama"])))
    ay = ayarlar()
    metin = gorev_dosyasi(gid).read_text(encoding="utf-8")
    bilgi = on_bilgi(metin)
    tur = g["tur"]
    isci = g["turlar"][-1]["isci"]
    izinli = ay["inceleme_matrisi"].get(isci, [])
    inceleyici = args.inceleyici or bilgi.get("inceleyici") or (izinli[0] if izinli else None)
    if inceleyici == isci or inceleyici not in izinli:
        sys.exit(t("inceleyemez", isci=isci, inceleyici=inceleyici, izinli=izinli or t("hicbiri")))
    abonelik_kontrol(inceleyici, ay)

    tur_dir = CIKTILAR / gid / tur_adi(tur)
    ince_dir = CIKTILAR / gid / f"{tur_adi(tur)}-{Y['inceleme']}-{inceleyici}"
    if ince_dir.exists():
        shutil.rmtree(ince_dir)  # aynı inceleyiciyle yeniden inceleme
    shutil.copytree(tur_dir, ince_dir / Y["cikti"],
                    ignore=shutil.ignore_patterns(Y["istem"], Y["isci_log"], Y["son_mesaj"], ".agents",
                                                  *ay.get("inceleme_haric") or []))
    shutil.copy2(gorev_dosyasi(gid), ince_dir / Y["gorev_md"])
    onceki = ""
    if tur > 1 and gb_yolu(gid, tur - 1).exists():
        shutil.copy2(gb_yolu(gid, tur - 1), ince_dir / Y["onceki_inceleme"])
        onceki = ONCEKI_INCELEME[ADIL].format(dosya=Y["onceki_inceleme"])
    istem = INCELEME_ISTEMI[ADIL].format(
        isci=isci, inceleyici=inceleyici, gid=gid, tur=tur, onceki=onceki, not_=Y["inceleme_notu"],
        gorev_md=Y["gorev_md"], cikti=Y["cikti"], derleme_log=Y["derleme_log"], diff=Y["diff"],
        araclar_log=Y["araclar_log"], izin_log=Y["izin_log"])
    (ince_dir / Y["istem"]).write_text(istem, encoding="utf-8")

    # `goruntuler: *.png; render/*.png` → çıktı altındaki eşleşen görüntüler inceleyiciye verilir.
    goruntuler = [Path(y) for k in bilgi.get("goruntuler", "").split(";") if k.strip()
                  for y in glob.glob(str(ince_dir / Y["cikti"] / "**" / k.strip()), recursive=True)]
    ay_ince = dict(ay, claude_model=ay.get("inceleme_model", ay.get("claude_model")))
    i_model = bilgi.get("inceleme_model") or (ay.get("codex_model") if inceleyici == "codex" else None)
    i_efor = bilgi.get("inceleme_efor") or (ay.get("codex_inceleme_efor") if inceleyici == "codex" else None)
    komut, stdin_ile = isci_komutu(inceleyici, ay_ince, ince_dir, ince_dir / Y["inceleyici_son"], goruntuler,
                                   model=i_model, efor=i_efor)
    gunluge_yaz(inceleyici, ta("inceleme_basladi", gid=gid, tur=tur, isci=isci))
    baslangic = time.time()
    kod, cikti, hata, erken, _ = isci_calistir(komut, ince_dir, istem if stdin_ile else None,
                                               tur_suresi(args, bilgi, ay), ay.get("bitis_sessizlik_sn", 90),
                                               bitis=Y["inceleme_notu"])
    sure = round(time.time() - baslangic)
    (ince_dir / Y["inceleyici_log"]).write_text(f"--- stdout ---\n{cikti}\n--- stderr ---\n{hata}", encoding="utf-8")

    not_dosyasi = ince_dir / Y["inceleme_notu"]
    m = KARAR_KALIBI.search(not_dosyasi.read_text(encoding="utf-8")) if not_dosyasi.exists() else None
    if not m:
        kota = kota_mesaji(cikti + "\n" + hata)
        gunluge_yaz(inceleyici, ta("inceleme_sonucsuz", gid=gid, tur=tur, kod=kod, kota="; " + kota if kota else "",
                                   log=f"{ince_dir.name}/{Y['inceleyici_log']}"))
        sys.exit(t("karar_okunamadi", kod=kod, kota=": " + kota + t("sonra_incele") if kota else "", yol=ince_dir))
    karar = "GECTI" if m.group(1).upper()[:2] in ("GE", "PA") else "DUZELT"
    shutil.copy2(not_dosyasi, gb_yolu(gid, tur))
    karar_uygula(gid, karar, inceleyici, {"inceleyici": inceleyici, "inceleme_sure_sn": sure})
    print(t("inceleme_yolu", yol=gb_yolu(gid, tur)))


def k_iptal(args):
    """Altyapı hatasıyla boş geçen son turu sayımdan düşer; klasörü kayıt için saklar."""
    gid = args.gorev
    d = durum_oku()
    g = gorev_kaydi(d, gid)
    if not g["turlar"]:
        sys.exit(t("iptal_yok", gid=gid))
    kayit = g["turlar"].pop()
    iptaller = g.setdefault("iptal_turlar", [])
    eski = CIKTILAR / gid / tur_adi(kayit["tur"])
    yeni = CIKTILAR / gid / f"{tur_adi(kayit['tur'])}-{Y['iptal']}-{len(iptaller) + 1}"
    if eski.exists():
        eski.rename(yeni)
    iptaller.append({**kayit, "iptal_nedeni": args.neden, "klasor": yeni.name})
    g["tur"] = kayit["tur"] - 1
    g["asama"] = "bekliyor"
    durum_yaz(d, gid)
    gunluge_yaz("Claude", ta("gunluk_iptal", gid=gid, tur=kayit["tur"], neden=args.neden))
    print(t("iptal_sonuc", gid=gid, tur=kayit["tur"], klasor=yeni.name, asama=t.deger("bekliyor")))


def k_yonlendirme(args):
    """İş türü → işçi tablosunu gösterir ya da değiştirir (ayar dosyasına yazar; kullanıcının ayarı)."""
    ay = ayarlar()
    tablo = dict(ay["yonlendirme"])
    if args.tur:
        if not args.isci:
            sys.exit(f"{args.tur} → {tablo.get(args.tur, t('tanimsiz'))}")
        dosya = ayar_dosyasi()
        tablo[args.tur] = args.isci
        dosya["yonlendirme"] = tablo
        ayar_dosyasina(dosya)
        gunluge_yaz(ta("kullanici"), ta("gunluk_yonlendirme", tur=args.tur, isci=args.isci))
    for tur, isci in sorted(tablo.items()):
        print(f"  {tur:12s} → {isci}")
    print(t("yonlendirme_alt", isci=ay.get("varsayilan_isci", "codex")))


def k_durum(args):
    d = durum_oku()
    gorevler = d["gorevler"]
    if args.gorev:
        gorevler = {args.gorev: gorev_kaydi(d, args.gorev)}
    if args.json:
        veri = dil.durum_cevir(gorevler) if t.dil == "en" else gorevler
        print(json.dumps(veri, ensure_ascii=False, indent=2))
        return
    if not gorevler:
        print(t("durum_bos"))
        return
    s = t("durum_sutunlar").split()
    print(t("durum_baslik", gid=s[0], asama=s[1], tur=s[2], isci=s[3], baslik=s[4]))
    for gid, g in gorevler.items():
        son = g["turlar"][-1] if g.get("turlar") else {}
        asama = t.deger(g["asama"]) + (f" ({t.deger(son['karar'])})" if son.get("karar") == "DUZELT" else "")
        print(t("durum_baslik", gid=gid, asama=asama, tur=f"{g['tur']}/{g['tur_siniri']}", isci=g["isci"],
                baslik=g["baslik"]))
        if son.get("neden") and g["asama"] == "takıldı":
            print(f"{'':12s}! {son['neden']}")


SABLONLAR = Path(__file__).resolve().parent / "sablonlar"
KILAVUZLAR = {"tr": "KILAVUZ.md", "en": "GUIDE.md"}


def sablon(ad):
    return (SABLONLAR / ADIL / ad).read_text(encoding="utf-8")


def kilavuz_metni():
    return (SABLONLAR.parent / KILAVUZLAR[ADIL]).read_text(encoding="utf-8")


def yoksa_yaz(yol, icerik, rapor, yeniler):
    if yol.exists():
        rapor.append(t("dokunulmadi", yol=yol.relative_to(KOK)))
        return
    yol.parent.mkdir(parents=True, exist_ok=True)
    yol.write_text(icerik, encoding="utf-8")
    rapor.append(f"  + {yol.relative_to(KOK)}")
    yeniler.append(yol)


def git(*args):
    return subprocess.run(["git", "-C", str(KOK), *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


def gitignore_metni():
    return f"{ta('gitignore_baslik')}\n__pycache__/\n*.atolye.tmp\n*.lock\n"


def atolye_dosyalari():
    """Kurulumun yazdığı, içeriği hâlâ atölyenin kendi yazdığı haliyle duran dosyalar.
    Aynı yolda kullanıcının kendi dosyası varsa (ör. kendi AGENTS.md'si) listeye girmez."""
    beklenen = {
        KOK / "AGENTS.md": sablon("AGENTS.md"),
        KOK / Y["kilavuz"]: kilavuz_metni(),
        KOK / "CLAUDE.md": "@AGENTS.md\n",
        KOK / "GEMINI.md": "@AGENTS.md\n",
        KOK / ".vscode" / "tasks.json": sablon("tasks.json"),
    }
    sonuc = [k / ".gitkeep" for k in (GOREVLER, CIKTILAR, GERIBILDIRIM)
             if (k / ".gitkeep").exists() and (k / ".gitkeep").stat().st_size == 0]
    sonuc += [y for y, icerik in beklenen.items() if y.exists() and y.read_text(encoding="utf-8") == icerik]
    gi = KOK / ".gitignore"
    if gi.exists() and gi.read_text(encoding="utf-8").startswith(("# Derleme çıktıları\n", "# Build outputs\n")):
        sonuc.append(gi)
    try:
        if "inceleme_matrisi" in ayar_dosyasi():
            sonuc.append(AYARLAR)
    except (OSError, json.JSONDecodeError):
        pass
    return sonuc


def kurulumu_kaydet(yeniler):
    """Atölye dosyalarından git'te olmayanları commit eder; kullanıcının diğer değişikliklerine dokunmaz."""
    if not shutil.which("git"):
        return t("git_yok")
    if git("rev-parse", "--is-inside-work-tree").stdout.strip() != "true":
        git("init")
    if not git("config", "user.email").stdout.strip():
        return t("git_kimlik")
    # Atölye dosyalarından git'te henüz olmayanlar (önceki kurulumda commit atlandıysa onlar da).
    adaylar = [str(y.relative_to(KOK)) for y in yeniler if y.exists()]
    izsiz = git("status", "--porcelain", "-uall", "--", *adaylar).stdout.splitlines() if adaylar else []
    yollar = [satir[3:].strip().strip('"') for satir in izsiz if satir.startswith("??")]
    if not yollar:
        return t("commit_yok")
    git("add", "--", *yollar)
    s = git("commit", "-m", ta("commit_mesaj"), "--", *yollar)  # yalnızca bu yollar commit edilir
    if s.returncode != 0:
        return t("commit_hata", hata=(s.stdout + s.stderr).strip()[-300:])
    return t("commit_tamam", kisa=git("rev-parse", "--short", "HEAD").stdout.strip(), n=len(yollar))


def k_kur(args):
    """Bir klasörü atölyeye çevirir; var olan dosyalara dokunmaz."""
    rapor, yeniler = [], []
    for klasor in (GOREVLER, CIKTILAR, GERIBILDIRIM):
        klasor.mkdir(parents=True, exist_ok=True)
        if not (klasor / ".gitkeep").exists():
            (klasor / ".gitkeep").touch()
            yeniler.append(klasor / ".gitkeep")
    # Yalnızca atölyeye özgü ayarlar dosyaya yazılır; geri kalanı aracın varsayılanlarından gelir
    # (araç güncellenince izin kuralları gibi varsayılanlar da güncellenir).
    if not AYARLAR.exists():
        ay = {
            "dil": t.dil,
            "derleme_komutu": args.derleme_komutu,
            "fteqcc": args.fteqcc,
            "claude_model": VARSAYILAN_AYARLAR["claude_model"],
            "inceleme_model": VARSAYILAN_AYARLAR["inceleme_model"],
            "inceleme_matrisi": VARSAYILAN_AYARLAR["inceleme_matrisi"],
            "yonlendirme": dil.VARSAYILAN_YONLENDIRME[ADIL],
        }
        ay = {k: v for k, v in ay.items() if v is not None}
        ayar_dosyasina(ay)
        rapor.append(f"  + {AYARLAR.name}")
        yeniler.append(AYARLAR)
    else:
        rapor.append(t("dokunulmadi", yol=AYARLAR.name))
    yoksa_yaz(KOK / ".gitignore", gitignore_metni(), rapor, yeniler)
    # VS Code'da elle çağrılan Codex / Antigravity / Claude atölye kurallarını buradan okur.
    yoksa_yaz(KOK / "AGENTS.md", sablon("AGENTS.md"), rapor, yeniler)
    yoksa_yaz(KOK / Y["kilavuz"], kilavuz_metni(), rapor, yeniler)
    yoksa_yaz(KOK / "CLAUDE.md", "@AGENTS.md\n", rapor, yeniler)
    yoksa_yaz(KOK / "GEMINI.md", "@AGENTS.md\n", rapor, yeniler)
    yoksa_yaz(KOK / ".vscode" / "tasks.json", sablon("tasks.json"), rapor, yeniler)

    ay = ayarlar()
    print(t("atolye_hazir", kok=KOK))
    print("\n".join(rapor))
    print(f"  git: {t('commit_istenmedi') if args.commit_yok else kurulumu_kaydet(atolye_dosyalari())}")
    for arac in ("codex", "agy", "claude"):
        print(f"  {arac}: {ay[arac] or t('bulunamadi_arac', ayar=Y['ayar'])}")
    derleme = ay.get("derleme_komutu") or (f"fteqcc: {ay['fteqcc']}" if ay.get("fteqcc") else t("derleme_bilgi_yok"))
    print(t("derleme_bilgi", komut=derleme))


def k_sina(args):
    """Abonelikleri ve agy izin kapısını gerçek ama küçük bir denemeyle sınar; atölyeye dokunmaz."""
    ay = ayarlar()
    tamam = True
    print(t("sina_baslik", surum=SURUM))
    for arac in ("codex", "claude"):
        if not ay.get(arac):
            print(t("kurulu_degil", arac=arac))
            continue
        try:
            abonelik_kontrol(arac, ay)
            print(t("abonelik_girisi", arac=arac))
        except SystemExit as e:
            tamam = False
            print(f"  ✗ {arac}: {e}")
    if not ay.get("agy"):
        print(t("kurulu_degil", arac="agy"))
    else:
        asil_kok, asil_dil = KOK, ADIL
        with tempfile.TemporaryDirectory(prefix="atolye_sina_", ignore_cleanup_errors=True) as gecici:
            kok_ayarla(gecici, asil_dil)
            calisma = Path(gecici) / "is"
            calisma.mkdir()
            pol_dir, hooks = izin_kur("sina", 1, calisma, ay, ta("sina_gorev_ozeti"), {})
            komut, _ = isci_komutu("agy", ay, calisma, None)
            komut[komut.index(None)] = ta("sina_agy_gorev", sonuc=Y["sonuc"], ozet=Y["ozet"])
            baslangic = time.time()
            try:
                kod, cikti, hata, _, ihlal = isci_calistir(komut, calisma, None, 300, 15, agy_denetim)
            finally:
                ozet = izin_kaldir(pol_dir, calisma, hooks)
            sonuc_yolu = calisma / Y["sonuc"]
            sonuc = sonuc_yolu.read_text(encoding="utf-8") if sonuc_yolu.exists() else ""
            giris = agy_giris(baslangic)
            sonuc_adi = Y["sonuc"]
            kok_ayarla(asil_kok, asil_dil)
        denetimler = [
            (t("sina_d1"), giris == "consumer" and not ihlal),
            (t("sina_d2"), ozet["komut_izin"] >= 1),
            (t("sina_d3", sonuc=sonuc_adi), "atolye-sina" in sonuc),
            (t("sina_d4"), ozet["silinen_gecici_kural"] >= 1),
            (t("sina_d5"), not ozet.get("hook_kurcalandi")),
        ]
        for ad, iyi in denetimler:
            print(f"  {'✓' if iyi else '✗'} agy: {ad}")
            tamam &= iyi
        if not all(iyi for _, iyi in denetimler):
            print(t("agy_cikis", kod=kod, hata=hata.strip()[-300:]))
    print(t("sina_gecti") if tamam else t("sina_basarisiz", kilavuz=Y["kilavuz"]))
    if not tamam:
        sys.exit(1)


# ---------- komut satırı ----------

def arayuz_dili():
    """--lang/--dil > ATELIER_LANG > bulunan atölyenin ayarındaki dil > sistem dili."""
    acik = dil.argv_dili()
    if acik:
        return dil.ilk_dil(acik)
    if os.environ.get("ATELIER_LANG"):
        return dil.ilk_dil(os.environ["ATELIER_LANG"])
    argv = sys.argv[1:]
    kok_arg = next((argv[i + 1] for i, a in enumerate(argv[:-1]) if a in ("--kok", "--root")), None)
    kok = kok_ara(kok_arg)
    if kok:
        for y in dil.YERLESIM.values():
            try:
                ham = json.loads((Path(kok) / y["ayar"]).read_text(encoding="utf-8"))
                return dil.ilk_dil(ham.get("dil") or ham.get("lang"))
            except (OSError, json.JSONDecodeError):
                continue
    return dil.sistem_dili()


def o(tr, en):
    """İki adlı seçenek: arayüz dilindeki ad önce (yardımda o görünür)."""
    return (tr, en) if t.dil == "tr" else (en, tr)


def ayristirici():
    p = argparse.ArgumentParser(prog="atelier", description=t("h_aciklama"))
    p.add_argument(*o("--surum", "--version"), action="version", version=f"atelier {SURUM}")
    p.add_argument(*o("--kok", "--root"), dest="kok", help=t("h_kok"))
    p.add_argument(*o("--lang", "--dil"), dest="lang", choices=dil.DILLER, help=t("h_lang"))
    alt = p.add_subparsers(dest="komut", required=True, metavar="{init,new,run,review,decide,cancel,route,status,check}"
                           if t.dil == "en" else "{kur,yeni,calistir,incele,karar,iptal,yonlendirme,durum,sina}")

    def komut(tr, en, yardim, f):
        ad, takma = (tr, en) if t.dil == "tr" else (en, tr)
        a = alt.add_parser(ad, aliases=[takma], help=t(yardim))
        a.set_defaults(f=f)
        return a

    kr = komut("kur", "init", "h_kur", k_kur)
    kr.add_argument(*o("--atolye-dili", "--atelier-lang"), dest="atolye_dili", choices=dil.DILLER, help=t("h_kur_dil"))
    kr.add_argument(*o("--derleme-komutu", "--build-cmd"), dest="derleme_komutu", help=t("h_derleme_komutu"))
    kr.add_argument("--fteqcc", help=t("h_fteqcc"))
    kr.add_argument(*o("--commit-yok", "--no-commit"), dest="commit_yok", action="store_true", help=t("h_commit_yok"))

    y = komut("yeni", "new", "h_yeni", k_yeni)
    y.add_argument("baslik")
    y.add_argument(*o("--isci", "--worker"), dest="isci", choices=["codex", "agy", "claude"], help=t("h_isci"))
    y.add_argument(*o("--tur", "--type"), dest="tur", help=t("h_tur"))
    y.add_argument(*o("--baz", "--base"), dest="baz", help=t("h_baz"))
    y.add_argument(*o("--tur-siniri", "--rounds"), dest="tur_siniri", type=int, default=3, help=t("h_tur_siniri"))

    c = komut("calistir", "run", "h_calistir", k_calistir)
    c.add_argument("gorev")
    c.add_argument(*o("--sure", "--minutes"), dest="sure", type=float, help=t("h_sure"))
    zaman = c.add_mutually_exclusive_group()
    zaman.add_argument(*o("--saat", "--at"), dest="saat", help=t("h_saat"))
    zaman.add_argument(*o("--sonra", "--after"), dest="sonra", type=float, help=t("h_sonra"))
    c.add_argument(*o("--kota-bekle", "--wait-quota"), dest="kota_bekle", type=int, nargs="?", const=1, default=0,
                   help=t("h_kota_bekle"))

    k = komut("karar", "decide", "h_karar", k_karar)
    k.add_argument("gorev")
    k.add_argument("karar", type=str.upper, choices=list(KARARLAR))
    k.add_argument(*o("--kim", "--by"), dest="kim", help=t("h_kim"))

    n = komut("incele", "review", "h_incele", k_incele)
    n.add_argument("gorev")
    n.add_argument(*o("--sure", "--minutes"), dest="sure", type=float, help=t("h_sure"))
    n.add_argument(*o("--inceleyici", "--reviewer"), dest="inceleyici", choices=["codex", "claude", "agy"],
                   help=t("h_inceleyici"))

    i = komut("iptal", "cancel", "h_iptal", k_iptal)
    i.add_argument("gorev")
    i.add_argument("neden")

    yo = komut("yonlendirme", "route", "h_yonlendirme", k_yonlendirme)
    yo.add_argument("tur", nargs="?")
    yo.add_argument("isci", nargs="?", choices=["codex", "agy", "claude"])

    s = komut("durum", "status", "h_durum", k_durum)
    s.add_argument("gorev", nargs="?")
    s.add_argument("--json", action="store_true", help=t("h_json"))

    komut("sina", "check", "h_sina", k_sina)
    if t.dil == "en":  # yardımda iç adlar (dest) görünmesin
        for a in p._actions + [x for alt_p in alt.choices.values() for x in alt_p._actions]:
            if a.dest in METAVAR_EN and not a.choices:
                a.metavar = METAVAR_EN[a.dest]
    return p


METAVAR_EN = {"sure": "MIN", "saat": "HH:MM", "sonra": "MIN", "kota_bekle": "N", "gorev": "task", "baslik": "title",
              "tur": "type", "baz": "PATH", "tur_siniri": "N", "kim": "NAME", "neden": "reason", "kok": "PATH",
              "derleme_komutu": "CMD", "fteqcc": "PATH"}


def main():
    global t
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    t = dil.Ceviri(arayuz_dili())
    args = ayristirici().parse_args()
    if args.f is k_kur:
        kok = Path(args.kok or Path.cwd())
        kok.mkdir(parents=True, exist_ok=True)
        kok_ayarla(kok, args.atolye_dili or t.dil)
    elif args.f is k_sina:
        kok_ayarla(kok_ara(args.kok) or Path.cwd())  # atölyedeyse onun ayarlarıyla
    else:
        kok_ayarla(kok_bul(args.kok))
    args.f(args)


if __name__ == "__main__":
    main()
