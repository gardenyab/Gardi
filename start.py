import asyncio


async def run():
    from bot import main

    await main()


if __name__ == "__main__":
    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        import utils

        asyncio.run(utils.log("Bot suspended"))
    