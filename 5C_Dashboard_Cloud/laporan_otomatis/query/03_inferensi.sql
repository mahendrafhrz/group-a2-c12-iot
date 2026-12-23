-- Kueri 3: Sebaran hasil inferensi (synthetic = 0)
SELECT device_id,
       ts_efektif,
       label_inferensi,
       nilai_inferensi,
       skor_kepercayaan,
       di_luar_rentang
FROM telemetri
WHERE synthetic = 0
  AND subtopik = 'telemetry/inference'
  AND ts_efektif >= :awal
  AND ts_efektif <= :akhir
ORDER BY ts_efektif ASC;
