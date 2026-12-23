set terminal pdfcairo enhanced size 14cm,8cm font "Sans,10"
set termoption noenhanced
set output "hasil/gbr/04_cdf_latensi.pdf"
set title "Fungsi Distribusi Kumulatif (CDF) Latensi Ujung ke Ujung"
set xlabel "Latensi (ms)"
set ylabel "Probabilitas Kumulatif F(x)"
set yrange [0:1.05]
set grid
unset key
plot "hasil/dat/04_cdf_latensi.dat" using 1:2 with linespoints pt 7 ps 0.5 lw 2 lc rgb "#0284c7"
