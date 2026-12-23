-- Kueri 2: Ketersediaan & episode luring perangkat (synthetic = 0)
SELECT e.device_id,
       e.alasan,
       e.mulai_ts,
       COALESCE(e.selesai_ts, :akhir) AS selesai_ts,
       e.durasi_detik
FROM episode_luring e
WHERE e.synthetic = 0
  AND e.mulai_ts <= :akhir
  AND (e.selesai_ts IS NULL OR e.selesai_ts >= :awal)
ORDER BY e.device_id ASC, e.mulai_ts ASC;
