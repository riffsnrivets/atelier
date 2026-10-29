#!/usr/bin/env python3
"""Atelier aracını dağıtım zip'ine paketler.

  python paketle.py [--cikti klasor]     # varsayılan: bu klasörün yanındaki dist/

Zip'in içinde tek bir `atelier/` klasörü olur; açınca kurulum.bat, GUIDE.md ve KILAVUZ.md hazırdır.
"""

import argparse
import re
import sys
import zipfile
from pathlib import Path

ARAC = Path(__file__).resolve().parent
HARIC = re.compile(r"(__pycache__|\.pyc$|\.atolye\.tmp$|^dist$|^KURULUM_TALIMATI\.md$|^SETUP_INSTRUCTIONS\.md$)")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description="Atelier paketleyici / packager")
    p.add_argument("--cikti", default=str(ARAC.parent / "dist"))
    args = p.parse_args()

    surum = re.search(r'^SURUM = "([^"]+)"', (ARAC / "dagitici.py").read_text(encoding="utf-8"), re.M).group(1)
    for gerekli in ("dagitici.py", "dil.py", "izin_denetci.py", "kur.py", "kur.bat", "kurulum.py", "kurulum_gui.py",
                    "kurulum.bat", "KILAVUZ.md", "GUIDE.md", "README.md", "KURULUM_AJANI.md", "SETUP_AGENT.md",
                    "ajanlar/atolye-kurulum.md", "sablonlar/tr/AGENTS.md", "sablonlar/tr/tasks.json",
                    "sablonlar/en/AGENTS.md", "sablonlar/en/tasks.json"):
        if not (ARAC / gerekli).exists():
            sys.exit(f"Eksik dosya: {gerekli}")

    cikti = Path(args.cikti)
    cikti.mkdir(parents=True, exist_ok=True)
    zip_yolu = cikti / f"atelier-{surum}.zip"
    dosyalar = sorted(y for y in ARAC.rglob("*")
                      if y.is_file() and not any(HARIC.search(parca) for parca in y.relative_to(ARAC).parts))
    with zipfile.ZipFile(zip_yolu, "w", zipfile.ZIP_DEFLATED) as z:
        for y in dosyalar:
            z.write(y, Path("atelier") / y.relative_to(ARAC))
    print(f"{zip_yolu}  ({len(dosyalar)} dosya, {zip_yolu.stat().st_size // 1024} KB)")
    for y in dosyalar:
        print(f"  atelier/{y.relative_to(ARAC).as_posix()}")


if __name__ == "__main__":
    main()
