set terminal pdfcairo enhanced size 14cm,8cm font "Sans,10"
set termoption noenhanced
set output "hasil/gbr/06_perbandingan_perangkat.pdf"
set title "Pembandingan Latensi Antarperangkat (Median & IQR)"
set style fill solid 0.75 border -1
set boxwidth 0.45
set yrange [0:*]
set ylabel "Latensi (ms)"
set xlabel "Device ID"
set grid ytics
unset key
plot "hasil/dat/06_perbandingan_perangkat.dat" using 0:2:3:xtic(1) with boxerrorbars lc rgb "#8b5cf6"
