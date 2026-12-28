#!/usr/bin/env python3
"""DigiPark Instagram yayıncısı (GitHub Actions'ta çalışır).

takvim.json içindeki "onayli" öğelerden zamanı gelmiş olanları Instagram'a
yayınlar, sonucu takvim.json'a yazar. Medya dosyaları depodaki `medya`
dalındadır (raw.githubusercontent.com üzerinden herkese açık).

Ortam değişkenleri:
  IG_TOKEN, IG_ID      : GitHub Secrets
  SADECE_ID            : (isteğe bağlı) yalnızca bu id'li öğeyi, saatine bakmadan yayınla
  KURU_CALISMA=1       : hiçbir şey yayınlama, sadece ne yapılacağını yaz ve medya linklerini kontrol et
  SIMDI                : (test için) "2026-12-02T13:30" gibi İstanbul saati
"""
import json, os, sys, time, urllib.parse, urllib.request, urllib.error
from datetime import datetime, timedelta, timezone

GRAPH = "https://graph.facebook.com"
DEPO = os.environ.get("GITHUB_REPOSITORY", "digitaralab85-ctrl/digipark-yayin")
MEDYA_KOK = f"https://raw.githubusercontent.com/{DEPO}/medya/"
IST = timezone(timedelta(hours=3))
GECIKME_SINIRI = timedelta(hours=3)  # bundan daha eski kaçmış öğeler otomatik yayınlanmaz

TOKEN = os.environ.get("IG_TOKEN", "")
IG_ID = os.environ.get("IG_ID", "")
SADECE_ID = os.environ.get("SADECE_ID", "").strip()
KURU = os.environ.get("KURU_CALISMA", "") == "1"


def log(*a):
    print(*a, flush=True)


def istek(method, url, params=None, data=None, headers=None, timeout=120):
    if params:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        govde = e.read().decode(errors="replace")
        raise RuntimeError(f"{method} {url.split('?')[0]} -> HTTP {e.code}: {govde}") from None


def graph(method, yol, **params):
    params["access_token"] = TOKEN
    if method == "GET":
        return istek("GET", f"{GRAPH}/{yol}", params=params)
    body = urllib.parse.urlencode(params).encode()
    return istek("POST", f"{GRAPH}/{yol}", data=body,
                 headers={"Content-Type": "application/x-www-form-urlencoded"})


def medya_url(yol):
    return MEDYA_KOK + urllib.parse.quote(yol)


def medya_kontrol(yol):
    url = medya_url(yol)
    req = urllib.request.Request(url, method="HEAD")
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.headers.get("Content-Type"), int(r.headers.get("Content-Length") or 0)


def hazir_bekle(cid, sure=600):
    bitis = time.time() + sure
    while time.time() < bitis:
        d = graph("GET", cid, fields="status_code,status")
        kod = d.get("status_code")
        if kod == "FINISHED":
            return
        if kod in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Konteyner {cid} hata: {d}")
        time.sleep(10)
    raise RuntimeError(f"Konteyner {cid} {sure} sn içinde hazır olmadı")


def video_yukle(yol, **params):
    """Reels / video hikâye: dosyayı indirip Meta'ya doğrudan (resumable) yükler."""
    with urllib.request.urlopen(medya_url(yol), timeout=300) as r:
        veri = r.read()
    d = graph("POST", f"{IG_ID}/media", upload_type="resumable", **params)
    cid, uri = d["id"], d["uri"]
    istek("POST", uri, data=veri, timeout=600, headers={
        "Authorization": f"OAuth {TOKEN}",
        "offset": "0",
        "file_size": str(len(veri)),
    })
    return cid


class OnceHata(RuntimeError):
    """media_publish çağrılmadan önce oluşan hata: tekrar denemek güvenli (çift yayın olmaz)."""


def yayinla(o, deneme_sayisi=3):
    son = None
    for d in range(deneme_sayisi):
        try:
            cid = konteyner_hazirla(o)
            break
        except Exception as e:
            son = e
            log(f"   Deneme {d+1}/{deneme_sayisi} başarısız: {str(e)[:300]}")
            time.sleep(30)
    else:
        raise OnceHata(str(son))
    try:
        mid = graph("POST", f"{IG_ID}/media_publish", creation_id=cid)["id"]
    except Exception as e:
        # 2207006 = "medya bulunamadı": Instagram konteyneri yayınlamadı, hiçbir şey paylaşılmadı.
        # Bu durumda yeni konteynerle tekrar denemek güvenli (çift yayın olmaz).
        if "2207006" in str(e):
            raise OnceHata(str(e))
        raise
    try:
        bilgi = graph("GET", mid, fields="permalink,is_ai_generated")
        link = bilgi.get("permalink", "")
        if "is_ai_generated" in bilgi:
            log(f"   AI etiketi: {bilgi['is_ai_generated']}")
    except Exception:
        link = ""
    return mid, link


def konteyner_hazirla(o):
    tur = o["tur"]
    dosyalar = o["dosyalar"]
    aciklama = o.get("aciklama", "")
    if tur == "REELS":
        p = dict(media_type="REELS", caption=aciklama, share_to_feed="true")
        if o.get("kapak"):
            p["cover_url"] = medya_url(o["kapak"])
        # Instagram AI etiketi ("AI bilgisi"): gerçekçi AI seslendirme / Flow videosu olan
        # Reels için zorunlu (Meta, Aralık 2026). Öğede "ai_etiketi": false ile kapatılabilir.
        if o.get("ai_etiketi", True):
            p["is_ai_generated"] = "true"
        try:
            cid = video_yukle(dosyalar[0], **p)
        except Exception as e:
            if "is_ai_generated" not in str(e) or "is_ai_generated" not in p:
                raise
            log("   UYARI: is_ai_generated kabul edilmedi, etiketsiz yükleniyor: " + str(e)[:200])
            p.pop("is_ai_generated")
            cid = video_yukle(dosyalar[0], **p)
    elif tur == "STORIES":
        if dosyalar[0].lower().endswith(".mp4"):
            cid = video_yukle(dosyalar[0], media_type="STORIES")
        else:
            cid = graph("POST", f"{IG_ID}/media", media_type="STORIES",
                        image_url=medya_url(dosyalar[0]))["id"]
    elif tur == "IMAGE":
        cid = graph("POST", f"{IG_ID}/media", image_url=medya_url(dosyalar[0]),
                    caption=aciklama)["id"]
    elif tur == "CAROUSEL":
        cocuklar = []
        for f in dosyalar:
            if f.lower().endswith(".mp4"):
                c = video_yukle(f, media_type="VIDEO", is_carousel_item="true")
            else:
                c = graph("POST", f"{IG_ID}/media", image_url=medya_url(f),
                          is_carousel_item="true")["id"]
            hazir_bekle(c)
            cocuklar.append(c)
        cid = graph("POST", f"{IG_ID}/media", media_type="CAROUSEL",
                    children=",".join(cocuklar), caption=aciklama)["id"]
    else:
        raise RuntimeError(f"Bilinmeyen tür: {tur}")
    hazir_bekle(cid)
    return cid


def hesap_kaydet(simdi):
    """Günde bir kez takipçi sayısını hesap.json'a yazar (agent anket eşiği için okur)."""
    try:
        eski = json.load(open("hesap.json", encoding="utf-8"))
    except Exception:
        eski = {}
    bugun = simdi.strftime("%Y-%m-%d")
    if eski.get("tarih") == bugun:
        return
    try:
        d = graph("GET", IG_ID, fields="followers_count,media_count")
    except Exception as e:
        log(f"Hesap bilgisi alınamadı: {e}")
        return
    json.dump({"tarih": bugun, "takipci": d.get("followers_count"), "gonderi": d.get("media_count")},
              open("hesap.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    log(f"Takipçi: {d.get('followers_count')}")


def one_cikan_hatirlat(o):
    """Hikâye yayınlandıysa 'öne çıkana ekle' hatırlatması için GitHub issue açar."""
    hedef = o.get("one_cikan")
    gh = os.environ.get("GITHUB_TOKEN")
    if not hedef or not gh:
        return
    govde = json.dumps({
        "title": f"📌 Öne çıkana ekle: {hedef} ({o['tarih']} {o['saat']} hikâyesi)",
        "body": (f"@{DEPO.split('/')[0]} Az önce yayınlanan hikâyeyi **{hedef}** öne çıkanına ekleyin.\n\n"
                 "Instagram → profil → hikâye halkası → hikâyeyi açın → sağ altta **Öne çıkar** → "
                 f"**{hedef}**.\n\nHikâye 24 saat sonra kaybolur; bu süre içinde ekleyin. "
                 "Ekledikten sonra bu kaydı kapatın (Close issue)."),
    }).encode()
    try:
        istek("POST", f"https://api.github.com/repos/{DEPO}/issues", data=govde, headers={
            "Authorization": f"Bearer {gh}", "Accept": "application/vnd.github+json",
            "Content-Type": "application/json"})
        log("   Öne çıkan hatırlatması açıldı.")
    except Exception as e:
        log(f"   Hatırlatma açılamadı: {e}")


def main():
    if not KURU and (not TOKEN or not IG_ID):
        sys.exit("IG_TOKEN / IG_ID eksik")
    simdi = (datetime.fromisoformat(os.environ["SIMDI"]).replace(tzinfo=IST)
             if os.environ.get("SIMDI") else datetime.now(IST))
    with open("takvim.json", encoding="utf-8") as f:
        takvim = json.load(f)
    if takvim.get("duraklat") and not SADECE_ID:
        log(f"Yayın duraklatıldı: {takvim['duraklat']}")
        return
    if not KURU:
        hesap_kaydet(simdi)

    adaylar = []
    for o in takvim["ogeler"]:
        if SADECE_ID:
            if o["id"] == SADECE_ID:
                adaylar.append(o)
            continue
        if o.get("durum") != "onayli":
            continue
        zaman = datetime.fromisoformat(f"{o['tarih']}T{o['saat']}").replace(tzinfo=IST)
        if zaman <= simdi:
            if simdi - zaman > GECIKME_SINIRI:
                if not o.get("uyari"):
                    log(f"ATLANDI (çok gecikmiş, elle yayınlayın ya da SADECE_ID ile): {o['id']}")
                continue
            adaylar.append(o)

    if not adaylar:
        log(f"{simdi:%Y-%m-%d %H:%M} — yayınlanacak öğe yok.")
        return

    degisti = False
    hata = False
    for o in sorted(adaylar, key=lambda x: (x["tarih"], x["saat"])):
        log(f"==> {o['id']} ({o['tur']}, {o['tarih']} {o['saat']})")
        if o.get("durum") == "yayinlandi" and SADECE_ID:
            log("   Zaten yayınlanmış; tekrar yayınlanmıyor.")
            continue
        if KURU:
            for f in o["dosyalar"] + ([o["kapak"]] if o.get("kapak") else []):
                try:
                    ct, n = medya_kontrol(f)
                    log(f"   OK  {f}  {ct}  {n/1e6:.2f} MB")
                except Exception as e:
                    log(f"   EKSİK {f}: {e}")
                    hata = True
            log("   (kuru çalışma: yayınlanmadı)")
            continue
        try:
            mid, link = yayinla(o)
            o["durum"] = "yayinlandi"
            o["medya_id"] = mid
            o["link"] = link
            o["yayin_zamani"] = datetime.now(IST).strftime("%Y-%m-%d %H:%M")
            log(f"   YAYINLANDI {mid} {link}")
            if o["tur"] == "STORIES":
                one_cikan_hatirlat(o)
        except OnceHata as e:
            o["deneme"] = o.get("deneme", 0) + 1
            o["hata"] = str(e)[:500]
            if o["deneme"] >= 3:
                o["durum"] = "hata"
            log(f"::error::{o['id']} yayınlanamadı (çalışma {o['deneme']}/3, yayın öncesi; "
                f"{'bir sonraki kontrolde tekrar denenecek' if o['durum'] != 'hata' else 'vazgeçildi'}): {e}")
            hata = True
        except Exception as e:
            o["durum"] = "hata"
            o["hata"] = str(e)[:500]
            log(f"::error::{o['id']} yayın sırasında/sonrasında hata (tekrar denenmeyecek): {e}")
            hata = True
        degisti = True

    if degisti:
        with open("takvim.json", "w", encoding="utf-8") as f:
            json.dump(takvim, f, ensure_ascii=False, indent=2)
            f.write("\n")
    if hata:
        sys.exit(1)


if __name__ == "__main__":
    main()
