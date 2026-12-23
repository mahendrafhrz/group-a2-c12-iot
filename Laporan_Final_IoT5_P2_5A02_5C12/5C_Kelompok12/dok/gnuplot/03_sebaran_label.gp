# Masukan: dat/03_sebaran_label.dat (kelas label jumlah)
load "gnuplot/umum.gp"
set output "gbr/03_sebaran_label.pdf"
set style data histograms
set style fill solid 0.85 border lc rgb "#444444"
set boxwidth 0.6
set xlabel "Label hasil inferensi (kelas P2)"
set ylabel "Jumlah sampel"
set yrange [0:*]
set key off
plot "dat/03_sebaran_label.dat" using 3:xtic(sprintf("%d %s",$1,stringcolumn(2))) lc rgb "#265C91", \
     "" using 0:($3+40):3 with labels font ",9" notitle
