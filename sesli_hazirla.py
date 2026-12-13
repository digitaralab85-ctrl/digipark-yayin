#!/usr/bin/env python3
"""takvim.json'da "seslendirme" alanı olup henüz sesli hali üretilmemiş Reels'leri
seslendirir + müzik ekler. Medya dalının çalışma kopyası ./medya-dal içinde olmalı.
Sesli videoyu <ad>_sesli.mp4 olarak yanına yazar ve takvimdeki dosya yolunu günceller."""
import json, os, subprocess, sys, time

takvim = json.load(open("takvim.json", encoding="utf-8"))
yapilan = 0
for o in takvim["ogeler"]:
    s = o.get("seslendirme")
    if not s or o["tur"] != "REELS" or o.get("durum") in ("yayinlandi", "atlandi", "video-bekliyor"):
        continue
    if not o.get("dosyalar"):  # Flow Reel: video henüz gelmedi
        continue
    kaynak = o["dosyalar"][0]
    if kaynak.endswith("_sesli.mp4"):
        continue
    hedef = kaynak[:-4] + "_sesli.mp4"
    if yapilan:
        time.sleep(25)  # Gemini ücretsiz katman dakika sınırı
    print(f"==> {o['id']}: {s['ses']} + {s.get('muzik','-')}", flush=True)
    subprocess.check_call([sys.executable, "seslendir.py", s["ses"], "/tmp/ses.wav", s["metin"]])
    muzik = f"muzik/{s['muzik']}" if s.get("muzik") else "-"
    args = [sys.executable, "karistir.py", f"medya-dal/{kaynak}", "/tmp/ses.wav", muzik, f"medya-dal/{hedef}"]
    if s.get("seviye"):
        args.append(str(s["seviye"]))
    subprocess.check_call(args)
    o["dosyalar"][0] = hedef
    yapilan += 1

json.dump(takvim, open("takvim.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print(f"{yapilan} Reel seslendirildi.")
