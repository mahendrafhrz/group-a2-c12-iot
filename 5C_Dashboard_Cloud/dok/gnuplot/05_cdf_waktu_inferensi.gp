# Masukan: dat/05_cdf_waktu_inferensi.dat (waktu_inferensi_us cdf)
load "gnuplot/umum.gp"
set output "gbr/05_cdf_waktu_inferensi.pdf"
set logscale x 10
set xrange [150:3000]
set yrange [0:1]
set xlabel "Waktu inferensi di ESP32 (mikrodetik, skala log)"
set ylabel "Proporsi kumulatif"
set key bottom right noreverse
plot "dat/05_cdf_waktu_inferensi.dat" using 1:2 with steps ls 1 title "CDF empiris"
