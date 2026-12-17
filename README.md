# Flaws

A Telegram bot that makes short vertical videos (TikTok format) about the top Product Hunt launches of the previous day.

For each product it:

1. gets the launch from the Product Hunt API,
2. scrapes the product's website,
3. asks a model on AWS Bedrock to write a short voiceover script and the captions,
4. records the website with Playwright,
5. generates the voiceover with edge-tts,
6. renders the video with Remotion (the `flaws-remotion/` project) and sends it to a Telegram chat.

## Schedule and commands

- Every day at 08:30 UTC the bot makes and sends videos for the top 6 launches of the day before.
- At 00:00 UTC it deletes the files generated the day before.
- `/top` lists yesterday's top 20 launches, with buttons to make a video on demand.
- `/runjob` starts the daily job by hand, `/stop` stops it, `/start` shows the help.

Only the chats listed in `ALLOWED_CHAT_IDS` can use the commands.

## Running it

The bot runs with Docker Compose and reads its settings from a `.env` file:

```
TELEGRAM_KEY=
ALLOWED_CHAT_IDS=
GROUP_CHAT_ID=
PH_API_KEY=
PH_API_SECRET=
AWS_BEARER_TOKEN_BEDROCK=
BEDROCK_REGION=
TEXT_MODEL=
CODING_MODEL=
VISION_MODEL=
VOICE_MODEL=
PEXELS_API_KEY=
GIPHY_API_KEY=
```

```bash
docker compose up -d --build
```

## License

The code is under the MIT license. The font, sound and images in `flaws/static/` and `flaws-remotion/` belong to their respective owners and are not covered by it.
