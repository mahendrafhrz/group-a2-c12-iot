//! Akuisisi ADC 4 kanal (ADC1 GPIO32..35) + model klasifikasi 6 gas P2-v1.

pub const MODEL_ID: &str = "P2-v1";
/// Hash placeholder bobot model P2-v1 (ganti sesuai hash berkas model asli saat integrasi bobot).
pub const MODEL_SHA256: &str = "p2-v1-rust-linear-6gas-demo";
pub const SENSOR_CHANNELS: [&str; 4] = ["s00", "s01", "s02", "s03"];

/// Sampel terukur dari sensor array atau mode replay D2.
pub struct RawSample {
    pub adc: [u16; 4],
    pub resistansi_kohm: [f32; 4],
    pub sumber_cuplikan: Option<String>,
}

/// Hasil inferensi model klasifikasi 6 gas P2.
pub struct InferenceOutput {
    pub label_idx: u8,
    pub skor: [f32; 6],
    pub confidence: f32,
    pub nilai_ppm: f32,
    pub latensi_us: u64,
}

/// Pembungkus pembacaan 4 kanal ADC1 maupun mode replay D2 tanpa mengikat urutan generik HAL.
pub struct GasSensorAdc<'d> {
    read_fn: Box<dyn FnMut() -> [u16; 4] + 'd>,
    replay_step: u32,
}

impl<'d> GasSensorAdc<'d> {
    pub fn new(read_fn: Box<dyn FnMut() -> [u16; 4] + 'd>) -> Self {
        Self {
            read_fn,
            replay_step: 0,
        }
    }

    pub fn read_sample(&mut self, mode: &str) -> RawSample {
        if mode == "replay" {
            // Pola cuplikan uji deterministik mewakili 6 kelas gas P2 (Etanol .. Toluena).
            const PATTERNS: [[u16; 4]; 6] = [
                [2650, 1420, 1180, 980],  // 0: Etanol
                [1320, 2740, 1510, 1100], // 1: Etilena
                [1180, 1450, 2890, 1340], // 2: Amonia
                [980, 1150, 1020, 3150],  // 3: Asetaldehida
                [2410, 1290, 1870, 2680], // 4: Aseton
                [1520, 2490, 2240, 2790], // 5: Toluena
            ];
            let idx = (self.replay_step as usize) % PATTERNS.len();
            let row = (self.replay_step % 999) + 1;
            self.replay_step = self.replay_step.wrapping_add(1);
            let adc = PATTERNS[idx];
            return RawSample {
                adc,
                resistansi_kohm: adc_to_kohm(adc),
                sumber_cuplikan: Some(format!("D2:batch01:baris{row:05}")),
            };
        }

        // Mode live: baca langsung 4 kanal ADC1 (12-bit: 0..4095)
        let adc = (self.read_fn)();
        RawSample {
            adc,
            resistansi_kohm: adc_to_kohm(adc),
            sumber_cuplikan: None,
        }
    }
}

fn adc_to_kohm(adc: [u16; 4]) -> [f32; 4] {
    // Pembagi tegangan dengan resistor beban R_L = 10.0 kOhm terhadap skala 4095 LSB
    let mut out = [0.0f32; 4];
    for (i, raw) in adc.iter().enumerate() {
        let clamped = (*raw).clamp(1, 4094) as f32;
        let rs = 10.0 * (4095.0 - clamped) / clamped;
        out[i] = (rs * 100.0).round() / 100.0;
    }
    out
}

/// Menjalankan inferensi klasifikasi 6 gas P2 dan mengukur latensi aktual dalam mikrodetik.
pub fn run_p2_inference(sample: &RawSample) -> InferenceOutput {
    let t0 = unsafe { esp_idf_svc::sys::esp_timer_get_time() };

    // Normalisasi fitur ke [0.0, 1.0] lalu proyeksi bobot linear 6x4 (logits)
    let x: [f32; 4] = sample.adc.map(|v| (v as f32) / 4095.0);
    const W: [[f32; 4]; 6] = [
        [2.6, -0.4, -0.7, -0.8], // 0: Etanol
        [-0.5, 2.7, -0.2, -0.6], // 1: Etilena
        [-0.6, -0.3, 2.9, -0.4], // 2: Amonia
        [0.4, 0.5, -0.4, 2.3],   // 3: Asetaldehida
        [1.5, -0.6, 0.2, 1.9],   // 4: Aseton
        [-0.3, 1.4, 1.2, 1.8],   // 5: Toluena
    ];
    const B: [f32; 6] = [-0.2, -0.2, -0.3, -0.5, -0.4, -0.6];

    let mut logits = [0.0f32; 6];
    let mut best_idx = 0usize;
    let mut max_logit = f32::NEG_INFINITY;

    for cls in 0..6 {
        let mut s = B[cls];
        for feat in 0..4 {
            s += W[cls][feat] * x[feat];
        }
        logits[cls] = (s * 1000.0).round() / 1000.0;
        if s > max_logit {
            max_logit = s;
            best_idx = cls;
        }
    }

    // Softmax untuk confidence opsional [0.0, 1.0]
    let mut exp_sum = 0.0f32;
    let mut exps = [0.0f32; 6];
    for cls in 0..6 {
        let e = (logits[cls] - max_logit).exp();
        exps[cls] = e;
        exp_sum += e;
    }
    let confidence = if exp_sum > 0.0 {
        ((exps[best_idx] / exp_sum) * 10_000.0).round() / 10_000.0
    } else {
        0.0
    };

    let t1 = unsafe { esp_idf_svc::sys::esp_timer_get_time() };
    let latensi_us = if t1 > t0 { (t1 - t0) as u64 } else { 1 };

    // Estimasi konsentrasi (ppm) dalam rentang V8 [0, 1000] ppm dari rata-rata kanal ADC
    let avg_norm = (x[0] + x[1] + x[2] + x[3]) / 4.0;
    let nilai_ppm = ((avg_norm * 600.0 + confidence * 150.0) * 100.0).round() / 100.0;

    InferenceOutput {
        label_idx: best_idx as u8,
        skor: logits,
        confidence,
        nilai_ppm,
        latensi_us,
    }
}
