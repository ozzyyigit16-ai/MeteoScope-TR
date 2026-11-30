# MeteoScope-TR Instagram otomasyonu

Bu sistem Streamlit uygulamasından bağımsızdır. app.py ve mevcut requirements.txt değiştirilmez.

## İşleyiş
- Türkiye saatiyle 08.00'de dört ayrı 9:16 JPEG Story üretir.
- 81 il merkezinin verisi tam ve tarih kontrolü başarılı değilse yayın yapmaz.
- Kritik uyarılar için ECMWF IFS, GFS ve ICON modellerinden en az ikisinin aynı olayı desteklemesi gerekir.
- 08.00 dışındaki taramalar 11.00, 14.00, 17.00 ve 20.00 saatlerinde kritik olayları kontrol eder.
- Aynı günlük Story sayfası ve aynı il/olay/tarih uyarısı tekrar yayımlanmaz.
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

## Rota uyarıları
instagram_routes.json şimdilik boş bırakılmıştır. Mevcut uygulamada kullanıcı tarafından o anda sorgulanan rota analizi vardır; sürekli izlenecek kayıtlı rota listesi yoktur. Kullanıcı tarafından doğrulanmış başlangıç ve varış noktaları eklenmeden hiçbir rota izlenmez.

## Zamanlama
GitHub Actions UTC cron kullanır. 05.00 UTC Türkiye'de 08.00; diğer saatler de UTC+3 dönüşümüdür. GitHub zamanlanmış işlerde birkaç dakikalık gecikme olabilir.

## Durdurma
GitHub deposu > Actions > MeteoScope Instagram Automation > Disable workflow.
