# Masukan: dat/06_linimasa_ota.dat (jam_mulai jam_akhir indeks kode), dat/06_label_kampanye.dat
load "gnuplot/umum.gp"
set output "gbr/06_linimasa_ota.pdf"
set terminal pdfcairo size 15cm,12cm
set xlabel "Jam (WIB), 21 Desember 2026"
set ylabel "Kampanye (urut waktu dibuat), versi sasaran"
set xrange [0.9:15.7]
set xtics 1,1,15
set yrange [-0.7:25.7]
set ytics font ",7"
unset grid
set grid xtics lc rgb "#E3E7EC"
set style fill solid 0.9 noborder
set key inside top left vertical samplen 1 font ",8" box lc rgb "#CCCCCC" opaque
warna(k) = k==1 ? 0x9AA5B1 : k==2 ? 0x265C91 : k==3 ? 0x7A5195 : k==4 ? 0xC98A2B : 0
plot "dat/06_linimasa_ota.dat" using (($1+$2)/2):($4==7 ? $3 : 1/0):(($2-$1)/2):(0.18) with boxxyerror fs solid 0.55 lc rgb "#B8BEC6" title "macet (tanpa keadaan berikutnya)", \
     for [k=1:4] "dat/06_linimasa_ota.dat" using (($1+$2)/2):($4==k ? $3 : 1/0):(($2-$1)/2):(0.32) with boxxyerror lc rgb sprintf("#%06X",warna(k)) title word("OFFERED DOWNLOADING VERIFYING/READY REBOOTING/SELF\\_TEST",k), \
     "" using 1:($4==5 ? $3 : 1/0) with points pt 7 ps 0.9 lc rgb "#185636" title "CONFIRMED", \
     "" using 1:($4==6 ? $3 : 1/0) with points pt 2 ps 1.0 lw 2 lc rgb "#842020" title "FAILED", \
     "dat/06_label_kampanye.dat" using (0.9):1:ytic(sprintf("%s (%s)",stringcolumn(2),stringcolumn(3))) with points ps 0 notitle
