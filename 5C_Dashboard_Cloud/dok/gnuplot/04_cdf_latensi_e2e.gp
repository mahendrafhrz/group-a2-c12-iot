# Masukan: dat/04_cdf_latensi_e2e.dat (latensi_ms_terukur cdf)
load "gnuplot/umum.gp"
set output "gbr/04_cdf_latensi_e2e.pdf"
set logscale x 10
set xrange [100:30000]
set yrange [0:1]
set xlabel "Latensi ujung ke ujung terukur, ts\\_terima - ts\\_perangkat (ms, skala log)"
set ylabel "Proporsi kumulatif"
set key bottom right noreverse
plot "dat/04_cdf_latensi_e2e.dat" using 1:2 with steps ls 1 title "CDF empiris (batas atas)", \
     "" using ($1-1000 > 100 ? $1-1000 : 1/0):2 with steps ls 2 title "Batas bawah (terukur - 1000 ms)"
