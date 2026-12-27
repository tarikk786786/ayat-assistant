"""Exact spoken percentages. Never extract numbers from a longer sentence."""

from __future__ import annotations

import unicodedata


def _lexicon() -> dict[str, int]:
    # Hindi and Urdu two-digit forms are irregular. Keep them in indexed
    # rows of ten so we never have to approximate a device setting.
    words = {}
    for line in (
        """शून्य एक दो तीन चार पाँच छह सात आठ नौ
        दस ग्यारह बारह तेरह चौदह पंद्रह सोलह सत्रह अठारह उन्नीस
        बीस इक्कीस बाईस तेईस चौबीस पच्चीस छब्बीस सत्ताईस अट्ठाईस उनतीस
        तीस इकतीस बत्तीस तैंतीस चौंतीस पैंतीस छत्तीस सैंतीस अड़तीस उनतालीस
        चालीस इकतालीस बयालीस तैंतालीस चवालीस पैंतालीस छियालीस सैंतालीस अड़तालीस उनचास
        पचास इक्यावन बावन तिरपन चौवन पचपन छप्पन सत्तावन अट्ठावन उनसठ
        साठ इकसठ बासठ तिरसठ चौंसठ पैंसठ छियासठ सड़सठ अड़सठ उनहत्तर
        सत्तर इकहत्तर बहत्तर तिहत्तर चौहत्तर पचहत्तर छिहत्तर सतहत्तर अठहत्तर उन्नासी
        अस्सी इक्यासी बयासी तिरासी चौरासी पचासी छियासी सत्तासी अट्ठासी नवासी
        नब्बे इक्यानवे बानवे तिरानवे चौरानवे पचानवे छियानवे सत्तानवे अट्ठानवे निन्यानवे सौ""",
        """صفر ایک دو تین چار پانچ چھ سات آٹھ نو
        دس گیارہ بارہ تیرہ چودہ پندرہ سولہ سترہ اٹھارہ انیس
        بیس اکیس بائیس تئیس چوبیس پچیس چھبیس ستائیس اٹھائیس انتیس
        تیس اکتیس بتیس تینتیس چونتیس پینتیس چھتیس سینتیس اڑتیس انتالیس
        چالیس اکتالیس بیالیس تینتالیس چوالیس پینتالیس چھیالیس سینتالیس اڑتالیس انچاس
        پچاس اکیاون باون ترپن چوّن پچپن چھپن ستاون اٹھاون انسٹھ
        ساٹھ اکسٹھ باسٹھ تریسٹھ چونسٹھ پینسٹھ چھیاسٹھ سڑسٹھ اڑسٹھ انہتر
        ستر اکہتر بہتر تہتر چوہتر پچھتر چھہتر ستتر اٹھتر اناسی
        اسی اکیاسی بیاسی تراسی چوراسی پچاسی چھیاسی ستاسی اٹھاسی نواسی
        نوے اکانوے بانوے ترانوے چورانوے پچانوے چھیانوے ستانوے اٹھانوے ننانوے سو""",
        """zero one two three four five six seven eight nine ten eleven twelve
        thirteen fourteen fifteen sixteen seventeen eighteen nineteen""",
        """sifar ek do teen chaar paanch chhe saat aath nau das gyarah barah
        terah chaudah pandrah solah satrah atharah unnis""",
    ):
        words.update({unicodedata.normalize("NFKC", s): i for i, s in enumerate(line.split())})
    for n, tens in enumerate(
        ["twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"], 2
    ):
        words[tens] = n * 10
        for i, digit in enumerate(
            ["one", "two", "three", "four", "five", "six", "seven", "eight", "nine"], 1
        ):
            words[f"{tens} {digit}"] = words[f"{tens}-{digit}"] = n * 10 + i
    words.update(
        {
            "one hundred": 100,
            "a hundred": 100,
            "एक सौ": 100,
            "ایک سو": 100,
            "ek sau": 100,
            "sau": 100,
            "पांच": 5,
            "छः": 6,
            "چون": 54,
            "char": 4,
            "panch": 5,
            "bees": 20,
            "pachis": 25,
            "pachchis": 25,
            "tees": 30,
            "paintis": 35,
            "chalis": 40,
            "chaalis": 40,
            "paintalis": 45,
            "pachas": 50,
            "pachaas": 50,
            "pachpan": 55,
            "sattar": 70,
            "pachhattar": 75,
            "assi": 80,
            "nabbe": 90,
        }
    )
    return words


NUMBERS = _lexicon()
