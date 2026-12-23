set terminal pdfcairo enhanced size 14cm,8cm font "Sans,10"
set termoption noenhanced
set output "hasil/gbr/05_durasi_ota.pdf"
set title "Rata-rata Lama Berada per Keadaan OTA"
set style data boxes
set style fill solid 0.8 border -1
set boxwidth 0.55
set yrange [0:*]
set ylabel "Rata-rata Durasi (detik)"
set xlabel "Keadaan OTA"
set xtics rotate by -20
set grid ytics
unset key
plot "hasil/dat/05_durasi_ota.dat" using 0:2:xtic(1) with boxes lc rgb "#14b8a6"
