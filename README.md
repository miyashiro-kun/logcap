# ADB Log Capture

GUI Windows untuk merekam dmesg, xlog, dan logcat. Python dan ADB sudah ada di dalam EXE.

## Membuat EXE
1. Buat repo kosong di GitHub.
2. Ekstrak proyek ini, lalu di foldernya jalankan:

       git init -b main
       git add .
       git commit -m "Initial commit"
       git remote add origin https://github.com/USERNAME/REPO.git
       git push -u origin main

3. Buka tab **Actions**, tunggu selesai, unduh artifact **ADBLogCapture**.

Tanpa Git: unggah semua file lewat web GitHub (pastikan `.github/workflows/build.yml` ikut).

Untuk membuat Release: `git tag v1.0.0` lalu `git push origin v1.0.0`.

## Pemakaian
- Aktifkan USB debugging dan izinkan komputer di HP.
- Driver USB dari pabrikan HP mungkin tetap perlu dipasang.
- dmesg dan xlog umumnya butuh root. Di HP biasa, pakai logcat.
