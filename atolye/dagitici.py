#!/usr/bin/env python3
"""Çoklu yapay zekâ atölyesi dağıtıcısı.

Görevi işçiye (Codex veya Antigravity) iletir, çıktıyı tur klasörüne koyar,
derler, değişiklikleri diff olarak kaydeder ve durum.json'u günceller.
İnceleme kararını Claude (yönetici) `karar` komutuyla işler.

Script herhangi bir yerde durabilir; atölye kökü sırayla --kok, ATOLYE_KOK ya da
çalışma dizininden yukarı doğru ayarlar.json bulunan ilk klasördür. Görev dosyalarındaki
göreli yollar (baz, baglam, derleyici) atölye köküne göre çözülür.

Komutlar:
  python dagitici.py kur [--fteqcc yol]        (bu klasörü atölyeye çevirir)
  python dagitici.py yeni "Başlık" --isci codex [--baz "C:/Quake Zero/src_qc"]
  python dagitici.py calistir gorev-001
  python dagitici.py incele gorev-001 [--inceleyici codex|claude]   (inceleme + otomatik karar)
  python dagitici.py karar gorev-001 GECTI|DUZELT                  (kararı elle işle)
  python dagitici.py iptal gorev-001 "neden"   (altyapı hatasıyla boş geçen turu sayımdan düşer)
  python dagitici.py durum [gorev-001]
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

SURUM = "1.1.0"

ASAMALAR = ("bekliyor", "işçide", "incelemede", "kapandı", "takıldı")

# Atölye kökü çalışma anında seçilir (kok_ayarla); script herhangi bir yerde durabilir.
KOK = GOREVLER = CIKTILAR = GERIBILDIRIM = DURUM = GUNLUK = AYARLAR = None

VARSAYILAN_AYARLAR = {
    "codex": None,      # boşsa PATH'te aranır
    "agy": None,        # boşsa PATH'te aranır
    "claude": None,     # boşsa PATH'te aranır
    "claude_model": "sonnet",
    # Codex modeli ve düşünme seviyesi (minimal|low|medium|high|xhigh). Boşsa Codex'in kendi ayarı
    # (~/.codex/config.toml) kullanılır. Görev dosyasında `model:` ve `efor:` bunları o görev için ezer.
    "codex_model": None,
    "codex_efor": None,
    "codex_inceleme_efor": "low",  # Codex inceleyiciyken; inceleme kotayı düşük seviyede daha az harcar
    # İş türü → işçi. Kullanıcı seçer (`atolye yonlendirme tür işçi`); `atolye yeni --tur X` buna göre atar,
    # `--isci` tek seferlik ezer. agy atölyede komutla dosya üretemediği için yalnız dosya yazmayla biten işler.
    "yonlendirme": {"kod": "codex", "blender": "codex", "derleme": "codex", "test": "codex",
                    "arastirma": "agy", "belge": "agy", "cok_adimli": "claude"},
    "varsayilan_isci": "codex",
    "fteqcc": None,     # görev dosyasındaki `derleyici:` bunu ezer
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


def kok_ayarla(kok):
    global KOK, GOREVLER, CIKTILAR, GERIBILDIRIM, DURUM, GUNLUK, AYARLAR
    KOK = Path(kok).resolve()
    GOREVLER = KOK / "gorevler"
    CIKTILAR = KOK / "ciktilar"
    GERIBILDIRIM = KOK / "geribildirim"
    DURUM = KOK / "durum.json"
    GUNLUK = KOK / "gunluk.md"
    AYARLAR = KOK / "ayarlar.json"


def kok_bul(acik):
    """Sıra: --kok, ATOLYE_KOK, çalışma dizininden yukarı doğru ayarlar.json bulunan ilk klasör."""
    if acik:
        return Path(acik)
    if os.environ.get("ATOLYE_KOK"):
        return Path(os.environ["ATOLYE_KOK"])
    for klasor in (Path.cwd(), *Path.cwd().parents):
        if (klasor / "ayarlar.json").exists():
            return klasor
    sys.exit("Atölye bulunamadı: bir atölye klasöründe çalıştır, --kok ver ya da önce `kur` komutunu kullan.")


def kok_yolu(yol):
    """Görev dosyasındaki göreli yollar atölye köküne göre çözülür."""
    yol = Path(yol)
    return yol if yol.is_absolute() else KOK / yol


# ---------- yardımcılar ----------

def simdi():
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def ayarlar():
    ay = dict(VARSAYILAN_AYARLAR)
    if AYARLAR.exists():
        ay.update(json.loads(AYARLAR.read_text(encoding="utf-8")))
    # Kullanıcının tablosu varsayılanın üstüne biner: yalnız değiştirdiği türleri yazması yeter.
    ay["yonlendirme"] = {**VARSAYILAN_AYARLAR["yonlendirme"], **(ay.get("yonlendirme") or {})}
    for arac in ("codex", "agy", "claude"):
        ay[arac] = ay.get(arac) or shutil.which(arac)
    return ay


def arac_yolu(ay, arac):
    if not ay.get(arac):
        sys.exit(f"'{arac}' bulunamadı: PATH'e ekle ya da ayarlar.json'a yolunu yaz.")
    return ay[arac]


def durum_oku():
    if DURUM.exists():
        return json.loads(DURUM.read_text(encoding="utf-8"))
    return {"gorevler": {}}


@contextlib.contextmanager
def durum_kilidi(bekleme_sn=60, bayat_sn=300):
    """durum.json'a yazan herkes bu kilidi alır (durum.lock, atomik oluşturma). Komutlar uzun sürer ve aynı
    anda birden fazla atolye süreci çalışabilir; kilit yalnızca oku-değiştir-yaz anında tutulur."""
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
                sys.exit(f"durum.json kilidi {bekleme_sn} sn içinde alınamadı: {kilit} (başka atolye süreci?)")
            time.sleep(0.1)
    try:
        yield
    finally:
        kilit.unlink(missing_ok=True)


def durum_dosyaya(d):
    gecici = DURUM.with_suffix(".json.tmp")
    gecici.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(gecici, DURUM)


def durum_yaz(d, gid):
    """Yalnızca `gid` görevinin kaydını yazar: durum.json kilit altında yeniden okunur, o arada başka
    süreçlerin değiştirdiği kayıtlar korunur. (1.0.0 bütün sözlüğü yazıyordu; paralel iki komut
    birbirinin kaydını siliyordu.)"""
    with durum_kilidi():
        guncel = durum_oku()
        guncel.setdefault("gorevler", {})[gid] = d["gorevler"][gid]
        durum_dosyaya(guncel)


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
        print(f"  {neden}: {hedef:%Y-%m-%d %H:%M} bekleniyor ({int(kalan // 60)} dk kaldı)", flush=True)
        time.sleep(min(60, kalan))


def baslangic_saati(args):
    """`--saat HH:MM` (geçmişse yarın) ya da `--sonra DK`."""
    if getattr(args, "saat", None):
        m = re.fullmatch(r"(\d{1,2})[:.](\d{2})", args.saat.strip())
        if not m:
            sys.exit(f"--saat biçimi HH:MM olmalı: {args.saat}")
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
            sys.exit(f"sure_dk sayı olmalı: {bilgi['sure_dk']}")
    return ay.get("zaman_asimi_sn", 1800)


def kota_mesaji(metin):
    """Codex/ChatGPT kullanım sınırı mesajı varsa yenilenme bilgisiyle döner."""
    m = re.search(r"hit your usage limit.*?try again at ([^.\n]+)", metin, re.I | re.S)
    if m:
        return f"kota doldu (yenilenme: {m.group(1).strip()})"
    if re.search(r"usage limit|rate limit exceeded|quota exceeded", metin, re.I):
        return "kota doldu"
    return None


def gunluge_yaz(kim, ne):
    if not GUNLUK.exists():
        GUNLUK.write_text("# Günlük\n\n| Zaman | Kim | Ne |\n| --- | --- | --- |\n", encoding="utf-8")
    with GUNLUK.open("a", encoding="utf-8") as f:
        f.write(f"| {simdi()} | {kim} | {ne} |\n")


def on_bilgi(metin):
    """Görev dosyasının başındaki --- arasındaki `anahtar: değer` satırlarını okur."""
    satirlar = metin.splitlines()
    if not satirlar or satirlar[0].strip() != "---":
        return {}
    bilgi = {}
    for satir in satirlar[1:]:
        if satir.strip() == "---":
            break
        if ":" in satir and not satir.lstrip().startswith("#"):
            k, v = satir.split(":", 1)
            bilgi[k.strip()] = v.strip()
    return bilgi


def gorev_dosyasi(gid):
    yol = GOREVLER / f"{gid}.md"
    if not yol.exists():
        sys.exit(f"Görev dosyası yok: {yol}")
    return yol


def calistir_komut(komut, cwd, girdi=None, zaman_asimi=None):
    return subprocess.run(
        komut, cwd=cwd, input=girdi, capture_output=True,
        text=True, encoding="utf-8", errors="replace", timeout=zaman_asimi,
    )


def son_degisiklik(klasor):
    return max((p.stat().st_mtime for p in klasor.rglob("*") if p.is_file()), default=0)


def isci_calistir(komut, cwd, girdi, zaman_asimi, sessizlik, denetim=None, bitis="OZET.md"):
    """İşçiyi çalıştırır. OZET.md yazıldıktan sonra klasör `sessizlik` saniye değişmezse
    iş bitmiş sayılır ve süreç ağacı kapatılır (agy bazen iş bitince de açık kalıyor).
    `denetim(baslangic)` hata metni dönerse (ör. abonelik dışı giriş) süreç hemen kapatılır.
    Dönüş: (kod, stdout, stderr, erken_kapatildi, denetim_hatasi)"""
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
        return -2, cikti, f"[dağıtıcı] {ihlal}; süreç kapatıldı\n{hata}", False, ihlal
    if asim:
        return -1, cikti, f"ZAMAN AŞIMI ({zaman_asimi} sn)\n{hata}", False, None
    if erken:
        return 0, cikti, f"[dağıtıcı] {bitis} sonrası {sessizlik} sn sessizlik; süreç kapatıldı\n{hata}", True, None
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

# Dağıtıcının tur klasörüne yazdığı kayıtlar; işçi çıktısı sayılmaz, sonraki tura taşınmaz.
DAGITICI_DOSYALARI = ("istem.txt", "isci.log", "isci_son_mesaj.txt", "degisiklik.diff", "derleme.log", ".agents",
                      "izin.log", "araclar.log")


# ---------- izin denetimi (agy) ----------

def kisa_yol(yol):
    """Hook komutu `cmd /c` ile çalışır ve tırnağı bozar; boşluklu yollar için 8.3 kısa ad."""
    yol = str(Path(yol).resolve())
    if (" " not in yol and yol.isascii()) or os.name != "nt":
        return yol
    import ctypes
    tampon = ctypes.create_unicode_buffer(32768)
    if not ctypes.windll.kernel32.GetShortPathNameW(yol, tampon, len(tampon)) or " " in tampon.value:
        sys.exit(f"Boşluksuz kısa yol alınamadı (hook çalışamaz): {yol}")
    return tampon.value


def gorev_ozeti(metin):
    govde = metin.split("---", 2)[-1] if metin.startswith("---") else metin
    return re.sub(r"\n{3,}", "\n\n", govde).strip()[:1500]


def izin_kur(gid, tur, calisma, ay, metin, bilgi):
    """Tur politikasını çalışma alanı DIŞINA yazar, hook'u çalışma alanına kurar."""
    pol_dir = KOK / "izinler" / gid / f"tur-{tur}"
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
    for kayit in (KOK / "izinler").glob("*/*/gecici_kurallar.json"):
        gecici_kurallari_sil(kayit.parent)


def izin_kaldir(pol_dir, calisma, hooks_icerik):
    """Turdan sonra: geçici kuralları siler, hook kurcalanmış mı bakar, özet döner."""
    ozet = {"silinen_gecici_kural": gecici_kurallari_sil(pol_dir)}
    hooks_json = calisma / ".agents" / "hooks.json"
    if not hooks_json.exists() or hooks_json.read_bytes() != hooks_icerik:
        ozet["hook_kurcalandi"] = True
    shutil.rmtree(calisma / ".agents", ignore_errors=True)
    log = pol_dir / "izin.log"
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
        sys.exit(f"claude auth status okunamadı; görev başlatılmadı: {s.stdout[:200]!r}")
    if not d.get("loggedIn") or d.get("authMethod") != "claude.ai" or d.get("apiProvider") != "firstParty":
        sys.exit(f"Claude, claude.ai aboneliğiyle giriş yapmamış; görev başlatılmadı: {d}")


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
        sys.exit(f"Codex ChatGPT aboneliğiyle giriş yapmamış; görev başlatılmadı. login status: {durum!r}")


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
        return f"Antigravity abonelik dışı giriş kullandı (authMethod={giris})"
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
    sys.exit(f"Bilinmeyen işçi: {isci}")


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
                ajan = " (alt ajan)" if olay.get("parent_tool_use_id") else ""
                satirlar.append(f"{parca.get('name')}{ajan}: {girdi[:400]}")
            elif isinstance(parca, dict) and parca.get("type") == "tool_result" and parca.get("is_error"):
                icerik = parca.get("content")
                icerik = icerik if isinstance(icerik, str) else json.dumps(icerik, ensure_ascii=False)
                satirlar.append(f"  ! HATA: {icerik[:300]}")
    return son, satirlar


def istem_hazirla(gorev_metni, tur, onceki_geribildirim, derleme, isci):
    parcalar = [
        "Sen bir atölyede çalışan işçisin. Yalnızca şu anki çalışma klasöründe dosya oluştur veya düzenle; "
        "klasör dışına yazma.",
        "İş bittiğinde bu klasöre OZET.md yaz: ne yaptın, hangi dosyalara dokundun, bilinen eksikler.",
    ]
    if isci == "agy":
        # Komutlar izin_denetci.py hook'undan geçer; ret gerekçesi işçiye döner.
        parcalar.append("Terminal komutları atölye denetçisinden geçer: zararsız ve görevle ilgili komutlara izin verilir, "
                        "diğerleri gerekçeyle reddedilir. Reddedilirsen gerekçeyi oku ve başka yoldan devam et; "
                        "aynı komutu tekrar deneme. Dosya okuma/yazma için terminal yerine dosya araçlarını kullan. "
                        ".agents klasörüne dokunma.")
    if derleme:
        parcalar.append("Derlemeyi dağıtıcı kendisi yapacak; derleyici çalıştırman gerekmiyor.")
    parcalar += [
        "",
        "=== GÖREV ===",
        gorev_metni,
    ]
    if tur > 1 and onceki_geribildirim:
        parcalar += [
            "",
            f"=== TUR {tur}: DÜZELTME ===",
            "Önceki turun kodu bu klasörde duruyor. Yalnızca aşağıda başarısız olan kriterleri düzelt; "
            "geçen kısımları bozma.",
            onceki_geribildirim,
        ]
    return "\n".join(parcalar)


# ---------- komutlar ----------

def k_yeni(args):
    ay = ayarlar()
    if args.tur and args.tur not in ay["yonlendirme"]:
        sys.exit(f"Bilinmeyen iş türü: {args.tur}. Türler: {', '.join(ay['yonlendirme'])} "
                 f"(eklemek için: atolye yonlendirme {args.tur} codex)")
    args.isci = args.isci or (ay["yonlendirme"][args.tur] if args.tur else ay.get("varsayilan_isci", "codex"))
    GOREVLER.mkdir(exist_ok=True)
    with durum_kilidi():
        d = durum_oku()
        # Kayıt sayısı değil en büyük numara: silinmiş/eksik kayıt yüzünden aynı numara iki kez verilmesin.
        numaralar = [int(m.group(1)) for k in list(d["gorevler"]) + [p.stem for p in GOREVLER.glob("gorev-*.md")]
                     if (m := re.fullmatch(r"gorev-(\d+)", k))]
        no = max(numaralar, default=0) + 1
        gid = f"gorev-{no:03d}"
        d["gorevler"][gid] = {
            "baslik": args.baslik, "isci": args.isci, "asama": "bekliyor",
            "tur": 0, "tur_siniri": args.tur_siniri, "turlar": [], "olusturuldu": simdi(),
        }
        durum_dosyaya(d)
    yol = GOREVLER / f"{gid}.md"
    baz = args.baz or ""
    yol.write_text(
        f"---\nisci: {args.isci}\n" + (f"is_turu: {args.tur}\n" if args.tur else "") +
        f"tur_siniri: {args.tur_siniri}\nbaz: {baz}\nderleme: {'evet' if baz else 'hayir'}\n"
        f"# sure_dk: 45      (isteğe bağlı tur süresi; varsayılan ayarlar.json zaman_asimi_sn)\n---\n\n"
        f"# {args.baslik}\n\n## Hedef\n\n\n## Kabul kriterleri\n\n1. \n\n## Kapsam\n\n- Dokunma: \n- Koru: \n",
        encoding="utf-8",
    )
    gunluge_yaz("Claude", f"{gid} oluşturuldu: {args.baslik} (işçi: {args.isci}{', tür: ' + args.tur if args.tur else ''})")
    print(yol)


def k_calistir(args):
    """--saat/--sonra ile ileri saatte başlar; --kota-bekle ile kota yüzünden düşen turu yenilenme saatinde yeniden dener."""
    hedef = baslangic_saati(args)
    if hedef:
        saat_bekle(hedef, f"{args.gorev} başlangıcı")
    for deneme in range(1 + (args.kota_bekle if getattr(args, "kota_bekle", 0) else 0)):
        sonuc = calistir_tur(args)
        if not (sonuc and sonuc.get("kota_yenilenme")) or deneme == args.kota_bekle:
            return
        yenilenme = dt.datetime.fromisoformat(sonuc["kota_yenilenme"]) + dt.timedelta(minutes=2)
        saat_bekle(yenilenme, f"kota ({deneme + 1}/{args.kota_bekle})")


def calistir_tur(args):
    gid = args.gorev
    d = durum_oku()
    g = d["gorevler"].get(gid) or sys.exit(f"durum.json'da yok: {gid}")
    if g["asama"] != "bekliyor":
        sys.exit(f"{gid} aşaması '{g['asama']}'; yalnızca 'bekliyor' çalıştırılır.")
    if g["tur"] >= g["tur_siniri"]:
        sys.exit(f"{gid} tur sınırına ({g['tur_siniri']}) ulaştı.")

    ay = ayarlar()
    metin = gorev_dosyasi(gid).read_text(encoding="utf-8")
    bilgi = on_bilgi(metin)
    isci = bilgi.get("isci", g["isci"])
    abonelik_kontrol(isci, ay)
    tur = g["tur"] + 1
    tur_dir = CIKTILAR / gid / f"tur-{tur}"
    if tur_dir.exists():
        sys.exit(f"Tur klasörü zaten var: {tur_dir}")

    # Çalışma kopyası: tur 1 bazdan, sonraki turlar önceki turdan.
    baz = kok_yolu(bilgi["baz"]) if bilgi.get("baz") else None
    kaynak_adi = baz.name if baz else None
    if baz:
        onceki = CIKTILAR / gid / f"tur-{tur - 1}" / kaynak_adi if tur > 1 else baz
        # .git kopyalanmaz: işçi asıl projenin geçmişini kurcalamasın, atölye deposuna iç içe depo girmesin.
        shutil.copytree(onceki, tur_dir / kaynak_adi, ignore=shutil.ignore_patterns(".git"))
    elif tur > 1:
        # baz'sız görevde önceki turun işçi dosyaları taşınır (dağıtıcının kayıtları hariç).
        shutil.copytree(CIKTILAR / gid / f"tur-{tur - 1}", tur_dir,
                        ignore=shutil.ignore_patterns(*DAGITICI_DOSYALARI))
    else:
        tur_dir.mkdir(parents=True)
    calisma = tur_dir / kaynak_adi if baz else tur_dir
    # Bekçi bitişi yeni OZET.md'den anlar; önceki turunki adı değiştirilerek saklanır.
    if (calisma / "OZET.md").exists():
        (calisma / "OZET.md").replace(calisma / "OZET_onceki_tur.md")

    # Başsız işçiler çalışma alanı dışını okuyamaz; bağlam dosyaları içeri kopyalanır.
    # `baglam: C:/a/*.md; C:/b/dosya.md` (noktalı virgülle ayrılmış glob kalıpları)
    if bilgi.get("baglam"):
        if baz:
            sys.exit("baglam yalnızca baz'sız görevlerde kullanılabilir (diff'i kirletir).")
        hedef = calisma / "baglam"
        if hedef.exists():
            shutil.rmtree(hedef)  # önceki turdan geldiyse kaynaktan tazelenir
        hedef.mkdir()
        for kalip in filter(None, (k.strip() for k in bilgi["baglam"].split(";"))):
            eslesen = [Path(y) for y in glob.glob(str(kok_yolu(kalip)))]
            if not eslesen:
                sys.exit(f"Bağlam kalıbı hiçbir dosyayla eşleşmedi: {kalip}")
            for y in eslesen:
                (shutil.copytree if y.is_dir() else shutil.copy2)(y, hedef / y.name)

    onceki_gb = None
    if tur > 1:
        gb = GERIBILDIRIM / f"{gid}-tur-{tur - 1}.md"
        onceki_gb = gb.read_text(encoding="utf-8") if gb.exists() else None
        duz = GERIBILDIRIM / f"{gid}-tur-{tur - 1}-duzeltme.md"
        if duz.exists():
            onceki_gb = duz.read_text(encoding="utf-8")  # Claude'un hedefli talimatı önceliklidir
    istem = istem_hazirla(metin, tur, onceki_gb, bilgi.get("derleme") == "evet", isci)
    (tur_dir / "istem.txt").write_text(istem, encoding="utf-8")

    g.update(asama="işçide", tur=tur)
    durum_yaz(d, gid)
    gunluge_yaz(isci, f"{gid} tur {tur} başladı")

    if isci == "agy":
        artik_kurallari_temizle()
        pol_dir, hooks_icerik = izin_kur(gid, tur, calisma, ay, metin, bilgi)

    son_mesaj = tur_dir / "isci_son_mesaj.txt"
    model = bilgi.get("model") or (ay.get("codex_model") if isci == "codex" else None)
    efor = bilgi.get("efor") or (ay.get("codex_efor") if isci == "codex" else None)
    komut, stdin_ile = isci_komutu(isci, ay, calisma, son_mesaj, model=model, efor=efor)
    if not stdin_ile:
        komut[komut.index(None)] = istem
    baslangic = dt.datetime.now()
    try:
        kod, cikti, hata, erken, ihlal = isci_calistir(
            komut, calisma, istem if stdin_ile else None,
            tur_suresi(args, bilgi, ay), ay.get("bitis_sessizlik_sn", 90),
            agy_denetim if isci == "agy" else None,
        )
    finally:
        izin_ozeti = izin_kaldir(pol_dir, calisma, hooks_icerik) if isci == "agy" else None
    sure = round((dt.datetime.now() - baslangic).total_seconds())
    # agy için olumlu kanıt da istenir: log'da authMethod=consumer görülmeli.
    if isci == "agy" and not ihlal and agy_giris(baslangic.timestamp()) != "consumer":
        ihlal = "Antigravity'nin Google aboneliğiyle çalıştığı log'dan doğrulanamadı"
    (tur_dir / "isci.log").write_text(f"$ {' '.join(map(str, komut[:-1]))} ...\n\n--- stdout ---\n{cikti}\n--- stderr ---\n{hata}", encoding="utf-8")
    if isci == "agy":
        son_mesaj.write_text(cikti, encoding="utf-8")
        if (pol_dir / "izin.log").exists():  # inceleyici için kanıt
            shutil.copy2(pol_dir / "izin.log", tur_dir / "izin.log")
    elif isci == "claude":
        son, araclar = araclar_cikar(cikti)
        son_mesaj.write_text(son, encoding="utf-8")
        (tur_dir / "araclar.log").write_text("\n".join(araclar) + "\n", encoding="utf-8")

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
            ihlal = "işçi .agents/hooks.json dosyasını değiştirdi ya da sildi"

    if baz:
        diff = calistir_komut(["git", "diff", "--no-index", "--stat", "-p", str(baz), str(calisma)], KOK)
        (tur_dir / "degisiklik.diff").write_text(diff.stdout, encoding="utf-8")
        kayit["degisti"] = bool(diff.stdout.strip())

    if bilgi.get("derleme") == "evet":
        # progs.src'nin ilk satırı çıktı yoludur; klasör yoksa FTEQCC yazamaz ama yine de 0 döner.
        cikti_yolu = (calisma / (calisma / "progs.src").read_text(encoding="utf-8").split()[0]).resolve()
        cikti_yolu.parent.mkdir(parents=True, exist_ok=True)
        cikti_yolu.unlink(missing_ok=True)
        derleyici = bilgi.get("derleyici") or ay.get("fteqcc")
        if not derleyici:
            sys.exit("derleme: evet ama derleyici yok (görevde `derleyici:` ya da ayarlar.json'da `fteqcc`).")
        dr = calistir_komut([str(kok_yolu(derleyici))], calisma)
        log = dr.stdout + dr.stderr
        (tur_dir / "derleme.log").write_text(log, encoding="utf-8")
        satirlar = [l for l in log.splitlines() if not re.match(r"^\s*(Done\.\s*)?\d+ (warning|error)s?", l, re.I)]
        kayit["uyari"] = sum(1 for l in satirlar if re.search(r"\bwarning\b", l, re.I))
        kayit["hata"] = sum(1 for l in satirlar if re.search(r"\berror\b", l, re.I))
        kayit["derlendi"] = dr.returncode == 0 and kayit["hata"] == 0 and cikti_yolu.exists()

    # agy, izin reddinde bile 0 döner; OZET.md yoksa tur boş geçmiştir.
    if ihlal:
        kayit["neden"] = ihlal
    elif kod != 0:
        kayit["neden"] = f"işçi {kod} koduyla çıktı"
    elif not (calisma / "OZET.md").exists():
        kayit["neden"] = "işçi OZET.md yazmadı (isci.log'a bak)"

    kota = kota_mesaji(cikti + "\n" + hata) if kod != 0 or "neden" in kayit else None
    if kota:
        # Altyapı hatası: tur hakkı yemez (elle `iptal` gerekmesin). Klasör kayıt için saklanır.
        kayit["neden"] = kota
        yenilenme = kota_saati(cikti + "\n" + hata)
        if yenilenme:
            kayit["kota_yenilenme"] = yenilenme.isoformat(timespec="minutes")
        iptaller = g.setdefault("iptal_turlar", [])
        yeni_ad = tur_dir.with_name(f"tur-{tur}-kota-{len(iptaller) + 1}")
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
    gunluge_yaz(isci, f"{gid} tur {tur} bitti (kod {kod}, {sure} sn) → {g['asama']}")
    print(json.dumps(kayit, ensure_ascii=False, indent=2))
    print(f"Çıktı: {tur_dir}")
    return kayit


def karar_uygula(gid, karar, kim="İnceleme ajanı", ek=None):
    d = durum_oku()
    g = d["gorevler"].get(gid) or sys.exit(f"durum.json'da yok: {gid}")
    if g["asama"] != "incelemede":
        sys.exit(f"{gid} incelemede değil ('{g['asama']}').")
    gb = GERIBILDIRIM / f"{gid}-tur-{g['tur']}.md"
    if not gb.exists():
        sys.exit(f"Önce inceleme notu yazılmalı: {gb}")
    g["turlar"][-1].update(ek or {}, karar=karar)
    if karar == "GECTI":
        g["asama"] = "kapandı"
    elif g["tur"] >= g["tur_siniri"]:
        g["asama"] = "takıldı"
    else:
        g["asama"] = "bekliyor"
    durum_yaz(d, gid)
    gunluge_yaz(kim, f"{gid} tur {g['tur']}: {karar} → {g['asama']}")
    print(f"{gid}: {g['asama']}")


def k_karar(args):
    karar_uygula(args.gorev, args.karar.upper(), args.kim)


INCELEME_ISTEMI = """Sen bir atölyede bağımsız inceleme ajanısın. Bu işi sen yapmadın; işi yapan: {isci}.
İşini YALNIZCA görev dosyasındaki kabul kriterlerine göre denetle. Çıktıyı düzeltme; tek yazacağın dosya INCELEME.md.

Bu klasörde:
- gorev.md: görev ve kabul kriterleri
- cikti/: işçinin bu turdaki çıktısı (kod, rapor, varsa derleme.log, degisiklik.diff, görüntüler)
  ve araç kaydı: araclar.log (Claude işçinin çağırdığı araçlar) ya da izin.log (Antigravity'nin komutları ve izin kararları).
  İşçi "çalıştırdım" diyorsa bu kayıtla karşılaştır.
{onceki}
Nasıl denetle:
- Her kabul kriterini baştan, tek tek kontrol et; geçmiş turlarda geçti diye atlama.
- İddiaları kanıtla doğrula: kodu oku, derleme/diff çıktısına bak; kaynak gösterilmişse web'de aç ve iddiayı sayfada gör.
- Görüntü verildiyse ona bakarak değerlendir.
- Çalışma klasörü dışına yazma; cikti/ altındaki dosyaları değiştirme.

INCELEME.md biçimi (Türkçe):

# {gid} tur {tur} incelemesi ({inceleyici})
Karar: GECTI veya DUZELT
| # | Kriter | Sonuç (GEÇTİ/KALDI) | Kanıt (dosya:satır ya da URL) |
## Başarısız kriterler için düzeltme
(her biri için dosya, fonksiyon, satır düzeyinde somut talimat; yoksa "Yok")
## Notlar
(kriter dışı gözlemler; kararı etkilemez)

Karar kuralı: kriterlerin hepsi GEÇTİ ise GECTI, biri bile KALDI ise DUZELT. Önemsiz biçim kusurlarını Notlar'a yaz.
"Karar:" satırı tam olarak `Karar: GECTI` ya da `Karar: DUZELT` olmalı (ASCII, başka kelime yok).
"""


def k_incele(args):
    """İncelemeyi matristeki bir inceleyiciye yaptırır, kararı otomatik işler."""
    gid = args.gorev
    d = durum_oku()
    g = d["gorevler"].get(gid) or sys.exit(f"durum.json'da yok: {gid}")
    if g["asama"] != "incelemede":
        sys.exit(f"{gid} incelemede değil ('{g['asama']}').")
    ay = ayarlar()
    metin = gorev_dosyasi(gid).read_text(encoding="utf-8")
    bilgi = on_bilgi(metin)
    tur = g["tur"]
    isci = g["turlar"][-1]["isci"]
    izinli = ay["inceleme_matrisi"].get(isci, [])
    inceleyici = args.inceleyici or bilgi.get("inceleyici") or (izinli[0] if izinli else None)
    if inceleyici == isci or inceleyici not in izinli:
        sys.exit(f"{isci} işini {inceleyici} inceleyemez; matris izin veriyor: {izinli or 'hiçbiri'}")
    abonelik_kontrol(inceleyici, ay)

    tur_dir = CIKTILAR / gid / f"tur-{tur}"
    ince_dir = CIKTILAR / gid / f"tur-{tur}-inceleme-{inceleyici}"
    if ince_dir.exists():
        shutil.rmtree(ince_dir)  # aynı inceleyiciyle yeniden inceleme
    shutil.copytree(tur_dir, ince_dir / "cikti",
                    ignore=shutil.ignore_patterns("istem.txt", "isci.log", "isci_son_mesaj.txt", ".agents", "zero"))
    shutil.copy2(gorev_dosyasi(gid), ince_dir / "gorev.md")
    onceki = ""
    if tur > 1 and (GERIBILDIRIM / f"{gid}-tur-{tur - 1}.md").exists():
        shutil.copy2(GERIBILDIRIM / f"{gid}-tur-{tur - 1}.md", ince_dir / "onceki_inceleme.md")
        onceki = "- onceki_inceleme.md: önceki turun incelemesi; orada kalan maddelerin düzelip düzelmediğine özellikle bak\n"
    istem = INCELEME_ISTEMI.format(isci=isci, inceleyici=inceleyici, gid=gid, tur=tur, onceki=onceki)
    (ince_dir / "istem.txt").write_text(istem, encoding="utf-8")

    # `goruntuler: *.png; render/*.png` → cikti/ altındaki eşleşen görüntüler inceleyiciye verilir.
    goruntuler = [Path(y) for k in bilgi.get("goruntuler", "").split(";") if k.strip()
                  for y in glob.glob(str(ince_dir / "cikti" / "**" / k.strip()), recursive=True)]
    ay_ince = dict(ay, claude_model=ay.get("inceleme_model", ay.get("claude_model")))
    i_model = bilgi.get("inceleme_model") or (ay.get("codex_model") if inceleyici == "codex" else None)
    i_efor = bilgi.get("inceleme_efor") or (ay.get("codex_inceleme_efor") if inceleyici == "codex" else None)
    komut, stdin_ile = isci_komutu(inceleyici, ay_ince, ince_dir, ince_dir / "son_mesaj.txt", goruntuler,
                                   model=i_model, efor=i_efor)
    gunluge_yaz(inceleyici, f"{gid} tur {tur} incelemesi başladı ({isci} işi)")
    baslangic = time.time()
    kod, cikti, hata, erken, _ = isci_calistir(komut, ince_dir, istem if stdin_ile else None,
                                               tur_suresi(args, bilgi, ay), ay.get("bitis_sessizlik_sn", 90),
                                               bitis="INCELEME.md")
    sure = round(time.time() - baslangic)
    (ince_dir / "inceleyici.log").write_text(f"--- stdout ---\n{cikti}\n--- stderr ---\n{hata}", encoding="utf-8")

    not_dosyasi = ince_dir / "INCELEME.md"
    m = re.search(r"^\s*\**Karar:?\**\s*:?\s*\**\s*(GE[CÇ]T[Iİ]|D[UÜ]ZELT)", not_dosyasi.read_text(encoding="utf-8"),
                  re.M | re.I) if not_dosyasi.exists() else None
    if not m:
        kota = kota_mesaji(cikti + "\n" + hata)
        gunluge_yaz(inceleyici, f"{gid} tur {tur} incelemesi sonuçsuz (kod {kod}){'; ' + kota if kota else ''}; "
                                f"{ince_dir.name}/inceleyici.log")
        sys.exit(f"İnceleme kararı okunamadı (kod {kod}){': ' + kota + ' — sonra yeniden incele' if kota else ''}. "
                 f"Bak: {ince_dir}")
    karar = "GECTI" if m.group(1).upper().startswith("GE") else "DUZELT"
    shutil.copy2(not_dosyasi, GERIBILDIRIM / f"{gid}-tur-{tur}.md")
    karar_uygula(gid, karar, inceleyici, {"inceleyici": inceleyici, "inceleme_sure_sn": sure})
    print(f"İnceleme: {GERIBILDIRIM / f'{gid}-tur-{tur}.md'}")


def k_iptal(args):
    """Altyapı hatasıyla boş geçen son turu sayımdan düşer; klasörü kayıt için saklar."""
    gid = args.gorev
    d = durum_oku()
    g = d["gorevler"].get(gid) or sys.exit(f"durum.json'da yok: {gid}")
    if not g["turlar"]:
        sys.exit(f"{gid} için iptal edilecek tur yok.")
    kayit = g["turlar"].pop()
    iptaller = g.setdefault("iptal_turlar", [])
    eski = CIKTILAR / gid / f"tur-{kayit['tur']}"
    yeni = CIKTILAR / gid / f"tur-{kayit['tur']}-iptal-{len(iptaller) + 1}"
    if eski.exists():
        eski.rename(yeni)
    iptaller.append({**kayit, "iptal_nedeni": args.neden, "klasor": yeni.name})
    g["tur"] = kayit["tur"] - 1
    g["asama"] = "bekliyor"
    durum_yaz(d, gid)
    gunluge_yaz("Claude", f"{gid} tur {kayit['tur']} iptal edildi: {args.neden}")
    print(f"{gid}: tur {kayit['tur']} iptal → {yeni.name}, aşama bekliyor")


def k_yonlendirme(args):
    """İş türü → işçi tablosunu gösterir ya da değiştirir (ayarlar.json'a yazar; kullanıcının ayarı)."""
    ay = ayarlar()
    tablo = dict(ay["yonlendirme"])
    if args.tur:
        if not args.isci:
            sys.exit(f"{args.tur} → {tablo.get(args.tur, '(tanımsız)')}")
        dosya = json.loads(AYARLAR.read_text(encoding="utf-8")) if AYARLAR.exists() else {}
        tablo[args.tur] = args.isci
        dosya["yonlendirme"] = tablo
        AYARLAR.write_text(json.dumps(dosya, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        gunluge_yaz("Kullanıcı", f"yönlendirme: {args.tur} → {args.isci}")
    for tur, isci in sorted(tablo.items()):
        print(f"  {tur:12s} → {isci}")
    print(f"  (varsayılan işçi: {ay.get('varsayilan_isci', 'codex')}; değiştir: atolye yonlendirme <tür> <işçi>)")


def k_durum(args):
    d = durum_oku()
    secili = {args.gorev: d["gorevler"][args.gorev]} if args.gorev else d["gorevler"]
    print(json.dumps(secili, ensure_ascii=False, indent=2))


SABLONLAR = Path(__file__).resolve().parent / "sablonlar"


def yoksa_yaz(yol, icerik, rapor, yeniler):
    if yol.exists():
        rapor.append(f"  = {yol.relative_to(KOK)} zaten var, dokunulmadı")
        return
    yol.parent.mkdir(parents=True, exist_ok=True)
    yol.write_text(icerik, encoding="utf-8")
    rapor.append(f"  + {yol.relative_to(KOK)}")
    yeniler.append(yol)


def git(*args):
    return subprocess.run(["git", "-C", str(KOK), *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


def atolye_dosyalari():
    """Kurulumun yazdığı, içeriği hâlâ atölyenin kendi yazdığı haliyle duran dosyalar.
    Aynı yolda kullanıcının kendi dosyası varsa (ör. kendi AGENTS.md'si) listeye girmez."""
    sablon = {
        KOK / "AGENTS.md": (SABLONLAR / "AGENTS.md").read_text(encoding="utf-8"),
        KOK / "ATOLYE_KILAVUZU.md": (SABLONLAR.parent / "KILAVUZ.md").read_text(encoding="utf-8"),
        KOK / "CLAUDE.md": "@AGENTS.md\n",
        KOK / "GEMINI.md": "@AGENTS.md\n",
        KOK / ".vscode" / "tasks.json": (SABLONLAR / "tasks.json").read_text(encoding="utf-8"),
    }
    sonuc = [k / ".gitkeep" for k in (GOREVLER, CIKTILAR, GERIBILDIRIM)
             if (k / ".gitkeep").exists() and (k / ".gitkeep").stat().st_size == 0]
    sonuc += [y for y, icerik in sablon.items() if y.exists() and y.read_text(encoding="utf-8") == icerik]
    gi = KOK / ".gitignore"
    if gi.exists() and gi.read_text(encoding="utf-8").startswith("# Derleme çıktıları\n"):
        sonuc.append(gi)
    try:
        if "inceleme_matrisi" in json.loads(AYARLAR.read_text(encoding="utf-8")):
            sonuc.append(AYARLAR)
    except (OSError, json.JSONDecodeError):
        pass
    return sonuc


def kurulumu_kaydet(yeniler):
    """Atölye dosyalarından git'te olmayanları commit eder; kullanıcının diğer değişikliklerine dokunmaz."""
    if not shutil.which("git"):
        return "git yok; commit atlandı"
    if git("rev-parse", "--is-inside-work-tree").stdout.strip() != "true":
        git("init")
    if not git("config", "user.email").stdout.strip():
        return ("git kimliği tanımlı değil; commit atlandı. Ayarlayıp tekrar `atolye kur` çalıştır: "
                "git config user.name \"Ad Soyad\" && git config user.email \"posta@ornek.com\"")
    # Atölye dosyalarından git'te henüz olmayanlar (önceki kurulumda commit atlandıysa onlar da).
    adaylar = [str(y.relative_to(KOK)) for y in yeniler if y.exists()]
    izsiz = git("status", "--porcelain", "-uall", "--", *adaylar).stdout.splitlines() if adaylar else []
    yollar = [satir[3:].strip().strip('"') for satir in izsiz if satir.startswith("??")]
    if not yollar:
        return "commit edilecek yeni atölye dosyası yok"
    git("add", "--", *yollar)
    s = git("commit", "-m", "Atölye kuruldu", "--", *yollar)  # yalnızca bu yollar commit edilir
    if s.returncode != 0:
        return f"commit yapılamadı: {(s.stdout + s.stderr).strip()[-300:]}"
    return f"commit: {git('rev-parse', '--short', 'HEAD').stdout.strip()} Atölye kuruldu ({len(yollar)} dosya)"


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
    yoksa_yaz(AYARLAR, json.dumps({
        "fteqcc": args.fteqcc,
        "claude_model": VARSAYILAN_AYARLAR["claude_model"],
        "inceleme_model": VARSAYILAN_AYARLAR["inceleme_model"],
        "inceleme_matrisi": VARSAYILAN_AYARLAR["inceleme_matrisi"],
    }, ensure_ascii=False, indent=2) + "\n", rapor, yeniler)
    yoksa_yaz(KOK / ".gitignore", "# Derleme çıktıları\n*.dat\n*.lno\n__pycache__/\n*.atolye.tmp\n", rapor, yeniler)
    # VS Code'da elle çağrılan Codex / Antigravity / Claude atölye kurallarını buradan okur.
    yoksa_yaz(KOK / "AGENTS.md", (SABLONLAR / "AGENTS.md").read_text(encoding="utf-8"), rapor, yeniler)
    yoksa_yaz(KOK / "ATOLYE_KILAVUZU.md", (SABLONLAR.parent / "KILAVUZ.md").read_text(encoding="utf-8"), rapor, yeniler)
    yoksa_yaz(KOK / "CLAUDE.md", "@AGENTS.md\n", rapor, yeniler)
    yoksa_yaz(KOK / "GEMINI.md", "@AGENTS.md\n", rapor, yeniler)
    yoksa_yaz(KOK / ".vscode" / "tasks.json", (SABLONLAR / "tasks.json").read_text(encoding="utf-8"), rapor, yeniler)

    ay = ayarlar()
    print(f"Atölye hazır: {KOK}")
    print("\n".join(rapor))
    print(f"  git: {'commit istenmedi (--commit-yok)' if args.commit_yok else kurulumu_kaydet(atolye_dosyalari())}")
    for arac in ("codex", "agy", "claude"):
        print(f"  {arac}: {ay[arac] or 'BULUNAMADI (PATH ya da ayarlar.json)'}")
    print(f"  fteqcc: {ay['fteqcc'] or '- (görevde derleyici: ile verilebilir)'}")


def k_sina(args):
    """Abonelikleri ve agy izin kapısını gerçek ama küçük bir denemeyle sınar; atölyeye dokunmaz."""
    ay = ayarlar()
    tamam = True
    print(f"atolye {SURUM} sınaması")
    for arac in ("codex", "claude"):
        if not ay.get(arac):
            print(f"  - {arac}: kurulu değil")
            continue
        try:
            abonelik_kontrol(arac, ay)
            print(f"  ✓ {arac}: abonelik girişi")
        except SystemExit as e:
            tamam = False
            print(f"  ✗ {arac}: {e}")
    if not ay.get("agy"):
        print("  - agy: kurulu değil")
    else:
        asil_kok = KOK
        with tempfile.TemporaryDirectory(prefix="atolye_sina_", ignore_cleanup_errors=True) as gecici:
            kok_ayarla(gecici)
            calisma = Path(gecici) / "is"
            calisma.mkdir()
            pol_dir, hooks = izin_kur("sina", 1, calisma, ay, "# Sınama\nYalnızca echo çalıştır.", {})
            komut, _ = isci_komutu("agy", ay, calisma, None)
            komut[komut.index(None)] = ("Terminalde `echo atolye-sina` komutunu çalıştır, çıktısını SONUC.md "
                                        "dosyasına yaz, sonra OZET.md dosyasına 'bitti' yaz.")
            baslangic = time.time()
            try:
                kod, cikti, hata, _, ihlal = isci_calistir(komut, calisma, None, 300, 15, agy_denetim)
            finally:
                ozet = izin_kaldir(pol_dir, calisma, hooks)
            sonuc = (calisma / "SONUC.md").read_text(encoding="utf-8") if (calisma / "SONUC.md").exists() else ""
            giris = agy_giris(baslangic)
            kok_ayarla(asil_kok)
        denetimler = [
            ("Google aboneliği (authMethod=consumer)", giris == "consumer" and not ihlal),
            ("hook çağrıldı ve komuta izin verdi", ozet["komut_izin"] >= 1),
            ("komut gerçekten çalıştı (SONUC.md)", "atolye-sina" in sonuc),
            ("geçici izin kuralı silindi", ozet["silinen_gecici_kural"] >= 1),
            ("hook dosyası sağlam", not ozet.get("hook_kurcalandi")),
        ]
        for ad, iyi in denetimler:
            print(f"  {'✓' if iyi else '✗'} agy: {ad}")
            tamam &= iyi
        if not all(iyi for _, iyi in denetimler):
            print(f"    agy çıkış kodu {kod}; stderr: {hata.strip()[-300:]}")
    print("Sınama geçti." if tamam else "Sınama BAŞARISIZ: yukarıdaki ✗ satırlarına bak (ATOLYE_KILAVUZU.md §11).")
    if not tamam:
        sys.exit(1)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description="Atölye dağıtıcısı")
    p.add_argument("--surum", action="version", version=f"atolye {SURUM}")
    p.add_argument("--kok", help="Atölye klasörü (varsayılan: ATOLYE_KOK ya da ayarlar.json bulunan üst klasör)")
    alt = p.add_subparsers(dest="komut", required=True)

    kr = alt.add_parser("kur", help="Bu klasörü (ya da --kok) atölye olarak hazırla")
    kr.add_argument("--fteqcc", help="QuakeC derleyicisinin yolu")
    kr.add_argument("--commit-yok", action="store_true", help="Kurulumdan sonra git commit yapma")
    kr.set_defaults(f=k_kur)

    y = alt.add_parser("yeni")
    y.add_argument("baslik")
    y.add_argument("--isci", choices=["codex", "agy", "claude"],
                   help="işçi (verilmezse --tur'a göre yönlendirme tablosundan, o da yoksa varsayilan_isci)")
    y.add_argument("--tur", help="iş türü (kod, blender, derleme, test, arastirma, belge, cok_adimli...)")
    y.add_argument("--baz", help="Çalışma kopyası alınacak kaynak klasör")
    y.add_argument("--tur-siniri", type=int, default=3)
    y.set_defaults(f=k_yeni)

    c = alt.add_parser("calistir")
    c.add_argument("gorev")
    c.add_argument("--sure", type=float, help="tur üst sınırı, dakika (görevdeki sure_dk ve ayarı ezer)")
    zaman = c.add_mutually_exclusive_group()
    zaman.add_argument("--saat", help="bu saatte başlat (HH:MM; geçmişse yarın)")
    zaman.add_argument("--sonra", type=float, help="şu kadar dakika sonra başlat")
    c.add_argument("--kota-bekle", type=int, nargs="?", const=1, default=0,
                   help="kota yüzünden düşerse yenilenme saatinde yeniden dene (en fazla N kez, varsayılan 1)")
    c.set_defaults(f=k_calistir)

    k = alt.add_parser("karar")
    k.add_argument("gorev")
    k.add_argument("karar", choices=["GECTI", "DUZELT", "gecti", "duzelt"])
    k.add_argument("--kim", default="Claude (yönetici)", help="Günlüğe yazılacak karar veren")
    k.set_defaults(f=k_karar)

    n = alt.add_parser("incele", help="İncelemeyi matristeki bir inceleyiciye yaptır, kararı işle")
    n.add_argument("gorev")
    n.add_argument("--sure", type=float, help="inceleme üst sınırı, dakika")
    n.add_argument("--inceleyici", choices=["codex", "claude", "agy"],
                   help="Yöneticinin seçimi; yoksa görevdeki `inceleyici:`, yoksa matrisin ilk sırası")
    n.set_defaults(f=k_incele)

    i = alt.add_parser("iptal")
    i.add_argument("gorev")
    i.add_argument("neden")
    i.set_defaults(f=k_iptal)

    yo = alt.add_parser("yonlendirme", help="iş türü → işçi tablosunu göster/değiştir")
    yo.add_argument("tur", nargs="?")
    yo.add_argument("isci", nargs="?", choices=["codex", "agy", "claude"])
    yo.set_defaults(f=k_yonlendirme)

    s = alt.add_parser("durum")
    s.add_argument("gorev", nargs="?")
    s.set_defaults(f=k_durum)

    sn = alt.add_parser("sina", help="Abonelikleri ve agy izin kapısını sına (atölye dışında da çalışır)")
    sn.set_defaults(f=k_sina)

    args = p.parse_args()
    if args.komut == "kur":
        kok_ayarla(Path(args.kok or Path.cwd()))
    elif args.komut == "sina":
        try:
            kok_ayarla(kok_bul(args.kok))  # atölyedeyse onun ayarlarıyla
        except SystemExit:
            kok_ayarla(Path.cwd())
    else:
        kok_ayarla(kok_bul(args.kok))
    args.f(args)


if __name__ == "__main__":
    main()
