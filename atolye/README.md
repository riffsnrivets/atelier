# Atölye

Claude'un yönettiği, Codex, Antigravity ve Claude'un işçi olarak çalışıp birbirini çapraz incelediği görev dağıtıcısı. Her araç kendi aboneliğiyle çalışır, API anahtarı kullanılmaz.

## Hızlı başlangıç

1. Bu klasörü kalıcı bir yere koy (ör. `C:\Araclar\atolye`) ve `kur.bat`'ı çalıştır.
2. `atolye sina`: abonelikleri ve Antigravity izin kapısını sınar.
3. Proje klasöründe `atolye kur`: klasörü atölyeye çevirir, kılavuzu ve kuralları oraya koyar, kurulumu commit eder.
4. `atolye yeni "Başlık" --isci codex`, ardından görev dosyasını düzenle, `atolye calistir gorev-001`, `atolye incele gorev-001`.

**Ayrıntılı anlatım: [KILAVUZ.md](KILAVUZ.md)** (akış, görev dosyası, komutlar, inceleme matrisi, güvenlik, sorun giderme).

## Paket içeriği

| Dosya | Ne yapar |
| --- | --- |
| `KILAVUZ.md` | Aracın tam anlatımı; her atölyeye `ATOLYE_KILAVUZU.md` olarak kopyalanır |
| `kur.bat`, `kur.py` | Makine kurulumu: denetim, `atolye` komutu, isteğe bağlı atölye ve sınama |
| `dagitici.py` | `atolye` komutunun kendisi |
| `izin_denetci.py` | Antigravity komutları için izin kapısı (hook) |
| `sablonlar/` | Atölyeye konan `AGENTS.md` (ajan kuralları + yönetici yönergesi) ve VS Code görevleri |
| `paketle.py` | Bu klasörden dağıtım zip'i üretir |
