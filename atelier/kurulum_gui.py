#!/usr/bin/env python3
"""Atelier kurulum sihirbazı (pencere). kurulum.bat çift tıklanınca açılır; işi kurulum.py'deki adımlar yapar.

Sayfalar: dil → araçlar → iş yönlendirmesi → atölye klasörü → denetim ve kurulum → bitiş.
Program kurmadan önce her adım için onay sorar. Giriş (login) adımları tarayıcı istediği için elle yapılır.
"""

import queue
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

ARAC = Path(__file__).resolve().parent
sys.path.insert(0, str(ARAC))
import dil  # noqa: E402
import kur  # noqa: E402
import kurulum  # noqa: E402

m = dil.m
GM = {
    "baslik": m("Atelier kurulumu", "Atelier setup"),
    "geri": m("< Geri", "< Back"),
    "ileri": m("İleri >", "Next >"),
    "kapat": m("Kapat", "Close"),
    "bitir": m("Bitir", "Finish"),
    "p0_baslik": m("Atelier'e hoş geldin", "Welcome to Atelier"),
    "p0_metin": m("Atelier, Claude, Codex ve Antigravity'yi tek klasörde birlikte çalıştırır: Claude yönetir, "
                  "işçiler görevi yapar, işler çapraz incelenir. Her araç kendi aboneliğiyle çalışır; API anahtarı "
                  "gerekmez.\n\nBu sihirbaz bilgisayarı hazırlar: hangi araçları kullanacağını sorar, eksikleri "
                  "(onayınla) kurar, `atelier` komutunu yazar ve istersen bir klasörü atölyeye çevirir.",
                  "Atelier makes Claude, Codex and Antigravity work together in one folder: Claude manages, the "
                  "workers do the tasks and the work is cross-reviewed. Each tool runs on its own subscription; no "
                  "API key is needed.\n\nThis wizard prepares the computer: it asks which tools you will use, "
                  "installs what is missing (with your approval), writes the `atelier` command and can turn a "
                  "folder into an atelier."),
    "dil": m("Dil", "Language"),
    "p1_baslik": m("Hangi araçları kullanacaksın?", "Which tools will you use?"),
    "p1_metin": m("Claude yönetici olarak önerilir. Codex kod, Blender ve derleme gibi komut çalıştıran işler için "
                  "iyidir. Antigravity (agy) atölyede yalnız dosya yazmayla biten küçük işlere uygundur.",
                  "Claude is recommended as the manager. Codex is good for jobs that run commands: code, Blender, "
                  "builds. In the atelier Antigravity (agy) suits small jobs that end with writing files."),
    "denetleniyor": m("denetleniyor...", "checking..."),
    "kurulu_giris": m("kurulu, giriş yapılmış", "installed, signed in"),
    "kurulu_girissiz": m("kurulu, giriş gerekli", "installed, sign-in needed"),
    "kurulu_degil": m("kurulu değil", "not installed"),
    "en_az_bir": m("En az bir araç seç.", "Select at least one tool."),
    "p2_baslik": m("Hangi iş hangi araca gitsin?", "Which task goes to which tool?"),
    "p2_metin": m("`atelier new \"...\" --type <tür>` görevi buradaki araca verir. Sonra da `atelier route <tür> "
                  "<araç>` ile değiştirebilirsin.",
                  "`atelier new \"...\" --type <type>` gives the task to the tool chosen here. You can change it "
                  "later with `atelier route <type> <tool>`."),
    "agy_uyari": m("agy komut çalıştıramaz", "agy cannot run commands"),
    "yeni_tur": m("Yeni tür:", "New type:"),
    "ekle": m("Ekle", "Add"),
    "p3_baslik": m("Atölye klasörü (isteğe bağlı)", "Atelier folder (optional)"),
    "p3_metin": m("Bir proje klasörü seçersen atölyeye çevrilir: görev klasörleri, kurallar ve kılavuz eklenir, "
                  "var olan dosyalara dokunulmaz. Boş bırakırsan yalnız araçlar ve komut kurulur.",
                  "If you pick a project folder it becomes an atelier: task folders, rules and the guide are added; "
                  "existing files are not touched. Leave it empty to only install the tools and the command."),
    "klasor": m("Klasör", "Folder"),
    "gozat": m("Gözat...", "Browse..."),
    "atolye_dili": m("Atölye dili (klasör/dosya adları)", "Atelier language (folder/file names)"),
    "derleme": m("Derleme komutu (isteğe bağlı)", "Build command (optional)"),
    "derleme_ornek": m("ör. npm run build, make, dotnet build", "e.g. npm run build, make, dotnet build"),
    "profil": m("Proje profili (isteğe bağlı, .json)", "Project profile (optional, .json)"),
    "git_ad": m("git adı (eksikse)", "git name (if missing)"),
    "git_eposta": m("git e-postası (eksikse)", "git e-mail (if missing)"),
    "p4_baslik": m("Denetim ve kurulum", "Check and install"),
    "p4_metin": m("✓ hazır, ✗ eksik (zorunlu), - eksik (isteğe bağlı). \"Eksikleri kur\" her program için onay "
                  "sorar. Giriş adımlarını sen yaparsın: komut aşağıdaki listede yazar.",
                  "✓ ready, ✗ missing (required), - missing (optional). \"Install missing\" asks before each "
                  "program. You do the sign-in steps yourself: the command is shown in the list."),
    "sutun_adim": m("Adım", "Step"),
    "sutun_bilgi": m("Durum / ne yapmalı", "State / what to do"),
    "yeniden": m("Yeniden denetle", "Check again"),
    "eksikleri_kur": m("Eksikleri kur", "Install missing"),
    "kurulsun_mu": m("{ad} kurulsun mu?\n\n{komut}", "Install {ad}?\n\n{komut}"),
    "kuruluyor": m("kuruluyor: {ad}", "installing: {ad}"),
    "kurulacak_yok": m("Otomatik kurulabilecek eksik yok. Kalanlar elle yapılır (listede yazıyor).",
                       "Nothing left that can be installed automatically. The rest is manual (see the list)."),
    "kurulum_bitti": m("Kurulum adımları bitti. Yeni programlar için bazen oturumu kapatıp açmak gerekir.",
                       "Install steps finished. New programs sometimes need you to sign out and back in."),
    "p5_baslik": m("Son adım", "Final step"),
    "p5_metin": m("\"Kurulumu tamamla\" `atelier` komutunu yazar, seçtiysen klasörü atölyeye çevirir, yönlendirmeyi "
                  "kaydeder ve sana özel talimat dosyasını yazar.",
                  "\"Complete setup\" writes the `atelier` command, turns the chosen folder into an atelier, saves "
                  "the routing and writes your personal instructions file."),
    "tamamla": m("Kurulumu tamamla", "Complete setup"),
    "eksik_uyari": m("Zorunlu adımlardan {n} tanesi eksik. Yine de devam edilsin mi? (Eksikleri sonra da "
                     "tamamlayabilirsin.)", "{n} required steps are missing. Continue anyway? (You can complete "
                                            "them later.)"),
    "ozet_komut": m("✓ komut: {yol}", "✓ command: {yol}"),
    "ozet_path": m("! {klasor} PATH'te değil; yeni terminalde görünmezse oturumu kapatıp aç.",
                   "! {klasor} is not on PATH; if a new terminal cannot find it, sign out and back in."),
    "ozet_talimat": m("✓ talimat: {yol}", "✓ instructions: {yol}"),
    "ozet_elle": m("Elle yapılacaklar:", "Still to do by hand:"),
    "ozet_sonra": m("Sonra: yeni bir terminalde `atelier check`, ardından atölye klasöründe Claude Code'u aç.",
                    "Next: in a new terminal run `atelier check`, then open Claude Code in the atelier folder."),
    "hata": m("Hata", "Error"),
}


class Ceviri(dil.Ceviri):
    def __call__(self, anahtar, **kw):
        metin = GM[anahtar].get(self.dil) or GM[anahtar]["en"]
        return metin.format(**kw) if kw else metin


class Sihirbaz(tk.Tk):
    def __init__(self):
        super().__init__()
        self.t = Ceviri(kurulum.t.dil)
        self.geometry("760x560")
        self.minsize(640, 480)
        self.dil = tk.StringVar(value=self.t.dil)
        self.araclar = {a: tk.BooleanVar(value=True) for a in kurulum.ARACLAR}
        self.tablo = {}                      # tür → StringVar
        self.klasor = tk.StringVar()
        self.atolye_dili = tk.StringVar(value=self.t.dil)
        self.derleme = tk.StringVar()
        self.profil = tk.StringVar()
        self.git_ad = tk.StringVar()
        self.git_eposta = tk.StringVar()
        self.bolumler, self.notlar = [], []
        self.kuyruk = queue.Queue()
        self.mesgul = False
        self.sayfa = 0
        self.sayfalar = [self.s_hosgeldin, self.s_araclar, self.s_yonlendirme, self.s_atolye, self.s_denetim,
                         self.s_bitis]

        stil = ttk.Style(self)
        stil.configure("Baslik.TLabel", font=("Segoe UI", 14, "bold"))
        self.govde = ttk.Frame(self, padding=16)
        self.govde.pack(fill="both", expand=True)
        alt = ttk.Frame(self, padding=(16, 8))
        alt.pack(fill="x")
        self.b_kapat = ttk.Button(alt, command=self.destroy)
        self.b_kapat.pack(side="right")
        self.b_ileri = ttk.Button(alt, command=self.ileri)
        self.b_ileri.pack(side="right", padx=6)
        self.b_geri = ttk.Button(alt, command=self.geri)
        self.b_geri.pack(side="right")
        self.after(100, self.kuyrugu_isle)
        self.goster()

    # ---------- gezinme ----------

    def goster(self):
        self.title(self.t("baslik"))
        for w in self.govde.winfo_children():
            w.destroy()
        self.sayfalar[self.sayfa]()
        son = self.sayfa == len(self.sayfalar) - 1
        self.b_geri.config(text=self.t("geri"), state="normal" if self.sayfa else "disabled")
        self.b_ileri.config(text=self.t("ileri"), state="disabled" if son else "normal")
        self.b_kapat.config(text=self.t("kapat"))

    def ileri(self):
        if self.mesgul:
            return
        if self.sayfa == 1 and not self.secilen():
            messagebox.showwarning(self.t("baslik"), self.t("en_az_bir"))
            return
        self.sayfa += 1
        self.goster()

    def geri(self):
        if not self.mesgul and self.sayfa:
            self.sayfa -= 1
            self.goster()

    def secilen(self):
        return [a for a, v in self.araclar.items() if v.get()]

    def baslik(self, anahtar, metin_anahtar=None):
        ttk.Label(self.govde, text=self.t(anahtar), style="Baslik.TLabel").pack(anchor="w")
        if metin_anahtar:
            ttk.Label(self.govde, text=self.t(metin_anahtar), wraplength=700, justify="left").pack(anchor="w", pady=(6, 12))

    def arka_planda(self, is_, bitince=None):
        """`is_` arka planda çalışır; pencereye dokunan her şey kuyruk üzerinden ana iş parçacığında yapılır."""
        self.mesgul = True

        def sar():
            try:
                sonuc = is_()
                self.kuyruk.put(("bitti", bitince, sonuc))
            except Exception as e:  # pencere çökmesin, hatayı göster
                self.kuyruk.put(("hata", None, e))
        threading.Thread(target=sar, daemon=True).start()

    def kuyrugu_isle(self):
        try:
            while True:
                tur, f, veri = self.kuyruk.get_nowait()
                if tur == "log" and getattr(self, "log", None) and self.log.winfo_exists():
                    self.log.insert("end", veri + "\n")
                    self.log.see("end")
                elif tur == "bitti":
                    self.mesgul = False
                    if f:
                        f(veri)
                elif tur == "hata":
                    self.mesgul = False
                    messagebox.showerror(self.t("hata"), str(veri))
                elif tur == "cagir":
                    f(veri)
        except queue.Empty:
            pass
        self.after(100, self.kuyrugu_isle)

    # ---------- sayfalar ----------

    def s_hosgeldin(self):
        self.baslik("p0_baslik", "p0_metin")
        kutu = ttk.LabelFrame(self.govde, text=self.t("dil"), padding=10)
        kutu.pack(anchor="w", pady=8)
        for kod, ad in (("tr", "Türkçe"), ("en", "English")):
            ttk.Radiobutton(kutu, text=ad, value=kod, variable=self.dil, command=self.dil_degisti).pack(anchor="w")

    def dil_degisti(self):
        kod = self.dil.get()
        self.t = Ceviri(kod)
        kurulum.dil_sec(kod)
        self.atolye_dili.set(kod)
        self.tablo = {}
        self.goster()

    def s_araclar(self):
        self.baslik("p1_baslik", "p1_metin")
        self.arac_etiket = {}
        for a in kurulum.ARACLAR:
            satir = ttk.Frame(self.govde)
            satir.pack(fill="x", pady=4)
            ttk.Checkbutton(satir, text=kurulum.ADLAR[a], variable=self.araclar[a], width=28,
                            command=lambda: self.tablo.clear()).pack(side="left")
            e = ttk.Label(satir, text=self.t("denetleniyor"), foreground="gray")
            e.pack(side="left")
            self.arac_etiket[a] = e

        def denetle():
            return {a: kurulum.ARAC_ADIMLARI[a]() for a in kurulum.ARACLAR}

        def yaz(sonuc):
            for a, adimlar in sonuc.items():
                if not self.arac_etiket[a].winfo_exists():
                    return
                kurulu = adimlar[1].tamam if a == "codex" else adimlar[0].tamam
                giris = all(x.tamam for x in adimlar)
                metin, renk = ((self.t("kurulu_giris"), "green") if giris else
                               (self.t("kurulu_girissiz"), "darkorange") if kurulu else (self.t("kurulu_degil"), "red"))
                self.arac_etiket[a].config(text=metin, foreground=renk)
        self.arka_planda(denetle, yaz)

    def s_yonlendirme(self):
        self.baslik("p2_baslik", "p2_metin")
        secilen = self.secilen()
        if not self.tablo:
            self.tablo = {k: tk.StringVar(value=v)
                          for k, v in kurulum.varsayilan_tablo(secilen, self.atolye_dili.get()).items()}
        izgara = ttk.Frame(self.govde)
        izgara.pack(anchor="w")
        for i, (tur, var) in enumerate(self.tablo.items()):
            if var.get() not in secilen:
                var.set(secilen[0])
            ttk.Label(izgara, text=tur, width=14).grid(row=i, column=0, sticky="w", pady=2)
            ttk.Combobox(izgara, textvariable=var, values=secilen, state="readonly", width=10).grid(row=i, column=1, pady=2)
            if tur in dil.KOMUT_ISTEYEN_TURLER and "agy" in secilen:
                ttk.Label(izgara, text=f"({self.t('agy_uyari')})", foreground="gray").grid(row=i, column=2, padx=8, sticky="w")
        ekle = ttk.Frame(self.govde)
        ekle.pack(anchor="w", pady=12)
        yeni = tk.StringVar()
        ttk.Label(ekle, text=self.t("yeni_tur")).pack(side="left")
        ttk.Entry(ekle, textvariable=yeni, width=16).pack(side="left", padx=6)

        def ekle_f():
            ad = yeni.get().strip().lower().replace(" ", "_")
            if ad and ad not in self.tablo:
                self.tablo[ad] = tk.StringVar(value=secilen[0])
                self.goster()
        ttk.Button(ekle, text=self.t("ekle"), command=ekle_f).pack(side="left")

    def s_atolye(self):
        self.baslik("p3_baslik", "p3_metin")
        f = ttk.Frame(self.govde)
        f.pack(fill="x")
        f.columnconfigure(1, weight=1)

        def satir(r, anahtar, var, gozat=None, ipucu=None):
            ttk.Label(f, text=self.t(anahtar)).grid(row=r, column=0, sticky="w", pady=4, padx=(0, 8))
            ttk.Entry(f, textvariable=var).grid(row=r, column=1, sticky="ew", pady=4)
            if gozat:
                ttk.Button(f, text=self.t("gozat"), command=gozat).grid(row=r, column=2, padx=6)
            if ipucu:
                ttk.Label(f, text=self.t(ipucu), foreground="gray").grid(row=r + 1, column=1, sticky="w")

        satir(0, "klasor", self.klasor, lambda: self.klasor.set(filedialog.askdirectory() or self.klasor.get()))
        ttk.Label(f, text=self.t("atolye_dili")).grid(row=1, column=0, sticky="w", pady=4)
        r = ttk.Frame(f)
        r.grid(row=1, column=1, sticky="w")
        for kod, ad in (("tr", "Türkçe"), ("en", "English")):
            ttk.Radiobutton(r, text=ad, value=kod, variable=self.atolye_dili,
                            command=lambda: self.tablo.clear()).pack(side="left", padx=(0, 12))
        satir(2, "derleme", self.derleme, ipucu="derleme_ornek")
        satir(4, "profil", self.profil, lambda: self.profil.set(
            filedialog.askopenfilename(filetypes=[("JSON", "*.json")]) or self.profil.get()))
        satir(5, "git_ad", self.git_ad)
        satir(6, "git_eposta", self.git_eposta)

    def s_denetim(self):
        self.baslik("p4_baslik", "p4_metin")
        self.agac = ttk.Treeview(self.govde, columns=("bilgi",), height=9)
        self.agac.heading("#0", text=self.t("sutun_adim"))
        self.agac.heading("bilgi", text=self.t("sutun_bilgi"))
        self.agac.column("#0", width=290)
        self.agac.column("bilgi", width=420)
        self.agac.pack(fill="both", expand=True)
        dugmeler = ttk.Frame(self.govde)
        dugmeler.pack(fill="x", pady=6)
        ttk.Button(dugmeler, text=self.t("yeniden"), command=self.denetle).pack(side="left")
        ttk.Button(dugmeler, text=self.t("eksikleri_kur"), command=self.eksikleri_kur).pack(side="left", padx=6)
        self.log = tk.Text(self.govde, height=7, font=("Consolas", 9))
        self.log.pack(fill="both")
        self.denetle()

    def denetle(self):
        if self.mesgul:
            return
        self.agac.delete(*self.agac.get_children())
        profil = self.profil.get().strip() or None

        def is_():
            return kurulum.bolumler_hazirla(self.secilen(), profil, self.git_ad.get().strip() or None,
                                            self.git_eposta.get().strip() or None)

        def yaz(sonuc):
            self.bolumler, self.notlar = sonuc
            if not self.agac.winfo_exists():
                return
            for baslik, adimlar in self.bolumler:
                ust = self.agac.insert("", "end", text=baslik, open=True)
                for a in adimlar:
                    isaret = "✓" if a.tamam else ("✗" if a.zorunlu else "-")
                    if a.tamam:
                        bilgi = a.bilgi
                    elif a.kur_komutu:
                        bilgi = f"{kurulum.t('t_kur')}: {kurulum.komut_metni(a.kur_komutu)}"
                    else:
                        bilgi = f"{kurulum.t('t_elle')}: {a.elle or ''}"
                    self.agac.insert(ust, "end", text=f"{isaret} {a.ad}", values=(bilgi,))
        self.arka_planda(is_, yaz)

    def eksikleri_kur(self):
        if self.mesgul:
            return
        adaylar = [a for _, adimlar in self.bolumler for a in adimlar if not a.tamam and a.kur_komutu]
        onayli = []
        for a in adaylar:
            komut = kurulum.komut_metni(a.kur_komutu) if not isinstance(a.kur_komutu[0], list) else \
                " && ".join(kurulum.komut_metni(k) for k in a.kur_komutu)
            if messagebox.askyesno(self.t("baslik"), self.t("kurulsun_mu", ad=a.ad, komut=komut)):
                onayli.append(a)
        if not onayli:
            if not adaylar:
                messagebox.showinfo(self.t("baslik"), self.t("kurulacak_yok"))
            return

        def is_():
            for a in onayli:
                self.kuyruk.put(("log", None, self.t("kuruluyor", ad=a.ad)))
                kurulum.adim_calistir(a, lambda s: self.kuyruk.put(("log", None, "  " + s)))

        def bitti(_):
            self.kuyruk.put(("log", None, self.t("kurulum_bitti")))
            self.denetle()
        self.arka_planda(is_, bitti)

    def s_bitis(self):
        self.baslik("p5_baslik", "p5_metin")
        self.b_tamamla = ttk.Button(self.govde, text=self.t("tamamla"), command=self.tamamla)
        self.b_tamamla.pack(anchor="w")
        self.log = tk.Text(self.govde, height=16, font=("Consolas", 9))
        self.log.pack(fill="both", expand=True, pady=8)

    def tamamla(self):
        if self.mesgul:
            return
        eksik = [a for _, adimlar in self.bolumler for a in adimlar if a.zorunlu and not a.tamam]
        if eksik and not messagebox.askyesno(self.t("baslik"), self.t("eksik_uyari", n=len(eksik))):
            return
        secilen = self.secilen()
        tablo = {k: v.get() for k, v in self.tablo.items()} or kurulum.varsayilan_tablo(secilen, self.atolye_dili.get())
        klasor = self.klasor.get().strip()
        atolye_dil, derleme = self.atolye_dili.get(), self.derleme.get().strip() or None
        bolumler, notlar = self.bolumler, self.notlar

        def yaz(s):
            self.kuyruk.put(("log", None, s))

        def is_():
            hedef, pathte = kur.komut_yaz(kur.komut_klasoru_sec(None))
            yaz(self.t("ozet_komut", yol=hedef))
            if not pathte:
                yaz(self.t("ozet_path", klasor=hedef.parent))
            if klasor:
                kod, cikti = kurulum.atolye_kur(klasor, atolye_dil, derleme)
                yaz(cikti)
                if kod == 0:
                    yaz(kurulum.t("y_yazildi", yol=kurulum.yonlendirme_yaz(klasor, tablo)).lstrip())
            ajan = kurulum.ajan_kur(secilen, True)
            if ajan:
                yaz(ajan.strip())
            uyarilar = kurulum.rol_uyarilari(secilen)
            for u in uyarilar:
                yaz("! " + u)
            talimat = Path(klasor or ARAC) / kurulum.talimat_adi()
            sonraki = [kurulum.t("s_sina"), kurulum.t("s_ac")]
            kurulum.talimat_yaz(talimat, secilen, bolumler, uyarilar, notlar, sonraki, tablo)
            yaz(self.t("ozet_talimat", yol=talimat))
            elle = [a for _, adimlar in bolumler for a in adimlar if not a.tamam]
            if elle:
                yaz("\n" + self.t("ozet_elle"))
                for a in elle:
                    yaz(f"  - {a.ad}: {a.elle or kurulum.komut_metni(a.kur_komutu or '')}")
            yaz("\n" + self.t("ozet_sonra"))

        def bitti(_):
            self.b_tamamla.config(state="disabled")
            self.b_kapat.config(text=self.t("bitir"))
        self.arka_planda(is_, bitti)


def main():
    Sihirbaz().mainloop()


if __name__ == "__main__":
    main()
