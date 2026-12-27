"""Small, whole-utterance shortcuts for user input. No network or model calls here."""
from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Command:
    kind: str
    value: str = ""


_QUERIES = {
    "time": ("time", "time now", "tell me the time", "what time is it now", "abhi time kya hai", "what time is it", "what's the time", "what is the time",
             "time batao", "abhi kitne baje hain", "kitne baje hai", "kitne baje hain",
             "अभी कितने बजे हैं", "कितने बजे हैं", "समय बताओ", "टाइम बताओ",
             "وقت بتاؤ", "ابھی کیا وقت ہے", "کیا وقت ہے", "کتنے بجے ہیں"),
    "date": ("date today", "what is the date today", "आज तारीख क्या है", "آج تاریخ کیا ہے", "today's date", "what is today's date", "what's today's date",
             "aaj ki date", "aaj ki tareekh", "aaj kya date hai", "aaj ki tarikh batao",
             "आज की तारीख", "आज की तारीख बताओ", "आज क्या तारीख है",
             "آج کی تاریخ", "آج کیا تاریخ ہے", "آج کی تاریخ بتاؤ"),
    "day": ("what day is it", "which day is it today", "आज कौनसा दिन है", "آج کونسا دن ہے", "aaj kaunsa din hai", "what day is it today", "aaj kaun sa din hai",
            "aaj konsa din hai", "आज कौन सा दिन है", "آج کون سا دن ہے"),
    "volume_query": ("what is the volume", "current volume", "what's the volume", "abhi volume kitna hai",
                     "आवाज़ कितनी है", "آواز کتنی ہے", "awaaz kitni hai", "awaz kitni hai",
                     "अभी वॉल्यूम कितना है", "ابھی والیوم کتنا ہے", "volume kitna hai",
                     "वॉल्यूम कितना है", "والیوم کتنا ہے"),
}
_APPS = {
    "गूगल क्रोम": "Google Chrome", "گوگل کروم": "Google Chrome",
    "फायरफॉक्स": "Firefox", "فائر فاکس": "Firefox",
    "वी एस कोड": "Visual Studio Code", "وی ایس کوڈ": "Visual Studio Code",
    "chrome": "Google Chrome", "google chrome": "Google Chrome", "क्रोम": "Google Chrome",
    "کروم": "Google Chrome", "firefox": "Firefox", "notepad": "Notepad", "नोटपैड": "Notepad",
    "نوٹ پیڈ": "Notepad", "calculator": "Calculator", "कैलकुलेटर": "Calculator",
    "کیلکولیٹر": "Calculator", "vs code": "Visual Studio Code", "vscode": "Visual Studio Code",
    "visual studio code": "Visual Studio Code",
}
_VOLUME = r"(?:volume|वॉल्यूम|वॉल्युम|والیوم|awaaz|awaz|आवाज़|آواز)"
_LEVEL = r"(.+?)(?: ?(?:%|٪|percent|प्रतिशत|فیصد))?"
_SET = re.compile(rf"(?:(?:set (?:the )?)?{_VOLUME} (?:to )?{_LEVEL}"
                  r"(?: (?:kar do|karo|कर दो|करो|کر دو|کرو))?)")
_OPEN = re.compile(r"(?:(?:open|launch|start) (.+)|(.+) (?:kholo|khol do|open karo|खोलो|खोल दो|کھولو|کھول دو))")
_PREFIX = re.compile(r"^(?:(?:hey )?(?:ayat|आयत|آیت)[,،]? )?(?:(?:please|zara|ज़रा|ذرا) )?")
_SUFFIX = re.compile(r" (?:please|plz)$")


def _norm(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


_COMMANDS = {_norm(phrase): Command(kind) for kind, phrases in _QUERIES.items() for phrase in phrases}


def parse(text: str) -> Command | None:
    """Never infer an action from a substring, quoted request or fuzzy match."""
    if not isinstance(text, str) or len(text) > 128 or "\n" in text or "\r" in text:
        return None
    line = _norm(text).rstrip(".!?।؟۔ ").replace("’", "'")
    line = _SUFFIX.sub("", _PREFIX.sub("", line))
    if line in _COMMANDS:
        return _COMMANDS[line]
    match = _OPEN.fullmatch(line)
    if match:
        name = _APPS.get(match[1] or match[2])
        return Command("open_app", name) if name else None
    if re.fullmatch(rf"(?:set (?:the )?{_VOLUME}|{_VOLUME} (?:set karo|सेट करो|سیٹ کرو))", line):
        return Command("ask_volume")
    level = _SET.fullmatch(line)
    if level:
        token = level[1]
        if token.isdecimal() and len(token) <= 3:
            value = int(token)
        else:
            # "Awaaz do" can mean "call out". Require an explicit unit or
            # action ending for worded levels unless "set" is explicit.
            if level.end(1) == len(line) and not line.startswith("set "):
                return None
            from core.volume_words import NUMBERS
            value = NUMBERS.get(token)
            if value is None:
                return None
        return Command("volume", str(value)) if value <= 100 else Command("ask_volume")
    return None


_DAYS = (
    ("सोमवार", "मंगलवार", "बुधवार", "गुरुवार", "शुक्रवार", "शनिवार", "रविवार"),
    ("پیر", "منگل", "بدھ", "جمعرات", "جمعہ", "ہفتہ", "اتوار"),
    ("Somvaar", "Mangalvaar", "Budhvaar", "Guruvaar", "Shukravaar", "Shanivaar", "Ravivaar"),
    ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"),
)


def answer(command: Command, run: Callable[[str, dict], str], *, style: str,
           now: datetime | None = None) -> str:
    """Only report success when the existing action returned matching verified facts."""
    lang = {"hindi": 0, "hindustani": 0, "urdu": 1, "english_indian": 3}.get(style, 2)

    def say(hi, ur, roman, en):
        return (hi, ur, roman, en)[lang]

    if command.kind in ("time", "day", "date"):
        stamp = now or datetime.now()
        if command.kind == "time":
            clock = f"{stamp.hour % 12 or 12}:{stamp.minute:02d} {'AM' if stamp.hour < 12 else 'PM'}"
            return say(f"अभी {clock} है।", f"ابھی {clock} ہے۔", f"Abhi {clock} hai.", f"It's {clock}.")
        value = (_DAYS[lang][stamp.weekday()] if command.kind == "day"
                 else stamp.strftime("%d-%m-%Y"))
        return say(f"आज {value} है।", f"آج {value} ہے۔", f"Aaj {value} hai.", f"Today is {value}.")
    if command.kind == "ask_volume":
        return say("वॉल्यूम 0 से 100 में कितना रखूँ?", "والیوم 0 سے 100 تک کتنا رکھوں؟",
                   "Volume 0 se 100 mein kitna rakhun?", "What volume should I set, from 0 to 100?")
    if command.kind == "volume_query":
        from actions.computer_settings import volume_get
        value = volume_get()
        if value is not None:
            return say(f"वॉल्यूम {value}% है।", f"والیوم {value}% ہے۔",
                       f"Volume {value}% hai.", f"Volume is {value}%.")
        return say("वॉल्यूम पढ़ नहीं पाई।", "والیوم معلوم نہیں ہوا۔",
                   "Volume check nahi ho paya.", "I couldn't read the volume.")
    if command.kind == "volume" and command.value.isdecimal() and int(command.value) <= 100:
        target = int(command.value)
        result = run("computer_settings", {"action": "volume_set", "value": target})
        if (result.startswith("status=done action=computer_settings ") and
                f"volume={target}" in result.split() and "verified=true" in result.split()):
            return say(f"वॉल्यूम अब {target}% है।", f"والیوم اب {target}% ہے۔",
                       f"Volume ab {target}% hai.", f"Volume is now {target}%.")
    elif command.kind == "open_app" and command.value in _APPS.values():
        app = command.value
        result = run("open_app", {"app_name": app, "local_only": True})
        if result.startswith("status=started action=open_app "):
            return say(f"{app} खोल रही हूँ।", f"{app} کھول رہی ہوں۔",
                       f"{app} khol rahi hoon.", f"Opening {app}.")
        if result.startswith("status=done action=open_app ") and "verified=true" in result.split():
            return say(f"{app} खुला है।", f"{app} کھلا ہے۔", f"{app} khula hai.", f"{app} is open.")
    else:
        raise ValueError("Unknown local command")
    if result.startswith("status=failed "):
        return say("ये काम नहीं हो पाया।", "یہ کام نہیں ہو سکا۔",
                   "Ye kaam nahi ho paya.", "I couldn't complete that action.")
    return say("इसकी पुष्टि नहीं हो पाई।", "اس کی تصدیق نہیں ہو سکی۔",
               "Iski tasdeeq nahi ho paayi.", "I couldn't confirm that it worked.")
