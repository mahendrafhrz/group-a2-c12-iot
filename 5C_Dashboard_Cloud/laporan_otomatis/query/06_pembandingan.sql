-- Kueri 6: Data pembandingan antarperangkat (synthetic = 0)
SELECT device_id,
       latensi_ms,
       nilai_inferensi
FROM telemetri
WHERE synthetic = 0
  AND subtopik = 'telemetry/inference'
  AND latensi_ms IS NOT NULL
  AND ts_efektif >= :awal
  AND ts_efektif <= :akhir
ORDER BY device_id ASC, ts_efektif ASC;
