#!/usr/bin/env python3
"""Atölye aracını dağıtım zip'ine paketler.

  python paketle.py [--cikti klasor]     # varsayılan: bu klasörün yanındaki dist/

Zip'in içinde tek bir `atolye/` klasörü olur; açınca kur.bat ve KILAVUZ.md hazırdır.
"""

import argparse
import re
import sys
import zipfile
from pathlib import Path

ARAC = Path(__file__).resolve().parent
HARIC = re.compile(r"(__pycache__|\.pyc$|\.atolye\.tmp$|^dist$)")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description="Atölye paketleyici")
    p.add_argument("--cikti", default=str(ARAC.parent / "dist"))
    args = p.parse_args()

    surum = re.search(r'^SURUM = "([^"]+)"', (ARAC / "dagitici.py").read_text(encoding="utf-8"), re.M).group(1)
    for gerekli in ("dagitici.py", "izin_denetci.py", "kur.py", "kur.bat", "kurulum.py", "kurulum.bat", "KILAVUZ.md", "README.md", "KURULUM_AJANI.md", "ajanlar/atolye-kurulum.md",
                    "sablonlar/AGENTS.md", "sablonlar/tasks.json"):
        if not (ARAC / gerekli).exists():
            sys.exit(f"Eksik dosya: {gerekli}")

    cikti = Path(args.cikti)
    cikti.mkdir(parents=True, exist_ok=True)
    zip_yolu = cikti / f"atolye-{surum}.zip"
    dosyalar = sorted(y for y in ARAC.rglob("*")
                      if y.is_file() and not any(HARIC.search(parca) for parca in y.relative_to(ARAC).parts))
    with zipfile.ZipFile(zip_yolu, "w", zipfile.ZIP_DEFLATED) as z:
        for y in dosyalar:
            z.write(y, Path("atolye") / y.relative_to(ARAC))
    print(f"{zip_yolu}  ({len(dosyalar)} dosya, {zip_yolu.stat().st_size // 1024} KB)")
    for y in dosyalar:
        print(f"  atolye/{y.relative_to(ARAC).as_posix()}")


if __name__ == "__main__":
    main()
