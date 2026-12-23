set term pdfcairo size 6.2in,2.85in font "Liberation Sans,11"
set output 'drift.pdf'
set datafile separator ','
set yrange [0.68:0.95]
set xrange [0:17]
set xtics ("B8   (1,5)" 1.5,"B9   (6)" 6,"B10   (15)" 15)
set xlabel 'Batch uji dan jarak dari B7 (bulan)'
set ylabel 'Skor'
set key above horizontal
set grid ytics lc rgb '#ced8df'
set border 3
set tics nomirror
plot for [i=4:6] 'drift.dat' using ($1==8?1.5:$1==9?6:15):i with linespoints lw 2 pt (i*2-3) lc rgb word('#126c72 #d66a28 #38477d',i-3) title word('Macro-F1 Balanced_accuracy Akurasi',i-3) noenhanced
reset
set term pdfcairo size 4.9in,3.45in font "Liberation Sans,11"
set output 'matriks.pdf'
set datafile separator ','
set palette defined (0 '#eff6f6',300 '#86c6bd',660 '#08445b')
unset colorbox
set xrange [-0.5:5.5]
set yrange [5.5:-0.5]
set xtics 0,1,5
set ytics 0,1,5
set xlabel 'Indeks prediksi'
set ylabel 'Indeks acuan'
set tics scale 0
plot 'matriks.dat' matrix with image notitle,'' matrix using 1:2:(sprintf('%d',$3)):($3>400?0xffffff:0x102541) with labels tc rgb variable notitle
reset
set term pdfcairo size 6.1in,2.25in font "Liberation Sans,10"
set output 'model.pdf'
set key above horizontal
set border 3
set tics nomirror
set grid ytics lc rgb '#dfebed'
set xtics ("B8" 8,"B9" 9,"B10" 10)
set xrange [7.65:10.35]
set yrange [0:1.05]
set ytics 0.2
set boxwidth 0.28
set style fill solid 1 noborder
set ylabel 'Macro-F1'
plot 'model.dat' using ($1-0.15):2 with boxes lc rgb '#125C64' title 'Regresi logistik', '' using ($1+0.15):3 with boxes lc rgb '#cf7337' title 'Ridge', '' using ($1-0.15):($2+0.06):(sprintf('%.3f',$2)) with labels notitle, '' using ($1+0.15):($3+0.06):(sprintf('%.3f',$3)) with labels notitle
