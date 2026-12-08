
# GBT NASDAQ

Alpaca IEX üzerinden 1 dakikalık NASDAQ verilerini izleyen ve
teknik koşullar oluştuğunda bildirim gönderen alarm botu.

## Özellikler
- 1 dakikalık mum verisi
- EMA 9 ve EMA 20
- Yaklaşık VWAP
- 20 mumluk tepe kırılımı
- Hacim artışı kontrolü
- Skor bazlı alarm
- İsteğe bağlı ntfy bildirimi

## Kurulum
1. Python 3.10 veya üzerini yükleyin.
2. `pip install -r requirements.txt` komutunu çalıştırın.
3. `.env.example` dosyasını `.env` olarak kopyalayın.
4. Alpaca API anahtarlarınızı `.env` dosyasına girin.
5. `python live_alert_bot.py` komutuyla başlatın.

## Güvenlik
API anahtarlarını GitHub'a yüklemeyin.
Bot otomatik emir göndermez; yalnızca alarm üretir.

## Veri uyarısı
IEX veri kapsamı sınırlı olabilir. Bu sürümdeki hacim
karşılaştırması yaklaşık bir göstergedir; profesyonel,
çok günlük aynı-saat RVOL hesabı değildir.
