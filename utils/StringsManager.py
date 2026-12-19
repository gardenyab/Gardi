import yaml
import os
import utils.data as dataManager
import re

from app.cache import usersCachedData, chatCachedData, usersLangsCachedData, chatLangsCachedData, langs, config


class Localizer:
    def __init__(self, locale_dir="./locales", default_lang="ru"):
        self.locale_dir = locale_dir
        self.default_lang = default_lang
        self.translations = {}
        self.keysCount = 1
        self.loadAll()

    def getByPath(self, dictionary, path):
        if not isinstance(dictionary, dict):
            return None
        if path in dictionary and isinstance(dictionary[path], str):
            return dictionary[path]
        keys = path.split(".")
        for k in keys:
            if isinstance(dictionary, dict) and k in dictionary:
                dictionary = dictionary[k]
            else:
                return None
        return dictionary if isinstance(dictionary, str) else None

    def countKeys(self, dictionary):
        if not isinstance(dictionary, dict):
            return 0
        total = 0
        for k, v in dictionary.items():
            if isinstance(v, dict):
                total += self.countKeys(v)
            elif not str(k).startswith("_"):
                total += 1
        return total

    def loadAll(self):
        if langs and "ru" in langs:
            self.keysCount = self.countKeys(langs["ru"]) or 1
            return
        for filename in os.listdir(self.locale_dir):
            if filename.endswith(".yaml"):
                lang = filename.split(".")[0]
                with open(os.path.join(self.locale_dir, filename), "r", encoding="utf-8") as f:
                    langs[lang] = yaml.safe_load(f) or {}
                    if lang == "ru":
                        self.keysCount = self.countKeys(langs[lang]) or 1

    def reloadAll(self):
        langs.clear()
        self.loadAll()

    async def getDataTool(self, userId, ischat, cacheData, dataClass):
        userId = int(userId)
        if userId in cacheData:
            return cacheData[userId]

        data = dataClass(userId)
        await data.load()
        return data.data

    async def t(self, key, userId=None, callback=False, lang=None, isChat=False, *args, **kwargs):
        if userId:
            profile = await self.getDataTool(
                userId,
                isChat,
                (chatCachedData if isChat else usersCachedData),
                (dataManager.Chat if isChat else dataManager.User),
            )
            lang = lang or profile.get("lang") or self.default_lang
        else:
            lang = lang or self.default_lang

        text = (
            self.getByPath(langs.get(lang, {}), path=key)
            or self.getByPath(langs.get(self.default_lang, {}), path=key)
            or f"[{key}]"
        )

        htmlTagsList = [
            "<blockquote>", "</blockquote>", "<blockquote expandable>",
            "<b>", "</b>",
            "<i>", "</i>",
            "<code>", "</code>",
            "<u>", "</u>",
            "<tg-spoiler>", "</tg-spoiler>",
            "<s>", "</s>"
        ]
        if callback:
            for i in htmlTagsList:
                text = text.replace(i, "")
            text = re.sub(r'</?tg-emoji[^>]*>', '', text)

        if config.get("isBeta", False):
            text = text.replace("Gardi", "Gardi BETA")

        if args or kwargs:
            try:
                text = text.format(*args, **kwargs)
            except (KeyError, IndexError, ValueError):
                pass

        return text
