#![no_std]
#![no_main]

mod model;
mod vektor_uji;

use embassy_executor::Spawner;
use embassy_time::{Duration, Instant, Timer};
use esp_backtrace as _;
use esp_hal::clock::CpuClock;
use esp_hal::timer::timg::TimerGroup;
use esp_println::println;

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

    // Jalankan uji silang 100 vektor acuan + ukur waktu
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
    println!("======================================\n");

    // Loop diam agar tidak restart
    loop {
        Timer::after(Duration::from_secs(10)).await;
    }
}