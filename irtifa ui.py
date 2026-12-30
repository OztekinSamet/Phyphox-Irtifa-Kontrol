import csv
from datetime import datetime
import threading
import time
import tkinter as tk
from tkinter import filedialog
import customtkinter as ctk
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
import requests

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")


def basinctan_irtifaya(p_hpa: float, p0_hpa: float) -> float:
    return 44330.0 * (1.0 - (p_hpa / p0_hpa) ** 0.1903)


def irtifa_komutu_uret(h_m: float, hedef_h: float, tolerans_m: float) -> tuple[float, str]:
    hata = hedef_h - h_m
    if hata > tolerans_m:
        return hata, "YÜKSEL"
    elif hata < -tolerans_m:
        return hata, "ALÇAL"
    else:
        return hata, "KORU"


class IrtifaKontrolUI(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("Phyphox Barometrik İrtifa Kontrol Paneli")
        self.geometry("1040x800")
        self.minsize(920, 700)
        self.resizable(True, True)

        # Çalışma durumları
        self.calisiyor = False
        self.p0_baslangic = None
        self.ornekler = []
        self.pencere_baslangic = None

        # Anlık uygulanabilir ayarlar
        self.hedef_h = 100.0
        self.tolerans = 1.0
        self.olcum_suresi = 1.0

        # Animasyon durumları
        self.mevcut_komut = "BEKLEMEDE"
        self.hedef_anim_h = 0.0
        self.cizilen_h = 0.0
        self.anim_faz = 0

        # Grafik ve CSV geçmişi
        self.olcum_no = 0
        self.grafik_x = []
        self.grafik_h = []
        self.grafik_hedef = []
        self.kayitlar = []

        self._arayuzu_olustur()
        self._animasyon_dongusu()

    def _arayuzu_olustur(self):
        baslik = ctk.CTkLabel(
            self, text="BAROMETRİK İRTİFA KONTROL PANELİ",
            font=ctk.CTkFont(size=20, weight="bold")
        )
        baslik.pack(pady=(12, 8))

        # Ayarlar Çerçevesi
        ayar_frame = ctk.CTkFrame(self)
        ayar_frame.pack(fill="x", padx=20, pady=4)
        ayar_frame.grid_columnconfigure((0, 1, 2, 3, 4, 5, 6, 7), weight=0)
        ayar_frame.grid_columnconfigure(8, weight=1)

        ctk.CTkLabel(ayar_frame, text="Telefon IP:").grid(row=0, column=0, padx=(12, 4), pady=10, sticky="w")
        self.ip_entry = ctk.CTkEntry(ayar_frame, width=125)
        self.ip_entry.insert(0, "172.20.10.1")
        self.ip_entry.grid(row=0, column=1, padx=4, pady=10, sticky="w")

        ctk.CTkLabel(ayar_frame, text="Hedef H (m):").grid(row=0, column=2, padx=(12, 4), pady=10, sticky="w")
        self.hedef_entry = ctk.CTkEntry(ayar_frame, width=70)
        self.hedef_entry.insert(0, "100.0")
        self.hedef_entry.grid(row=0, column=3, padx=4, pady=10, sticky="w")

        ctk.CTkLabel(ayar_frame, text="Tolerans (±m):").grid(row=0, column=4, padx=(12, 4), pady=10, sticky="w")
        self.tol_entry = ctk.CTkEntry(ayar_frame, width=60)
        self.tol_entry.insert(0, "1.0")
        self.tol_entry.grid(row=0, column=5, padx=4, pady=10, sticky="w")

        ctk.CTkLabel(ayar_frame, text="Ort. Süre (sn):").grid(row=0, column=6, padx=(12, 4), pady=10, sticky="w")
        self.sure_entry = ctk.CTkEntry(ayar_frame, width=55)
        self.sure_entry.insert(0, "1")
        self.sure_entry.grid(row=0, column=7, padx=4, pady=10, sticky="w")

        self.uygula_btn = ctk.CTkButton(
            ayar_frame, text="Uygula", width=85, height=30,
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color="#2d6a4f", hover_color="#1b4332",
            command=self.ayarlari_uygula
        )
        self.uygula_btn.grid(row=0, column=8, padx=(12, 12), pady=10, sticky="e")

        # Büyük Komut Kartı + İlerleme Çubuğu
        self.komut_frame = ctk.CTkFrame(self, fg_color="#2b2b2b", corner_radius=12)
        self.komut_frame.pack(fill="x", padx=20, pady=10)

        self.komut_label = ctk.CTkLabel(
            self.komut_frame, text="BEKLEMEDE",
            font=ctk.CTkFont(size=34, weight="bold"),
            text_color="#aaaaaa"
        )
        self.komut_label.pack(pady=(12, 2))

        self.durum_label = ctk.CTkLabel(
            self.komut_frame, text="Bağlantı başlatılmadı (Okuma sıklığı: 0.1 sn)",
            font=ctk.CTkFont(size=13),
            text_color="#bbbbbb"
        )
        self.durum_label.pack(pady=(0, 8))

        self.progress_bar = ctk.CTkProgressBar(
            self.komut_frame, height=8, corner_radius=4,
            fg_color="#1a1a1a", progress_color="#4cc9f0"
        )
        self.progress_bar.pack(fill="x", padx=20, pady=(0, 12))
        self.progress_bar.set(0.0)

        # Sayısal Veri Kartları
        veri_frame = ctk.CTkFrame(self)
        veri_frame.pack(fill="x", padx=20, pady=4)
        veri_frame.grid_columnconfigure((0, 1, 2), weight=1)

        self.p0_val = self._veri_karti(veri_frame, "Referans Basınç (P0)", "-- hPa", 0, 0)
        self.p_anlik_val = self._veri_karti(veri_frame, "Anlık Basınç", "-- hPa", 0, 1)
        self.p_ort_val = self._veri_karti(veri_frame, "Ort. Basınç (P)", "-- hPa", 0, 2)

        self.h_val = self._veri_karti(veri_frame, "Hesaplanan İrtifa (h)", "-- m", 1, 0)
        self.hata_val = self._veri_karti(veri_frame, "Hata (H - h)", "-- m", 1, 1)
        self.sayac_val = self._veri_karti(veri_frame, "Ölçüm Sayacı", "0.0 / 1 sn", 1, 2)

        # Orta Bölüm: Sol Grafik + Sağ Dikey Drone Kulesi
        orta_frame = ctk.CTkFrame(self, fg_color="transparent")
        orta_frame.pack(fill="both", expand=True, padx=20, pady=10)
        orta_frame.grid_columnconfigure(0, weight=3)
        orta_frame.grid_columnconfigure(1, weight=0)
        orta_frame.grid_rowconfigure(0, weight=1)

        # Grafik Alanı
        grafik_frame = ctk.CTkFrame(orta_frame, fg_color="#1e1e1e", corner_radius=10)
        grafik_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 10))

        self.fig = Figure(figsize=(6.5, 2.8), dpi=100, facecolor="#1e1e1e")
        self.ax = self.fig.add_subplot(111)
        self._grafik_stilini_uygula()

        self.canvas = FigureCanvasTkAgg(self.fig, master=grafik_frame)
        self.canvas.get_tk_widget().pack(fill="both", expand=True, padx=8, pady=8)

        # Dikey İHA / Drone İrtifa Kulesi
        kule_frame = ctk.CTkFrame(orta_frame, fg_color="#1e1e1e", corner_radius=10, width=210)
        kule_frame.grid(row=0, column=1, sticky="nsew")
        kule_frame.grid_propagate(False)

        ctk.CTkLabel(
            kule_frame, text="CANLI İRTİFA KULESİ",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#cccccc"
        ).pack(pady=(8, 4))

        self.kule_canvas = tk.Canvas(
            kule_frame, bg="#181818", highlightthickness=0
        )
        self.kule_canvas.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        # Alt Butonlar
        btn_frame = ctk.CTkFrame(self, fg_color="transparent")
        btn_frame.pack(fill="x", padx=20, pady=(4, 15))

        self.baslat_btn = ctk.CTkButton(
            btn_frame, text="Başlat", width=160, height=40,
            font=ctk.CTkFont(size=14, weight="bold"),
            fg_color="#1f7a3e", hover_color="#165a2d",
            command=self.baslat_durdur
        )
        self.baslat_btn.pack(side="left", expand=True, padx=6)

        self.sifirla_btn = ctk.CTkButton(
            btn_frame, text="P0 ve Grafiği Sıfırla", width=180, height=40,
            font=ctk.CTkFont(size=14, weight="bold"),
            fg_color="#3b4d61", hover_color="#2a3746",
            command=self.p0_sifirla
        )
        self.sifirla_btn.pack(side="left", expand=True, padx=6)

        self.csv_btn = ctk.CTkButton(
            btn_frame, text="CSV Kaydet", width=160, height=40,
            font=ctk.CTkFont(size=14, weight="bold"),
            fg_color="#8a5a10", hover_color="#66420b",
            command=self.csv_kaydet
        )
        self.csv_btn.pack(side="left", expand=True, padx=6)

    def _grafik_stilini_uygula(self):
        self.ax.set_facecolor("#262626")
        self.ax.set_title("Ortalama İrtifa Grafiği (h ve Hedef H)", color="#e0e0e0", fontsize=11)
        self.ax.set_xlabel("Ölçüm Noktası", color="#bbbbbb", fontsize=9)
        self.ax.set_ylabel("İrtifa (m)", color="#bbbbbb", fontsize=9)
        self.ax.tick_params(colors="#bbbbbb", labelsize=8)
        self.ax.grid(True, linestyle="--", alpha=0.25, color="#ffffff")
        for spine in self.ax.spines.values():
            spine.set_color("#555555")

    def _veri_karti(self, parent, baslik, ilk_deger, row, col):
        kutu = ctk.CTkFrame(parent, fg_color="#1e1e1e", corner_radius=8)
        kutu.grid(row=row, column=col, padx=8, pady=6, sticky="nsew")
        ctk.CTkLabel(kutu, text=baslik, font=ctk.CTkFont(size=12), text_color="#999999").pack(pady=(6, 2))
        deger_lbl = ctk.CTkLabel(kutu, text=ilk_deger, font=ctk.CTkFont(size=17, weight="bold"))
        deger_lbl.pack(pady=(0, 6))
        return deger_lbl

    def _animasyon_dongusu(self):
      self.anim_faz += 1

      # Drone yüksekliğini yumuşakça hedefe yaklaştır (interpolasyon)
      self.cizilen_h += (self.hedef_anim_h - self.cizilen_h) * 0.15

      # Komut animasyonu (sabit genişlikli, yazı kaymaz)
      if self.calisiyor:
        parlak = (self.anim_faz // 8) % 2 == 0
        if self.mevcut_komut == "YÜKSEL":
          ok = "▲" if parlak else "△"
          self.komut_label.configure(text=f"{ok}  YÜKSEL  {ok}")
        elif self.mevcut_komut == "ALÇAL":
          ok = "▼" if parlak else "▽"
          self.komut_label.configure(text=f"{ok}  ALÇAL  {ok}")
        elif self.mevcut_komut == "KORU":
          halka = "●" if parlak else "○"
          self.komut_label.configure(text=f"{halka}  KORU  {halka}")

      self._kuleyi_ciz()
      self.after(50, self._animasyon_dongusu)  # ~20 FPS akıcı animasyon

    def _kuleyi_ciz(self):
        c = self.kule_canvas
        c.delete("all")
        w = c.winfo_width()
        h = c.winfo_height()
        if w < 20 or h < 40:
            return

        ust_pad = 24
        alt_pad = 24
        kullanilabilir_h = h - ust_pad - alt_pad

        # Gösterge ölçeği: 0 m ile (Hedef + %25) veya anlık yükseklikten büyük olanı
        ust_sinir = max(self.hedef_h * 1.25, self.cizilen_h + 5.0, 10.0)
        alt_sinir = min(0.0, self.cizilen_h - 2.0)
        aralik = max(ust_sinir - alt_sinir, 1.0)

        def y_koordinati(irtifa):
            oran = (irtifa - alt_sinir) / aralik
            return h - alt_pad - (oran * kullanilabilir_h)

        # Arka plan cetvel çizgileri
        adim = aralik / 5
        for i in range(6):
            deger = alt_sinir + i * adim
            yy = y_koordinati(deger)
            c.create_line(10, yy, w - 10, yy, fill="#2c2c2c", dash=(2, 4))
            c.create_text(14, yy - 8, text=f"{deger:.0f}m", anchor="w", fill="#777777", font=("Arial", 8))

        # Tolerans bandı (H - tol ile H + tol arası)
        y_tol_ust = y_koordinati(self.hedef_h + self.tolerans)
        y_tol_alt = y_koordinati(self.hedef_h - self.tolerans)
        if abs(y_tol_alt - y_tol_ust) < 4:
            y_tol_ust -= 2
            y_tol_alt += 2
        c.create_rectangle(36, y_tol_ust, w - 14, y_tol_alt, fill="#1b4332", outline="#40916c", width=1)

        # Hedef H çizgisi
        y_hedef = y_koordinati(self.hedef_h)
        c.create_line(36, y_hedef, w - 10, y_hedef, fill="#f77f00", width=2, dash=(6, 3))
        c.create_text(w - 14, y_hedef - 10, text=f"H: {self.hedef_h:.1f}m", anchor="e", fill="#f77f00", font=("Arial", 8, "bold"))

        # Drone konumu
        cx = (w + 22) // 2
        cy = y_koordinati(self.cizilen_h)

        if self.mevcut_komut == "YÜKSEL":
            renk = "#74c69d"
        elif self.mevcut_komut == "ALÇAL":
            renk = "#ff8fa3"
        elif self.mevcut_komut == "KORU":
            renk = "#4cc9f0"
        else:
            renk = "#aaaaaa"

        # KORU durumunda etrafında parlayan halka
        if self.mevcut_komut == "KORU":
            r = 24 + (self.anim_faz % 6)
            c.create_oval(cx - r, cy - r, cx + r, cy + r, outline="#4cc9f0", width=1)

        # YÜKSEL/ALÇAL itki çizgileri
        if self.mevcut_komut in ("YÜKSEL", "ALÇAL") and (self.anim_faz % 4 < 2):
            yon = 1 if self.mevcut_komut == "YÜKSEL" else -1
            c.create_line(cx - 18, cy + yon * 6, cx - 18, cy + yon * 18, fill=renk, width=2)
            c.create_line(cx + 18, cy + yon * 6, cx + 18, cy + yon * 18, fill=renk, width=2)

        # Drone gövdesi ve kolları
        c.create_line(cx - 22, cy, cx + 22, cy, fill=renk, width=3)
        c.create_rectangle(cx - 10, cy - 5, cx + 10, cy + 5, fill="#222222", outline=renk, width=2)

        # Dönen pervaneler
        pv = 9 if self.anim_faz % 2 == 0 else 4
        c.create_line(cx - 22 - pv, cy - 7, cx - 22 + pv, cy - 7, fill="#e0e0e0", width=2)
        c.create_line(cx + 22 - pv, cy - 7, cx + 22 + pv, cy - 7, fill="#e0e0e0", width=2)
        c.create_line(cx - 22, cy - 7, cx - 22, cy, fill=renk, width=2)
        c.create_line(cx + 22, cy - 7, cx + 22, cy, fill=renk, width=2)

        # Drone yanında anlık irtifa etiketi
        c.create_text(cx, cy + 20, text=f"{self.cizilen_h:.2f} m", fill=renk, font=("Arial", 9, "bold"))

    def ayarlari_uygula(self):
        try:
            yeni_hedef = float(self.hedef_entry.get().strip().replace(",", "."))
            yeni_tol = float(self.tol_entry.get().strip().replace(",", "."))
            yeni_sure = float(self.sure_entry.get().strip().replace(",", "."))
            if yeni_tol < 0 or yeni_sure <= 0:
                self.durum_label.configure(text="Hata: Tolerans ≥ 0 ve Süre > 0 olmalıdır!")
                return
            self.hedef_h = yeni_hedef
            self.tolerans = yeni_tol
            self.olcum_suresi = yeni_sure
            self.durum_label.configure(
                text=f"Ayarlar güncellendi: H={self.hedef_h:.2f} m | Tol=±{self.tolerans:.2f} m | Süre={self.olcum_suresi:.1f} sn"
            )
        except ValueError:
            self.durum_label.configure(text="Hata: Hedef, Tolerans ve Süre geçerli bir sayı olmalıdır!")

    def baslat_durdur(self):
        if not self.calisiyor:
            self.ayarlari_uygula()
            self.calisiyor = True
            self.ornekler.clear()
            self.pencere_baslangic = time.time()
            self.baslat_btn.configure(text="Durdur", fg_color="#a82828", hover_color="#7d1e1e")
            self.durum_label.configure(text="Phyphox'tan hızlı veri bekleniyor (0.1 sn)...")
            threading.Thread(target=self.veri_dongusu, daemon=True).start()
        else:
            self.calisiyor = False
            self.mevcut_komut = "DURDURULDU"
            self.baslat_btn.configure(text="Başlat", fg_color="#1f7a3e", hover_color="#165a2d")
            self.komut_label.configure(text="DURDURULDU", text_color="#aaaaaa")
            self.komut_frame.configure(fg_color="#2b2b2b")
            self.progress_bar.set(0.0)
            self.durum_label.configure(text="Ölçüm kullanıcı tarafından durduruldu.")

    def p0_sifirla(self):
        self.p0_baslangic = None
        self.ornekler.clear()
        self.pencere_baslangic = time.time()
        self.olcum_no = 0
        self.hedef_anim_h = 0.0
        self.cizilen_h = 0.0
        self.mevcut_komut = "BEKLEMEDE"
        self.grafik_x.clear()
        self.grafik_h.clear()
        self.grafik_hedef.clear()
        self.kayitlar.clear()

        self.p0_val.configure(text="-- hPa")
        self.p_ort_val.configure(text="-- hPa")
        self.h_val.configure(text="-- m")
        self.hata_val.configure(text="-- m")
        self.sayac_val.configure(text=f"0.0 / {self.olcum_suresi:.0f} sn")
        self.progress_bar.set(0.0)

        self.ax.clear()
        self._grafik_stilini_uygula()
        self.canvas.draw()
        self.durum_label.configure(text="P0, grafik ve kayıtlar sıfırlandı. Yeni ilk okuma referans alınacak.")

    def csv_kaydet(self):
        if not self.kayitlar:
            self.durum_label.configure(text="Kaydedilecek ortalama verisi henüz yok.")
            return

        varsayilan_ad = f"irtifa_kayit_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        dosya_yolu = filedialog.asksaveasfilename(
            defaultextension=".csv",
            initialfile=varsayilan_ad,
            filetypes=[("CSV Dosyası", "*.csv"), ("Tüm Dosyalar", "*.*")]
        )
        if not dosya_yolu:
            return

        try:
            with open(dosya_yolu, mode="w", newline="", encoding="utf-8-sig") as f:
                writer = csv.writer(f, delimiter=";")
                writer.writerow([
                    "Olcum_No", "Tarih_Saat", "P0_hPa", "P_Ort_hPa",
                    "Okuma_Sayisi", "Hedef_H_m", "Hesaplanan_h_m", "Hata_m", "Komut"
                ])
                writer.writerows(self.kayitlar)
            self.durum_label.configure(text=f"Kaydedildi ({len(self.kayitlar)} satır): {dosya_yolu}")
        except OSError as e:
            self.durum_label.configure(text=f"Dosya kaydetme hatası: {e}")

    def veri_dongusu(self):
        session = requests.Session()
        while self.calisiyor:
            ip = self.ip_entry.get().strip()
            url = f"http://{ip}/get?pressure"

            try:
                data = session.get(url, timeout=2).json()
                buf = data.get("buffer", {}).get("pressure", {}).get("buffer", [])

                if buf:
                    anlik_p = buf[-1]
                    self.ornekler.append(anlik_p)

                    if self.p0_baslangic is None:
                        self.p0_baslangic = anlik_p

                    # Kuledeki drone'un canlı tepki vermesi için anlık yüksekliği de güncelle
                    anlik_h = basinctan_irtifaya(anlik_p, self.p0_baslangic)
                    self.hedef_anim_h = anlik_h

                    gecen = time.time() - self.pencere_baslangic
                    sure = self.olcum_suresi
                    self.after(
                        0,
                        lambda p=anlik_p, p0=self.p0_baslangic, g=gecen, s=sure:
                        self._anlik_guncelle(p, p0, g, s)
                    )

                    if gecen >= sure and len(self.ornekler) > 0:
                        p_ort = sum(self.ornekler) / len(self.ornekler)
                        okuma_sayisi = len(self.ornekler)
                        hedef = self.hedef_h
                        tol = self.tolerans
                        h_hesap = basinctan_irtifaya(p_ort, self.p0_baslangic)
                        hata, komut = irtifa_komutu_uret(h_hesap, hedef, tol)

                        self.after(
                            0,
                            lambda po=p_ort, h=h_hesap, ht=hata, k=komut, n=okuma_sayisi,
                            p0=self.p0_baslangic, hd=hedef:
                            self._sonuc_guncelle(po, h, ht, k, n, p0, hd)
                        )
                        self.ornekler.clear()
                        self.pencere_baslangic = time.time()
                else:
                    self.after(0, lambda: self.durum_label.configure(text="Telefonda Başlat (▶) tuşuna bas!"))

            except requests.RequestException:
                self.after(0, lambda: self.durum_label.configure(text="Bağlantı koptu/gecikti, tekrar deneniyor..."))

            time.sleep(0.1)

    def _anlik_guncelle(self, anlik_p, p0, gecen, sure):
        self.p0_val.configure(text=f"{p0:.2f} hPa")
        self.p_anlik_val.configure(text=f"{anlik_p:.2f} hPa")
        self.sayac_val.configure(text=f"{min(gecen, sure):.1f} / {sure:.0f} sn")
        self.progress_bar.set(min(gecen / max(sure, 0.1), 1.0))

    def _sonuc_guncelle(self, p_ort, h_hesap, hata, komut, okuma_sayisi, p0, hedef_h):
        self.olcum_no += 1
        self.mevcut_komut = komut
        self.p_ort_val.configure(text=f"{p_ort:.2f} hPa")
        self.h_val.configure(text=f"{h_hesap:.2f} m")
        self.hata_val.configure(text=f"{hata:+.2f} m")

        if komut == "YÜKSEL":
            self.komut_frame.configure(fg_color="#1b4332")
            self.komut_label.configure(text="▲ YÜKSEL", text_color="#74c69d")
            self.progress_bar.configure(progress_color="#74c69d")
        elif komut == "ALÇAL":
            self.komut_frame.configure(fg_color="#5c1a1a")
            self.komut_label.configure(text="▼ ALÇAL", text_color="#ff8fa3")
            self.progress_bar.configure(progress_color="#ff8fa3")
        else:
            self.komut_frame.configure(fg_color="#1d3557")
            self.komut_label.configure(text="● KORU", text_color="#a8dadc")
            self.progress_bar.configure(progress_color="#4cc9f0")

        zaman_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.kayitlar.append([
            self.olcum_no, zaman_str,
            f"{p0:.4f}", f"{p_ort:.4f}", okuma_sayisi,
            f"{hedef_h:.2f}", f"{h_hesap:.4f}", f"{hata:+.4f}", komut
        ])

        self.grafik_x.append(self.olcum_no)
        self.grafik_h.append(h_hesap)
        self.grafik_hedef.append(hedef_h)

        self.ax.clear()
        self._grafik_stilini_uygula()
        self.ax.plot(self.grafik_x, self.grafik_h, marker="o", color="#4cc9f0", linewidth=2, label="Hesaplanan h (m)")
        self.ax.plot(self.grafik_x, self.grafik_hedef, linestyle="--", color="#f77f00", linewidth=1.5, label="Hedef H (m)")
        self.ax.legend(facecolor="#1e1e1e", edgecolor="#555555", labelcolor="#e0e0e0", fontsize=8)
        self.fig.tight_layout()
        self.canvas.draw()

        self.durum_label.configure(
            text=f"#{self.olcum_no} güncellendi ({okuma_sayisi} okuma) | Toplam kayıt: {len(self.kayitlar)}"
        )


if __name__ == "__main__":
    app = IrtifaKontrolUI()
    app.mainloop()