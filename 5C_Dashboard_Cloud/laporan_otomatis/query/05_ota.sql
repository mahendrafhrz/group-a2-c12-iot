-- Kueri 5: Kampanye OTA & durasi per keadaan (synthetic = 0)
SELECT k.campaign_id,
       k.target_device_id,
       k.status_kampanye,
       k.ts_dibuat,
       k.ts_selesai,
       r.state,
       r.durasi_detik
FROM ota_kampanye k
LEFT JOIN ota_riwayat_state r
  ON r.campaign_id = k.campaign_id AND r.synthetic = 0
WHERE k.ts_dibuat >= :awal
  AND k.ts_dibuat <= :akhir
ORDER BY k.ts_dibuat ASC, r.id ASC;
