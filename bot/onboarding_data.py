import re
import unicodedata


PROGRAMMING_LANGUAGES = {
    "Python": ("python", "py", "پایتون", "پایتن"),
    "JavaScript": ("javascript", "js", "ecmascript", "جاوااسکریپت", "جاوا اسکریپت"),
    "TypeScript": ("typescript", "ts", "تایپ‌اسکریپت", "تایپ اسکریپت"),
    "Java": ("java", "جاوا"),
    "C": ("c", "سی"),
    "C++": ("c++", "cpp", "cplusplus", "سی پلاس پلاس"),
    "C#": ("c#", "c sharp", "csharp", "سی شارپ"),
    "Go": ("go", "golang", "گولنگ", "گو"),
    "Rust": ("rust", "راست"),
    "PHP": ("php", "پی اچ پی", "پی‌اچ‌پی"),
    "Ruby": ("ruby", "روبی"),
    "Swift": ("swift", "سوئیفت"),
    "Kotlin": ("kotlin", "کاتلین"),
    "Objective-C": ("objective-c", "objective c", "objc"),
    "Scala": ("scala",),
    "Dart": ("dart",),
    "R": ("r",),
    "MATLAB": ("matlab",),
    "SQL": ("sql",),
    "Perl": ("perl",),
    "Lua": ("lua",),
    "Haskell": ("haskell",),
    "Elixir": ("elixir",),
    "Erlang": ("erlang",),
    "Clojure": ("clojure",),
    "F#": ("f#", "f sharp", "fsharp"),
    "Visual Basic": ("visual basic", "vb", "vb.net", "visualbasic"),
    "Assembly": ("assembly", "asm", "زبان اسمبلی"),
    "Bash": ("bash", "shell script", "اسکریپت شل"),
    "PowerShell": ("powershell", "pwsh"),
    "Solidity": ("solidity",),
    "Julia": ("julia",),
    "Fortran": ("fortran",),
    "COBOL": ("cobol",),
    "Groovy": ("groovy",),
    "OCaml": ("ocaml",),
    "Lisp": ("lisp",),
    "Scheme": ("scheme",),
    "Prolog": ("prolog",),
    "Scratch": ("scratch",),
    "APL": ("apl",),
    "AWK": ("awk", "gawk"),
    "Crystal": ("crystal",),
    "D": ("d", "dlang"),
    "S": ("s",),
    "Standard ML": ("sml", "standard ml"),
    "Zig": ("zig",),
    "Nim": ("nim",),
}

LANGUAGE_BUTTONS = (
    "Python", "JavaScript", "TypeScript", "Java", "C", "C++", "C#", "Go", "Rust",
    "PHP", "Ruby", "Swift", "Kotlin",
)

GOAL_OPTIONS = (
    ("استخدام بک‌اند", "پیدا کردن شغل به‌عنوان توسعه‌دهندهٔ بک‌اند"),
    ("برنامه‌نویس بهتر", "بهتر شدن در برنامه‌نویسی"),
    ("مصاحبه فنی", "آمادگی برای مصاحبه‌های فنی"),
    ("یادگیری زبان جدید", "یادگیری یک زبان برنامه‌نویسی جدید"),
    ("حل مسئله", "بهبود مهارت حل مسئله"),
    ("پروژه واقعی", "ساخت پروژه‌های واقعی"),
    ("فریلنسری", "شروع کار فریلنسری در برنامه‌نویسی"),
    ("افزایش درآمد", "افزایش درآمد از برنامه‌نویسی"),
)

INCOME_CLARIFICATIONS = (
    ("فریلنسری", "فریلنسری"),
    ("استخدام", "استخدام در یک موقعیت برنامه‌نویسی"),
    ("ساخت محصول", "ساخت محصولات نرم‌افزاری"),
    ("تقویت مهارت‌ها", "تقویت مهارت‌های برنامه‌نویسی"),
)

_LANGUAGE_ALIASES = {
    alias: canonical
    for canonical, aliases in PROGRAMMING_LANGUAGES.items()
    for alias in (canonical, *aliases)
}
_REPEATED_CHARACTER = re.compile(r"(.)\1{3,}", re.IGNORECASE)
_LANGUAGE_NAME = re.compile(r"^[\w+#. -]{1,60}$", re.UNICODE)


def _normalize_text(value: str) -> str:
    return " ".join(value.replace("ي", "ی").replace("ك", "ک").replace("‌", " ").casefold().split())


def normalize_programming_language(value: str, *, allow_custom: bool = False) -> str | None:
    normalized = _normalize_text(value.strip())
    if not normalized:
        return None

    canonical = _LANGUAGE_ALIASES.get(normalized)
    if canonical:
        return canonical
    if not allow_custom or not _LANGUAGE_NAME.fullmatch(value.strip()):
        return None

    name = " ".join(value.strip().split())
    letters = [character for character in name if character.isalpha()]
    if len(letters) < 2 or _REPEATED_CHARACTER.search(name):
        return None
    latin_letters = [character for character in letters if "LATIN" in unicodedata.name(character, "")]
    if len(latin_letters) >= 3:
        latin_name = "".join(latin_letters).casefold()
        if not any(character in "aeiouy" for character in latin_name):
            return None
        if any(sequence in latin_name for sequence in ("qwer", "wert", "erty", "asdf", "sdfg", "dfgh", "zxcv", "xcvb", "qaz", "wsx", "edc", "rfv", "tgb")):
            return None
    return name


def is_broad_goal(value: str) -> str | None:
    normalized = _normalize_text(value).strip(" .!؟?")
    income_goals = {
        "پول", "درآمد", "پول درآوردن", "کسب درآمد", "درآمدزایی", "پول دربیارم",
        "money", "income", "earn money", "make money",
    }
    if normalized in income_goals:
        return "income"
    broad_goals = {
        "برنامه نویسی", "برنامه نویسی یاد بگیرم", "یادگیری", "یاد گرفتن",
        "پیشرفت", "موفقیت", "کار", "یادگیری برنامه نویسی", "programming", "learn programming",
    }
    return "general" if normalized in broad_goals else None