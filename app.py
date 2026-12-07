"""Dashboard lengkap (W12-W15): streamlit run app.py."""
import os
os.environ.setdefault('MPLCONFIGDIR', '/tmp/tubes-kb-mpl')
import json
import joblib
import pandas as pd
import streamlit as st
from src.common import ROOT, FEATURES, NUMERIC, TARGET, load_data, splits, validate_inputs
from src.fuzzy_inference import RULES_DESCRIPTION, evaluate_batch_fuzzy, evaluate_fuzzy

st.set_page_config(page_title='K01 | Predictive Maintenance', page_icon='⚙️', layout='wide')
st.markdown('''<style>.block-container{max-width:1200px;padding-top:4rem}
[data-testid="stMetric"]{background:white;border:1px solid #dce5ed;border-radius:12px;padding:16px}
h1,h2,h3{color:#142c42}</style>''', unsafe_allow_html=True)
st.caption('Kecerdasan Buatan, Kelompok 1, Kelas B')
st.title('Intelligent Predictive Maintenance')
st.write('Eksplorasi kondisi mesin, seleksi fitur GA, optimasi PSO, dan prioritas perawatan Fuzzy.')

GA_DIR = ROOT / 'W13' / 'hasil'
PSO_DIR = ROOT / 'W14' / 'hasil'
FUZZY_DIR = ROOT / 'W15' / 'hasil'


@st.cache_data
def data():
    return load_data()


@st.cache_resource
def artifact():
    return joblib.load(ROOT / 'artifacts' / 'baseline.joblib')


@st.cache_resource
def pso_artifacts():
    path = ROOT / 'artifacts' / 'pso_mlp.joblib'
    return joblib.load(path) if path.exists() else None


@st.cache_data
def ga_results():
    return json.loads((GA_DIR / 'summary.json').read_text(encoding='utf-8'))


@st.cache_data
def pso_results():
    return json.loads((PSO_DIR / 'summary.json').read_text(encoding='utf-8'))


@st.cache_data
def test_results():
    return json.loads((FUZZY_DIR / 'test_evaluation.json').read_text(encoding='utf-8'))


try:
    df = data()
    bundle = artifact()
except Exception as exc:
    st.error(f'Belum bisa memuat data/model: {exc}')
    st.code('python -m src.eda\npython -m src.train_baseline')
    st.stop()

pso_bundle = pso_artifacts()
cfg = json.loads((ROOT / 'project.json').read_text(encoding='utf-8'))
meta = bundle['metadata']
val = meta['validation']

menu = [
    'Overview',
    'Dataset Explorer',
    'Neural Network',
    'Prediction / Simulation',
    'GA Optimization',
    'PSO Optimization',
    'Fuzzy Inference',
    'Model Comparison',
]
page = st.sidebar.radio('Halaman', menu)
st.sidebar.success('Progres lengkap · W12–W15')
st.sidebar.caption('Baseline · GA · PSO · Fuzzy · Evaluasi Test')
st.sidebar.caption(f"Kelas: {cfg['class']}")


def _show_priority_banner(label, score):
    msg = f'**Prioritas Perawatan (Fuzzy Mamdani):** {label} (Skor: {score:.2f} / 100)'
    if label == 'Normal':
        st.success(msg)
    elif label == 'Inspection':
        st.info(msg)
    elif label == 'Maintenance':
        st.warning(msg)
    else:
        st.error(msg)


if page == 'Overview':
    cols = st.columns(4)
    best_test_f1 = (
        f"{test_results()['models'][test_results()['best_validation_model']]['test']['f1']:.4f}"
        if (FUZZY_DIR / 'test_evaluation.json').exists()
        else f"{val['f1']:.4f}"
    )
    for c, label, value in zip(
        cols,
        ['Data', 'Fitur input', 'Kegagalan', 'F1 terbaik (test)'],
        [f'{len(df):,}', '6', f'{df[TARGET].mean():.2%}', best_test_f1],
    ):
        c.metric(label, value)
    st.subheader('Tujuan sistem')
    st.write(
        'Mengklasifikasikan kegagalan mesin dari jenis produk dan lima variabel operasi, '
        'lalu mengubah probabilitas model bersama tool wear dan torque menjadi prioritas perawatan berbasis Fuzzy Mamdani.'
    )
    st.code('UCI → preprocessing → GA → PSO → Dropout MLP → Fuzzy Mamdani → Streamlit', language=None)
    st.info(
        'Seluruh komponen sistem (EDA, Baseline MLP, GA Feature Selection, PSO Hyperparameter Optimization, '
        'Fuzzy Inference System, dan Evaluasi Test) sudah lengkap dan tersedia pada menu di sebelah kiri.'
    )
    st.subheader('Anggota dan tanggung jawab')
    st.dataframe(
        pd.DataFrame(cfg['members']).rename(columns={'nim': 'NIM', 'name': 'Nama', 'proposed_role': 'Tanggung jawab'}),
        hide_index=True,
        width='stretch',
    )
    st.link_button('Dataset resmi UCI 601', 'https://archive.ics.uci.edu/dataset/601/ai4i+2020+predictive+maintenance+dataset')
    st.warning(
        'Dataset sintetis. Prediksi status kegagalan pada satu pengamatan, bukan estimasi sisa umur mesin. '
        'Skor probabilitas belum dikalibrasi untuk penggunaan industri.'
    )

elif page == 'Dataset Explorer':
    st.subheader('Kualitas dan distribusi data')
    a, b, c = st.columns(3)
    a.metric('Baris', len(df))
    b.metric('Missing values', int(df.isna().sum().sum()))
    c.metric('Kolom total', len(df.columns))
    st.dataframe(df.head(30), hide_index=True, width='stretch')
    st.dataframe(df[NUMERIC].describe().T, width='stretch')
    for name in ['target_and_order.png', 'feature_distributions.png', 'correlation.png']:
        st.image(str(ROOT / 'W12/eda' / name), width='stretch')
    st.dataframe(df.isna().sum().rename('Missing values'), width='stretch')
    st.caption(
        'EDA seluruh data untuk audit deskriptif. Parameter scaler/imputer dan bobot kelas hanya dihitung dari train; '
        'test tidak dipakai memilih model.'
    )
    st.subheader('Split tetap berdasarkan UDI')
    st.dataframe(
        pd.DataFrame([
            {
                'Split': n,
                'Baris': len(p),
                'Failure': int(p[TARGET].sum()),
                'UDI awal': int(p.UDI.min()),
                'UDI akhir': int(p.UDI.max()),
            }
            for n, p in splits(df).items()
        ]),
        hide_index=True,
    )

elif page == 'Neural Network':
    st.subheader('Baseline MLP · hasil validasi (W12)')
    st.code(
        f"6 variabel → 8 input hasil encoding → Dense 32 ReLU → Dense 16 ReLU → output biner\n"
        f"Adam · lr 0.001 · batch 128 · L2 0.0001 · seed {meta['seed']}\n"
        f"Parameter: {meta['parameter_count']:,} · checkpoint epoch {meta['best_epoch']} · threshold 0.5",
        language=None,
    )
    cols = st.columns(4)
    for c, key in zip(cols, ['accuracy', 'precision', 'recall', 'f1']):
        c.metric(key.capitalize(), f'{val[key]:.4f}')
    st.image(str(ROOT / 'W12/baseline/baseline_curves.png'), width='stretch')
    st.write(f"Average precision: {val['average_precision']:.4f} · ROC AUC: {val['roc_auc']:.4f}")
    st.write('Loss kurva ditampilkan tanpa bobot untuk membandingkan train/validation. Optimasi training menggunakan bobot kelas dari train.')
    st.info('Untuk arsitektur Dropout MLP hasil optimasi PSO serta evaluasi pada test split, lihat menu PSO Optimization dan Model Comparison.')
    st.json(meta)

elif page == 'Prediction / Simulation':
    st.subheader('Simulasi Prediksi & Prioritas Perawatan')
    model_options = ['Baseline MLP (W12)']
    if pso_bundle is not None:
        model_options = ['C · PSO + NN (Terbaik Validasi)', 'D · GA + PSO + NN', 'Baseline MLP (W12)']
    chosen_model = st.selectbox('Model prediksi', model_options)
    mode = st.radio('Cara input', ['Manual', 'Upload CSV'], horizontal=True)

    def infer(frame):
        clean = validate_inputs(frame, df)
        if chosen_model == 'Baseline MLP (W12)' or pso_bundle is None:
            probability = bundle['pipeline'].predict_proba(clean)[:, 1]
            threshold = bundle['threshold']
        else:
            entry = pso_bundle[chosen_model]
            feats = entry['meta']['features']
            probability = entry['pipeline'].predict_proba(clean[feats])[:, 1]
            threshold = entry['meta'].get('threshold', 0.5)
        fuzzy_df = evaluate_batch_fuzzy(
            probability,
            clean['Tool wear [min]'].to_numpy(),
            clean['Torque [Nm]'].to_numpy(),
        )
        return clean.assign(
            probability_failure=probability,
            predicted_failure=(probability >= threshold).astype(int),
            fuzzy_score=fuzzy_df['fuzzy_score'].to_numpy(),
            maintenance_priority=fuzzy_df['maintenance_priority'].to_numpy(),
        )

    if mode == 'Manual':
        with st.form('manual'):
            values = {'Type': st.selectbox('Type', ['L', 'M', 'H'])}
            cols = st.columns(2)
            for i, col in enumerate(NUMERIC):
                values[col] = cols[i % 2].number_input(
                    col,
                    min_value=float(df[col].min()),
                    max_value=float(df[col].max()),
                    value=float(df[col].median()),
                    format='%.2f',
                )
            submit = st.form_submit_button('Prediksi kondisi mesin', type='primary')
        if submit:
            out = infer(pd.DataFrame([values]))
            p = float(out.probability_failure.iloc[0])
            f_score = float(out.fuzzy_score.iloc[0])
            f_label = str(out.maintenance_priority.iloc[0])
            c1, c2, c3 = st.columns(3)
            c1.metric('Probabilitas kegagalan', f'{p:.2%}')
            c2.metric('Prediksi NN', 'Failure' if p >= 0.5 else 'Non-failure')
            c3.metric('Skor Prioritas Fuzzy', f'{f_score:.2f} / 100')
            _show_priority_banner(f_label, f_score)
    else:
        st.download_button('Unduh template CSV', df[FEATURES].head(3).to_csv(index=False), 'template_input.csv', 'text/csv')
        upload = st.file_uploader('CSV dengan enam kolom input', type='csv')
        if upload is not None:
            try:
                result = infer(pd.read_csv(upload))
                st.dataframe(result, hide_index=True, width='stretch')
                st.download_button('Unduh hasil', result.to_csv(index=False), 'prediksi_maintenance.csv', 'text/csv')
            except (ValueError, KeyError, TypeError) as exc:
                st.error(f'Periksa CSV: {exc}')

elif page == 'GA Optimization':
    st.subheader('Seleksi fitur dengan Genetic Algorithm (W13)')
    if not (GA_DIR / 'summary.json').exists():
        st.info('Jalankan eksperimen GA untuk menghasilkan ringkasan dan grafik.')
        st.code('python -m src.ga_feature_selection')
        st.stop()
    summary = ga_results()
    selected = summary['selected']
    st.write(
        'Setiap bit mewakili satu variabel. Type dipilih sebagai satu kelompok, '
        'termasuk seluruh kolom hasil pengkodeannya. Fitness dihitung dari '
        'F1 validasi dikurangi penalti 0,02 × jumlah fitur / 6.'
    )
    columns = st.columns(3)
    columns[0].metric('Kromosom terbaik', selected['chromosome'])
    columns[1].metric('Fitur terpilih', f"{len(selected['features'])} dari 6")
    columns[2].metric('Fitness terbaik', f"{selected['fitness']:.4f}")
    st.caption('Urutan bit: ' + ', '.join(summary['chromosome_order']))
    st.image(str(GA_DIR / 'convergence.png'), width='stretch')
    st.caption(
        'Kurva menunjukkan kandidat terbaik pada setiap generasi. '
        'Nilai yang tetap menunjukkan bahwa belum ditemukan kandidat dengan fitness lebih tinggi.'
    )
    st.dataframe(
        pd.DataFrame([
            {
                'Seed': run['seed'],
                'Kromosom': run['ga']['chromosome'],
                'Fitness': run['ga']['fitness'],
                'F1 validasi': run['ga']['validation']['f1'],
                'Jumlah fitur': len(run['ga']['features']),
                'Subset unik dievaluasi': run['ga']['unique_evaluations'],
            }
            for run in summary['runs']
        ]),
        hide_index=True,
        width='stretch',
    )
    stats = summary['fitness']
    st.write(
        f"Fitness terbaik {stats['best']:.4f}, rata-rata {stats['mean']:.4f}, "
        f"dan simpangan baku {stats['std']:.4f}."
    )
    st.subheader('Fitur sebelum dan sesudah seleksi')
    by_seed = {run['seed']: run['ga']['features'] for run in summary['runs']}
    chosen_seed = st.selectbox('Seed untuk melihat fitur', list(by_seed), index=list(by_seed).index(selected['seed']))
    st.dataframe(
        pd.DataFrame([
            {'Fitur baseline': feature, 'Hasil GA': 'Terpilih' if feature in by_seed[chosen_seed] else 'Dikeluarkan'}
            for feature in summary['chromosome_order']
        ]),
        hide_index=True,
        width='stretch',
    )
    with st.expander('Pengaturan eksperimen GA'):
        st.json(summary['config'])

elif page == 'PSO Optimization':
    st.subheader('Optimasi Hyperparameter MLP dengan PSO (W14)')
    if not (PSO_DIR / 'summary.json').exists():
        st.info('Jalankan eksperimen PSO untuk menghasilkan ringkasan dan grafik.')
        st.code('python -m src.pso_optimization')
        st.stop()
    pso_sum = pso_results()
    best_pso = pso_sum['selected_pso']
    best_gapso = pso_sum['selected_ga_pso']

    st.write(
        'Seluruh empat konfigurasi (Baseline, GA+NN, PSO+NN, GA+PSO+NN) dilatih ulang menggunakan backend '
        '`DropoutMLP` dengan split tetap dan pembobotan kelas. PSO mencari kombinasi optimal `learning_rate`, '
        '`hidden_units`, `dropout`, dan `batch_size`.'
    )
    c1, c2, c3, c4 = st.columns(4)
    c1.metric('Best F1 Validasi (PSO+NN)', f"{best_pso['validation']['f1']:.4f}")
    c2.metric('Hidden Units (gbest)', f"{best_pso['hidden_layers'][0]}")
    c3.metric('Learning Rate (gbest)', f"{best_pso['learning_rate']:.5f}")
    c4.metric('Dropout / Batch', f"{best_pso['dropout']:.3f} / {best_pso['batch_size']}")

    st.image(str(PSO_DIR / 'convergence.png'), width='stretch')
    st.caption('Kurva konvergensi Global Best F1 pada data validasi untuk setiap seed (11, 22, 33).')

    st.subheader('Hasil terbaik per seed (PSO + NN & GA + PSO + NN)')
    comp_df = pd.read_csv(PSO_DIR / 'comparison.csv')
    pso_only = comp_df[comp_df['model'].isin(['C · PSO + NN', 'D · GA + PSO + NN'])]
    st.dataframe(pso_only, hide_index=True, width='stretch')

    with st.expander('Ruang pencarian & konfigurasi PSO'):
        st.json(pso_sum['config'])

elif page == 'Fuzzy Inference':
    st.subheader('Sistem Inferensi Fuzzy Mamdani (W15)')
    st.write(
        'FIS mengubah keluaran probabilitas kegagalan dari Neural Network bersama nilai **Tool wear** dan **Torque** '
        'menjadi skor prioritas perawatan (`0–100`) menggunakan metode **Mamdani** (operator `min`, agregasi `max`, '
        'defuzzifikasi **Centroid**).'
    )

    st.markdown('#### Simulator Interaktif FIS')
    sc1, sc2, sc3 = st.columns(3)
    sim_p = sc1.slider('Probabilitas Failure', 0.0, 1.0, 0.65, 0.01)
    sim_w = sc2.slider('Tool wear [min]', 0.0, 260.0, 180.0, 1.0)
    sim_t = sc3.slider('Torque [Nm]', 0.0, 80.0, 52.0, 0.5)
    f_res = evaluate_fuzzy(sim_p, sim_w, sim_t)
    _show_priority_banner(f_res['priority_label'], f_res['priority_score'])

    col_a, col_b = st.columns(2)
    with col_a:
        st.write('**Derajat keanggotaan input:**')
        st.json(f_res['membership_inputs'])
    with col_b:
        st.write('**Aktivasi himpunan output:**')
        st.json(f_res['activations'])

    if (FUZZY_DIR / 'membership_functions.png').exists():
        st.subheader('Fungsi Keanggotaan Input & Output')
        st.image(str(FUZZY_DIR / 'membership_functions.png'), width='stretch')

    st.subheader('Basis Aturan Fuzzy (18 Rules)')
    st.dataframe(
        pd.DataFrame(RULES_DESCRIPTION, columns=['Probabilitas', 'Tool Wear', 'Torque', 'Prioritas Output']),
        hide_index=True,
        width='stretch',
    )

    if (FUZZY_DIR / 'test_fuzzy_distribution.png').exists():
        st.subheader('Distribusi Prioritas Perawatan pada Test Set')
        st.image(str(FUZZY_DIR / 'test_fuzzy_distribution.png'), width='stretch')

elif page == 'Model Comparison':
    st.subheader('Perbandingan 4 Konfigurasi Model (Validation & Final Test)')

    if (PSO_DIR / 'summary.json').exists():
        pso_sum = pso_results()
        st.markdown('#### 1. Rata-rata Validasi (Seed 11, 22, 33 · Backend DropoutMLP)')
        labels = {
            'accuracy': 'Accuracy',
            'precision': 'Precision',
            'recall': 'Recall',
            'f1': 'F1',
            'average_precision': 'AP',
            'roc_auc': 'ROC AUC',
            'feature_count': 'Jumlah fitur',
            'search_seconds': 'Waktu total (detik)',
        }
        st.dataframe(
            pd.DataFrame([
                {'Model': name, **{label: round(res[key]['mean'], 4) for key, label in labels.items()}}
                for name, res in pso_sum['aggregate'].items()
            ]),
            hide_index=True,
            width='stretch',
        )
        with st.expander('Detail validasi setiap seed (W14)'):
            st.dataframe(pd.read_csv(PSO_DIR / 'comparison.csv'), hide_index=True, width='stretch')

    if (FUZZY_DIR / 'test_comparison.csv').exists():
        t_eval = test_results()
        st.markdown(f"#### 2. Evaluasi Final pada Test Split (UDI 8001–10000 · {t_eval['test_rows']:,} baris, {t_eval['test_failures']} failure)")
        st.dataframe(pd.read_csv(FUZZY_DIR / 'test_comparison.csv'), hide_index=True, width='stretch')
        best_m = t_eval['best_validation_model']
        best_f1 = t_eval['models'][best_m]['test']['f1']
        st.success(f"Model terbaik berdasarkan validasi: **{best_m}** dengan **F1 Test = {best_f1:.4f}**.")
    else:
        st.info('Jalankan `python -m src.evaluate_test` untuk melihat evaluasi final pada test split.')

    st.write(
        f"Dummy selalu non-failure pada validation: accuracy {meta['dummy_validation']['accuracy']:.2%}, "
        f"recall 0%, F1 0. Accuracy tinggi saja tidak menunjukkan kemampuan mendeteksi failure."
    )
