# digipark-yayin

@digipark_app Instagram hesabı için otomatik yayın.

- `takvim.json`: yayın takvimi. Yalnızca `"durum": "onayli"` öğeler yayınlanır; saatler İstanbul saatidir.
- `medya` dalı: haftanın görsel/videoları (her hafta tek commit olarak yenilenir).
- `.github/workflows/yayin.yml`: 08:00–21:30 arası her 30 dakikada zamanı gelen onaylı öğeleri yayınlar, sonucu takvime yazar.
- `.github/workflows/baglanti-testi.yml`: token kontrolü (yalnızca okuma).

Elle yayın: Actions → "Instagram yayını" → Run workflow → `sadece_id` alanına öğe id'si.
