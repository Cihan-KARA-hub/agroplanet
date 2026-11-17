# agro-ui

Tarla Takip web arayüzü: React 19 + TypeScript + Vite. Veriyi [agro-web](../agro-web) REST
API'sinden alır.

## Çalıştırma

```
cd ..\agro-web
docker compose up -d
.\mvnw spring-boot:run          # API: http://localhost:8080

cd ..\agro-ui
npm install                     # ilk seferde
npm run dev                     # arayüz: http://localhost:5173
```

Geliştirmede `/api` istekleri Vite tarafından 8080'e aktarılır (`vite.config.ts`), CORS gerekmez.

| Komut | |
| --- | --- |
| `npm run dev` | geliştirme sunucusu |
| `npm test` | birim ve bileşen testleri (Vitest) |
| `npm run typecheck` | TypeScript kontrolü |
| `npm run lint` | oxlint |
| `npm run build` | üretim derlemesi (`dist/`) |

## Ekranlar

- **Giriş:** kullanıcı numarasıyla gir ya da yeni kullanıcı oluştur (GEÇİCİ: kimlik doğrulama yok).
- **Tarlalarım:** uydu haritasında bütün tarlalar ve liste; tarlaya tıklayınca ayrıntı.
- **Yeni tarla / düzenle:** haritada sınır çizme (Leaflet-Geoman), toprak ve sulama yöntemi.
- **Tarla ayrıntısı:** sezonlar (aç, düzenle, kapat, sil), sezon başına sulamalar, saha olayları.

## Kod yapısı

```
src/
  api/          client.ts (fetch, X-User-Id, RFC 9457 hataları) · endpoints.ts · types.ts
  auth/         oturumdaki kullanıcı (geçici)
  hooks/        useResource (yükle / yeniden yükle) · useSubmit (form gönderimi)
  components/   BaseMap (uydu/harita) · FieldsLayer · BoundaryEditor · ui (Card, ErrorBox, Select...)
  features/     auth · fields · seasons · events (ekranlar ve bölümleri)
  labels.ts     kodların Türkçe karşılıkları, tarih/sayı biçimi
  geo.ts · forms.ts
```

- Bileşenler `fetch` bilmez; yalnızca `api/endpoints.ts`'i kullanır.
- Sunucu kodları (`kumlu_tin`, `aycicegi`) değişmez; ekranda `labels.ts` ile Türkçe gösterilir.
- Haritalar: uydu Esri World Imagery, sokak OpenStreetMap. Ürün satılmadan önce karo kullanım
  koşulları gözden geçirilmeli.
