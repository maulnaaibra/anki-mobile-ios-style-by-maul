# ANKI MOBILE ( IOS ) STYLE BY MAUL

Add-on tampilan ala **AnkiMobile iOS** untuk **Kioku (iOS)** — dibuat khusus supaya Anki di HP terasa seperti aplikasi mobile, bukan tampilan desktop.

## Fitur
- Deck list gaya iOS: kartu rounded, angka **Review (hijau)**, **Learning (merah)**, **New (biru)**, plus statistik **Studied today**.
- Top bar & bottom bar gaya navigation bar iOS (teks biru).
- Layar review: tombol jawab **Again / Hard / Good / Easy** warna-warni dengan interval di atas label, tombol **Show Answer** biru.
- **Wallpaper**: pilih dari **Galeri Foto iPhone** atau dari Files; ada slider gelap overlay.
- Anti geser/drag: baris deck tidak bisa di-drag, teks tidak terseleksi, pinch-zoom diblok, layar tidak geser horizontal.
- **Auto-update**: add-on mengecek versi terbaru otomatis saat Kioku dibuka (via GitHub raw / server PC lewat Tailscale), lalu minta restart Kioku.
- Hanya aktif di HP/Kioku (`mobile_only`), tidak mengubah tampilan Anki desktop.

## Instalasi (Kioku iOS)
1. Download file `MobileLook-Kioku.ankiaddon`.
2. Buka **Kioku** → `Tools` → `Add-ons` → **Install from file** → pilih file `.ankiaddon`.
3. Restart Kioku.
4. Ganti wallpaper: `Tools` → **Philia UI Mobile / Ganti Wallpaper...** → pilih **Galeri Foto** atau **Pilih Gambar (Files)** → Save.

## Update
- Otomatis dicek saat Kioku dibuka (butuh internet untuk GitHub raw, atau Tailscale ke PC).
- Manual: `Tools` → **Philia UI Mobile: Cek Update**.
- Setelah update terpasang, cukup tutup-buka Kioku.

## Struktur
- `__init__.py` — logika add-on (CSS iOS, dialog wallpaper, auto-update)
- `web/mobile.js` — anti-drag / anti-geser
- `manifest.json`, `config.json`, `version.json`

## Credits
Dibuat oleh **Maul** (MUHAMMAD MAULANA IBRAHIM).
Referensi tampilan: dokumentasi resmi AnkiMobile & screenshot App Store AnkiMobile.
