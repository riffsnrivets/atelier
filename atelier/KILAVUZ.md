# Atelier (Atölye) Kılavuzu

Atelier, birkaç yapay zekâyı tek bir klasör üzerinden birlikte çalıştıran bir görev dağıtıcısıdır. **Claude yöneticidir**: görevi yazar, işçiyi seçer, incelemeyi yönetir, karar verir. **Codex, Antigravity (agy) ve Claude işçidir**: kod yazar, araştırır, program çalıştırır. İşler **çapraz incelenir**: kimse kendi işini notlamaz. Hepsi kendi **aboneliğiyle** çalışır; API anahtarı kullanılmaz. Her türlü projede kullanılır: yazılım, oyun, belge, araştırma, 3B model...

Bu kılavuz paketle birlikte gelir ve `atolye kur` ile her Türkçe atölyeye `ATOLYE_KILAVUZU.md` adıyla kopyalanır. İngilizcesi: `GUIDE.md`.

Komut iki adla kurulur: `atelier` ve `atolye` (aynı program). Alt komutlar da iki dilde çalışır: `atolye yeni` = `atelier new`.

---

## 1. Akış

```
 Yönetici (Claude)                 Dağıtıcı (atolye)                        İşçi / İnceleyici
 ─────────────────                 ─────────────────                        ─────────────────
 gorevler/gorev-NNN.md yazar  ──►  atolye calistir gorev-NNN
                                     • çalışma kopyası: ciktilar/.../tur-N/
                                     • abonelik denetimi, izin kapısı  ──►  işçi çalışır, OZET.md yazar
                                     • derleme, diff, araç kaydı       ◄──
                                   atolye incele gorev-NNN --inceleyici X
                                     • çıktının kopyası + görev        ──►  inceleyici INCELEME.md yazar
                                     • "Karar:" satırını okur          ◄──
          GECTI ─────────────────►   görev kapanır
          DUZELT ── düzeltme ────►   sonraki tur (en fazla tur_siniri)
          3 turda geçmedi ───────►   "takıldı": karar kullanıcıya sorulur
```

Aşamalar: `bekliyor → işçide → incelemede → kapandı | takıldı`.

---

## 2. Kurulum

### Yeni bilgisayar

**Kolay yol: `kurulum.bat`'a çift tıkla.** Python yoksa izin isteyip kurar, sonra pencereli kurulum sihirbazını açar:

1. **Dil**: Türkçe / English.
2. **Araçlar**: Claude Code, Codex, Antigravity'den hangilerini kullanacaksın. Her birinin kurulu ve giriş yapılmış olup olmadığını gösterir.
3. **İş yönlendirmesi**: hangi iş türü hangi araca gitsin (§10b).
4. **Atölye klasörü** (isteğe bağlı): bir klasörü hemen atölyeye çevirir. İstersen derleme komutu ve proje profili de verilir.
5. **Kur**: eksik bileşenleri gösterir, onayladıklarını kurar (`winget`, `npm`), `atelier` komutunu yazar, yönlendirmeyi kaydeder. Giriş adımları (codex login, claude, agy) tarayıcı ister; sihirbaz hangi komutu yazacağını söyler.

Terminal tercih edersen: `kurulum.bat --konsol` (ya da `py -3 kurulum.py`). Aynı adımları sorar; `--araclar claude,codex --yonlendirme blender=codex --atolye C:/Proje --uygula` gibi seçeneklerle sorusuz da çalışır. Sonunda sana özel `KURULUM_TALIMATI.md` yazar. Bir yapay zekâya yaptırmak için `KURULUM_AJANI.md`'yi ona ver; Claude seçiliyse kurulum onu Claude Code'a `atolye-kurulum` alt ajanı olarak da ekler.

Projeye özgü adımlar (derleyici, kaynak deposu, veri dosyaları) için **proje profili**: `--proje profil.json`. Biçim `kurulum.py`'nin başındaki açıklamada; `{PROFIL}`, `{ATOLYE}`, `{PYTHON}` yer tutucuları kullanılabilir.

Elle yol: klasörü kalıcı bir yere koy, `kur.bat`'ı çalıştır (Python ve git'i denetler, araçların giriş durumunu yazar, `atelier`/`atolye` komutunu `~/.local/bin` altına kurar), sonra `atolye sina`.

Ön koşullar:

| Araç | Kurulum | Giriş |
| --- | --- | --- |
| Python 3.10+ | python.org ya da `winget install Python.Python.3.12` | — |
| git | git-scm.com | `git config --global user.name/user.email` (kurulum commit'i için) |
| Codex CLI | `npm i -g @openai/codex` | `codex login` → ChatGPT hesabı |
| Antigravity CLI (`agy`) | Antigravity kurulumu | Google hesabı |
| Claude Code (`claude`) | claude.com/claude-code | `claude` → claude.ai hesabı |

Kullanmayacağın işçiyi kurmak zorunda değilsin. Ancak Claude, Antigravity'nin izin hakemi olarak da kullanılır.

### Yeni atölye klasörü

```
cd C:\Proje
atolye kur [--atolye-dili tr|en] [--derleme-komutu "npm run build"] [--commit-yok]
```

Oluşturur: `gorevler/`, `ciktilar/`, `geribildirim/`, `ayarlar.json`, `.gitignore`, `AGENTS.md` (+ `CLAUDE.md`, `GEMINI.md` yönlendirmeleri), `ATOLYE_KILAVUZU.md`, `.vscode/tasks.json`. İngilizce atölyede adlar İngilizcedir (§12). Var olan dosyalara dokunmaz. Sonunda yalnızca bu dosyaları commit eder: klasör depo değilse `git init` yapar, senin diğer değişikliklerine dokunmaz, `--commit-yok` ile kapatılır.

Aracın kendisini taşırsan `kur.bat`'ı yeniden çalıştır. Atölye klasörlerini serbestçe taşıyabilirsin.

---

## 3. İlk görev: adım adım

```
atolye yeni "Giriş sayfasına şifre sıfırlama bağlantısı" --tur kod --baz "C:/Proje/web"
```

`gorevler/gorev-001.md` iskeletini düzenle: hedef, **ölçülebilir** kabul kriterleri, kapsam (Dokunma / Koru). Sonra:

```
atolye calistir gorev-001                    # işçi çalışır (Codex ~2-10 dk, agy ~5-12 dk)
atolye incele gorev-001 --inceleyici claude  # inceleme + karar otomatik işlenir
atolye durum
```

DÜZELT çıkarsa `geribildirim/gorev-001-tur-1.md`'yi oku. İstersen `geribildirim/gorev-001-tur-1-duzeltme.md` dosyasına başarısız kriterleri hedefleyen kısa bir talimat yaz (varsa işçiye bu verilir). Sonra yine `atolye calistir gorev-001`.

---

## 4. Görev dosyası

```
---
isci: codex            # codex | agy | claude
tur_siniri: 3
baz: C:/Proje/src      # varsa her tur bu klasörün kopyasında çalışılır (.git hariç), diff alınır
derleme: evet          # tur sonunda derleme komutu çalışır
derleme_komutu: npm run build    # çalışma kopyasında çalışır; yoksa ayarlar.json → derleme_komutu
derleme_cikti: dist/app.js       # isteğe bağlı: derlemeden sonra var olması gereken dosya
baglam: C:/a/*.md; C:/b/not.md   # baz'sız görevde işçiye kopyalanacak okuma dosyaları
izin: ^blender\b.* ;; ^python\s+render\.py$   # agy için ek komut izni (regex, ";;" ile ayrılır)
inceleyici: claude     # varsayılan inceleyici (matrise uymalı)
goruntuler: *.png      # inceleyiciye görüntü olarak verilecek çıktılar
model: gpt-6-mini      # isteğe bağlı: bu görevde işçi modeli (codex: -m, claude: --model)
efor: low              # isteğe bağlı: Codex düşünme seviyesi minimal|low|medium|high|xhigh
inceleme_efor: low     # isteğe bağlı: Codex inceleyicinin düşünme seviyesi
is_turu: kod           # `yeni --tur` ile yazılır (bilgi amaçlı)
sure_dk: 45            # isteğe bağlı: tur/inceleme üst sınırı, dakika (zaman_asimi_sn'yi ezer)
---

# Başlık
## Hedef
## Kabul kriterleri
1. ...   (her biri doğrulanabilir: derlenir mi, şu çıktıyı verir mi, şu kaynakla doğrulanır mı)
## Kapsam
- Dokunma: ...
- Koru: ...
```

İngilizce başlık anahtarları da her atölyede geçerlidir (`worker`, `rounds`, `base`, `build`, `build_cmd`...).

**Derleme**: `derleme: evet` iken dağıtıcı derleme komutunu çalışma kopyasında kabuk komutu olarak çalıştırır, çıktıyı `derleme.log`'a yazar. Çıkış kodu 0 ise (ve `derleme_cikti` verildiyse dosya varsa) `derlendi: true`. Uyarı/hata satırları sayılır. QuakeC hazır ayarı: `fteqcc` (ayar) ya da `derleyici:` (görev) verilirse FTEQCC çalışma kopyasının kökündeki `progs.src` ile çalıştırılır ve çıktı dosyası denetlenir.

İyi kabul kriteri örnekleri: "`npm test` 0 hatayla geçer", "aynı kayıt iki kez eklenmez", "her iddianın yanında açılmış bir sayfanın URL'si var", "en fazla 1500 kelime".

İpucu: Antigravity başsız modda çalışma klasörü dışını **okuyamaz**. Okuması gereken dosyaları `baglam:` ile ver. Klasörü listeleyemeyebilir; düzeltme talimatında dosya adlarını tek tek yaz.

---

## 5. Komutlar

| Komut (Türkçe \| İngilizce) | Ne yapar |
| --- | --- |
| `kur` \| `init` `[--atolye-dili tr\|en] [--derleme-komutu K] [--fteqcc yol] [--commit-yok]` | Bulunulan klasörü atölyeye çevirir |
| `sina` \| `check` | Abonelikleri ve agy izin kapısını sınar |
| `yeni` \| `new` `"Başlık" [--tur T] [--isci X] [--baz yol] [--tur-siniri N]` | Görev iskeleti açar; işçi `--isci`, yoksa `--tur`'un yönlendirmesi, yoksa `varsayilan_isci` |
| `yonlendirme` \| `route` `[tür [işçi]]` | İş türü → işçi tablosunu gösterir / değiştirir (§10b) |
| `calistir` \| `run` `gorev-NNN [--sure DK] [--saat HH:MM \| --sonra DK] [--kota-bekle [N]]` | Sıradaki turu işçiye yaptırır; zamanlayıcı §11b |
| `incele` \| `review` `gorev-NNN [--inceleyici X] [--sure DK]` | İnceletir, kararı işler |
| `karar` \| `decide` `gorev-NNN GECTI\|DUZELT [--kim ad]` | Kararı elle işler (inceleme notu mevcut olmalı; PASS/FIX da olur) |
| `iptal` \| `cancel` `gorev-NNN "neden"` | Altyapı hatasıyla boş geçen turu sayımdan düşer |
| `durum` \| `status` `[gorev-NNN] [--json]` | Görev tablosu (aşama, tur, işçi); `--json` ham kayıt |
| `--kok yol <komut>` | Başka bir atölyede çalıştır (ya da `ATELIER_ROOT` ortam değişkeni) |
| `--lang tr\|en <komut>` | Arayüz dilini bu komut için seç (ya da `ATELIER_LANG`) |

Seçeneklerin İngilizce adları da vardır: `--worker`, `--type`, `--base`, `--rounds`, `--minutes`, `--at`, `--after`, `--wait-quota`, `--reviewer`, `--by`, `--root`, `--no-commit`, `--build-cmd`.

Atölye kökü, çalıştığın klasörden yukarı doğru `ayarlar.json` ya da `atelier.json` aranarak bulunur. Alt klasörlerden de çalışır.

---

## 6. İnceleme matrisi

| İşi yapan ↓ / İnceleyen → | Codex | Claude | Antigravity |
| --- | --- | --- | --- |
| Antigravity | ✓ | ✓ | — |
| Codex | — | ✓ | — |
| Claude | ✓ | — | — |

`ayarlar.json` → `inceleme_matrisi`. Matris dışı bir çifti dağıtıcı reddeder. Hangi inceleyiciyi seçeceğine yönetici karar verir. Kaba kural: rutin ve kod işlerinde Codex (Claude kotasını korur), kaynak doğrulama gerektiren, son tur ya da önemli işlerde Claude (`inceleme_model`, varsayılan opus).

---

## 7. Güvenlik ve izinler

**Abonelik koruması**: işçilere geçen ortamdan `OPENAI_API_KEY`, `CODEX_API_KEY`, `GEMINI_API_KEY`, `GOOGLE_API_KEY`, `ANTHROPIC_API_KEY` ve Vertex değişkenleri silinir.
- Codex: başlamadan `codex login status` içinde "ChatGPT" aranır.
- Claude: `claude auth status` → `authMethod: claude.ai` olmalı.
- Antigravity: çalışırken log'daki `authMethod=consumer` izlenir; başka bir değer görülürse süreç kapatılır, hiç görülmezse tur "takıldı" sayılır.

**İşçilerin sınırları**:

| İşçi | Yazma | Komut |
| --- | --- | --- |
| Codex | `--sandbox workspace-write`: yalnızca tur klasörü | Sandbox içinde serbest |
| Claude | `--permission-mode auto`: Claude Code'un sınıflandırıcısı her aracı onaylar/reddeder | Bash, alt ajanlar, skill'ler dahil tam ajan |
| Antigravity | Kendi izin katmanı: yalnızca çalışma alanı | **İzin kapısı** (aşağıda) |

**Antigravity izin kapısı** (`izin_denetci.py`, `.agents/hooks.json` hook'u). Her komut sırayla şu adımlardan geçer:
1. `.agents/`, hook ve güvenlik dosyalarına dokunuyorsa → ret.
2. Ret kuralı eşleşirse (silme, kayıt defteri, ağdan indirme, `git push`...) → ret.
3. İzin kuralı eşleşirse (`echo`, `dir`, `blender -b`... ve görevin `izin:` alanı) → izin.
4. Bilinmeyen komut → **hakem** (`claude -p --model haiku`) görevi ve komutu görüp karar verir. Karar önbelleğe alınır; bir turda en fazla 15 soru sorulur.
5. Hakem yoksa, zaman aşımına uğrarsa ya da hata verirse → ret.

İzin verilen komut için tam o komuta özel geçici bir kural `~/.gemini/config/config.json` dosyasına yazılır ve tur bitince silinir. Ret gerekçesi işçiye atölye dilinde döner; işçi oturumu kapatmadan başka yol dener. Politika `izinler/` altında, işçinin erişemediği yerde durur. Kayıt `izin.log` dosyasındadır ve tur klasörüne de kopyalanır.

**Bekçi**: işçi `OZET.md`'yi (inceleyici `INCELEME.md`'yi) yazdıktan sonra klasör 90 sn değişmezse iş bitmiş sayılır ve süreç kapatılır (`bitis_sessizlik_sn`). Üst sınır 30 dk'dır (`zaman_asimi_sn`).

---

## 8. Klasör yapısı

```
atölye/
  gorevler/gorev-NNN.md                 görev
  ciktilar/gorev-NNN/tur-N/             işçi çıktısı + istem.txt, isci.log, araclar.log|izin.log, derleme.log, degisiklik.diff
  ciktilar/gorev-NNN/tur-N-inceleme-X/  inceleyicinin kopyası ve INCELEME.md
  ciktilar/gorev-NNN/tur-N-iptal-K/     iptal edilen (sayılmayan) tur; kota yüzünden düşenler tur-N-kota-K
  geribildirim/gorev-NNN-tur-N.md       inceleme notu
  geribildirim/gorev-NNN-tur-N-duzeltme.md  yöneticinin hedefli talimatı (varsa işçiye bu gider)
  izinler/gorev-NNN/tur-N/              agy politikası, izin.log, hakem kararları
  durum.json, gunluk.md                 yalnızca dağıtıcı yazar
  ayarlar.json                          atölye ayarları
```

Kurallar: `durum.json` ve `gunluk.md` elle düzenlenmez. Eski tur klasörleri değiştirilmez. Yöneticinin son dokunuşu `ciktilar/gorev-NNN/son/` ve `geribildirim/gorev-NNN-yonetici.md` olarak ayrıca kaydedilir.

---

## 9. VS Code ile

- Terminal → Run Task → "Atölye: durum / yeni görev / çalıştır / incele / karar / yönlendirme".
- Codex eklentisi, Antigravity ve Claude Code bu klasörde `AGENTS.md`'yi (Claude `CLAUDE.md` üzerinden) okur. Hangi dosyaya kim yazar, matris, abonelik şartı ve güvenlik dosyaları gibi kuralları oradan öğrenirler.

---

## 10. Ayarlar (`ayarlar.json`)

Yazılmayan her anahtar aracın varsayılanından gelir. İngilizce anahtarlar (`routing`, `build_cmd`, `review_matrix`...) da okunur.

| Anahtar | Varsayılan | Açıklama |
| --- | --- | --- |
| `dil` | sistem dili | Arayüz dili: `tr` \| `en` |
| `codex`, `agy`, `claude` | PATH'ten | Araç yolları |
| `derleme_komutu` | — | Varsayılan derleme komutu (§4) |
| `fteqcc` | — | QuakeC hazır ayarı: FTEQCC yolu |
| `claude_model` | `sonnet` | Claude işçinin modeli |
| `codex_model` | — | Codex işçi/inceleyici modeli; boşsa Codex'in kendi ayarı (`~/.codex/config.toml`) |
| `codex_efor` | — | Codex işçinin düşünme seviyesi (`minimal`…`xhigh`); boşsa Codex ayarı |
| `codex_inceleme_efor` | `low` | Codex inceleyicinin düşünme seviyesi |
| `inceleme_model` | `opus` | Claude inceleyicinin modeli |
| `inceleme_matrisi` | §6 | İşi yapan → inceleyebilecekler |
| `inceleme_haric` | `[]` | İnceleyiciye kopyalanmayacak büyük klasörler (glob), ör. `["oyun_verisi"]` |
| `yonlendirme` | §10b | İş türü → işçi |
| `varsayilan_isci` | `codex` | `--tur` ve `--isci` verilmezse |
| `zaman_asimi_sn` | 1800 | Tur üst sınırı (görevde `sure_dk:`, komutta `--sure` ezer) |
| `bitis_sessizlik_sn` | 90 | Bekçinin bitiş sessizliği |
| `izin` | araçta | agy izin/ret kalıpları ve hakem (`hakem.komut`, `zaman_asimi_sn`, `tur_basina_en_fazla`) |

### 10b. İş yönlendirmesi

Hangi işin hangi araca gideceğini **kullanıcı seçer**. Kurulum sihirbazı her tür için sorar (konsolda `kurulum.py --yonlendirme blender=codex,belge=claude`); sonra istediğin an:

```
atolye yonlendirme                 # tabloyu göster
atolye yonlendirme belge claude    # belge işleri artık Claude'a
atolye yonlendirme ses codex       # yeni tür ekle
atolye yeni "Kılıf sesi" --tur ses  # → codex
```

Varsayılan: kod, blender, derleme, test → codex; arastirma, belge → agy; cok_adimli → claude. agy atölyede komutla dosya üretemediği için komut isteyen türleri ona verme. Tek seferlik istisna için `--isci`.

---

## 11. Sorun giderme

| Belirti | Neden | Çözüm |
| --- | --- | --- |
| agy turu birkaç saniyede bitiyor, çıktı yok, `isci.log`'da "headless mode cannot prompt" | İzin kapısı devrede değil ya da agy sürümü değişti | `atolye sina`; hata sürerse `izinler/.../izin.log`'a bak |
| agy "invalid UTF-8" ile düşüyor | Hook çıktısında ASCII olmayan karakter | Denetçi çıktısı salt ASCII olmalı (araçta öyle); özel hakem komutunu kontrol et |
| İşçi "dosya yok" diyor ama var | agy klasör listeleyemiyor | Talimatta dosya adlarını tek tek yaz |
| Tur "takıldı: OZET.md yazmadı" | İşçi işi bitiremedi ya da izin reddiyle düştü | `isci.log`'a bak; altyapı hatasıysa `atolye iptal` + yeniden `calistir` |
| Derleme "başarılı" ama çıktı yok | Bazı derleyiciler hata verse de 0 döner | Görevde `derleme_cikti:` ver; dağıtıcı dosyanın varlığını da denetler |
| `atolye` / `atelier` bulunamıyor | `~/.local/bin` PATH'te değil ya da araç taşındı | `kur.bat`'ı yeniden çalıştır |
| Kurulum commit'i atlandı | git kimliği yok | `git config --global user.name/user.email`, sonra `atolye kur` |
| "X işini Y inceleyemez" | Matris dışı çift | Başka inceleyici seç ya da `inceleme_matrisi`'ni değiştir |
| Sihirbaz açılmıyor | Python'da tkinter yok | python.org kurulumunda "tcl/tk" seçili olmalı; ya da `kurulum.bat --konsol` |

### 11b. Kota, zamanlayıcı ve aynı anda çalışma

- **Model/efor**: kota çabuk bitiyorsa `ayarlar.json`'da `codex_efor` düşür ya da görev başına `efor:`/`model:` ver. Basit işler ve incelemeler `low` ile yeter; zor işlere `medium`/`high`.
- **Kota**: Codex "usage limit" verirse tur **otomatik olarak sayımdan düşer** (`tur-N-kota-K` klasörü, `iptal_turlar` kaydı, yenilenme saati `neden` alanında), görev `bekliyor`a döner. İnceleme kota yüzünden düşerse dağıtıcı bunu söyler; sonra yeniden `incele`.
- **Zamanlayıcı**: `calistir --sure 45` turun üst sınırını 45 dk yapar (görevde kalıcı: `sure_dk: 45`). `--saat 03:30` o saatte, `--sonra 90` 90 dk sonra başlatır (terminal açık kalmalı). `--kota-bekle` kota yüzünden düşen turu mesajdaki yenilenme saatinden 2 dk sonra yeniden dener (`--kota-bekle 3`: en fazla 3 kez). Birlikte: `atolye calistir gorev-009 --saat 18:00 --kota-bekle`.
- **Aynı anda çalışma**: durum dosyası her yazışta kilitlenir (`durum.lock`) ve yalnızca ilgili görevin kaydı güncellenir; paralel komutlar birbirinin kaydını silmez. Yeni görev numarası en büyük mevcut numaradan verilir.

---

## 12. Dil

İki ayrı dil vardır:

- **Arayüz dili** (ekrana yazılanlar, yardım): `--lang` > `ATELIER_LANG` > atölye ayarındaki `dil` > sistem dili.
- **Atölye dili** (klasör ve dosya adları, görev şablonu, işçilere ve inceleyicilere giden talimatlar, günlük): atölye kurulurken seçilir (`kur --atolye-dili en`, varsayılan arayüz dili) ve kökteki ayar dosyasından anlaşılır.

| Türkçe atölye | İngilizce atölye |
| --- | --- |
| `ayarlar.json`, `durum.json`, `gunluk.md` | `atelier.json`, `status.json`, `log.md` |
| `gorevler/gorev-001.md` | `tasks/task-001.md` |
| `ciktilar/gorev-001/tur-1/` | `outputs/task-001/round-1/` |
| `geribildirim/gorev-001-tur-1-duzeltme.md` | `feedback/task-001-round-1-fix.md` |
| `OZET.md`, `INCELEME.md` (`Karar: GECTI\|DUZELT`) | `SUMMARY.md`, `REVIEW.md` (`Decision: PASS\|FIX`) |
| `ATOLYE_KILAVUZU.md` | `ATELIER_GUIDE.md` |

Eski (1.0/1.1) atölyeler Türkçe atölye olarak aynen çalışır.

---

## 13. Sınırlar

- Windows'ta geliştirildi ve denendi. Linux/macOS için yedek yollar var ama denenmedi. Ret kuralları PowerShell/cmd komutlarına göredir.
- Antigravity entegrasyonu agy 1.4.7'deki davranışa dayanır: hook dosyasının yeri, izinlerin tam eşleşmesi, izin deposunun konumu. Güncellemeden sonra `atolye sina` çalıştır. Kapı bozulursa güvenli tarafta kalır: komutlar reddedilir.
- Codex'in giriş türü yalnızca başlangıçta denetlenir; ortamda API anahtarı bırakılmadığı için çalışırken API'ye geçemez.
- Görev dosyalarındaki mutlak yollar (`baz`, `baglam`, `derleyici`) makineye özgüdür; göreli yazılırsa atölye köküne göre çözülür.
