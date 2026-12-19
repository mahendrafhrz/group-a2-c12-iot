# Kartu Data D2: Gas Sensor Array Drift Dataset at Different Concentrations

## K1. Identitas
- Nama resmi: Gas Sensor Array Drift Dataset at Different Concentrations
- Tautan: https://archive.ics.uci.edu/dataset/270/gas+sensor+array+drift+dataset
- DOI: 10.24432/C5MK6M
- Lisensi: CC BY 4.0
- Donatur: Vergara
- Tanggal unduh: 16 Desember 2026 (perkiraan, dari waktu berkas zip di D:\IoT minggu akhir)

## K2. Berkas dan hash
- Arsip asal: gas+sensor+array+drift+dataset+at+different+concentrations (1).zip
- Berkas: batch1.dat sampai batch10.dat (10 berkas)
- Hash SHA-256: lihat data/checksums.sha256

## K3. Jumlah baris (hitungan sendiri)
- Total terbaca: 13.910 baris, 128 fitur per baris
- Per batch: B1 445; B2 1244; B3 1586; B4 161; B5 197; B6 2300; B7 3613; B8 294; B9 470; B10 3600
- Baris terbuang: 0

## K4. Kolom
- Format libsvm: `kelas;konsentrasi` lalu pasangan `indeks:nilai`, indeks 1 sampai 128
- Masukan: 128 fitur (8 fitur x 16 sensor)
- Target: kelas (label 1 sampai 6)
- Pengelompokan: batch (B1 sampai B10)
- Konsentrasi: tidak dipakai sebagai target pada P2
- Pemetaan label 1 sampai 6 ke nama gas: - Pemetaan kode kelas ke nama gas: 1 Etanol, 2 Etilena, 3 Amonia, 4 Asetaldehida, 5 Aseton, 6 Toluena. [PERLU VERIFIKASI] Sumber: keterangan di laman UCI DOI 10.24432/C5MK6M. Belum dikonfirmasi oleh dosen. Jumlah sampel per kelas di B1 dan B2 (K5) tidak sesuai urutan ini, dan rentang konsentrasi maksimum kelas 4 dan 6 juga tidak sesuai (lihat K8).

## K5. Distribusi kelas per batch
| Batch | k1 | k2 | k3 | k4 | k5 | k6 |
|---|---|---|---|---|---|---|
| B1 | 90 | 98 | 83 | 30 | 70 | 74 |
| B2 | 164 | 334 | 100 | 109 | 532 | 5 |
| B3 | 365 | 490 | 216 | 240 | 275 | 0 |
| B4 | 64 | 43 | 12 | 30 | 12 | 0 |
| B5 | 28 | 40 | 20 | 46 | 63 | 0 |
| B6 | 514 | 574 | 110 | 29 | 606 | 467 |
| B7 | 649 | 662 | 360 | 744 | 630 | 568 |
| B8 | 30 | 30 | 40 | 33 | 143 | 18 |
| B9 | 61 | 55 | 100 | 75 | 78 | 101 |
| B10 | 600 | 600 | 600 | 600 | 600 | 600 |

Catatan: kelas 6 tidak muncul di B3, B4, dan B5. Kelas 3 hanya 12 sampel di B4, dan kelas 6 hanya 5 sampel di B2.

## K6. Nilai hilang, di luar rentang, dan baris buang
- Nilai hilang: 0. Setiap baris memiliki 128 pasangan `indeks:nilai` dengan indeks 1 sampai 128 lengkap, dan semua nilai numerik.
- Konsentrasi di luar rentang Tabel 4.3 (urutan kelas [PERLU VERIFIKASI], lihat K4):
  - kelas 1 (rentang 10–600): 42 di bawah 10, 0 di atas 600
  - kelas 2 (rentang 10–300): 2 di bawah 10, 0 di atas 300
  - kelas 3 (rentang 50–1000): 31 di bawah 50, 0 di atas 1000
  - kelas 4 (rentang 5–500): 1 di bawah 5, 0 di atas 500
  - kelas 5 (rentang 12–1000): 2 di bawah 12, 0 di atas 1000
  - kelas 6 (rentang 10–100): 145 di bawah 10, 15 di atas 100
  - Total di luar rentang: 238 dari 13.910 sampel (sekitar 1,7%)
- Baris dibuang: 0. Sampel di luar rentang tidak dibuang, karena panduan tidak memberi dasar untuk itu dan membuangnya dapat mengubah distribusi per batch.
- Hitungan dibangkitkan oleh src/cek_k6.py.

## K7. Variabel pengelompokan
- Variabel: batch (B1 sampai B10)
- Alasan: batch mewakili bulan pengambilan, sehingga jarak batch merepresentasikan jarak waktu dan pergeseran sensor

## K8. Selisih dengan metadata
- Jumlah instans: sesuai (13.910).
- Jumlah fitur: sesuai (128 = 8 x 16).
- Konsentrasi minimum data lebih rendah dari rentang Tabel 4.3 untuk setiap kelas:
  - kelas 1: data 2.5, rentang 10
  - kelas 2: data 2.5, rentang 10
  - kelas 3: data 2.5, rentang 50
  - kelas 4: data 2.5, rentang 5
  - kelas 5: data 10.0, rentang 12
  - kelas 6: data 1.0, rentang 10
- Konsentrasi maksimum kelas 6 mencapai 230, melampaui rentang 10–100 yang disebut Tabel 4.3, dengan 15 sampel di atas 100. Kelas lain tidak melampaui rentang maksimum.
- Penjelasan selisih ini belum diketahui. [PERLU VERIFIKASI] Dicatat sebagai temuan, bukan dikoreksi.
- Pemetaan kelas 1 sampai 6 ke nama gas belum dikonfirmasi. [PERLU VERIFIKASI] Lihat K4.