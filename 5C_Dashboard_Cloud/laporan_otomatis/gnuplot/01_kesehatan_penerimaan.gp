set terminal pdfcairo enhanced size 14cm,8cm font "Sans,10"
set termoption noenhanced
set output "hasil/gbr/01_kesehatan_penerimaan.pdf"
set title "Kesehatan Penerimaan MQTT per Perangkat"
set style data histograms
set style histogram clustered gap 1
set style fill solid 0.85 border -1
set boxwidth 0.8
set ylabel "Jumlah Pesan"
set xlabel "Device ID"
set grid ytics
set key top right
plot "hasil/dat/01_kesehatan_penerimaan.dat" using 2:xtic(1) title "Diterima" lc rgb "#22c55e", \
     "" using 3 title "Ditolak (Surat Mati)" lc rgb "#ef4444", \
     "" using 4 title "Duplikat QoS 1" lc rgb "#f59e0b"
