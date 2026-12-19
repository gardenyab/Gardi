import json
import os

usersCachedData = {}
chatCachedData = {}
participantsCachedData = {}
usersLangsCachedData = {}
chatLangsCachedData = {}
antispamCachedData = {}
promocodesCachedData = {}
langs = {}
botData = {}
config = {}
captcha_info = {}
captcha_tasks = {}

CONFIG_FILES = [
    "./data/config.json",
    "./data/shop.json",
    "./data/medals.json",
    "./data/casino.json",
]

def cacheConfig():
    merged = {}
    for path in CONFIG_FILES:
        if os.path.exists(path):
            with open(path, 'r', encoding='utf-8') as file:
                content = file.read()
                if content.strip():
                    merged.update(json.loads(content))
    config.clear()
    config.update(merged)