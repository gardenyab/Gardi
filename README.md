# Gardi

Telegram-бот для групп и личных сообщений с модерацией, экономикой, локализацией и интеграциями Spotify, Steam и Groq.

## Запуск

1. Установите Python 3.12 и зависимости:

   ```bash
   pip install -r requirements.txt
   ```

2. Создайте локальный конфиг:

   ```bash
   copy data\config.example.json data\config.json
   ```

3. Заполните `data/config.json` своими Telegram Bot/API credentials и ключами сервисов.

4. Запустите бота:

   ```bash
   python start.py
   ```

`data/config.json`, сессии, базы данных и локальные пользовательские данные игнорируются Git. Никогда не добавляйте реальные токены или ключи в репозиторий.

Подробное описание функций находится в [info.md](info.md).
