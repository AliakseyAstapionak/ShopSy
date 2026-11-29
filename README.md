<div align="center">

# 🛍️ Shopsy

**Микросервисный маркетплейс на FastAPI, RabbitMQ и PostgreSQL**

Покупатели и продавцы, каталог с фото и категориями, остатки на складе, корзина, заказы, оплата по ссылке, отзывы с рейтингом и уведомления — всё это отдельные сервисы, которые общаются через HTTP и события RabbitMQ.

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-async-009688?logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-15-4169E1?logo=postgresql&logoColor=white)
![RabbitMQ](https://img.shields.io/badge/RabbitMQ-3-FF6600?logo=rabbitmq&logoColor=white)
![Redis](https://img.shields.io/badge/Redis-alpine-DC382D?logo=redis&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-compose-2496ED?logo=docker&logoColor=white)

</div>

---

## 📑 Содержание

- [О проекте](#-о-проекте)
- [Как это работает: функционал простыми словами](#-как-это-работает-функционал-простыми-словами)
- [Архитектура](#-архитектура)
- [RabbitMQ: события и очереди](#-rabbitmq-события-и-очереди)
- [Сценарий «Заказ → Оплата → Уведомление»](#-сценарий-заказ--оплата--уведомление)
- [Сервисы](#-сервисы)
- [API Gateway и роли](#-api-gateway-и-роли)
- [Технологии](#-технологии)
- [Быстрый старт](#-быстрый-старт)
- [Конфигурация](#-конфигурация)
- [Структура репозитория](#-структура-репозитория)
- [Roadmap](#-roadmap)

---

## 🎯 О проекте

Shopsy — учебный, но «по-взрослому» устроенный маркетплейс. Главная идея: **каждый сервис владеет своими данными и своей базой**, синхронные вызовы между сервисами сведены к необходимому минимуму, а всё, что может случиться «потом», передаётся событиями через брокер.

**Что умеет сейчас:**

- 🔐 Регистрация с подтверждением почты, вход, **двухфакторная аутентификация** по коду из письма, восстановление пароля, смена почты и пароля
- 🧑‍💼 Роли `customer` / `provider` / `admin`; покупатель может стать продавцом
- 🖼️ Каталог товаров: категории, поиск по названию, фильтры по цене, сортировка (в том числе по рейтингу), пагинация, до 5 фото на товар, избранное, архив
- 📦 Остатки на складе: продавец задаёт количество, при заказе оно резервируется
- 🛒 Корзина и оформление заказа (с проверкой цен и наличия в каталоге)
- 💳 Оплата по ссылке с ограниченным временем жизни (15 минут), автоматическая отмена просроченных заказов
- ⭐ Отзывы и рейтинг товаров — оставить отзыв может только тот, кто купил товар
- 📊 Статистика продаж для продавца: выручка, проданные штуки, график по времени
- 🔔 Уведомления о ключевых событиях: вход, новый товар, заказ, оплата
- 🌐 Готовый SPA-фронтенд, который раздаёт сам API Gateway

---

## 💡 Как это работает: функционал простыми словами

Этот раздел — обзор «что происходит и зачем», без технических деталей. Подробности про устройство — в следующих разделах.

### 👤 Аккаунты и безопасность

Человек регистрируется по имени, почте и паролю, а затем подтверждает почту кодом из письма. После входа браузер получает защищённую cookie с токеном, и дальше сайт узнаёт пользователя по ней. По желанию можно включить **двухфакторную защиту**: тогда при входе на почту приходит ещё один код. Если пароль забыт, на почту приходит ссылка для сброса. Чтобы нельзя было подбирать пароли и коды, количество неудачных попыток ограничено (счётчики хранятся в Redis).

У каждого пользователя есть профиль: имя, аватарка, настройки (например, показывать ли почту другим). Обычный покупатель одним действием может **стать продавцом** — для этого указывается название магазина и адреса. Администратор отличается от остальных только набором прав.

### 🖼️ Каталог и товары

Продавец создаёт товар: название, описание, цена, категория и количество на складе. Категорию нужно выбрать из готового списка, чтобы каталог не превращался в свалку из «разных написаний одного и того же». К товару можно загрузить **до пяти фото** (jpeg, png или webp, до 5 МБ каждое) — сервер проверяет, что это действительно картинки.

Покупатель листает каталог страницами, ищет по названию, фильтрует по категории и цене, сортирует (новые, по названию, дешевле, дороже, по рейтингу). Понравившийся товар можно добавить в **избранное**. Свои товары продавец может убрать в **архив**: из общего каталога они пропадают, но не удаляются, и их можно вернуть. Со страницы товара можно перейти на страницу продавца и посмотреть все его товары.

### 📦 Склад и остатки

У каждого товара есть количество на складе. Пока товара мало, покупатель видит пометку «осталось менее 10/25/50 штук», а когда он закончился — «нет в наличии». В момент оформления заказа нужное количество **резервируется**: система проверяет остаток и списывает его одной неделимой операцией, поэтому два покупателя не смогут одновременно купить последнюю штуку. Если заказ не оформился или не был оплачен вовремя, остаток возвращается на склад.

### 🛒 Корзина и заказы

Покупатель складывает товары в корзину, меняет количество и оформляет заказ — целиком или только выбранные позиции. При оформлении сервис заказов сам спрашивает каталог о ценах и наличии, поэтому подменить цену со стороны браузера нельзя. Заказ проходит понятный путь: «ожидает оплаты» → «оплачен» (или «отменён», если не оплатили вовремя). В истории заказов видны все прошлые заказы и их статусы.

### 💳 Оплата

После оформления заказа создаётся платёж и **ссылка на оплату**, которая живёт 15 минут. Ссылку можно открыть без входа в аккаунт — защитой служит длинный секретный токен, который знает только владелец заказа. На странице оплаты видно сумму и оставшееся время. Если не успели, платёж помечается просроченным, заказ отменяется, а товар возвращается на склад. Сейчас оплата тестовая — это страница с кнопкой подтверждения, вместо реального платёжного провайдера.

### ⭐ Отзывы и рейтинг

На странице товара есть блок отзывов: средняя оценка, сколько всего отзывов, сколько оценок по каждому числу звёзд, и сами отзывы с именем автора и датой. Оценка — от 1 до 5 звёзд, текст необязателен. Правила простые: отзыв может оставить **только тот, кто оплатил заказ с этим товаром**; свой товар оценивать нельзя; на один товар — один отзыв, но его можно изменить или удалить. Средняя оценка и количество отзывов показываются прямо на карточках в каталоге и учитываются при сортировке «По рейтингу».

### 📊 Кабинет продавца

Продавец видит свои товары (включая архив), может менять остаток и фото. Раздел «Статистика» показывает, сколько штук продано и на какую сумму за день, неделю, месяц или всё время, какие товары продаются лучше всего и как менялись продажи на графике. В статистику попадают только оплаченные заказы.

### 🔔 Уведомления

Важные события приходят в личную ленту внутри сайта: вход в аккаунт, добавление товара, оформление заказа, ссылка на оплату, успешная оплата, истёкший срок оплаты. У ленты есть счётчик непрочитанных, можно отметить одно уведомление или сразу все как прочитанные. Уведомления формируются отдельным сервисом на основе событий — остальные сервисы о нём «не знают» и не ждут его ответа.

### 🌐 Единая точка входа и фронтенд

Браузер общается только с **API Gateway**. Он проверяет, что пользователь вошёл и что у него достаточно прав для действия, и только потом передаёт запрос нужному сервису. Он же раздаёт готовый сайт (одностраничное приложение на чистом JS): каталог, страница товара, корзина, заказы, профиль, уведомления, кабинет продавца и так далее.

---

## 🏗 Архитектура

Единственная точка входа — **API Gateway**: он проверяет JWT из cookie, сверяет роль с таблицей доступа и проксирует запрос во внутренний сервис, подставляя заголовок `X-User-Id`. Основное общение между сервисами идёт **событиями через RabbitMQ**; прямые HTTP-вызовы остались только там, где ответ нужен немедленно (цены, остатки, проверка покупки, имена авторов).

```mermaid
flowchart LR
    Client(["🌐 Браузер<br/>SPA-фронтенд"])

    subgraph EDGE["🛡️ Edge"]
        GW["<b>🚪 API Gateway</b><br/>FastAPI · JWT · RBAC<br/>раздаёт статику<br/><i>host :8004</i>"]
    end

    subgraph SERVICES["⚙️ Внутренние сервисы · docker-сеть"]
        direction TB
        US["<b>👤 users-service</b><br/>аккаунты · 2FA · аватары"]
        CS["<b>📦 catalog-service</b><br/>товары · фото · остатки<br/>избранное · отзывы"]
        OS["<b>🧾 orders-service</b><br/>корзина · заказы · статистика"]
        PS["<b>💳 payments-service</b><br/>платежи · TTL 15 мин"]
        NS["<b>🔔 notifications-service</b><br/>лента уведомлений"]
    end

    MQ{{"<b>🐇 RabbitMQ</b><br/>exchange <code>events</code><br/>direct · durable"}}

    subgraph DATA["🗄️ Хранилища"]
        direction TB
        UDB[("users-db<br/>PostgreSQL")]
        CDB[("catalog-db<br/>PostgreSQL")]
        ODB[("orders-db<br/>PostgreSQL")]
        PDB[("payments-db<br/>PostgreSQL")]
        NDB[("notifications-db<br/>PostgreSQL")]
        RD[("Redis<br/>лимиты попыток")]
    end

    SMTP(["✉️ SMTP-сервер"])

    Client == "HTTP · cookie access_token" ==> GW

    GW -- "/users/*" --> US
    GW -- "/catalog/*" --> CS
    GW -- "/orders/*" --> OS
    GW -- "/payments/*" --> PS
    GW -- "/notifications/*" --> NS

    OS -. "HTTP /internal<br/>цены, наличие,<br/>резерв и возврат остатка" .-> CS
    CS -. "HTTP /internal/purchased<br/>покупал ли пользователь" .-> OS
    CS -. "HTTP /internal/usernames<br/>имена авторов отзывов" .-> US

    US ==>|"📤 публикует"| MQ
    CS ==>|"📤 публикует"| MQ
    OS <==>|"📤 публикует · 📥 слушает"| MQ
    PS <==>|"📤 публикует · 📥 слушает"| MQ
    MQ ==>|"📥 слушает"| NS

    US --- UDB
    CS --- CDB
    OS --- ODB
    PS --- PDB
    NS --- NDB
    US -. "rate limit" .-> RD
    US -. "коды и письма" .-> SMTP

    classDef gw fill:#5b5bf0,stroke:#3a3ab8,color:#fff;
    classDef mq fill:#ff6600,stroke:#b34700,color:#fff,stroke-width:3px;
    classDef svc fill:#e8f0fe,stroke:#4a6fa5,color:#1a1a1a;
    classDef db fill:#f1f8e9,stroke:#558b2f,color:#1a1a1a;
    class GW gw;
    class MQ mq;
    class US,CS,OS,PS,NS svc;
    class UDB,CDB,ODB,PDB,NDB,RD db;
```

**Ключевые принципы**

| Принцип | Как реализовано |
|---|---|
| Единая точка входа | Все запросы идут через `/gateway/{service}/...`; внутренние сервисы наружу не опубликованы |
| База на сервис | У каждого сервиса свой PostgreSQL и свои Alembic-миграции |
| Асинхронное взаимодействие | События в RabbitMQ: заказ → платёж → статус заказа → уведомление |
| Синхронные вызовы — только по необходимости | Прямой HTTP между сервисами используется там, где ответ нужен сразу: `orders → catalog` (цены, остатки), `catalog → orders` (проверка покупки для отзыва), `catalog → users` (имена авторов отзывов) |
| Закрытые внутренние методы | Пути `/internal/...` отсутствуют в таблице доступа gateway, поэтому снаружи недоступны |
| Идемпотентность | Повторное событие не ломает данные (см. [ниже](#-rabbitmq-события-и-очереди)) |

---

## 🐇 RabbitMQ: события и очереди

Все сервисы работают с одним **durable direct-exchange `events`**. Продюсер публикует сообщение с routing key, а каждый потребитель держит **свою durable-очередь**, привязанную к нужным ключам. Благодаря этому один и тот же ключ (`orders.created`) спокойно доставляется сразу двум потребителям.

```mermaid
flowchart LR
    subgraph PRODUCERS["📤 Продюсеры"]
        direction TB
        U["👤 users-service"]
        C["📦 catalog-service"]
        O["🧾 orders-service"]
        P["💳 payments-service"]
    end

    X{{"<b>🐇 exchange: events</b><br/>type: direct · durable<br/>messages: persistent"}}

    subgraph QUEUES["📬 Очереди (durable)"]
        direction TB
        Q1["notification.users_queue"]
        Q2["notification.catalog_queue"]
        Q3["notification.order_queue"]
        Q4["notification.payments_queue"]
        Q5["payments.orders_queue"]
        Q6["orders.payments_queue"]
    end

    subgraph CONSUMERS["📥 Потребители"]
        direction TB
        N["🔔 notifications-service"]
        PC["💳 payments-service"]
        OC["🧾 orders-service"]
    end

    U -- "user.logged_in<br/>user.registrate_as_provider" --> X
    C -- "product.created" --> X
    O -- "orders.created" --> X
    P -- "payment.created<br/>payment.succeeded<br/>payment.expired" --> X

    X -- "user.logged_in<br/>user.registrate_as_provider" --> Q1
    X -- "product.created" --> Q2
    X -- "orders.created" --> Q3
    X -- "payment.created<br/>payment.succeeded<br/>payment.expired" --> Q4
    X -- "orders.created" --> Q5
    X -- "payment.succeeded<br/>payment.expired" --> Q6

    Q1 --> N
    Q2 --> N
    Q3 --> N
    Q4 --> N
    Q5 --> PC
    Q6 --> OC

    classDef mq fill:#ff6600,stroke:#b34700,color:#fff,stroke-width:3px;
    classDef q fill:#fff3e0,stroke:#ff6600,color:#1a1a1a;
    classDef svc fill:#e8f0fe,stroke:#4a6fa5,color:#1a1a1a;
    class X mq;
    class Q1,Q2,Q3,Q4,Q5,Q6 q;
    class U,C,O,P,N,PC,OC svc;
```

### 📋 Каталог событий

| Routing key | Кто публикует | Когда | Кто слушает (очередь) | Реакция |
|---|---|---|---|---|
| `user.logged_in` | users | успешный вход | notifications (`notification.users_queue`) | уведомление о входе |
| `user.registrate_as_provider` | users | пользователь стал продавцом | notifications (`notification.users_queue`) | приветственное уведомление продавцу |
| `product.created` | catalog | продавец создал товар | notifications (`notification.catalog_queue`) | уведомление «товар добавлен» |
| `orders.created` | orders | оформлен заказ | **payments** (`payments.orders_queue`) | создать платёж и ссылку на оплату |
| | | | notifications (`notification.order_queue`) | уведомление «заказ оформлен» |
| `payment.created` | payments | платёж создан | notifications (`notification.payments_queue`) | уведомление со ссылкой на оплату |
| `payment.succeeded` | payments | платёж подтверждён | **orders** (`orders.payments_queue`) | заказ → `paid` |
| | | | notifications (`notification.payments_queue`) | уведомление «оплата прошла» |
| `payment.expired` | payments | истёк срок оплаты | **orders** (`orders.payments_queue`) | заказ → `cancelled`, остаток возвращается в каталог |
| | | | notifications (`notification.payments_queue`) | уведомление «срок оплаты истёк» |

> ℹ️ Отзывы работают без событий: оценка и текст сохраняются сразу в базе каталога, а проверка «покупал ли пользователь» — обычный быстрый HTTP-запрос к сервису заказов.

### ✉️ Формат сообщения

Каждое событие — JSON с общим «конвертом» и полезной нагрузкой:

```json
{
  "event_id": "7c9e6679-7425-40de-944b-e07fc1f90ae7",
  "event_type": "payment.succeeded",
  "occurred_at": "2026-11-28T18:37:12.481+00:00",
  "order_id": 42,
  "user_id": 7,
  "payment_id": 15,
  "amount": "1299.00",
  "currency": "BYN",
  "paid_at": "2026-11-28T18:37:12.470+00:00"
}
```

> 💡 Суммы передаются строкой (`"1299.00"`), чтобы не терять точность `Decimal` при сериализации в JSON.

### 🛡️ Гарантии надёжности

- **Durable exchange + durable queues + persistent messages** — события переживают перезапуск брокера.
- **`connect_robust`** (aio-pika) — автоматическое переподключение к RabbitMQ.
- **Идемпотентные потребители** — повторная доставка безопасна:
  - payments создаёт платёж через `INSERT … ON CONFLICT (order_id) DO NOTHING`;
  - orders меняет статус только у заказа, который ждёт оплаты (`new` / `pending`).
- **Невалидные сообщения не зацикливаются** — `message.process(requeue=False)`, ошибка валидации логируется, сообщение отбрасывается.
- **Просрочка платежей** — фоновая задача в payments раз в 30 секунд помечает платежи `expired` и публикует событие. Публикация идёт *до* коммита: если брокер недоступен, транзакция откатывается и платёж подхватится на следующем проходе.

---

## 🔄 Сценарий «Заказ → Оплата → Уведомление»

Самый показательный путь по системе: он проходит через gateway, HTTP-вызовы в каталог (цены и резерв остатка) и несколько событий RabbitMQ.

```mermaid
sequenceDiagram
    autonumber
    actor U as 🧑 Покупатель
    participant GW as 🚪 API Gateway
    participant O as 🧾 orders
    participant C as 📦 catalog
    participant MQ as 🐇 RabbitMQ
    participant P as 💳 payments
    participant N as 🔔 notifications

    U->>GW: POST /gateway/orders/order
    GW->>GW: проверка JWT и роли
    GW->>O: POST /order · X-User-Id
    O->>C: GET /internal/products?ids=…
    C-->>O: цены и доступность
    O->>C: POST /internal/stock/reserve
    C-->>O: остаток зарезервирован (всё или ничего)
    O->>O: сохранить заказ · status = new
    O-)MQ: 📤 orders.created
    O-->>GW: 201 Created
    GW-->>U: заказ оформлен

    par доставка orders.created
        MQ-)P: 📥 payments.orders_queue
        MQ-)N: 📥 notification.order_queue
    end

    P->>P: создать платёж · pending · TTL 15 мин
    P-)MQ: 📤 payment.created
    MQ-)N: 📥 notification.payments_queue
    N->>N: «Заказ оформлен», «Ссылка на оплату»

    alt ✅ Покупатель оплатил
        U->>GW: POST /gateway/payments/pay/{token}/confirm
        GW->>P: POST /pay/{token}/confirm
        P-)MQ: 📤 payment.succeeded
        MQ-)O: 📥 orders.payments_queue
        O->>O: status = paid
        MQ-)N: 📥 notification.payments_queue
        N->>N: «Оплата прошла»
    else ⏰ Срок оплаты истёк
        P->>P: фоновая задача · каждые 30 с
        P-)MQ: 📤 payment.expired
        MQ-)O: 📥 orders.payments_queue
        O->>O: status = cancelled
        O->>C: POST /internal/stock/release
        MQ-)N: 📥 notification.payments_queue
        N->>N: «Срок оплаты истёк»
    end
```

**Жизненный цикл заказа**

```mermaid
stateDiagram-v2
    [*] --> new: заказ создан
    new --> paid: payment.succeeded
    new --> cancelled: payment.expired
    pending --> paid: payment.succeeded
    pending --> cancelled: payment.expired
    paid --> completed: 🔜 выполнение заказа
    paid --> [*]
    cancelled --> [*]
    completed --> [*]
```

**Сценарий «Отзыв на товар»**

```mermaid
sequenceDiagram
    autonumber
    actor U as 🧑 Покупатель
    participant GW as 🚪 API Gateway
    participant C as 📦 catalog
    participant O as 🧾 orders
    participant US as 👤 users

    U->>GW: POST /gateway/catalog/{id}/reviews
    GW->>GW: проверка JWT и роли
    GW->>C: POST /{id}/reviews · X-User-Id
    C->>C: товар существует и не принадлежит автору?
    C->>O: GET /internal/purchased
    O-->>C: есть оплаченный заказ с этим товаром
    C->>C: сохранить отзыв и пересчитать среднюю оценку
    C->>US: GET /internal/usernames
    US-->>C: имя автора
    C-->>GW: 201 · отзыв и новая сводка рейтинга
    GW-->>U: готово
```

---

## ⚙️ Сервисы

| Сервис | Ответственность | БД | Публикует | Слушает |
|---|---|---|---|---|
| 🚪 **api-gateway** | JWT-аутентификация, RBAC, проксирование, лимит тела запроса 6 МБ, раздача SPA | — | — | — |
| 👤 **users-service** | регистрация, вход, 2FA, письма, профиль, настройки, данные продавца, аватары; лимит неудачных попыток через Redis; внутренний метод с именами пользователей | PostgreSQL + Redis | `user.*` | — |
| 📦 **catalog-service** | товары, категории, фильтры и пагинация, фото, остатки (резерв и возврат), избранное, архив, отзывы и рейтинг; внутренние методы для orders | PostgreSQL + media-том | `product.created` | — |
| 🧾 **orders-service** | корзина, оформление заказа, история заказов, статусы, статистика продаж продавца; внутренний метод «покупал ли пользователь товар» | PostgreSQL | `orders.created` | `payment.succeeded`, `payment.expired` |
| 💳 **payments-service** | платежи, страница оплаты по токену, автоматическая просрочка | PostgreSQL | `payment.*` | `orders.created` |
| 🔔 **notifications-service** | лента уведомлений, счётчик непрочитанных, «прочитать всё» | PostgreSQL | — | все события выше |

---

## 🚪 API Gateway и роли

Все запросы имеют вид `/gateway/{service}/{path}`, например:

```
POST  /gateway/users/login
GET   /gateway/catalog?min_price=10&sort_by=by_rating
GET   /gateway/catalog/5/reviews?limit=10&offset=0
PUT   /gateway/orders/basket
GET   /gateway/notifications/my?unread_only=true
```

Gateway читает JWT из cookie `access_token` (HS256), проверяет роль по таблице доступа и передаёт сервису идентификатор пользователя в заголовке `X-User-Id`. Клиентский `X-User-Id` всегда отбрасывается — подделать его нельзя. Маршрут, которого нет в таблице, получает `404`.

| Область | Примеры маршрутов | Доступ |
|---|---|---|
| Аутентификация | `users/login`, `users/registration`, `users/forgot_password`, `users/reset_password` | 🌍 public |
| Публичные данные | `catalog`, `catalog/{id}`, `catalog/categories`, `catalog/{id}/reviews` (чтение), `users/{id}`, медиа | 🌍 public |
| Профиль | `users/me`, `users/me/settings`, `users/me/avatar`, `users/me/2fa/*` | 👤 customer · provider · admin |
| Стать продавцом | `users/registration/as_provider` | 👤 customer |
| Данные магазина | `users/me/provider` | 🏪 provider · admin |
| Товары | `POST catalog`, фото, остаток, `my_archive` | 🏪 provider · admin |
| Статистика продаж | `orders/seller/stats` | 🏪 provider · admin |
| Избранное | `catalog/{id}/toggle_favourite`, `catalog/my_favourites` | 👤 любой авторизованный |
| Отзывы | `POST / PUT / DELETE catalog/{id}/reviews` | 👤 любой авторизованный (покупку проверяет сервис) |
| Корзина и заказы | `orders/basket`, `orders/order` | 👤 любой авторизованный |
| Оплата | `payments/order/{id}` | 👤 любой авторизованный |
| Страница оплаты | `payments/pay/{token}`, `…/info`, `…/confirm` | 🌍 public (по секретному токену) |
| Уведомления | `notifications/my`, `notifications/{id}/read` | 👤 любой авторизованный |
| Все уведомления | `notifications` | 🛡️ admin |

> Внутренние методы (`catalog/internal/*`, `orders/internal/*`, `users/internal/*`) в таблице доступа отсутствуют, поэтому **через gateway они недоступны** — ими пользуются только сами сервисы напрямую по docker-сети.

---

## 🧰 Технологии

| Слой | Стек |
|---|---|
| Язык и фреймворк | Python 3.12 · FastAPI · Pydantic v2 · Uvicorn |
| База данных | PostgreSQL 15 · SQLAlchemy 2 (async) · asyncpg · Alembic |
| Брокер сообщений | RabbitMQ 3 (management UI) · aio-pika |
| Кэш / лимиты | Redis |
| Безопасность | PyJWT · bcrypt · HttpOnly-cookie |
| Почта | aiosmtplib (коды подтверждения, сброс пароля) |
| Изображения | Pillow (валидация и обработка фото) |
| HTTP-клиент | httpx |
| Инфраструктура | Docker · Docker Compose |
| Фронтенд | Vanilla JS SPA (hash-роутинг), раздаётся через gateway |

---

## 🚀 Быстрый старт

**Требования:** Docker и Docker Compose.

**1. Подготовьте окружение.** В корне и в каждом сервисе лежит свой `.env` (см. [Конфигурация](#-конфигурация)). Заполните их своими значениями.

**2. Запустите всё одной командой:**

```bash
docker compose up --build
```

Compose поднимет брокер, Redis, пять баз данных и шесть приложений. Сервисы стартуют только после `healthy`-статуса своей базы и RabbitMQ.

**3. Примените миграции.** Alembic не входит в образы, поэтому миграции запускаются с хоста — базы проброшены на локальные порты:

```bash
cd users-service          && alembic upgrade head && cd ..
cd catalog-service        && alembic upgrade head && cd ..
cd orders-service         && alembic upgrade head && cd ..
cd payments-service       && alembic upgrade head && cd ..
cd notifications-service  && alembic upgrade head && cd ..
```

> Для этого в `.env` сервиса должны быть `DB_HOST=localhost` и порт из таблицы ниже. Внутри docker-сети Compose переопределяет `DB_HOST` и `DB_PORT` сам.

**4. Откройте приложение:** <http://localhost:8004>

### 🔌 Порты (доступны только с localhost)

| Что | Адрес |
|---|---|
| 🌐 Приложение и API Gateway | `127.0.0.1:8004` |
| 🐇 RabbitMQ (AMQP) | `127.0.0.1:5672` |
| 🐇 RabbitMQ Management UI | <http://localhost:15672> |
| 🔴 Redis | `127.0.0.1:6380` |
| 🗄️ users-db | `127.0.0.1:5451` |
| 🗄️ notifications-db | `127.0.0.1:5452` |
| 🗄️ catalog-db | `127.0.0.1:5453` |
| 🗄️ orders-db | `127.0.0.1:5454` |
| 🗄️ payments-db | `127.0.0.1:5455` |

Внутренние сервисы наружу не проброшены — общаться с системой можно только через gateway.

> 💡 Хотите увидеть события вживую? Откройте RabbitMQ Management UI, перейдите в **Exchanges → events** и **Queues** — там видны привязки (bindings) и поток сообщений.

---

## 🔧 Конфигурация

Секреты хранятся в `.env`-файлах и **не должны попадать в репозиторий**. Основные переменные:

| Переменная | Где используется | Назначение |
|---|---|---|
| `PUBLIC_URL` | корень | публичный адрес приложения (ссылки на оплату) |
| `COOKIE_SECURE` | корень | `true` для HTTPS, `false` для локальной разработки |
| `JWT_SECRET_KEY` | gateway, users, catalog, notifications | общий секрет подписи JWT — **должен совпадать** во всех сервисах |
| `RABBIT_URL` | users, catalog, orders, payments, notifications | строка подключения к RabbitMQ |
| `DB_USER` · `DB_PASS` · `DB_HOST` · `DB_PORT` · `DB_NAME` | каждый сервис | подключение приложения к своей БД |
| `POSTGRES_USER` · `POSTGRES_PASSWORD` · `POSTGRES_DB` | каждый сервис | инициализация контейнера PostgreSQL |
| `REDIS_HOST` · `REDIS_PORT` | users | счётчики неудачных попыток |
| `SMTP_HOST` · `SMTP_PORT` · `SMTP_USER` · `SMTP_PASSWORD` · `SMTP_FROM` | users | отправка писем (465 — implicit TLS, 587/25 — STARTTLS) |
| `APP_NAME` · `FRONTEND_URL` | users | оформление писем и ссылки в них |
| `USERS_URL` · `CATALOG_URL` · `ORDERS_URL` · `PAYMENTS_URL` · `NOTIFICATIONS_URL` | gateway | адреса внутренних сервисов |
| `CATALOG_URL` | orders | адрес каталога (цены, остатки) |
| `ORDERS_URL` · `USERS_URL` | catalog | проверка покупки и имена авторов отзывов |

Добавьте в `.gitignore`:

```gitignore
.env
**/.env
```

---

## 📁 Структура репозитория

```
shopsy/
├── docker-compose.yml          # вся инфраструктура: брокер, Redis, БД, сервисы
├── .env                        # PUBLIC_URL, COOKIE_SECURE
│
├── api-gateway/                # единая точка входа + SPA-фронтенд
│   └── app/
│       ├── main.py             # динамический прокси /gateway/{service}/{path}
│       ├── auth.py             # проверка JWT и ролей
│       ├── config.py           # таблица маршрутов и прав доступа
│       ├── client.py           # httpx-клиент для проксирования
│       └── static/             # index.html, pay.html, app.js, style.css
│
├── users-service/              # аккаунты, 2FA, письма, аватары
│   └── app/{api, repositories, ...}
├── catalog-service/            # товары, фото, остатки, избранное, архив, отзывы
│   └── app/{repository.py, reviews.py, clients.py, categories.py, ...}
├── orders-service/             # корзина, заказы, статистика
│   └── app/{api, repositories, events_handler, ...}
├── payments-service/           # платежи и просрочка
│   └── app/{routers, events_handler, expire_payments.py, ...}
└── notifications-service/      # лента уведомлений
    └── app/events_handler/     # по обработчику на каждый источник событий
```

В каждом сервисе одинаковая структура для работы с брокером: `rabbitmq.py` (подключение, exchange, очереди), `publish_events.py` (публикация) и `events_handler/` (потребители с таблицей `routing key → handler`).

---

## 🗺 Roadmap

Что планируется разрабатывать дальше. Отмечено: ✅ — уже сделано, ⬜ — в планах.

### 🧱 Этап 1 — Доработка ядра

- [x] Микросервисы, gateway, JWT-аутентификация и роли
- [x] Событийная связь через RabbitMQ (заказ → платёж → статус → уведомления)
- [x] 2FA, подтверждение почты, восстановление пароля
- [x] Автоматическая отмена просроченных платежей
- [x] Имя продавца вместо `id` и страница продавца со всеми его товарами
- [ ] Автозапуск Alembic-миграций при старте контейнеров
- [ ] **Поиск продавцов**
- [ ] Использовать флаг `is_active`: блокировка и разблокировка пользователей
- [ ] Передавать роль пользователя в токены внутренних сервисов
- [ ] `.env.example` для каждого сервиса и единый шаблон конфигурации

### 📦 Этап 2 — Заказы и склад

- [x] Остатки товаров: резервирование при заказе, возврат при отмене
- [x] Кабинет продавца: статистика продаж (выручка, штуки, график по времени)
- [ ] Кабинет продавца: входящие заказы по его товарам (`seller_id` уже хранится в позициях заказа)
- [ ] Статусы выполнения: сборка → отправка → доставка → `completed`
- [ ] Отмена заказа покупателем и возвраты
- [ ] Адреса доставки и способы доставки

### 💳 Этап 3 — Реальные платежи

- [ ] Интеграция с платёжным провайдером вместо тестовой страницы оплаты
- [ ] Webhook-и от провайдера и сверка статусов
- [ ] Возвраты и частичные возвраты
- [ ] Чеки и история транзакций

### 🔔 Этап 4 — Уведомления

- [ ] Доставка уведомлений по **email** и **push**
- [ ] Реалтайм в интерфейсе через **WebSocket / SSE**
- [ ] Уведомление продавцу о новом отзыве
- [ ] Пользовательские настройки: какие уведомления получать
- [ ] Шаблоны сообщений и локализация

### 🛒 Этап 5 — Продуктовые фичи

- [x] Отзывы и рейтинг товаров (только для покупателей, один отзыв на товар)
- [x] Категории товаров и фильтр по ним
- [ ] Рейтинг продавцов
- [ ] Полнотекстовый поиск (Elasticsearch / OpenSearch или PostgreSQL FTS)
- [ ] Характеристики товаров
- [ ] Промокоды и скидки
- [ ] Админ-панель: модерация товаров и отзывов, управление пользователями
- [ ] Чат покупателя с продавцом

### 🛡️ Этап 6 — Надёжность событий

- [ ] **Transactional Outbox**: запись события в ту же транзакцию, что и данные, и отдельный публикатор
- [ ] **Dead Letter Queue** и retry с задержкой для упавших обработчиков
- [ ] Таблица обработанных `event_id` для строгой идемпотентности
- [ ] Версионирование схем событий
- [ ] Паттерн **Saga** для сложных сценариев (резерв склада ↔ оплата ↔ заказ)

### 🔭 Этап 7 — Эксплуатация

- [ ] Сквозной `correlation-id` через gateway и события
- [ ] Структурные логи, метрики Prometheus и дашборды Grafana
- [ ] Распределённая трассировка (OpenTelemetry)
- [ ] Rate limiting и защита от брутфорса на уровне gateway
- [ ] Refresh-токены и отзыв сессий
- [ ] Автотесты (unit, интеграционные, контрактные для событий) и **CI/CD**
- [ ] Healthcheck-и приложений и перезапуск по ним
- [ ] Развёртывание в Kubernetes, объектное хранилище (S3) для фото

---

<div align="center">

Сделано с ☕ и 🐇

</div>
