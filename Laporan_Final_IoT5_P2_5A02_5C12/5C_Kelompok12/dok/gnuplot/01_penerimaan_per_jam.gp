# Masukan: dat/01_penerimaan_per_jam.dat (jam_wib diterima duplikat ditolak)
load "gnuplot/umum.gp"
set output "gbr/01_penerimaan_per_jam.pdf"
set style data histograms
set style histogram clustered gap 1.5
set style fill solid 0.85 border lc rgb "#444444"
set xlabel "Jam (WIB), 21 Desember 2026"
set ylabel "Jumlah pesan per jam"
set yrange [0:*]
set key top right noreverse
plot "dat/01_penerimaan_per_jam.dat" using 2:xtic(1) lc rgb "#265C91" title "Diterima", \
     "" using 3 lc rgb "#C98A2B" fill pattern 4 title "Duplikat QoS 1 dibuang", \
     "" using 4 lc rgb "#842020" title "Ditolak (surat mati)"
