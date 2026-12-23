-- Kueri 4: Kelatenan ujung ke ujung (synthetic = 0)
SELECT device_id,
       ts_efektif,
       ts_terima,
       latensi_ms
FROM telemetri
WHERE synthetic = 0
  AND subtopik = 'telemetry/inference'
  AND latensi_ms IS NOT NULL
  AND ts_efektif >= :awal
  AND ts_efektif <= :akhir
ORDER BY latensi_ms ASC;
