# Masukan: dat/07_durasi_ota.dat (keadaan rata_durasi_s)
load "gnuplot/umum.gp"
set output "gbr/07_durasi_ota.pdf"
set style data histograms
set style fill solid 0.85 border lc rgb "#444444"
set boxwidth 0.6
set xlabel "Keadaan OTA"
set ylabel "Rata-rata lama (detik)"
set yrange [0:*]
set xtics font ",8"
set key off
plot "dat/07_durasi_ota.dat" using 2:xtic(stringcolumn(1)) lc rgb "#265C91", \
     "" using 0:($2+15):(sprintf("%.1f",$2)) with labels font ",9" notitle
