# Batuka

**Batuka** is a desktop tool that converts ANSYS static structural results (`.rst`)
into VTK unstructured grids (`.vtu`) and shows the result in an interactive 3D viewer.
It is intended as a support tool for stress-based infill density studies in additive
manufacturing, but it works for any static structural result with hexahedral solid elements.

Batuka is open source under the MIT License (see `LICENSE`).

## Features

- Convert `.rst` results to `.vtu` (von Mises stress per node).
- Select the result set (last set or a specific set) and the stress unit (Pa, MPa, kPa, GPa).
- Interactive 3D viewer: drag to rotate, scroll to zoom, reset view, show or hide mesh edges.
- Details panel with conversion settings, element counts, maximum stress, and conversion time.

## Requirements

- Windows 10 or Windows 11 (64-bit).
- **ANSYS or DPF Server** installed on the same computer. Batuka reads `.rst` files through
  `ansys-dpf-core`, which needs a DPF server from an ANSYS installation. ANSYS is proprietary
  and is not included in this project.
- For running from source: Python 3.10 or newer, then `pip install -r requirements.txt`.

Batuka is not affiliated with, endorsed by, or sponsored by ANSYS, Inc.

## Installation (end users)

1. Download `Batuka-Setup.exe` from the **Releases** page.
2. Run the installer. If Windows shows "Windows protected your PC", choose **More info > Run anyway**.
3. Make sure ANSYS or DPF Server is installed, then open **Batuka** from the Start Menu.

## Usage

1. Click **Choose .rst file** and select the result file.
2. Select the **Result set** and the **Units** (use Pa for metric m-N-s models).
3. Choose where to save the `.vtu` file with **Save as...**.
4. Click **Convert**. The 3D view appears on the right when conversion is complete.
5. Use **Detail information >>** to show conversion details.

## Running from source

```
pip install -r requirements.txt
python batuka.py
```

## Building the executable and installer

```
python -m pip install pyinstaller
python -m PyInstaller --noconsole --onefile --name "Batuka" --icon batuka.ico ^
  --add-data "batuka.ico;." --add-data "logo_unp_cae.png;." --collect-all ansys.dpf batuka.py
```

The executable is written to `dist\Batuka.exe`. To build the installer, open `Batuka.iss`
in [Inno Setup](https://jrsoftware.org) and press F9. The installer is written to `Output\`.

## Third-party software

See `THIRD_PARTY_NOTICES.txt`.

## Citation

If you use Batuka in academic work, please cite the associated article (to be added)
and this repository with the release version used.

---

# Batuka (Bahasa Indonesia)

**Batuka** adalah aplikasi desktop untuk mengubah hasil analisis static structural ANSYS
(`.rst`) menjadi file VTK unstructured grid (`.vtu`), lalu menampilkan hasilnya di viewer 3D
yang bisa diputar. Aplikasi ini ditujukan sebagai alat pendukung penelitian infill berbasis
stress pada manufaktur aditif, tetapi bisa dipakai untuk hasil static structural lain dengan
elemen solid hexahedron.

Batuka bersifat open source dengan lisensi MIT (lihat `LICENSE`).

## Fitur

- Konversi `.rst` ke `.vtu` (von Mises stress per node).
- Pilihan set hasil (set terakhir atau set tertentu) dan satuan stress (Pa, MPa, kPa, GPa).
- Viewer 3D interaktif: geser untuk memutar, scroll untuk zoom, reset tampilan, tampilkan atau sembunyikan garis mesh.
- Panel detail berisi pengaturan konversi, jumlah elemen, stress maksimum, dan waktu konversi.

## Persyaratan

- Windows 10 atau Windows 11 (64-bit).
- **ANSYS atau DPF Server** terpasang di komputer yang sama. Batuka membaca file `.rst` lewat
  `ansys-dpf-core`, yang membutuhkan DPF server dari instalasi ANSYS. ANSYS bersifat
  proprietary dan tidak disertakan dalam proyek ini.
- Untuk menjalankan dari source: Python 3.10 atau lebih baru, lalu `pip install -r requirements.txt`.

Batuka tidak berafiliasi dengan, didukung oleh, atau disponsori oleh ANSYS, Inc.

## Instalasi (pengguna)

1. Unduh `Batuka-Setup.exe` dari halaman **Releases**.
2. Jalankan installer. Jika muncul "Windows protected your PC", pilih **More info > Run anyway**.
3. Pastikan ANSYS atau DPF Server sudah terpasang, lalu buka **Batuka** dari Start Menu.

## Cara pakai

1. Klik **Choose .rst file** lalu pilih file hasil simulasi.
2. Pilih **Result set** dan **Units** (gunakan Pa untuk model metrik m-N-s).
3. Tentukan lokasi file `.vtu` dengan **Save as...**.
4. Klik **Convert**. Viewer 3D muncul di sisi kanan setelah konversi selesai.
5. Gunakan **Detail information >>** untuk menampilkan detail konversi.

## Menjalankan dari source

```
pip install -r requirements.txt
python batuka.py
```

## Membuat exe dan installer

```
python -m pip install pyinstaller
python -m PyInstaller --noconsole --onefile --name "Batuka" --icon batuka.ico ^
  --add-data "batuka.ico;." --add-data "logo_unp_cae.png;." --collect-all ansys.dpf batuka.py
```

Exe ada di `dist\Batuka.exe`. Untuk membuat installer, buka `Batuka.iss` di
[Inno Setup](https://jrsoftware.org) lalu tekan F9. Installer ada di folder `Output\`.

## Lisensi pihak ketiga

Lihat `THIRD_PARTY_NOTICES.txt`.

## Sitasi

Jika Batuka digunakan dalam karya ilmiah, silakan sitasi artikel terkait (akan ditambahkan)
dan repository ini dengan versi rilis yang digunakan.
