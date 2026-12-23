set terminal pdfcairo enhanced size 14cm,8cm font "Sans,10"
set termoption noenhanced
set output "hasil/gbr/03_sebaran_inferensi.pdf"
set title "Sebaran Frekuensi Label Inferensi"
set style data boxes
set style fill solid 0.8 border -1
set boxwidth 0.55
set yrange [0:*]
set ylabel "Frekuensi Sampel"
set xlabel "Label Inferensi"
set grid ytics
unset key
plot "hasil/dat/03_sebaran_inferensi.dat" using 0:2:xtic(1) with boxes lc rgb "#6366f1"
