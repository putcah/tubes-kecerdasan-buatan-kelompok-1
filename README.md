# Intelligent Predictive Maintenance System

Tugas Besar Kecerdasan Buatan, Kelompok 1 Kelas B, Institut Teknologi Kalimantan. Proyek ini menggunakan dataset AI4I 2020 untuk mengenali kegagalan mesin dari jenis produk dan lima variabel operasi, lalu memetakan probabilitas kegagalan menjadi prioritas perawatan menggunakan Fuzzy Inference System (Mamdani).

**Dashboard Publik:** https://tubes-kecerdasan-buatan-kelompok-1-t5netk9wmwd66awjcuzdty.streamlit.app/

| Progres | Ringkasan | Berkas & Artefak |
| --- | --- | --- |
| Minggu 12 | EDA dan Baseline MLP | [Laporan W12](W12/M12_Kelompok_1_B.pdf), [data dan artefak W12](W12/README.md) |
| Minggu 13 | Seleksi fitur dengan Genetic Algorithm (GA) | [Laporan PDF](W13/W13_GA_Progress.pdf), [hasil W13](W13/README.md) |
| Minggu 14 | Optimasi hyperparameter dengan PSO + Dropout MLP | [Ringkasan PSO](W14/hasil/summary.json), [kurva konvergensi](W14/hasil/convergence.png), [perbandingan validasi](W14/hasil/comparison.csv) |
| Minggu 15 | Fuzzy Inference System (Mamdani) & Evaluasi Final Test | [Evaluasi test](W15/hasil/test_comparison.csv), [fungsi keanggotaan](W15/hasil/membership_functions.png), [distribusi prioritas](W15/hasil/test_fuzzy_distribution.png) |

## Ringkasan Hasil Eksperimen

- **W13 (GA):** Rata-rata F1 validasi naik dari `0,4285` menjadi `0,4549` pada 3 seed (`11, 22, 33`).
- **W14 (PSO + Dropout MLP):** Optimasi `learning_rate`, `hidden_units`, `dropout`, dan `batch_size` meningkatkan F1 validasi terbaik menjadi `0,7059` (seed 33, `hidden_units=77`, `lr=0,01`, `dropout=0,0168`, `batch_size=32`).
- **W15 (Evaluasi Test Split, UDI 8001–10000):** Pada 2.000 baris data uji (`39` failure), model terbaik (`C · PSO + NN`) mencapai **F1 Test `0,6111`** (Accuracy `0,9860`, Precision `0,6667`, Recall `0,5641`) dibanding Baseline NN (`F1 Test 0,5586`).
- **Fuzzy Inference (Mamdani + Centroid):** Mengubah `(probabilitas failure, tool wear, torque)` menjadi skor `0–100` dengan kategori `Normal`, `Inspection`, `Maintenance`, dan `Critical`.

## Menjalankan Dashboard

Gunakan Python 3.12+ (atau `.venv` lokal). Dari folder repository, jalankan:

```bash
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Di Windows PowerShell (jika menggunakan `.venv` tanpa mengubah Execution Policy):

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Dataset diunduh otomatis dari UCI saat pertama kali dibutuhkan. Dashboard membaca model terlatih (`artifacts/baseline.joblib`, `artifacts/pso_mlp.joblib`) dan hasil eksperimen yang sudah tersedia di repository.

## Reproduksi Eksperimen

```bash
python -m src.eda
python -m src.train_baseline --seed 42
python -m src.ga_feature_selection --workers 3
python -m src.pso_optimization
python -m src.fuzzy_inference
python -m src.evaluate_test
```

## Anggota

| Nama | NIM | Tanggung Jawab |
| --- | --- | --- |
| Putri Cahaya Lestari | 04231072 | Pengolahan data, preprocessing, integrasi Streamlit, dan deployment |
| Hendra Firmansyah | 04231038 | Seleksi fitur Genetic Algorithm (GA) dan analisis fitur |
| Nur Rahmad | 04231070 | Neural Network, optimasi PSO, dan evaluasi model |
| Ricky Alfian Ronaldo | 04221045 | Fuzzy Inference System (Mamdani) dan penyusunan laporan |

Sumber data: [AI4I 2020 Predictive Maintenance Dataset (UCI 601)](https://doi.org/10.24432/C5HS5C).
