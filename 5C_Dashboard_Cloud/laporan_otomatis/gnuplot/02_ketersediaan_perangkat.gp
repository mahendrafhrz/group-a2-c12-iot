set terminal pdfcairo enhanced size 14cm,8cm font "Sans,10"
set termoption noenhanced
set output "hasil/gbr/02_ketersediaan_perangkat.pdf"
set title "Ketersediaan Perangkat (Proporsi Daring)"
set style data boxes
set style fill solid 0.8 border -1
set boxwidth 0.55
set yrange [0:105]
set ylabel "Proporsi Daring (%)"
set xlabel "Device ID"
set grid ytics
unset key
plot "hasil/dat/02_ketersediaan_perangkat.dat" using 0:2:xtic(1) with boxes lc rgb "#38bdf8"
