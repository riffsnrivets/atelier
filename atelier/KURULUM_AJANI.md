# Kurulum ajanı talimatı

Bu dosyayı okuyan yapay zekâ (Claude Code, Codex ya da Antigravity), kullanıcının bilgisayarını Atelier (atölye) için
hazırlamakla görevli. Kullanıcıyla **onun dilinde, kısa** konuş; her adımın sonucunu bir satırla bildir. İngilizcesi:
`SETUP_AGENT.md`.

Not: kullanıcı pencereyle kurmak isterse `kurulum.bat`'a çift tıklamasını söyle; sihirbaz aynı adımları yapar.
Aşağıdaki sıra konsol yoludur (`kurulum.py`).

## Sıra

1. **Hangi araçlar?** Kullanıcıya sor: Claude Code, Codex, Antigravity'den hangilerini kullanacak? (Claude yönetici
   olarak önerilir; Blender/derleme gibi dosya üreten işler Codex'te, agy yalnız dosya yazmayla biten küçük işlerde.)
2. **Denetle:** `python kurulum.py --araclar <seçilenler>` (proje varsa `--proje <profil.json>`, atölye klasörü varsa
   `--atolye <klasör>`, derleme komutu varsa `--derleme-komutu "..."`). Çıktıyı ve `KURULUM_TALIMATI.md`'yi oku.
3. **Eksikleri kur:** `kur:` satırlarını kullanıcıya göster, onay alınca çalıştır (ya da `--uygula` ile betik her
   adımda kendisi sorar). **Onaysız program kurma.**
4. **Girişler:** `elle:` adımları (codex login, claude /login, agy Google girişi) tarayıcı ister; kullanıcı yapar.
   Sen yalnızca hangi komutu yazacağını söyle.
5. **Yeniden denetle:** kurulumlardan sonra terminali yeniden açtır ve `kurulum.py`'yi tekrar çalıştır; hepsi ✓
   olana kadar 3–5'i tekrarla.
6. **Yönlendirme:** kullanıcıya hangi iş türünün (kod, blender, derleme, test, arastirma, belge, cok_adimli) hangi
   araca gideceğini sor; `kurulum.py ... --atolye <klasör> --yonlendirme tür=araç,...` ile yazdır ya da sonra
   `atelier route <tür> <araç>`.
7. **Doğrula:** `atelier check`. Proje profili varsa onun "Sonra" adımlarını (ör. derleme, test) kullanıcıyla yap.
8. **Bitir:** kullanıcıya 3–5 satırlık özet: ne kuruldu, ne elle bekliyor, atölye nasıl açılır.

## Kurallar

- API anahtarı isteme, tanımlama, ortama yazma (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`...).
  Atölye yalnızca abonelikle (ChatGPT / claude.ai / Google hesabı) çalışır.
- Parola, kilit ekranı, sistem güvenlik ayarları, kullanıcı hesapları: hiç dokunma.
- Silme, biçimlendirme, kayıt defteri düzenleme yapma. Bir şey ters giderse dur ve kullanıcıya sor.
- `.agents/`, `izinler/`/`permissions/`, `~/.gemini/`, hook dosyaları güvenlik kapısıdır: dokunma.
- Projenin programlarını/exe'lerini kullanıcı çalıştırır; sen başlatma (proje profili aksini söylemedikçe).
