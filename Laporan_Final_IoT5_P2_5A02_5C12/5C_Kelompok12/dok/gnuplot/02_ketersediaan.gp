# Masukan: dat/02_interval_daring.dat (jam_mulai jam_akhir), dat/09_boot.dat (kolom 2 = jam mulai boot)
load "gnuplot/umum.gp"
set output "gbr/02_ketersediaan.pdf"
set size ratio 0
set terminal pdfcairo size 14cm,5cm
set xlabel "Jam (WIB), 21 Desember 2026"
set xrange [0:24]
set xtics 0,2,24
set yrange [0:2]
set ytics ("Boot baru" 0.5, "Daring" 1.4)
unset grid
set grid xtics lc rgb "#D6DBE1"
set style fill solid 0.9 noborder
set key off
plot "dat/02_interval_daring.dat" using (($1+$2)/2):(1.4):(($2-$1)/2 > 0.02 ? ($2-$1)/2 : 0.02):(0.25) with boxxyerror lc rgb "#265C91", \
     "dat/09_boot.dat" using 2:(0.5) with points pt 2 ps 0.6 lc rgb "#842020"
