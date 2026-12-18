#![no_std]
#![no_main]

mod model;
mod vektor_uji;

use core::hint::black_box;
use embassy_executor::Spawner;
use embassy_time::{Duration, Instant, Timer};
use esp_backtrace as _;
use esp_hal::clock::CpuClock;
use esp_hal::timer::timg::TimerGroup;
use esp_println::println;

const N_BENCH: usize = 1000;

#[esp_hal_embassy::main]
async fn main(_spawner: Spawner) {
    let mut config = esp_hal::Config::default();
    config.cpu_clock = CpuClock::max();
    let peripherals = esp_hal::init(config);

    let timg0 = TimerGroup::new(peripherals.TIMG0);
    esp_hal_embassy::init(timg0.timer0);

    println!("\n======================================");
    println!("  IoT 5A - P2 (D2) Uji Inferensi M4   ");
    println!("======================================");

    // 1. Uji silang 100 vektor acuan (T-INF-01)
    let mut cocok = 0usize;
    let t_mulai = Instant::now();

    for i in 0..vektor_uji::N_UJI {
        let pred_rs = model::prediksi(&vektor_uji::VEKTOR_UJI[i]);
        if pred_rs == vektor_uji::PRED_I8_PY[i] {
            cocok += 1;
        }
    }

    let durasi_us = t_mulai.elapsed().as_micros();
    let rata_us = durasi_us / (vektor_uji::N_UJI as u64);

    println!(
        "[M4 OK] Cocok ESP32-S3 vs Python pred_i8: {}/{}",
        cocok,
        vektor_uji::N_UJI
    );
    println!(
        "[M4 OK] Total waktu {} vektor: {} us | Rata-rata: {} us/inferensi",
        vektor_uji::N_UJI,
        durasi_us,
        rata_us
    );

    // 2. Benchmark 1.000 pengulangan (T-INF-03) — cache panas setelah uji 100 vektor
    let mut waktu_us = [0u32; N_BENCH];
    for k in 0..N_BENCH {
        let idx = k % vektor_uji::N_UJI;
        let t0 = Instant::now();
        let out = model::prediksi(black_box(&vektor_uji::VEKTOR_UJI[idx]));
        let dt = t0.elapsed().as_micros() as u32;
        black_box(out);
        waktu_us[k] = dt;
    }

    // Cetak data mentah CSV ke serial (untuk disimpan ke hasil/waktu_inferensi.csv)
    println!("[CSV_START]");
    println!("iterasi,waktu_us");
    for k in 0..N_BENCH {
        println!("{},{}", k + 1, waktu_us[k]);
    }
    println!("[CSV_END]");

    // Urutkan salinan untuk hitung min, median, p95, max di papan
    waktu_us.sort_unstable();
    let min_us = waktu_us[0];
    let median_us = waktu_us[N_BENCH / 2];
    let p95_us = waktu_us[(N_BENCH * 95) / 100];
    let max_us = waktu_us[N_BENCH - 1];

    println!("[T-INF-03] N={} | CPU=240MHz (max) | Cache=panas", N_BENCH);
    println!(
        "[T-INF-03] Min={} us | Median={} us | p95={} us | Max={} us",
        min_us, median_us, p95_us, max_us
    );
    println!("======================================\n");

    loop {
        Timer::after(Duration::from_secs(10)).await;
    }
}
