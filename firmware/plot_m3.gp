set terminal pngcairo size 640,560 enhanced font 'Arial,11'
set output 'hasil/heatmap_cm_m3.png'

set datafile separator ","
set title "Matriks Kerancuan (Gabungan Batch 8-10)"
set xlabel "Kelas Prediksi (0-5)"
set ylabel "Kelas Asli (0-5)"
set yrange [-0.5:5.5] reverse
set xrange [-0.5:5.5]
set palette defined (0 "#f7fbff", 100 "#6baed6", 300 "#08306b")
plot 'hasil/matriks_kerancuan.csv' matrix with image notitle, \
     'hasil/matriks_kerancuan.csv' matrix using 1:2:(sprintf("%d", $3)) with labels font ",11" notitle