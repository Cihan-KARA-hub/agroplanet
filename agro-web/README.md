# agro-web

Tarla raporları için Spring Boot REST API. [agro-engine](../agro-engine-1) Python worker'ının
veritabanına yazdığı sonuçları (hava, uydu, radar, su dengesi, öneriler) web sitesine sunar;
kullanıcı, tarla, sezon, sulama ve saha olaylarını yönetir.

```
Python worker (cron) ──► PostgreSQL + PostGIS ◄── agro-web (Spring Boot) ◄── web sitesi
                         app şeması:    agro-web yazar, worker okur
                         engine şeması: worker yazar, agro-web okur
```

## Gereksinimler

- JDK 21 (`JAVA_HOME` buna işaret etmeli; `mvnw` Java'yı oradan bulur)
- Docker Desktop

## Çalıştırma

```
docker compose up -d          # PostGIS; ilk açılışta roller, şemalar ve yetkiler kurulur
.\mvnw spring-boot:run        # açılışta Flyway tabloları oluşturur
```

Sağlık kontrolü: http://localhost:8080/actuator/health

Veritabanını sıfırlamak için: `docker compose down -v` (veri silinir, sonraki `up` bootstrap'i baştan çalıştırır).

## API

Bütün uçlar `/api` altında, JSON. Kimlik doğrulama henüz yok: kullanıcı geçici olarak
`X-User-Id` başlığıyla seçiliyor (bkz. `common/security/HeaderCurrentUser`). Örnekler `http/api.http`
dosyasında; geliştirme başlangıç verisi `http/seed.http` (IntelliJ HTTP Client, ortam `dev`).

| Kaynak | Uçlar |
| --- | --- |
| Kullanıcı | `POST /users` · `GET /users/me` · `PUT /users/me` |
| Tarla | `GET /fields?includeArchived=` · `POST /fields` · `GET /fields/{id}` · `PATCH /fields/{id}` · `DELETE /fields/{id}` (arşivler) |
| Sezon | `GET /fields/{id}/seasons` · `POST /fields/{id}/seasons` · `GET /seasons/{id}` · `PUT /seasons/{id}` · `DELETE /seasons/{id}` |
| Sulama | `GET /seasons/{id}/irrigations` · `POST /seasons/{id}/irrigations` · `PUT /irrigations/{id}` · `DELETE /irrigations/{id}` |
| Saha olayı | `GET /fields/{id}/events?from=&to=` · `POST /fields/{id}/events` · `PUT /events/{id}` · `DELETE /events/{id}` |

Kurallar:
- Tarla sınırı GeoJSON `Polygon` / `MultiPolygon` ([boylam, enlem]); geçersiz çokgen 400. Alan ve merkez veritabanında hesaplanır.
- Tarla silinmez, arşivlenir (analiz geçmişi korunur).
- Aynı tarlada sezonlar üst üste binemez (409). Hasat tarihi girilmemiş sezon açıktır.
- Sulama sezonun içinde olmalı; saha olayı `seasonId` verilmezse o günü kapsayan sezona bağlanır.
- Başkasının kaydı 404 döner (varlığı sızdırılmaz).
- Hatalar RFC 9457 problem details: `{"status", "title", "detail", "errors": {alan: mesaj}}`.

## Kod yapısı

Özellik bazlı paketler; her birinde entity, repository, service, controller ve record DTO'lar:

```
com.agro.web
  common/error      ProblemDetail hata yönetimi, alan istisnaları
  common/enums      CodedEnum: veritabanı ve JSON'da aynı kod (ör. "kumlu_tin")
  common/geo        GeoJSON <-> JTS
  common/security   CurrentUser (kimlik soyutlaması)
  config            Clock (Europe/Istanbul)
  user · field · season · irrigation · fieldevent
```

- Sahiplik kontrolü tek yerde: `FieldAccess`, `SeasonAccess`.
- İş kuralları entity'lerde (ör. `Season.reschedule`, `Season.covers`); servisler akışı yönetir.
- Kümeler arası referanslar id ile (JPA ilişkisi yok): her tablo kendi başına yüklenir.

## Testler

```
docker compose up -d
.\mvnw test
```

`ApiIntegrationTests` gerçek PostGIS'e karşı uçtan uca çalışır; her test işlem sonunda geri alınır.

## Veritabanı

| Dosya | Ne zaman, kim |
| --- | --- |
| `docker/initdb/01-bootstrap.sql` | İlk açılışta, yönetici: PostGIS, btree_gist, roller, `app` / `engine` şemaları, varsayılan yetkiler |
| `docker/initdb/02-passwords.sh` | İlk açılışta: rol parolaları (geliştirme varsayılanları `compose.yaml`'da) |
| `src/main/resources/db/migration/V*.sql` | Spring açılışında Flyway, `agro_owner` rolüyle |

Roller:

| Rol | Kim kullanır | `app` | `engine` |
| --- | --- | --- | --- |
| `agro_owner` | Flyway | tablo sahibi | tablo sahibi |
| `agro_app` | bu uygulama | okur / yazar | okur |
| `agro_engine` | Python worker | okur | okur / yazar |

Bütün migration'lar (iki şema için de) burada. `engine` tablolarındaki değişiklikler
agro-engine tarafında tasarlanır ve buraya yeni bir `V<n>__...sql` dosyası olarak eklenir.
Hibernate şemayı değiştirmez (`ddl-auto: validate`).

Geliştirme parolaları (`*_dev`) yalnızca yerel içindir; sunucuda ortam değişkenleriyle verilir:
`AGRO_DB_URL`, `AGRO_OWNER_PASSWORD`, `AGRO_APP_PASSWORD`, `AGRO_ENGINE_PASSWORD`, `POSTGRES_PASSWORD`.
