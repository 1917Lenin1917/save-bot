# Telegram Save Bot MVP

Private Telegram bot that saves a title or URL into an existing Yonote database row.

## Configuration

Required environment variables:

- `TELEGRAM_BOT_TOKEN`
- `TELEGRAM_ALLOWED_USER_ID`
- `YONOTE_API_KEY`
- `YONOTE_DATABASE_ID`
- `YONOTE_BASE_URL` (for example `https://1917lenin1917.yonote.ru`)
- `MISTRAL_API_KEY`
- `MISTRAL_AGENT_ID`

Optional:

- `MISTRAL_MODEL=mistral-small-latest`
- `YONOTE_PAGE_ID` to build browser links when the page URL id differs from the database id
- `YONOTE_VIEW_ID` to include the database view parameter in final modal links

`YONOTE_BASE_URL` may also be provided as a full API URL such as
`https://1917lenin1917.yonote.ru/api` or `https://1917lenin1917.yonote.ru/api/v2`;
the bot normalizes it and uses `/api` for document RPC methods and `/api/v2`
for database transactions.

## Commands

```bash
uv run save-bot
uv run setup-mistral-agent
```

## Docker Compose

Create a `.env` file with the required variables, then run:

```bash
docker compose up -d --build
docker compose logs -f save-bot
```

The bot uses Telegram polling, so no ports need to be exposed.

The bot uses polling, creates records immediately, and always sets `Статус` to `inbox`.
