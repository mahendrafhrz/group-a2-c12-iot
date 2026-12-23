-- Kueri 1: Kesehatan penerimaan (wajib menyaring synthetic = 0)
SELECT device_id,
       jam_utc,
       SUM(diterima) AS diterima,
       SUM(ditolak) AS ditolak,
       SUM(duplikat) AS duplikat
FROM penghitung_penerimaan
WHERE synthetic = 0
  AND jam_utc >= :awal_jam
  AND jam_utc <= :akhir_jam
GROUP BY device_id, jam_utc
ORDER BY jam_utc ASC, device_id ASC;
