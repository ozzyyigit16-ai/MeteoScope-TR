# MeteoScope-TR Instagram otomasyonu

Bu sistem Streamlit uygulamasından bağımsızdır. app.py ve mevcut requirements.txt değiştirilmez.

## İşleyiş
- Türkiye saatiyle 07.00'de dört sayfalık 4:5 JPEG carousel gönderisi üretir; gönderi yayımlandıktan sonra ilk sayfanın görselini ayrıca Story olarak yükler.
- 81 il merkezinin verisi tam ve tarih kontrolü başarılı değilse yayın yapmaz.
- Kritik uyarılar için ECMWF IFS, GFS ve ICON modellerinden en az ikisinin aynı olayı desteklemesi gerekir.
- 07.00 dışındaki taramalar 11.00, 14.00, 17.00 ve 20.00 saatlerinde kritik olayları kontrol eder.
- Aynı günlük carousel, günlük Story ve aynı il/olay/tarih uyarısı tekrar yayımlanmaz.
- Ağ kopması nedeniyle Meta yayın sonucunun belirsiz olduğu durumlarda tekrar denenmez; mükerrer paylaşım engellenir.
- Model sinyali resmî MGM uyarısı olarak gösterilmez.

## Gerekli GitHub Secrets
Depoda Settings > Secrets and variables > Actions > New repository secret bölümüne:
- IG_USER_ID
- IG_ACCESS_TOKEN

Tokenı veya şifreyi kaynak koda ya da sohbet mesajına yazmayın.

## Meta kurulumu
Meta for Developers üzerinde uygulama oluşturun, Instagram API with Instagram Login ürününü ekleyin ve kendi Instagram Business hesabınızı yetkilendirin. Gerekli izinler:
- instagram_business_basic
- instagram_business_content_publish

Instagram Login Facebook Sayfası bağlantısını zorunlu tutmaz. Meta uygulama erişim seviyesi, hesap rolü veya ürün kurulumu ek adım isteyebilir. Uzun ömürlü tokenlar süresi dolduğunda yenilenmeli ve IG_ACCESS_TOKEN secret'ı güncellenmelidir.

## Görseller
Görseller instagram-media klasörüne kaydedilir ve GitHub'a commit edilir. Meta'nın görseli alabilmesi için raw GitHub HTTPS bağlantısı herkese açık olmalıdır; worker her görselin URL'sini yayın öncesinde kontrol eder.

## Rota uyarıları — 1. aşama: Türkiye ana karayolu koridorları

- Sistem artık boş bir özel rota listesine bağlı değil; Türkiye genelindeki sekiz ana karayolu koridorunu otomatik tarar.
- Her koridorun yol geometrisi OSRM / OpenStreetMap üzerinden gerçek karayolu ağı olarak alınır. Yol geometrisi doğrulanamazsa o koridor için risk yok sonucu üretilmez ve paylaşım yapılmaz.
- Her koridor boyunca beş temsilî nokta seçilir; 3 günlük tahmin ECMWF IFS ve GFS modellerinden ayrı ayrı alınır. Ara yerleşim noktaları için ayrıca koordinat tanımları bulunur; risk konumu en yakın il merkeziyle etiketlenir.
- Bir riskin yayımlanması için en az iki modelin aynı risk türünü aynı koridor kesiminde desteklemesi ve normal koşullarda en az iki kesimde sinyal görülmesi gerekir. Çok şiddetli sinyal iki modelce destekleniyorsa tek kesim de yeterli olabilir.
- Aynı koridor ve tahmin tarihi için tekrar paylaşım engellenir. Rota uyarısı önce feed gönderisi, ardından Story olarak yayımlanır. Günlük Story, carousel gönderisinin Instagram içindeki yerel yeniden paylaşımı değil, ilk sayfanın ayrı Story yüklemesidir.
- Bu aşama ana karayolu omurgasıdır; bütün sokakları, bütün ilçe yollarını veya anlık trafik/yol kapanmalarını kapsamaz. Hava tahmini, yolun açık olduğu anlamına gelmez.
- İkinci aşamada demiryolu, havayolu ve denizyolu; üçüncü aşamada kullanıcı tarafından belirlenen özel rotalar eklenecektir. `instagram_routes.json` bu sonraki özel rota aşaması için ayrılmıştır.

## Zamanlama
GitHub Actions UTC cron kullanır. 04.00 UTC Türkiye'de 07.00; diğer saatler de UTC+3 dönüşümüdür. GitHub zamanlanmış işlerde birkaç dakikalık gecikme olabilir.

## Durdurma
GitHub deposu > Actions > MeteoScope Instagram Automation > Disable workflow.
