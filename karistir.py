#!/usr/bin/env python3
"""Videoya seslendirme + fon müziği ekler (müzik konuşma altında kısılır).
Kullanım: karistir.py <video.mp4> <ses.wav|-> <muzik.mp3|-> <cikti.mp4> [muzik_seviyesi=0.38]"""
import subprocess, sys

def sure(f):
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries",
        "format=duration", "-of", "csv=p=0", f]).decode().strip())

def main():
    video, ses, muzik, cikti = sys.argv[1:5]
    seviye = float(sys.argv[5]) if len(sys.argv) > 5 else 0.38
    vs = sure(video)
    girdi = ["-i", video]
    filtre = []
    n = 1
    if ses != "-":
        ss = sure(ses)
        tempo = min(max(ss / (vs - 0.6), 1.0), 1.25)
        girdi += ["-i", ses]
        filtre.append(f"[{n}:a]aformat=sample_rates=44100:channel_layouts=stereo,"
                      f"atempo={tempo:.3f},adelay=300|300,apad,atrim=0:{vs:.3f}[v]")
        si = n; n += 1
    if muzik != "-":
        girdi += ["-stream_loop", "-1", "-i", muzik]
        filtre.append(f"[{n}:a]aformat=sample_rates=44100:channel_layouts=stereo,atrim=0:{vs:.3f},"
                      f"volume={seviye},afade=t=in:d=0.6,afade=t=out:st={max(vs-1.0,0):.3f}:d=1.0[m]")
    if ses != "-" and muzik != "-":
        filtre.append("[v]asplit=2[v1][v2]")
        filtre.append("[m][v1]sidechaincompress=threshold=0.03:ratio=6:attack=30:release=500[mk]")
        filtre.append("[mk][v2]amix=inputs=2:normalize=0:duration=first,loudnorm=I=-14:TP=-1.5[a]")
    elif ses != "-":
        filtre.append("[v]loudnorm=I=-14:TP=-1.5[a]")
    elif muzik != "-":
        filtre.append("[m]loudnorm=I=-16:TP=-1.5[a]")
    else:
        sys.exit("ses ya da müzik gerekli")
    subprocess.check_call(["ffmpeg", "-v", "error", "-y", *girdi, "-filter_complex", ";".join(filtre),
        "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
        "-ar", "44100", "-t", f"{vs:.3f}", "-movflags", "+faststart", cikti])

if __name__ == "__main__":
    main()
