# Atelier (Atölye)

**English** · [Türkçe](#türkçe)

A task dispatcher where Claude manages, and Codex, Antigravity and Claude work as workers and cross-review each other. Every tool runs on its own subscription; no API keys are used. Works for any project: code, games, documents, research, 3D.

## Quick start

1. Put this folder somewhere permanent (e.g. `C:\Tools\atelier`) and **double-click `kurulum.bat`**. The setup wizard asks for the language and tools, installs what is missing (with your approval), sets up task routing and writes the `atelier` command. Terminal instead: `kurulum.bat --console`.
2. `atelier check`: tests the subscriptions and the Antigravity permission gate.
3. In a project folder: `atelier init` turns it into an atelier (guide, rules, VS Code tasks) and commits the setup.
4. `atelier new "Title" --type code`, edit the task file, `atelier run task-001`, `atelier review task-001`.

**Full guide: [GUIDE.md](GUIDE.md)** (flow, task file, commands, review matrix, security, troubleshooting).

| File | What it does |
| --- | --- |
| `kurulum.bat`, `kurulum_gui.py`, `kurulum.py` | Setup: wizard window / console, tool checks, installs, routing |
| `kur.bat`, `kur.py` | Minimal install: checks and the `atelier`/`atolye` command |
| `dagitici.py`, `dil.py` | The `atelier` command itself and its language layer |
| `izin_denetci.py` | Permission gate (hook) for Antigravity commands |
| `sablonlar/en`, `sablonlar/tr` | `AGENTS.md` (agent rules + manager guide) and VS Code tasks put into each atelier |
| `GUIDE.md`, `KILAVUZ.md` | The guide in English / Turkish |
| `SETUP_AGENT.md`, `KURULUM_AJANI.md`, `ajanlar/` | Instructions for an AI doing the setup; Claude Code subagent |
| `paketle.py` | Builds the distribution zip from this folder |

---

## Türkçe

Claude'un yönettiği, Codex, Antigravity ve Claude'un işçi olarak çalışıp birbirini çapraz incelediği görev dağıtıcısı. Her araç kendi aboneliğiyle çalışır, API anahtarı kullanılmaz. Her türlü projede kullanılır: kod, oyun, belge, araştırma, 3B.

## Hızlı başlangıç

1. Bu klasörü kalıcı bir yere koy (ör. `C:\Araclar\atelier`) ve **`kurulum.bat`'a çift tıkla**. Sihirbaz dili ve araçları sorar, eksikleri (onayınla) kurar, iş yönlendirmesini ayarlar ve `atelier`/`atolye` komutunu yazar. Terminalden: `kurulum.bat --konsol`.
2. `atolye sina`: abonelikleri ve Antigravity izin kapısını sınar.
3. Proje klasöründe `atolye kur`: klasörü atölyeye çevirir (kılavuz, kurallar, VS Code görevleri) ve kurulumu commit eder.
4. `atolye yeni "Başlık" --tur kod`, görev dosyasını düzenle, `atolye calistir gorev-001`, `atolye incele gorev-001`.

**Ayrıntılı anlatım: [KILAVUZ.md](KILAVUZ.md).** Komutlar iki dilde de çalışır (`atolye yeni` = `atelier new`).
