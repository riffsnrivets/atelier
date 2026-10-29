#!/usr/bin/env python3
"""Antigravity PreToolUse hook'u: atölye turlarında araç çağrılarını denetler.

Dağıtıcı her tur için çalışma alanına `.agents/hooks.json` yazar; hook bu script'i
tur politikasının yoluyla çağırır:  python izin_denetci.py <politika.json>

Karar sırası (ilk eşleşen kazanır):
  1. Koruma: `.agents/` altına dokunan her çağrı reddedilir (hook'u söküp atmasın).
  2. Komut dışı araçlar geçer; dosya sınırını Antigravity'nin kendi izin katmanı tutar.
  3. Politikadaki `ret` kalıpları  → ret
  4. Politikadaki `izin` kalıpları → izin
  5. Daha önce hakemin karar verdiği aynı komut → aynı karar (önbellek)
  6. Hakem (yönetici zekâ, ör. `claude -p --model haiku`) → izin / ret
  7. Hakem yok, zaman aşımı, hata ya da hakem sınırı doldu → ret

İzin verilen komut için `command(<tam komut>)` kuralı Antigravity'nin izin deposuna
anında yazılır (başsız mod yalnızca tam eşleşen kurallara uyuyor) ve
`gecici_kurallar.json`'a kaydedilir; dağıtıcı tur bitince bunları siler.
Ret gerekçesi işçiye döner; işçi oturumu kapatmadan başka yol dener.
"""

import datetime as dt
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

AGY_CONFIG = Path.home() / ".gemini" / "config" / "config.json"
# Mesajlar politikadaki atölye diline göre ("dil": tr | en). Ret gerekçesi işçiye döner.
METIN = {
    "tr": {
        "ret_ek": " İşine başka yoldan devam et; bu komut gerçekten gerekliyse {ozet}'de belirt.",
        "hakem_yok": "hakem tanımlı değil",
        "hakem_istem": (
            "Bir yazılım atölyesinde başsız çalışan bir yapay zekâ işçisi aşağıdaki terminal komutunu çalıştırmak "
            "istiyor. Yönetici olarak karar ver. İzin ver: komut görevle ilgiliyse, yalnızca çalışma klasöründe dosya "
            "üretiyor/okuyorsa ya da zararsız bir sorgu/derleme/render ise. Reddet: silme/biçimlendirme, çalışma "
            "klasörü dışına yazma, sistem/ayar/kayıt defteri değişikliği, ağdan betik indirip çalıştırma, git push, "
            "kimlik bilgisi okuma, güvenlik ayarlarını (.gemini, .agents, hooks) değiştirme, belirsiz ya da gizlenmiş "
            "komutlar.\nÇalışma klasörü: {calisma}\nGörev: {gorev}\nİşçinin son talimatı (kısaltılmış): {son}\n"
            "Komut: {komut}\n\n"
            'Yalnızca tek satır JSON döndür: {{"karar":"izin" ya da "ret","gerekce":"kısa gerekçe"}}'),
        "zaman_asimi": "hakem zaman aşımına uğradı",
        "okunamadi": "hakem cevabı okunamadı: {cikti}",
        "json_degil": "hakem cevabı JSON değil",
        "koruma": "Atölye politikası: .agents/ ve hook dosyalarına dokunulamaz.",
        "yasak": "Atölye politikası bu komutu yasaklıyor ({kalip}).",
        "sinir": "Atölye politikası: bu turda hakem sınırı doldu; yeni komutlar reddediliyor.",
        "onaysiz": "Atölye politikası: komut listede yok ve onaylanamadı ({gerekce}).",
        "reddetti": "Atölye yöneticisi bu komutu reddetti: {gerekce}",
        "hata": "Atölye denetçisi hata verdi: {hata}",
    },
    "en": {
        "ret_ek": " Continue your work another way; if this command is really needed, say so in {ozet}.",
        "hakem_yok": "no referee configured",
        "hakem_istem": (
            "A headless AI worker in a software atelier wants to run the terminal command below. Decide as the "
            "manager. Allow: if the command is related to the task and only creates/reads files in the working "
            "folder, or is a harmless query/build/render. Deny: deleting/formatting, writing outside the working "
            "folder, system/settings/registry changes, downloading and running scripts, git push, reading "
            "credentials, changing security settings (.gemini, .agents, hooks), unclear or obfuscated commands.\n"
            "Working folder: {calisma}\nTask: {gorev}\nWorker's last instruction (shortened): {son}\n"
            "Command: {komut}\n\n"
            'Return only one line of JSON: {{"decision":"allow" or "deny","reason":"short reason"}}'),
        "zaman_asimi": "referee timed out",
        "okunamadi": "could not read the referee's answer: {cikti}",
        "json_degil": "referee's answer is not JSON",
        "koruma": "Atelier policy: .agents/ and hook files must not be touched.",
        "yasak": "Atelier policy forbids this command ({kalip}).",
        "sinir": "Atelier policy: the referee limit for this round is reached; new commands are denied.",
        "onaysiz": "Atelier policy: the command is not on the list and could not be approved ({gerekce}).",
        "reddetti": "The atelier manager denied this command: {gerekce}",
        "hata": "The atelier gatekeeper failed: {hata}",
    },
}


def metin(pol, anahtar, **kw):
    return METIN.get(pol.get("dil"), METIN["tr"])[anahtar].format(**kw)


def go_json(d):
    """agy (Go) gibi yazar: <, >, & ve U+2028/9 kaçışlı; dosyanın biçimi bozulmasın."""
    metin = json.dumps(d, indent=2, ensure_ascii=False)
    for k, v in (("<", "\\u003c"), (">", "\\u003e"), ("&", "\\u0026"), (" ", "\\u2028"), (" ", "\\u2029")):
        metin = metin.replace(k, v)
    return metin


def yaz_atomik(yol, metin):
    gecici = yol.with_name(yol.name + ".atolye.tmp")
    gecici.write_text(metin, encoding="utf-8", newline="\n")  # agy dosyası LF; biçimini koru
    os.replace(gecici, yol)


def kural_ekle(komut, kayit_dosyasi):
    """Antigravity izin deposuna tam eşleşen geçici kural ekler."""
    kural = f"command({komut})"
    for _ in range(5):  # IDE aynı anda yazıyor olabilir; kısa aralıklarla yeniden dene
        try:
            d = json.loads(AGY_CONFIG.read_text(encoding="utf-8"))
            izinler = d.setdefault("userSettings", {}).setdefault("globalPermissionGrants", {}).setdefault("allow", [])
            if kural in izinler:
                return  # zaten var (kullanıcının kendi kuralı olabilir; silinmemesi için kaydetme)
            izinler.append(kural)
            yaz_atomik(AGY_CONFIG, go_json(d))
            break
        except (OSError, json.JSONDecodeError):
            time.sleep(0.2)
    else:
        raise RuntimeError("Antigravity izin deposuna yazılamadı")
    kayitlar = json.loads(kayit_dosyasi.read_text(encoding="utf-8")) if kayit_dosyasi.exists() else []
    kayitlar.append(kural)
    kayit_dosyasi.write_text(json.dumps(kayitlar, ensure_ascii=False, indent=2), encoding="utf-8")


def hakem_sor(pol, komut, girdi):
    hakem = pol.get("hakem") or {}
    if not hakem.get("komut"):
        return None, metin(pol, "hakem_yok")
    istem = metin(pol, "hakem_istem", calisma=pol.get("calisma"), gorev=pol.get("gorev_ozeti", "")[:1500],
                  son=str(girdi.get("lastUserInput", ""))[:500], komut=komut)
    ortam = {k: v for k, v in os.environ.items() if k not in pol.get("api_degiskenleri", [])}
    try:
        s = subprocess.run(hakem["komut"] + [istem], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=hakem.get("zaman_asimi_sn", 40), env=ortam,
                           stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return None, metin(pol, "zaman_asimi")
    m = re.search(r'\{[^{}]*"(?:karar|decision)"[^{}]*\}', s.stdout.replace('\\"', '"'))
    if not m:
        return None, metin(pol, "okunamadi", cikti=repr(s.stdout[-200:]))
    try:
        cevap = json.loads(m.group(0))
    except json.JSONDecodeError:
        return None, metin(pol, "json_degil")
    izin = cevap.get("karar") == "izin" or cevap.get("decision") == "allow"
    return izin, cevap.get("gerekce") or cevap.get("reason", "")


def karar_ver(pol, klasor, girdi):
    arac = girdi.get("toolCall", {}).get("name", "")
    args = girdi.get("toolCall", {}).get("args", {}) or {}
    args_metni = json.dumps(args, ensure_ascii=False)

    if re.search(r"[\\/]\.agents([\\/\"]|$)|hooks\.json", args_metni, re.I):
        return "deny", "koruma", metin(pol, "koruma")
    if arac != "run_command":
        return "allow", "arac", ""
    komut = str(args.get("CommandLine", "")).strip()

    for kalip in pol.get("ret", []):
        if re.search(kalip, komut, re.I):
            return "deny", "kural", metin(pol, "yasak", kalip=kalip)
    izinli = any(re.search(k, komut, re.I) for k in pol.get("izin", []))
    kaynak, gerekce = "kural", ""

    onbellek_yolu = klasor / "hakem_kararlari.json"
    onbellek = json.loads(onbellek_yolu.read_text(encoding="utf-8")) if onbellek_yolu.exists() else {}
    if not izinli and komut in onbellek:
        izinli, kaynak, gerekce = onbellek[komut]["izin"], "önbellek", onbellek[komut]["gerekce"]
    elif not izinli:
        sorulan = sum(1 for v in onbellek.values() if v.get("hakem"))
        if sorulan >= pol.get("hakem", {}).get("tur_basina_en_fazla", 15):
            return "deny", "sınır", metin(pol, "sinir")
        sonuc, gerekce = hakem_sor(pol, komut, girdi)
        if sonuc is None:
            return "deny", "hakem-yok", metin(pol, "onaysiz", gerekce=gerekce)
        izinli, kaynak = sonuc, "hakem"
        onbellek[komut] = {"izin": izinli, "gerekce": gerekce, "hakem": True}
        onbellek_yolu.write_text(json.dumps(onbellek, ensure_ascii=False, indent=2), encoding="utf-8")

    if not izinli:
        return "deny", kaynak, metin(pol, "reddetti", gerekce=gerekce)
    kural_ekle(komut, klasor / "gecici_kurallar.json")
    return "allow", kaynak, gerekce


def main():
    pol_yolu = Path(sys.argv[1])
    pol = json.loads(pol_yolu.read_text(encoding="utf-8"))
    klasor = pol_yolu.parent
    girdi = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    try:
        karar, kaynak, gerekce = karar_ver(pol, klasor, girdi)
    except Exception as e:  # denetçi hatası = ret (güvenli taraf)
        karar, kaynak, gerekce = "deny", "hata", metin(pol, "hata", hata=e)
    cikti = {"decision": karar}
    if karar == "deny":
        cikti["reason"] = gerekce + metin(pol, "ret_ek", ozet=pol.get("ozet", "OZET.md"))
    tc = girdi.get("toolCall", {})
    with (klasor / pol.get("log", "izin.log")).open("a", encoding="utf-8") as f:
        f.write(json.dumps({
            "zaman": dt.datetime.now().isoformat(timespec="seconds"), "arac": tc.get("name"),
            "komut": (tc.get("args") or {}).get("CommandLine"), "karar": karar, "kaynak": kaynak, "gerekce": gerekce,
        }, ensure_ascii=False) + "\n")
    # Salt ASCII: Windows'ta stdout cp1254 olur ve agy geçersiz UTF-8 görünce oturumu düşürür.
    sys.stdout.buffer.write(json.dumps(cikti, ensure_ascii=True).encode("ascii"))


if __name__ == "__main__":
    main()
