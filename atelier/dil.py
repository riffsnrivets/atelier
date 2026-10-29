"""Atelier dil katmanı: arayüz dili, atölye yerleşimi (klasör/dosya adları) ve mesaj kataloğu.

İki ayrı dil vardır:
  - arayüz dili (mesajlar, yardım metinleri): --lang/--dil > ATELIER_LANG > atölye ayarındaki "dil"/"lang" > sistem dili
  - atölye dili (klasör ve dosya adları, görev başlıkları, işçilere giden talimatlar): atölye kurulurken seçilir,
    kökteki işaret dosyasından anlaşılır (ayarlar.json → tr, atelier.json → en). Eski Türkçe atölyeler aynen çalışır.
Kod içi adlar ve durum kaydının iç anahtarları Türkçedir; İngilizce atölyede dosyaya çevrilerek yazılır.
"""

import locale
import os
import sys

DILLER = ("tr", "en")

# ---------- yerleşim ----------

YERLESIM = {
    "tr": {
        "ayar": "ayarlar.json", "durum": "durum.json", "gunluk": "gunluk.md", "gorevler": "gorevler",
        "ciktilar": "ciktilar", "geribildirim": "geribildirim", "izinler": "izinler",
        "kilavuz": "ATOLYE_KILAVUZU.md", "gorev": "gorev", "tur": "tur", "duzeltme": "duzeltme",
        "inceleme": "inceleme", "kota": "kota", "iptal": "iptal", "ozet": "OZET.md",
        "ozet_onceki": "OZET_onceki_tur.md", "inceleme_notu": "INCELEME.md", "gorev_md": "gorev.md",
        "cikti": "cikti", "onceki_inceleme": "onceki_inceleme.md", "baglam": "baglam", "istem": "istem.txt",
        "isci_log": "isci.log", "son_mesaj": "isci_son_mesaj.txt", "diff": "degisiklik.diff",
        "derleme_log": "derleme.log", "izin_log": "izin.log", "araclar_log": "araclar.log",
        "inceleyici_log": "inceleyici.log", "inceleyici_son": "son_mesaj.txt", "sonuc": "SONUC.md",
    },
    "en": {
        "ayar": "atelier.json", "durum": "status.json", "gunluk": "log.md", "gorevler": "tasks",
        "ciktilar": "outputs", "geribildirim": "feedback", "izinler": "permissions",
        "kilavuz": "ATELIER_GUIDE.md", "gorev": "task", "tur": "round", "duzeltme": "fix",
        "inceleme": "review", "kota": "quota", "iptal": "cancelled", "ozet": "SUMMARY.md",
        "ozet_onceki": "SUMMARY_previous_round.md", "inceleme_notu": "REVIEW.md", "gorev_md": "task.md",
        "cikti": "output", "onceki_inceleme": "previous_review.md", "baglam": "context", "istem": "prompt.txt",
        "isci_log": "worker.log", "son_mesaj": "worker_last_message.txt", "diff": "changes.diff",
        "derleme_log": "build.log", "izin_log": "permissions.log", "araclar_log": "tools.log",
        "inceleyici_log": "reviewer.log", "inceleyici_son": "last_message.txt", "sonuc": "RESULT.md",
    },
}

# Görev başlığı anahtarları: İngilizce → iç ad. Türkçe adlar her atölyede geçerlidir.
BASLIK_ADLARI = {
    "worker": "isci", "task_type": "is_turu", "rounds": "tur_siniri", "base": "baz", "build": "derleme",
    "build_cmd": "derleme_komutu", "build_output": "derleme_cikti", "compiler": "derleyici",
    "context": "baglam", "allow": "izin", "reviewer": "inceleyici", "images": "goruntuler", "effort": "efor",
    "review_model": "inceleme_model", "review_effort": "inceleme_efor", "minutes": "sure_dk",
}

# Ayar anahtarları: İngilizce → iç ad.
AYAR_ADLARI = {
    "lang": "dil", "routing": "yonlendirme", "default_worker": "varsayilan_isci",
    "codex_effort": "codex_efor", "codex_review_effort": "codex_inceleme_efor", "review_model": "inceleme_model",
    "review_matrix": "inceleme_matrisi", "timeout_sec": "zaman_asimi_sn", "finish_silence_sec": "bitis_sessizlik_sn",
    "permissions": "izin", "build_cmd": "derleme_komutu",
}

# Durum kaydı anahtarları ve aşama/karar değerleri: iç ad → İngilizce.
DURUM_ADLARI = {
    "gorevler": "tasks", "baslik": "title", "isci": "worker", "asama": "stage", "tur": "round",
    "tur_siniri": "round_limit", "turlar": "rounds", "olusturuldu": "created", "iptal_turlar": "cancelled_rounds",
    "isci_kodu": "worker_exit", "sure_sn": "seconds", "bitti": "finished", "efor": "effort",
    "erken_kapatildi": "closed_early", "abonelik_ihlali": "subscription_violation", "izin": "permissions",
    "degisti": "changed", "uyari": "warnings", "hata": "errors", "derlendi": "built", "neden": "reason",
    "kota_yenilenme": "quota_reset", "karar": "decision", "inceleyici": "reviewer",
    "inceleme_sure_sn": "review_seconds", "iptal_nedeni": "cancel_reason", "klasor": "folder",
    "silinen_gecici_kural": "temp_rules_removed", "hook_kurcalandi": "hook_tampered",
    "komut_izin": "commands_allowed", "komut_ret": "commands_denied", "hakeme_sorulan": "asked_referee",
    "is_turu": "task_type",
}
DEGER_ADLARI = {
    "bekliyor": "waiting", "işçide": "working", "incelemede": "in_review", "kapandı": "closed",
    "takıldı": "stuck", "GECTI": "PASS", "DUZELT": "FIX",
}

# Varsayılan iş türleri (yönlendirme tablosu) atölye diline göre.
VARSAYILAN_YONLENDIRME = {
    "tr": {"kod": "codex", "blender": "codex", "derleme": "codex", "test": "codex",
           "arastirma": "agy", "belge": "agy", "cok_adimli": "claude"},
    "en": {"code": "codex", "blender": "codex", "build": "codex", "test": "codex",
           "research": "agy", "docs": "agy", "multi_step": "claude"},
}
KOMUT_ISTEYEN_TURLER = {"kod", "blender", "derleme", "test", "code", "build"}

EVET = {"evet", "yes", "true", "1", "e", "y"}


def sistem_dili():
    """Sistem arayüz dili Türkçeyse "tr", değilse "en"."""
    if os.name == "nt":
        try:
            import ctypes
            if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x1F:  # LANG_TURKISH
                return "tr"
            return "en"
        except (AttributeError, OSError):
            pass
    for ad in ("LC_ALL", "LC_MESSAGES", "LANG"):
        if os.environ.get(ad):
            return "tr" if os.environ[ad].lower().startswith("tr") else "en"
    kod = (locale.getlocale()[0] or "").lower()
    return "tr" if kod.startswith("tr") else "en"


def argv_dili(argv=None):
    """Komut satırında --lang/--dil varsa onu döner (argparse'tan önce, yardım metinleri için)."""
    argv = sys.argv[1:] if argv is None else argv
    for i, a in enumerate(argv):
        for on in ("--lang", "--dil"):
            if a == on and i + 1 < len(argv):
                return argv[i + 1].lower()
            if a.startswith(on + "="):
                return a.split("=", 1)[1].lower()
    return None


def ilk_dil(*adaylar):
    for a in adaylar:
        if a and a.lower()[:2] in DILLER:
            return a.lower()[:2]
    return sistem_dili()


# ---------- çeviri ----------

def iceri(sozluk, adlar):
    """İngilizce anahtarları iç adlara çevirir (sığ)."""
    return {adlar.get(k, k): v for k, v in sozluk.items()}


def disari(sozluk, adlar):
    """İç adları İngilizceye çevirir (sığ)."""
    ters = {v: k for k, v in adlar.items()}
    return {ters.get(k, k): v for k, v in sozluk.items()}


def durum_cevir(veri, ileri=True):
    """Durum kaydını iç ad ↔ İngilizce çevirir (derin). Görev kimlikleri ve bilinmeyen anahtarlar olduğu gibi kalır."""
    anahtar = DURUM_ADLARI if ileri else {v: k for k, v in DURUM_ADLARI.items()}
    deger = DEGER_ADLARI if ileri else {v: k for k, v in DEGER_ADLARI.items()}

    def cevir(x, gorev_sozlugu=False):
        if isinstance(x, dict):
            if gorev_sozlugu:  # {gorev-001: {...}}: kimlikler çevrilmez
                return {k: cevir(v) for k, v in x.items()}
            return {anahtar.get(k, k): cevir(v, k in ("gorevler", "tasks")) for k, v in x.items()}
        if isinstance(x, list):
            return [cevir(v) for v in x]
        if isinstance(x, str):
            return deger.get(x, x)
        return x
    return cevir(veri)


class Ceviri:
    """t("anahtar", ad=değer) → seçili dilde metin. Eksik çeviri İngilizceye, o da anahtara düşer."""

    def __init__(self, dil):
        self.dil = dil if dil in DILLER else "en"

    def __call__(self, anahtar, **kw):
        kayit = MESAJLAR.get(anahtar)
        if kayit is None:
            return anahtar
        metin = kayit.get(self.dil) or kayit.get("en") or anahtar
        return metin.format(**kw) if kw else metin

    def deger(self, x):
        """Aşama/karar değerini arayüz dilinde gösterir."""
        if self.dil == "en":
            return DEGER_ADLARI.get(x, x)
        return {v: k for k, v in DEGER_ADLARI.items()}.get(x, x)


def m(tr, en):
    return {"tr": tr, "en": en}


MESAJLAR = {
    # --- genel ---
    "atolye_yok": m("Atölye bulunamadı: bir atölye klasöründe çalıştır, --kok ver ya da önce `atelier init` kullan.",
                    "No atelier found: run inside an atelier folder, pass --root, or run `atelier init` first."),
    "arac_yok": m("'{arac}' bulunamadı: PATH'e ekle ya da {ayar}'a yolunu yaz.",
                  "'{arac}' not found: add it to PATH or write its path into {ayar}."),
    "kilit_yok": m("{dosya} kilidi {sn} sn içinde alınamadı: {kilit} (başka atelier süreci?)",
                   "Could not lock {dosya} within {sn} s: {kilit} (another atelier process?)"),
    "bekleniyor": m("  {neden}: {hedef} bekleniyor ({dk} dk kaldı)", "  {neden}: waiting until {hedef} ({dk} min left)"),
    "saat_bicim": m("--saat biçimi HH:MM olmalı: {deger}", "--at must be HH:MM: {deger}"),
    "sure_sayi": m("sure_dk sayı olmalı: {deger}", "minutes must be a number: {deger}"),
    "kota_doldu": m("kota doldu", "quota exhausted"),
    "kota_doldu_saat": m("kota doldu (yenilenme: {saat})", "quota exhausted (resets: {saat})"),
    "gorev_dosyasi_yok": m("Görev dosyası yok: {yol}", "Task file missing: {yol}"),
    "kayit_yok": m("Durum kaydında yok: {gid}", "Not in status file: {gid}"),
    "kisa_yol_yok": m("Boşluksuz kısa yol alınamadı (hook çalışamaz): {yol}",
                      "Could not get a short path without spaces (hook cannot run): {yol}"),
    "zaman_asimi": m("ZAMAN AŞIMI ({sn} sn)", "TIMEOUT ({sn} s)"),
    "sessizlik": m("[dağıtıcı] {dosya} sonrası {sn} sn sessizlik; süreç kapatıldı",
                   "[dispatcher] {sn} s of silence after {dosya}; process closed"),
    "ihlal_kapandi": m("[dağıtıcı] {ihlal}; süreç kapatıldı", "[dispatcher] {ihlal}; process closed"),
    "bilinmeyen_isci": m("Bilinmeyen işçi: {isci}", "Unknown worker: {isci}"),
    # --- abonelik ---
    "claude_okunamadi": m("claude auth status okunamadı; görev başlatılmadı: {cikti}",
                          "Could not read `claude auth status`; task not started: {cikti}"),
    "claude_abonelik": m("Claude, claude.ai aboneliğiyle giriş yapmamış; görev başlatılmadı: {d}",
                         "Claude is not signed in with a claude.ai subscription; task not started: {d}"),
    "codex_abonelik": m("Codex ChatGPT aboneliğiyle giriş yapmamış; görev başlatılmadı. login status: {d}",
                        "Codex is not signed in with a ChatGPT subscription; task not started. login status: {d}"),
    "agy_abonelik_disi": m("Antigravity abonelik dışı giriş kullandı (authMethod={giris})",
                           "Antigravity used a non-subscription sign-in (authMethod={giris})"),
    "agy_dogrulanamadi": m("Antigravity'nin Google aboneliğiyle çalıştığı log'dan doğrulanamadı",
                           "Could not confirm from the log that Antigravity ran on the Google subscription"),
    "hook_kurcalandi": m("işçi .agents/hooks.json dosyasını değiştirdi ya da sildi",
                         "the worker changed or deleted .agents/hooks.json"),
    # --- yeni ---
    "bilinmeyen_tur": m("Bilinmeyen iş türü: {tur}. Türler: {turler} (eklemek için: atelier route {tur} codex)",
                        "Unknown task type: {tur}. Types: {turler} (to add: atelier route {tur} codex)"),
    "gunluk_olustu": m("{gid} oluşturuldu: {baslik} (işçi: {isci}{tur})", "{gid} created: {baslik} (worker: {isci}{tur})"),
    "gunluk_tur": m(", tür: {tur}", ", type: {tur}"),
    # --- calistir ---
    "baslangic": m("{gid} başlangıcı", "{gid} start"),
    "kota_bekle": m("kota ({n}/{toplam})", "quota ({n}/{toplam})"),
    "asama_degil": m("{gid} aşaması '{asama}'; yalnızca '{gereken}' çalıştırılır.",
                     "{gid} is '{asama}'; only '{gereken}' can run."),
    "tur_siniri_doldu": m("{gid} tur sınırına ({n}) ulaştı.", "{gid} reached its round limit ({n})."),
    "tur_klasoru_var": m("Tur klasörü zaten var: {yol}", "Round folder already exists: {yol}"),
    "baglam_bazli": m("baglam yalnızca baz'sız görevlerde kullanılabilir (diff'i kirletir).",
                      "context only works in tasks without base (it would pollute the diff)."),
    "baglam_eslesmedi": m("Bağlam kalıbı hiçbir dosyayla eşleşmedi: {kalip}", "Context pattern matched no files: {kalip}"),
    "tur_basladi": m("{gid} tur {tur} başladı", "{gid} round {tur} started"),
    "tur_bitti": m("{gid} tur {tur} bitti (kod {kod}, {sure} sn) → {asama}",
                   "{gid} round {tur} finished (exit {kod}, {sure} s) → {asama}"),
    "derleme_yok": m("derleme: evet ama derleme komutu yok (görevde `derleme_komutu:` ya da ayarda `derleme_komutu`/`fteqcc`).",
                     "build: yes but no build command (task `build_cmd:` or `build_cmd`/`fteqcc` in settings)."),
    "isci_kodu": m("işçi {kod} koduyla çıktı", "worker exited with code {kod}"),
    "ozet_yok": m("işçi {ozet} yazmadı ({log}'a bak)", "worker did not write {ozet} (see {log})"),
    "cikti": m("Çıktı: {yol}", "Output: {yol}"),
    # --- karar / incele ---
    "incelemede_degil": m("{gid} incelemede değil ('{asama}').", "{gid} is not in review ('{asama}')."),
    "once_not": m("Önce inceleme notu yazılmalı: {yol}", "Write the review note first: {yol}"),
    "gunluk_karar": m("{gid} tur {tur}: {karar} → {asama}", "{gid} round {tur}: {karar} → {asama}"),
    "inceleyemez": m("{isci} işini {inceleyici} inceleyemez; matris izin veriyor: {izinli}",
                     "{inceleyici} cannot review {isci}'s work; the matrix allows: {izinli}"),
    "hicbiri": m("hiçbiri", "none"),
    "inceleme_basladi": m("{gid} tur {tur} incelemesi başladı ({isci} işi)", "{gid} round {tur} review started ({isci}'s work)"),
    "inceleme_sonucsuz": m("{gid} tur {tur} incelemesi sonuçsuz (kod {kod}){kota}; {log}",
                           "{gid} round {tur} review inconclusive (exit {kod}){kota}; {log}"),
    "karar_okunamadi": m("İnceleme kararı okunamadı (kod {kod}){kota}. Bak: {yol}",
                         "Could not read the review decision (exit {kod}){kota}. See: {yol}"),
    "sonra_incele": m(" — sonra yeniden incele", " — review again later"),
    "inceleme_yolu": m("İnceleme: {yol}", "Review: {yol}"),
    "inceleme_ajani": m("İnceleme ajanı", "Review agent"),
    # --- iptal ---
    "iptal_yok": m("{gid} için iptal edilecek tur yok.", "{gid} has no round to cancel."),
    "gunluk_iptal": m("{gid} tur {tur} iptal edildi: {neden}", "{gid} round {tur} cancelled: {neden}"),
    "iptal_sonuc": m("{gid}: tur {tur} iptal → {klasor}, aşama {asama}", "{gid}: round {tur} cancelled → {klasor}, stage {asama}"),
    # --- yönlendirme ---
    "tanimsiz": m("(tanımsız)", "(not set)"),
    "yonlendirme_alt": m("  (varsayılan işçi: {isci}; değiştir: atelier route <tür> <işçi>)",
                         "  (default worker: {isci}; change: atelier route <type> <worker>)"),
    "gunluk_yonlendirme": m("yönlendirme: {tur} → {isci}", "routing: {tur} → {isci}"),
    "kullanici": m("Kullanıcı", "User"),
    "yonetici": m("Claude (yönetici)", "Claude (manager)"),
    # --- durum ---
    "durum_bos": m("Henüz görev yok. Başlamak için: atelier new \"Başlık\" --type kod",
                   "No tasks yet. To start: atelier new \"Title\" --type code"),
    "durum_baslik": m("{gid:10s} {asama:18s} {tur:>5s}  {isci:7s} {baslik}", "{gid:10s} {asama:18s} {tur:>5s}  {isci:7s} {baslik}"),
    "durum_sutunlar": m("görev aşama tur işçi başlık", "task stage round worker title"),
    # --- kur ---
    "dokunulmadi": m("  = {yol} zaten var, dokunulmadı", "  = {yol} already exists, left untouched"),
    "git_yok": m("git yok; commit atlandı", "git not found; commit skipped"),
    "git_kimlik": m("git kimliği tanımlı değil; commit atlandı. Ayarlayıp tekrar `atelier init` çalıştır: "
                    "git config user.name \"Ad Soyad\" && git config user.email \"posta@ornek.com\"",
                    "git identity not set; commit skipped. Set it and run `atelier init` again: "
                    "git config user.name \"Your Name\" && git config user.email \"you@example.com\""),
    "commit_yok": m("commit edilecek yeni atölye dosyası yok", "no new atelier files to commit"),
    "commit_mesaj": m("Atölye kuruldu", "Atelier set up"),
    "commit_hata": m("commit yapılamadı: {hata}", "commit failed: {hata}"),
    "commit_tamam": m("commit: {kisa} Atölye kuruldu ({n} dosya)", "commit: {kisa} Atelier set up ({n} files)"),
    "atolye_hazir": m("Atölye hazır: {kok}", "Atelier ready: {kok}"),
    "commit_istenmedi": m("commit istenmedi (--commit-yok)", "commit not requested (--no-commit)"),
    "bulunamadi_arac": m("BULUNAMADI (PATH ya da {ayar})", "NOT FOUND (PATH or {ayar})"),
    "derleme_bilgi": m("  derleme: {komut}", "  build: {komut}"),
    "derleme_bilgi_yok": m("- (görevde derleme_komutu: ile verilebilir)", "- (can be given per task with build_cmd:)"),
    "gitignore_baslik": m("# Derleme çıktıları", "# Build outputs"),
    # --- sına ---
    "sina_baslik": m("atelier {surum} sınaması", "atelier {surum} check"),
    "kurulu_degil": m("  - {arac}: kurulu değil", "  - {arac}: not installed"),
    "abonelik_girisi": m("  ✓ {arac}: abonelik girişi", "  ✓ {arac}: subscription sign-in"),
    "sina_agy_gorev": m("Terminalde `echo atolye-sina` komutunu çalıştır, çıktısını {sonuc} dosyasına yaz, sonra {ozet} dosyasına 'bitti' yaz.",
                        "Run `echo atolye-sina` in the terminal, write its output to {sonuc}, then write 'done' to {ozet}."),
    "sina_gorev_ozeti": m("# Sınama\nYalnızca echo çalıştır.", "# Check\nOnly run echo."),
    "sina_d1": m("Google aboneliği (authMethod=consumer)", "Google subscription (authMethod=consumer)"),
    "sina_d2": m("hook çağrıldı ve komuta izin verdi", "hook was called and allowed the command"),
    "sina_d3": m("komut gerçekten çalıştı ({sonuc})", "command really ran ({sonuc})"),
    "sina_d4": m("geçici izin kuralı silindi", "temporary permission rule removed"),
    "sina_d5": m("hook dosyası sağlam", "hook file intact"),
    "agy_cikis": m("    agy çıkış kodu {kod}; stderr: {hata}", "    agy exit code {kod}; stderr: {hata}"),
    "sina_gecti": m("Sınama geçti.", "Check passed."),
    "sina_basarisiz": m("Sınama BAŞARISIZ: yukarıdaki ✗ satırlarına bak ({kilavuz} §11).",
                        "Check FAILED: see the ✗ lines above ({kilavuz} §11)."),
    # --- argparse yardımları ---
    "h_aciklama": m("Atelier: yapay zekâ işçilerine görev dağıtır, çapraz inceletir.",
                    "Atelier: dispatches tasks to AI workers and has them cross-review."),
    "h_kok": m("atölye klasörü (varsayılan: ATOLYE_KOK ya da ayar dosyası bulunan üst klasör)",
               "atelier folder (default: ATELIER_ROOT or the nearest parent with a settings file)"),
    "h_lang": m("arayüz dili: tr | en", "interface language: tr | en"),
    "h_kur": m("bu klasörü (ya da --kok) atölye olarak hazırla", "set up this folder (or --root) as an atelier"),
    "h_kur_dil": m("atölye dili (klasör/dosya adları, işçi talimatları); varsayılan arayüz dili",
                   "atelier language (folder/file names, worker prompts); default: interface language"),
    "h_fteqcc": m("QuakeC derleyicisinin yolu (FTEQCC hazır derleme ayarı)", "path to the QuakeC compiler (FTEQCC build preset)"),
    "h_derleme_komutu": m("derleme komutu, görevin çalışma klasöründe çalışır (ör. \"npm run build\")",
                          "build command, run in the task's work folder (e.g. \"npm run build\")"),
    "h_commit_yok": m("kurulumdan sonra git commit yapma", "do not git commit after setup"),
    "h_yeni": m("yeni görev iskeleti aç", "create a new task skeleton"),
    "h_isci": m("işçi (verilmezse --tur'a göre yönlendirme tablosundan, o da yoksa varsayılan işçi)",
                "worker (default: from the routing table by --type, else the default worker)"),
    "h_tur": m("iş türü (yönlendirme tablosundaki adlar: atelier route)", "task type (names in the routing table: atelier route)"),
    "h_baz": m("çalışma kopyası alınacak kaynak klasör", "source folder copied as the work copy"),
    "h_tur_siniri": m("en fazla tur sayısı", "maximum number of rounds"),
    "h_calistir": m("sıradaki turu işçiye yaptır", "run the next round with the worker"),
    "h_sure": m("üst sınır, dakika (görevdeki sure_dk ve ayarı ezer)", "time limit in minutes (overrides task minutes and settings)"),
    "h_saat": m("bu saatte başlat (HH:MM; geçmişse yarın)", "start at this time (HH:MM; tomorrow if past)"),
    "h_sonra": m("şu kadar dakika sonra başlat", "start after this many minutes"),
    "h_kota_bekle": m("kota yüzünden düşerse yenilenme saatinde yeniden dene (en fazla N kez, varsayılan 1)",
                      "if the quota runs out, retry when it resets (at most N times, default 1)"),
    "h_karar": m("kararı elle işle", "record a decision by hand"),
    "h_kim": m("günlüğe yazılacak karar veren", "who decided (written to the log)"),
    "h_incele": m("incelemeyi matristeki bir inceleyiciye yaptır, kararı işle", "have a reviewer from the matrix review, record the decision"),
    "h_inceleyici": m("yöneticinin seçimi; yoksa görevdeki inceleyici:, yoksa matrisin ilk sırası",
                      "manager's choice; else the task's reviewer:, else the first in the matrix"),
    "h_iptal": m("altyapı hatasıyla boş geçen son turu sayımdan düş", "drop the last round lost to an infrastructure error"),
    "h_yonlendirme": m("iş türü → işçi tablosunu göster/değiştir", "show/change the task type → worker table"),
    "h_durum": m("görevlerin aşaması, turları, kararları", "stage, rounds and decisions of tasks"),
    "h_json": m("ham JSON olarak yaz", "print raw JSON"),
    "h_sina": m("abonelikleri ve agy izin kapısını sına", "check subscriptions and the agy permission gate"),
}
