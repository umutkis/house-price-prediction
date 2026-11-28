# house-price-prediction
Cloud-based house price prediction using TensorFlow, FastAPI, PostgreSQL, Docker, and AWS EC2.

## Yerel kurulum

Docker ve Docker Compose ile proje dizininde çalıştırın. İlk komut mevcut bir `.env` dosyasını korur.

```bash
test -f .env || (umask 077 && printf 'POSTGRES_PASSWORD=%s\n' "$(openssl rand -hex 24)" > .env)
docker compose up --build -d --wait
```

[Tahmin formundan](http://127.0.0.1:8000/) konut bilgilerini girip fiyatı TL olarak görebilirsiniz. `Örnek doldur` düğmesi deneme bilgilerini yerleştirir.

API, `ann_100_50_cepheli` modelini başlangıçta yükler. Başarılı tahminlerin girdisi, fiyatı, model adı ve zamanı PostgreSQL'de `predictions` tablosuna kaydedilir. PostgreSQL dışarıya port açmaz. `postgres_data` birimi, `docker compose down` sonrası kayıtları saklar.

Son kayıtları incelemek için:

```bash
docker compose exec db psql -U house_app -d house_prices \
  -c 'SELECT id, created_at, model, predicted_price_tl FROM predictions ORDER BY id DESC LIMIT 5;'
```

`APP_PORT` değerini `.env` içinde değiştirerek yerel portu seçebilirsiniz. Varsayılan bağlantı adresi `127.0.0.1`.

## Tahmin API'si

[Swagger arayüzü](http://127.0.0.1:8000/docs) ile doğrudan istek gönderebilirsiniz. `GET /health` modelin ve veritabanının hazır olduğunu gösterir.

```bash
curl -X POST http://127.0.0.1:8000/predict \
  -H 'Content-Type: application/json' \
  -d '{
    "district": "Kadıköy",
    "neighborhood": "Kozyatağı",
    "rooms": 3,
    "halls": 1,
    "gross_sqm": 120,
    "net_sqm": 98,
    "building_age": 12,
    "total_floors": 5,
    "bathroom_count": 2,
    "floor": 3,
    "heating_type": "Combi Boiler",
    "usage_status": "Vacant",
    "deed_status": "Condominium Title",
    "furnished": false,
    "is_in_complex": true,
    "credit_eligible": true,
    "exchange": false,
    "orientation": ["North", "East"]
  }'
```

Başarılı yanıt, `model` alanında modelin adını ve `predicted_price_tl` alanında tahmini fiyatı döndürür. Geçersiz girdiler için HTTP 422 döner.

- Zorunlu alanlar `district`, `neighborhood`, `rooms`, `halls`, `gross_sqm`, `net_sqm` ve `building_age`.
- `bathroom_count` veya `total_floors` boşsa eğitim medyanları kullanılır. `floor` ve `floor_category`, zemin ve son kat bilgilerinin türetilmesi için kullanılabilir. Kat kategorisinde `Ground Floor` ve `Top Floor` eğitimdeki karşılıklarıyla işlenir.
- `orientation` en fazla iki komşu yön alabilir. `North` ile `South` ve `East` ile `West` birlikte gönderilirse HTTP 422 döner. Boş liste veya `null`, bilinmeyen cephe olarak işlenir.
- Kategori adları eğitimdeki yazımla eşleşir. Eğitimde görülmeyen kategorinin ilgili girişleri sıfır kalır. Dört evet/hayır alanı JSON'da `true` veya `false` alır ve boş bırakılırsa `false` kabul edilir.

## Performans ölçümü

Çalışan Compose servisinde, proje dizininden Python 3.10 veya üzeriyle çalıştırın.

```bash
python3 scripts/benchmark.py --duration 10 --concurrency 1 4 8 16 --output benchmarks/local.json
```

Betik eşzamanlı tahmin isteği gönderir ve medyan, p95, saniye başına başarılı istek, hata sayısı ve iki konteynerin CPU/RAM örneklerini JSON'a yazar. Test istekleri de tahmin tablosuna kaydedilir. EC2 ölçümü için aynı komutu EC2 sunucusunda çalıştırabilirsiniz.
