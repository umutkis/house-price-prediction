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

## Performans ölçümü

Çalışan Compose servisinde, proje dizininden Python 3.10 veya üzeriyle çalıştırın.

```bash
python3 scripts/benchmark.py --duration 10 --concurrency 1 4 8 16 --output benchmarks/run.json
```

Betik eşzamanlı tahmin isteği gönderir ve medyan, p95, saniye başına başarılı istek, hata sayısı ve iki konteynerin CPU/RAM örneklerini JSON'a yazar. Test istekleri de tahmin tablosuna kaydedilir. EC2 üzerinde ölçüm almak için aynı komutu sunucuda çalıştırın.

## Yerel ve EC2 test sonuçları

- [Yerel test kaydı](benchmarks/local.json) — Apple M2 ve Docker Desktop.
- [EC2 test kaydı](benchmarks/ec2.json) — Stockholm (`eu-north-1`), `t4g.small` ve Docker Compose.

Her iki ortamda 1, 4, 8 ve 16 eşzamanlı istemci ile ölçüm yapıldı. EC2 üzerinde
394 tahmin isteği hatasız tamamlandı ve örnek tahminin PostgreSQL'e kaydedildiği
doğrulandı. Deneme sunucusu testten sonra kaldırıldı. Bazı EC2 CPU örnekleri iki
vCPU için beklenen ölçüm aralığını aştığı için kayıtlarda ham değer olarak yer alıyor.
