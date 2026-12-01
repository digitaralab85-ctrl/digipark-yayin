#!/usr/bin/env python3
"""Gemini TTS ile seslendirme: metni WAV'a çevirir.
Kullanım: seslendir.py <ses_adi> <cikti.wav> "<metin>"   (GEMINI_API_KEY ortamda)"""
import base64, json, os, sys, time, urllib.request, urllib.error, wave

MODELLER = ["gemini-3.1-flash-tts-preview", "gemini-2.5-flash-preview-tts"]
TARZ = ("Türkçe, sıcak, samimi ama profesyonel bir tonla; bir işletme sahibine "
        "konuşur gibi, doğal hızda ve net telaffuzla oku. \"DigiPark\" kelimesini "
        "'dici park' diye oku: ")

def sentezle(ses, metin):
    anahtar = os.environ["GEMINI_API_KEY"]
    govde = json.dumps({
        "contents": [{"parts": [{"text": TARZ + metin}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": ses}}},
        },
    }).encode()
    son_hata = None
    for model in MODELLER:
        for deneme in range(4):
            req = urllib.request.Request(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                data=govde, method="POST",
                headers={"Content-Type": "application/json", "x-goog-api-key": anahtar})
            try:
                with urllib.request.urlopen(req, timeout=180) as r:
                    d = json.load(r)
                veri = d["candidates"][0]["content"]["parts"][0]["inlineData"]["data"]
                print(f"model: {model}, ses: {ses}", file=sys.stderr)
                return base64.b64decode(veri)
            except urllib.error.HTTPError as e:
                son_hata = f"{model} HTTP {e.code}: {e.read().decode(errors='replace')[:300]}"
                print(son_hata, file=sys.stderr)
                if e.code == 429:
                    time.sleep(30 * (deneme + 1)); continue
                break
            except (KeyError, IndexError) as e:
                son_hata = f"{model} beklenmeyen yanıt: {e}"; print(son_hata, file=sys.stderr); break
    sys.exit(f"Seslendirme başarısız: {son_hata}")

if __name__ == "__main__":
    ses, cikti, metin = sys.argv[1], sys.argv[2], sys.argv[3]
    pcm = sentezle(ses, metin)
    with wave.open(cikti, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(pcm)
