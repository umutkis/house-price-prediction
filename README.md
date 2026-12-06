# İstanbul Konut İlanı Fiyat Tahmini

Bu proje, İstanbul'daki bir konutun özelliklerinden ilan fiyatını tahmin eden bir web uygulamasıdır. Kullanıcı ilçe, mahalle, metrekare, oda sayısı ve bina yaşı gibi bilgileri tarayıcıdaki forma girer. Eğitilmiş TensorFlow modeli fiyatı TL cinsinden tahmin eder. Uygulama tahmini kullanıcıya gösterir ve PostgreSQL'e kaydeder.

Proje, **Bulut Bilişim ve Sanallaştırma** dersi kapsamında geliştirildi. Modelin eğitim ve test sonuçlarının yanı sıra uygulamanın Docker ile kurulumu, Amazon EC2 üzerinde çalıştırılması ve iki ortamda ölçülen yanıt süreleri de proje kapsamında değerlendirildi.

## Uygulamayı yerelde açma

Bilgisayarınızda Git, Docker ve Docker Compose bulunmalıdır. macOS'ta Docker Desktop'ı açıp hazır olmasını bekleyin. Depoyu daha önce indirdiyseniz proje klasörünü terminalde açarak kurulum komutlarına geçin.

```bash
git clone https://github.com/umutkis/house-price-prediction.git
cd house-price-prediction
```

Proje klasöründe şu komutları çalıştırın:

```bash
test -f .env || (umask 077 && printf 'POSTGRES_PASSWORD=%s\n' "$(openssl rand -hex 24)" > .env)
docker compose up --build -d --wait
```

İlk komut, `.env` dosyası yoksa PostgreSQL için rastgele bir parola üretir. Compose, PostgreSQL ve uygulama servislerini başlatır. Model ağırlıkları uygulama imajına dahil edildiği için formu kullanmak üzere model eğitmeniz veya Kaggle veri setini indirmeniz gerekmez. İlk kurulumda Docker bağımlılıkları indirirken işlem biraz daha uzun sürebilir.

Servisler hazır olduğunda [http://127.0.0.1:8000/](http://127.0.0.1:8000/) adresini açın. macOS'ta sayfayı terminalden açmak için `open http://127.0.0.1:8000/` komutunu da kullanabilirsiniz.

### Formdan tahmin alma

1. **Örnek doldur** düğmesine basarak formu hazır bir konutla doldurun veya kendi değerlerinizi girin.
2. İsterseniz banyo sayısı, ısınma türü, tapu durumu ve cephe gibi ek bilgileri girin.
3. **Fiyatı Tahmin Et** düğmesine basın. Tahmini ilan fiyatı ve kayıt durumu sonuç alanında görünür.

Cephe için en fazla iki komşu yön seçilebilir. Kuzey ile doğu birlikte seçilebilir. Kuzey ile güney veya doğu ile batı birlikte seçilemez. Cephe bilinmiyorsa alan boş bırakılabilir. Net alan brüt alandan büyük girildiğinde form geçerli bir değer ister.

### Servisleri kontrol etme ve durdurma

Form açılmıyorsa önce `docker compose ps` ile servislerin durumuna, ardından `docker compose logs --tail=50 app db` ile son günlüklere bakın. Varsayılan bağlantı noktası 8000'dir. Başka bir program bu noktayı kullanıyorsa `.env` dosyasında `APP_PORT` değerini değiştirip uygulamayı yeniden başlatın ve tarayıcıda yeni bağlantı noktasını açın.

Kayıtları incelemek için:

```bash
docker compose exec db psql -U house_app -d house_prices \
  -c 'SELECT id, created_at, model, predicted_price_tl FROM predictions ORDER BY id DESC LIMIT 5;'
```

Servisleri `docker compose down` ile durdurabilirsiniz. Tahmin kayıtları `postgres_data` adlı Docker depolama biriminde tutulur ve bu komuttan sonra da saklanır.

## Uygulama nasıl çalışıyor

| Bileşen | Görevi |
| --- | --- |
| HTML, CSS ve JavaScript | Konut bilgilerini alır, cephe seçimlerini kontrol eder ve tahmini gösterir. |
| FastAPI | Formdan gelen değerleri doğrular, eğitimdeki ön işleme kurallarını uygular ve modeli çalıştırır. |
| TensorFlow | Kaydedilmiş ağ ağırlıklarını kullanarak ilan fiyatını tahmin eder. |
| PostgreSQL | Başarılı tahminin girdilerini, fiyatını, model adını ve kayıt zamanını saklar. |
| Docker Compose | Uygulama ve veritabanı servislerini birlikte başlatır. Uygulama, veritabanı hazır olduğunda açılır. |

Model, uygulama başlarken bir kez yüklenir. Tahmin sırasında formdan gelen değerler eğitimde kaydedilen sütun sırasına göre hazırlanır. Sayısal değerler eğitim verisinin istatistikleriyle standartlaştırılır ve kategorik bilgiler ikili sütunlara dönüştürülür. Model çıktısı TL cinsine çevrilir. Veritabanına kayıt tamamlandığında sonuç forma döner.

## Veri hazırlığı ve model eğitimi

[İstanbul konut ilanı veri seti](https://www.kaggle.com/datasets/brahimenesulusoy/istanbul-apartment-prices-2026) başlangıçta 24.767 ilan içeriyordu. Fiyatı 1 milyar TL'yi aşan 9 ilan ve net alanı brüt alandan büyük olan 5 tutarsız kayıt çıkarıldı.

| Veri bölümü | İlan sayısı |
| --- | ---: |
| Eğitim | 17.327 |
| Doğrulama | 3.713 |
| Test | 3.713 |
| Toplam | 24.753 |

Eksik banyo ve bina kat sayıları eğitim verisinin medyanlarıyla dolduruldu. Metrekare başına fiyat, ilan fiyatından türetildiği için model girdisinden çıkarıldı. Cephe bilgisi ikinci deneyde kuzey, güney, doğu, batı ve bilinmiyor olmak üzere beş ikili sütunla kodlandı. Bir ilanda birden fazla yön bildirildiğinde ilgili sütunlar birlikte işaretlendi. Temizleme sonrası 5.310 ilanda cephe alanı boştu. Geçerli yön bilgisi bulunmayan toplam 5.311 ilan bilinmiyor olarak kodlandı.

Literatür taramasında incelenen İstanbul konut değerleme çalışmasındaki 50/25, 100/50 ve 150/100 ağ mimarileri projede de denendi. Her mimari aynı ilanlarla, cephe bilgisiyle ve cephe bilgisi çıkarılarak eğitildi. TensorFlow eğitiminde Adam, ReLU ve MSE kullanıldı. Doğrulama loss değeri 15 epoch boyunca iyileşmediğinde early stopping uygulandı. [İlgili çalışma](https://doi.org/10.3390/buildings15152773)

### Seçilen model ve test sonucu

Uygulamada kullanılan **cepheli 100/50 modelinin** gizli katmanlarında sırasıyla 100 ve 50 nöron, girişinde 655 özellik bulunur. Bu model doğrulama sonuçlarında en düşük RMSE ve MAPE ile en yüksek R² değerini verdi. Doğrulama MAE'si en düşük olan model ise cephesiz 150/100 ağıydı. Seçilen modelin ayrı test kümesindeki sonucu aşağıdadır.

| Ölçüt | Test sonucu | Ne gösterir |
| --- | ---: | --- |
| MAE | 2.545.736 TL | Tahminin ilan fiyatından ortalama mutlak sapması |
| RMSE | 7.773.293 TL | Büyük fiyat sapmalarına daha duyarlı hata ölçüsü |
| MAPE | %26,45 | İlan fiyatına göre ortalama mutlak yüzde hatası |
| R² | 0,7597 | Testteki fiyat değişkenliğinin model tarafından açıklanan payı |

[Altı modelin doğrulama sonuçları](results/model_karsilastirma_cephe.csv) · [Cephe bilgisinin etkisi](results/cephe_etkisi.csv) · [Seçilen modelin test sonucu](results/test_sonucu_100_50_cepheli.csv)

## Amazon EC2 ve yük testi

Aynı Docker Compose yapısı Stockholm bölgesinde (`eu-north-1`), ARM64 mimarili bir Amazon EC2 `t4g.small` sunucusunda çalıştırıldı. Sunucuda 2 vCPU, 2 GiB RAM ve 16 GiB gp3 disk vardı. Uygulama ve PostgreSQL aynı sanal makinede çalıştı. Örnek bir tahmin isteğinin sonuç döndürdüğü ve veritabanına yazıldığı doğrulandı. Yerel ölçüm Apple M2 işlemcili MacBook Air üzerinde Docker Desktop ile yapıldı.

İki ortamda da test istemcisi istekleri uygulamayla aynı makineden, aynı örnek konut girdisiyle gönderdi. Her eşzamanlılık seviyesi yaklaşık altı saniye ölçüldü. p95, başarılı isteklerin yaklaşık yüzde 95'inin tamamlandığı süreyi gösterir.

| Eşzamanlı istemci | Yerel p95 | EC2 p95 |
| ---: | ---: | ---: |
| 1 | 8,47 ms | 154,79 ms |
| 4 | 17,03 ms | 473,75 ms |
| 8 | 34,81 ms | 804,13 ms |
| 16 | 75,47 ms | 1.770,41 ms |

Yerelde **6.256**, EC2'de **394** başarılı istek kaydedildi. Her iki ortamda da bu ölçümlerde istek hatası görülmedi. Donanım ve sanallaştırma koşulları farklı olduğu için süreler kullanılan kurulumlar kapsamında değerlendirilmelidir. Bazı EC2 CPU örnekleri, iki vCPU için beklenen ölçüm aralığını aştı. Bu örnekler ham kayıtlarda yer alır. Test sunucusu ölçümler bittikten sonra kaldırıldı.

[Yerel test kaydı](benchmarks/local.json) · [EC2 test kaydı](benchmarks/ec2.json)

### Yük testini tekrarlama

Docker Compose servisleri çalışırken proje klasöründe, Python 3.10 veya üzeriyle aşağıdaki komutu kullanın:

```bash
python3 scripts/benchmark.py --duration 6 --concurrency 1 4 8 16 --output benchmarks/run.json
```

Betik medyan ve p95 yanıt süresini, başarılı ve başarısız istek sayılarını, saniyedeki istek sayısını ve konteynerlerin CPU ile RAM örneklerini JSON dosyasına yazar. Uygulama farklı bir bağlantı noktasında çalışıyorsa `--port` ile bu değeri verin. Test istekleri de tahmin tablosuna kaydedilir.

## Depo yapısı

| Dosya veya klasör | İçerik |
| --- | --- |
| [src/](src/) | Veri inceleme, ön işleme, model eğitimi ve değerlendirme notebook'ları |
| [models/](models/) | TensorFlow checkpoint'leri ve ön işleme bilgileri |
| [results/](results/) | Model karşılaştırmaları ve test sonuçları |
| [web/](web/) | Tarayıcıda çalışan tahmin formu |
| [api.py](api.py) | Modeli yükleyen, tahmini hesaplayan ve kaydeden uygulama |
| [compose.yaml](compose.yaml) ve [Dockerfile](Dockerfile) | Servis yapılandırması ve uygulama imajı |
| [scripts/benchmark.py](scripts/benchmark.py) | Eşzamanlı yük testi ve ölçüm betiği |
| [benchmarks/](benchmarks/) | Yerel ve EC2 ölçüm kayıtları |
