"""100% offline Windows 11 Emoji, Kaomoji, and Symbols catalogs with Fitzpatrick skin tones."""

from __future__ import annotations

from dataclasses import dataclass
import unicodedata


@dataclass(frozen=True, slots=True)
class EmojiEntry:
    char: str
    name: str
    keywords: str
    category: str
    toneable: bool = False


SKIN_TONES: tuple[tuple[str, str, str], ...] = (
    ("", "#FFC83D", "Default skin tone"),
    ("\U0001F3FB", "#FADCBC", "Light skin tone"),
    ("\U0001F3FC", "#E0BB95", "Medium-light skin tone"),
    ("\U0001F3FD", "#BF8F68", "Medium skin tone"),
    ("\U0001F3FE", "#9B643D", "Medium-dark skin tone"),
    ("\U0001F3FF", "#594539", "Dark skin tone"),
)

# Exact Windows 11 26H2 Emoji category bar (7 categories)
EMOJI_CATEGORIES: tuple[tuple[str, str, str], ...] = (
    ("recent", "Recent", "cat_recent"),
    ("smileys", "Smiley faces and animals", "cat_smileys"),
    ("people", "People", "cat_people"),
    ("objects", "Celebrations and objects", "cat_objects"),
    ("food", "Food and plants", "cat_food"),
    ("travel", "Transportation and places", "cat_travel"),
    ("symbols", "Symbols", "cat_symbols"),
)

DEFAULT_RECENT_EMOJIS: tuple[str, ...] = (
    "😊", "😂", "🤣", "❤️", "😍", "😒",
    "👌", "😘", "💕", "😁", "👍", "🙌",
    "🔥", "🎉", "✨", "🙏", "😎", "😢",
    "🤔", "😅", "💯", "🚀", "👀", "👏",
)


def apply_skin_tone(emoji: str, tone_index: int, toneable: bool = True) -> str:
    """Apply Fitzpatrick skin-tone modifier (1..5) to a toneable base emoji."""
    if not toneable or tone_index <= 0 or tone_index >= len(SKIN_TONES):
        return emoji
    mod = SKIN_TONES[tone_index][0]
    # Handle ZWJ sequences (insert after first base codepoint, stripping FE0F if present)
    zwj = "\u200d"
    if zwj in emoji:
        head, tail = emoji.split(zwj, 1)
        head = head.rstrip("\ufe0f")
        return f"{head}{mod}{zwj}{tail}"
    return emoji.rstrip("\ufe0f") + mod


def _e(char: str, name: str, kw: str, cat: str, toneable: bool = False) -> EmojiEntry:
    return EmojiEntry(char=char, name=name, keywords=f"{name} {kw}".lower(), category=cat, toneable=toneable)


EMOJI_CATALOG: tuple[EmojiEntry, ...] = (
    # --- Smileys & Animals ---
    _e("😀", "grinning face", "happy smile joy", "smileys"),
    _e("😃", "grinning face big eyes", "happy smile", "smileys"),
    _e("😄", "grinning face smiling eyes", "happy laugh", "smileys"),
    _e("😁", "beaming face", "grin happy teeth", "smileys"),
    _e("😆", "grinning squinting face", "laugh haha xd", "smileys"),
    _e("😅", "grinning face with sweat", "nervous relief laugh", "smileys"),
    _e("🤣", "rolling on the floor laughing", "rofl lol lmao", "smileys"),
    _e("😂", "face with tears of joy", "lol laugh cry happy", "smileys"),
    _e("🙂", "slightly smiling face", "smile okay", "smileys"),
    _e("🙃", "upside down face", "silly sarcasm", "smileys"),
    _e("😉", "winking face", "wink flirt", "smileys"),
    _e("😊", "smiling face with smiling eyes", "blush warm happy", "smileys"),
    _e("😇", "smiling face with halo", "angel innocent", "smileys"),
    _e("🥰", "smiling face with hearts", "love adore crush", "smileys"),
    _e("😍", "smiling face with heart eyes", "love heart crush", "smileys"),
    _e("🤩", "star struck", "wow amazed excited", "smileys"),
    _e("😘", "face blowing a kiss", "kiss love", "smileys"),
    _e("😗", "kissing face", "kiss", "smileys"),
    _e("😚", "kissing face closed eyes", "kiss blush", "smileys"),
    _e("😋", "face savoring food", "yum delicious tongue", "smileys"),
    _e("😛", "face with tongue", "playful silly", "smileys"),
    _e("😜", "winking face with tongue", "crazy playful", "smileys"),
    _e("🤪", "zany face", "goofy wild", "smileys"),
    _e("😝", "squinting face with tongue", "silly", "smileys"),
    _e("🤑", "money mouth face", "rich cash dollar", "smileys"),
    _e("🤗", "hugging face", "hug warm", "smileys"),
    _e("🤭", "face with hand over mouth", "oops giggle", "smileys"),
    _e("🤫", "shushing face", "quiet secret shh", "smileys"),
    _e("🤔", "thinking face", "hmm think wonder", "smileys"),
    _e("🫡", "saluting face", "salute respect yes sir", "smileys"),
    _e("🤐", "zipper mouth face", "secret quiet", "smileys"),
    _e("🤨", "face with raised eyebrow", "skeptical doubt sus", "smileys"),
    _e("😐", "neutral face", "meh blank", "smileys"),
    _e("😑", "expressionless face", "blank annoyed", "smileys"),
    _e("😶", "face without mouth", "speechless silent", "smileys"),
    _e("😏", "smirking face", "smirk smug", "smileys"),
    _e("😒", "unamused face", "annoyed meh side eye", "smileys"),
    _e("🙄", "face with rolling eyes", "eyeroll whatever", "smileys"),
    _e("😬", "grimacing face", "awkward yikes", "smileys"),
    _e("😮‍💨", "face exhaling", "sigh relief", "smileys"),
    _e("😌", "relieved face", "calm peaceful", "smileys"),
    _e("😔", "pensive face", "sad sorry down", "smileys"),
    _e("😪", "sleepy face", "tired", "smileys"),
    _e("😴", "sleeping face", "zzz sleep tired", "smileys"),
    _e("😷", "face with medical mask", "sick covid", "smileys"),
    _e("🤒", "face with thermometer", "sick fever", "smileys"),
    _e("🤕", "face with head bandage", "hurt injured", "smileys"),
    _e("🤢", "nauseated face", "sick gross", "smileys"),
    _e("🤮", "face vomiting", "sick gross", "smileys"),
    _e("🥵", "hot face", "heat sweat spicy", "smileys"),
    _e("🥶", "cold face", "freezing ice", "smileys"),
    _e("😵", "face with crossed out eyes", "dizzy knocked out", "smileys"),
    _e("🤯", "exploding head", "mind blown wow shocked", "smileys"),
    _e("🤠", "cowboy hat face", "yeehaw western", "smileys"),
    _e("🥳", "partying face", "party celebrate birthday", "smileys"),
    _e("😎", "smiling face with sunglasses", "cool chill shades", "smileys"),
    _e("🤓", "nerd face", "geek glasses smart", "smileys"),
    _e("🧐", "face with monocle", "inspect curious", "smileys"),
    _e("😕", "confused face", "unsure", "smileys"),
    _e("😟", "worried face", "concern anxious", "smileys"),
    _e("🙁", "slightly frowning face", "sad", "smileys"),
    _e("😮", "face with open mouth", "surprised oh", "smileys"),
    _e("😯", "hushed face", "surprised", "smileys"),
    _e("😲", "astonished face", "shocked wow", "smileys"),
    _e("😳", "flushed face", "embarrassed shy", "smileys"),
    _e("🥺", "pleading face", "puppy eyes please cute", "smileys"),
    _e("🥹", "face holding back tears", "touched proud emotional", "smileys"),
    _e("😢", "crying face", "sad tear", "smileys"),
    _e("😭", "loudly crying face", "sob cry sad laugh", "smileys"),
    _e("😱", "face screaming in fear", "scared omg shock", "smileys"),
    _e("😖", "confounded face", "frustrated", "smileys"),
    _e("😣", "persevering face", "struggle", "smileys"),
    _e("😞", "disappointed face", "sad", "smileys"),
    _e("😓", "downcast face with sweat", "stress hard work", "smileys"),
    _e("😩", "weary face", "tired exhausted", "smileys"),
    _e("😤", "face with steam from nose", "triumph hmph mad", "smileys"),
    _e("😡", "enraged face", "angry mad red", "smileys"),
    _e("😠", "angry face", "mad upset", "smileys"),
    _e("🤬", "face with symbols on mouth", "curse swear furious", "smileys"),
    _e("😈", "smiling face with horns", "devil mischievous", "smileys"),
    _e("💀", "skull", "dead rip lmao skeleton", "smileys"),
    _e("💩", "pile of poo", "poop crap", "smileys"),
    _e("🤡", "clown face", "clown silly", "smileys"),
    _e("👻", "ghost", "boo spooky halloween", "smileys"),
    _e("👽", "alien", "ufo space", "smileys"),
    _e("🤖", "robot", "ai bot tech", "smileys"),
    _e("😺", "grinning cat", "cat kitty", "smileys"),
    _e("🐶", "dog face", "puppy pet dog", "smileys"),
    _e("🐱", "cat face", "kitty pet cat", "smileys"),
    _e("🦊", "fox", "animal orange", "smileys"),
    _e("🐻", "bear", "animal", "smileys"),
    _e("🐼", "panda", "animal cute", "smileys"),
    _e("🦁", "lion", "animal king", "smileys"),
    _e("🐸", "frog", "pepe animal green", "smileys"),
    _e("🐵", "monkey face", "animal", "smileys"),
    _e("🐧", "penguin", "linux tux bird", "smileys"),
    _e("🦉", "owl", "bird night wise", "smileys"),
    _e("🐝", "honeybee", "bee bug", "smileys"),
    _e("🦋", "butterfly", "bug pretty", "smileys"),
    _e("🐢", "turtle", "slow animal", "smileys"),
    _e("🐙", "octopus", "sea ocean", "smileys"),
    _e("🐳", "spouting whale", "whale docker ocean", "smileys"),
    _e("🔥", "fire", "lit flame hot burn", "smileys"),
    _e("⚡", "high voltage", "lightning fast bolt zap", "smileys"),
    _e("🌈", "rainbow", "color sky", "smileys"),
    _e("☀️", "sun", "sunny warm bright", "smileys"),
    _e("🌙", "crescent moon", "night sleep", "smileys"),
    _e("⭐", "star", "favorite bright", "smileys"),
    _e("🌟", "glowing star", "sparkle shine", "smileys"),
    _e("❄️", "snowflake", "cold winter ice", "smileys"),
    # --- People (toneable!) ---
    _e("👋", "waving hand", "hi hello bye wave", "people", True),
    _e("🤚", "raised back of hand", "hand stop", "people", True),
    _e("✋", "raised hand", "stop high five", "people", True),
    _e("👌", "ok hand", "okay perfect nice", "people", True),
    _e("🤌", "pinched fingers", "italian chef kiss", "people", True),
    _e("✌️", "victory hand", "peace two", "people", True),
    _e("🤞", "crossed fingers", "luck hope", "people", True),
    _e("🤟", "love you gesture", "rock love", "people", True),
    _e("🤘", "sign of the horns", "rock metal", "people", True),
    _e("🤙", "call me hand", "shaka chill", "people", True),
    _e("👈", "backhand index pointing left", "left point", "people", True),
    _e("👉", "backhand index pointing right", "right point", "people", True),
    _e("👆", "backhand index pointing up", "up point", "people", True),
    _e("👇", "backhand index pointing down", "down point", "people", True),
    _e("☝️", "index pointing up", "one idea wait", "people", True),
    _e("👍", "thumbs up", "yes good ok like approve", "people", True),
    _e("👎", "thumbs down", "no bad dislike", "people", True),
    _e("✊", "raised fist", "power punch", "people", True),
    _e("👊", "oncoming fist", "bump bro punch", "people", True),
    _e("👏", "clapping hands", "applause bravo congrats", "people", True),
    _e("🙌", "raising hands", "celebrate hooray praise", "people", True),
    _e("🫶", "heart hands", "love care", "people", True),
    _e("👐", "open hands", "hug jazz", "people", True),
    _e("🤝", "handshake", "deal agree partner", "people", True),
    _e("🙏", "folded hands", "please thanks pray namaste", "people", True),
    _e("✍️", "writing hand", "write note pen", "people", True),
    _e("💪", "flexed biceps", "strong gym muscle", "people", True),
    _e("👀", "eyes", "look watch see", "people"),
    _e("🧠", "brain", "smart think mind", "people"),
    _e("👩", "woman", "person female", "people", True),
    _e("👨", "man", "person male", "people", True),
    _e("🧑", "person", "adult human", "people", True),
    _e("👧", "girl", "child kid", "people", True),
    _e("👦", "boy", "child kid", "people", True),
    _e("👶", "baby", "infant cute", "people", True),
    _e("👵", "old woman", "grandma elder", "people", True),
    _e("👴", "old man", "grandpa elder", "people", True),
    _e("🤦‍♀️", "woman facepalming", "facepalm doh", "people", True),
    _e("🤦‍♂️", "man facepalming", "facepalm doh", "people", True),
    _e("🤷‍♀️", "woman shrugging", "shrug idk dunno", "people", True),
    _e("🤷‍♂️", "man shrugging", "shrug idk dunno", "people", True),
    _e("🙋", "person raising hand", "question volunteer", "people", True),
    _e("🙇", "person bowing", "sorry respect", "people", True),
    _e("🧑‍💻", "technologist", "developer coder programmer laptop", "people", True),
    _e("🧑‍🎓", "student", "school university graduate", "people", True),
    _e("🏃", "person running", "run fast exercise", "people", True),
    _e("💃", "woman dancing", "dance party", "people", True),
    _e("🕺", "man dancing", "dance party", "people", True),
    # --- Celebrations and Objects ---
    _e("🎉", "party popper", "celebrate congrats hooray", "objects"),
    _e("🎊", "confetti ball", "party celebrate", "objects"),
    _e("🎈", "balloon", "party birthday", "objects"),
    _e("🎁", "wrapped gift", "present birthday", "objects"),
    _e("🎂", "birthday cake", "cake party", "objects"),
    _e("✨", "sparkles", "magic shine clean new", "objects"),
    _e("🎆", "fireworks", "celebrate new year", "objects"),
    _e("🏆", "trophy", "win award champion first", "objects"),
    _e("🥇", "first place medal", "gold win", "objects"),
    _e("🎯", "bullseye", "target goal exact", "objects"),
    _e("🎮", "video game", "gaming controller play", "objects"),
    _e("🎲", "game die", "dice random", "objects"),
    _e("🎵", "musical note", "music song", "objects"),
    _e("🎶", "musical notes", "music song", "objects"),
    _e("🎧", "headphone", "music audio listen", "objects"),
    _e("🎤", "microphone", "sing podcast voice", "objects"),
    _e("📷", "camera", "photo picture", "objects"),
    _e("🎬", "clapper board", "movie video", "objects"),
    _e("💻", "laptop", "computer code pc", "objects"),
    _e("🖥️", "desktop computer", "monitor pc screen", "objects"),
    _e("📱", "mobile phone", "smartphone cell", "objects"),
    _e("⌨️", "keyboard", "type computer", "objects"),
    _e("🖱️", "computer mouse", "click", "objects"),
    _e("🔋", "battery", "power charge", "objects"),
    _e("🔌", "electric plug", "power cord", "objects"),
    _e("💡", "light bulb", "idea bright tip", "objects"),
    _e("🔦", "flashlight", "light torch", "objects"),
    _e("📚", "books", "study school read library", "objects"),
    _e("📝", "memo", "note write edit todo", "objects"),
    _e("📋", "clipboard", "paste copy list", "objects"),
    _e("📌", "pushpin", "pin save", "objects"),
    _e("📎", "paperclip", "attach file", "objects"),
    _e("📁", "file folder", "directory", "objects"),
    _e("📅", "calendar", "date schedule event", "objects"),
    _e("⏰", "alarm clock", "time wake reminder", "objects"),
    _e("⏳", "hourglass", "wait loading time", "objects"),
    _e("🔍", "magnifying glass", "search find zoom", "objects"),
    _e("🔒", "locked", "security private password", "objects"),
    _e("🔓", "unlocked", "open security", "objects"),
    _e("🔑", "key", "password access secret", "objects"),
    _e("🔧", "wrench", "tool fix settings", "objects"),
    _e("🔨", "hammer", "build fix tool", "objects"),
    _e("⚙️", "gear", "settings config", "objects"),
    _e("🧪", "test tube", "science experiment test", "objects"),
    _e("📦", "package", "box delivery ship", "objects"),
    _e("✉️", "envelope", "mail email message", "objects"),
    _e("🔔", "bell", "notification alert", "objects"),
    _e("💰", "money bag", "cash rich dollar", "objects"),
    # --- Food and Plants ---
    _e("🍕", "pizza", "food slice dinner", "food"),
    _e("🍔", "hamburger", "burger food lunch", "food"),
    _e("🍟", "french fries", "fries snack", "food"),
    _e("🌭", "hot dog", "food", "food"),
    _e("🌮", "taco", "food mexican", "food"),
    _e("🍣", "sushi", "food japanese", "food"),
    _e("🍜", "steaming bowl", "ramen noodles soup", "food"),
    _e("🍝", "spaghetti", "pasta food", "food"),
    _e("🥗", "green salad", "healthy food", "food"),
    _e("🥪", "sandwich", "lunch food", "food"),
    _e("🥐", "croissant", "breakfast bread", "food"),
    _e("🥞", "pancakes", "breakfast sweet", "food"),
    _e("🍩", "doughnut", "donut sweet dessert", "food"),
    _e("🍪", "cookie", "sweet snack", "food"),
    _e("🍫", "chocolate bar", "sweet candy", "food"),
    _e("🍦", "soft ice cream", "dessert cold", "food"),
    _e("🍎", "red apple", "fruit healthy", "food"),
    _e("🍌", "banana", "fruit", "food"),
    _e("🍓", "strawberry", "fruit berry", "food"),
    _e("🍉", "watermelon", "fruit summer", "food"),
    _e("🥑", "avocado", "fruit green", "food"),
    _e("☕", "hot beverage", "coffee tea morning cafe", "food"),
    _e("🍵", "teacup", "tea matcha green", "food"),
    _e("🍺", "beer mug", "drink pub cheers", "food"),
    _e("🍻", "clinking beer mugs", "cheers drink", "food"),
    _e("🍷", "wine glass", "drink red", "food"),
    _e("🥤", "cup with straw", "soda drink", "food"),
    _e("🌱", "seedling", "plant grow green", "food"),
    _e("🌲", "evergreen tree", "pine forest nature", "food"),
    _e("🌳", "deciduous tree", "tree nature", "food"),
    _e("🍀", "four leaf clover", "luck green", "food"),
    _e("🌸", "cherry blossom", "flower spring pink", "food"),
    _e("🌹", "rose", "flower love red", "food"),
    _e("🌻", "sunflower", "flower yellow", "food"),
    _e("🌵", "cactus", "plant desert", "food"),
    # --- Transportation and Places ---
    _e("🚗", "automobile", "car drive auto", "travel"),
    _e("🚕", "taxi", "cab car", "travel"),
    _e("🚌", "bus", "transit public", "travel"),
    _e("🚆", "train", "rail commute ns", "travel"),
    _e("🚲", "bicycle", "bike cycle dutch", "travel"),
    _e("🛵", "motor scooter", "scooter", "travel"),
    _e("✈️", "airplane", "flight fly travel trip", "travel"),
    _e("🚀", "rocket", "launch ship fast space", "travel"),
    _e("🛸", "flying saucer", "ufo space", "travel"),
    _e("⛵", "sailboat", "boat sea water", "travel"),
    _e("🏠", "house", "home building", "travel"),
    _e("🏢", "office building", "work city", "travel"),
    _e("🏫", "school", "university campus", "travel"),
    _e("🏥", "hospital", "medical health", "travel"),
    _e("🗺️", "world map", "geo map gis earth", "travel"),
    _e("🌍", "globe europe africa", "earth world planet", "travel"),
    _e("🧭", "compass", "direction navigate", "travel"),
    _e("🏔️", "snow capped mountain", "alps mountain hike", "travel"),
    _e("🏖️", "beach with umbrella", "vacation summer sea", "travel"),
    _e("🏕️", "camping", "tent nature", "travel"),
    _e("🚦", "vertical traffic light", "signal road", "travel"),
    _e("⛽", "fuel pump", "gas petrol", "travel"),
    # --- Symbols ---
    _e("❤️", "red heart", "love like", "symbols"),
    _e("🧡", "orange heart", "love", "symbols"),
    _e("💛", "yellow heart", "love", "symbols"),
    _e("💚", "green heart", "love", "symbols"),
    _e("💙", "blue heart", "love", "symbols"),
    _e("💜", "purple heart", "love", "symbols"),
    _e("🖤", "black heart", "love dark", "symbols"),
    _e("🤍", "white heart", "love", "symbols"),
    _e("💔", "broken heart", "sad", "symbols"),
    _e("💕", "two hearts", "love", "symbols"),
    _e("💖", "sparkling heart", "love shine", "symbols"),
    _e("💯", "hundred points", "100 perfect score", "symbols"),
    _e("✅", "check mark button", "done ok yes pass verified", "symbols"),
    _e("❌", "cross mark", "no fail error wrong", "symbols"),
    _e("⚠️", "warning", "alert caution warn", "symbols"),
    _e("🚫", "prohibited", "no block ban stop", "symbols"),
    _e("❓", "red question mark", "question what", "symbols"),
    _e("❗", "red exclamation mark", "important alert", "symbols"),
    _e("➕", "plus", "add math", "symbols"),
    _e("➖", "minus", "subtract math", "symbols"),
    _e("➡️", "right arrow", "next arrow", "symbols"),
    _e("⬅️", "left arrow", "back arrow", "symbols"),
    _e("⬆️", "up arrow", "up", "symbols"),
    _e("⬇️", "down arrow", "down", "symbols"),
    _e("🔄", "counterclockwise arrows", "refresh sync reload", "symbols"),
    _e("ℹ️", "information", "info help", "symbols"),
    _e("🆕", "new button", "new", "symbols"),
    _e("🆗", "ok button", "ok", "symbols"),
    _e("🔴", "red circle", "dot red", "symbols"),
    _e("🟠", "orange circle", "dot orange", "symbols"),
    _e("🟡", "yellow circle", "dot yellow", "symbols"),
    _e("🟢", "green circle", "dot green online", "symbols"),
    _e("🔵", "blue circle", "dot blue", "symbols"),
    _e("🟣", "purple circle", "dot purple", "symbols"),
    _e("⚫", "black circle", "dot black", "symbols"),
    _e("⚪", "white circle", "dot white", "symbols"),
)

# Exact Windows 11 Kaomoji categories & authentic entries
DEFAULT_RECENT_KAOMOJIS: tuple[str, ...] = (
    "(❁´◡`❁)", "(●'◡'●)", "╰(*°▽°*)╯",
    "*: .｡. o(≧▽≦)o .｡.:*", "(*/ω\\*)", "(^///^)",
    ":-)", "^_^", ":-D",
    "ᓚᘏᗢ", "(┬┬﹏┬┬)", "ಠ_ಠ",
)

KAOMOJI_CATEGORIES: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("recent", "Recent", DEFAULT_RECENT_KAOMOJIS),
    (
        "classic",
        "Classic Ascii Emoticons",
        (
            ";)", "^_~", ";-)", ":)", "^_^", "^____^", ":-)", ":D", ":-D",
            ":P", ":-P", "XD", "xD", ":O", ":-O", ":(", ":-(", ":'(",
            ":/", ":-/", ":|", ":-|", "B)", "8)", "<3", "</3", "o_O", "O_o",
            "-_-", ">_<", "T_T", "UwU", "OwO", "\\o/",
        ),
    ),
    (
        "happy",
        "Happy",
        (
            "(❁´◡`❁)", "(●'◡'●)", "╰(*°▽°*)╯", "ヾ(≧▽≦*)o", "o(*^▽^*)┛",
            "(☆▽☆)", "(*^▽^*)", "(*^ω^*)", "(≧∇≦)ﾉ", "(o゜▽゜)o☆",
            "ヽ(✿ﾟ▽ﾟ)ノ", "(ﾉ◕ヮ◕)ﾉ*:･ﾟ✧", "(★‿★)", "✧(≖ ◡ ≖✿)", "(◕‿◕✿)",
            "♪(^∇^*)", "d=====(￣▽￣*)b", "q(≧▽≦q)",
        ),
    ),
    (
        "greeting",
        "Greeting",
        (
            "(^o^)/", "( ´ ▽ ` )ﾉ", "ヾ(•ω•`)o", "( •̀ ω •́ )y", "o(*￣▽￣*)ブ",
            "(^_~)b", "(oﾟvﾟ)ノ", "(*＾-＾*)", "(≧∀≦)ゞ", "ヾ(^▽^*)))",
            "( ´･･)ﾉ(._.`) ", "(づ￣ 3￣)づ",
        ),
    ),
    (
        "cute",
        "Acting Cute",
        (
            "(*/ω\\*)", "(^///^)", "(✿◡‿◡)", "(´▽`ʃ♡ƪ)", "(｡･ω･｡)ﾉ♡",
            "(●ˇ∀ˇ●)", "(≧◡≦)", "(◕ᴗ◕✿)", "ʕ•ᴥ•ʔ", "(=^･ω･^=)",
            "ᓚᘏᗢ", "( •_•)>⌐■-■", "(⌐■_■)", "¯\\_(ツ)_/¯", "(☞ﾟヮﾟ)☞",
        ),
    ),
    (
        "sad",
        "Sad",
        (
            "(┬┬﹏┬┬)", "(；′⌒`)", "(っ °Д °;)っ", "(´;︵;`)", "(ಥ﹏ಥ)",
            "(｡•́︿•̀｡)", "(╥_╥)", "o(TヘTo)", "(´；ω；`)", "(╯︵╰,)",
            "( ; ω ; )", "(-_-;)",
        ),
    ),
    (
        "angry",
        "Angry",
        (
            "ಠ_ಠ", "(ノ｀Д´)ノ", "(╯°□°）╯︵ ┻━┻", "┬─┬ノ( º _ ºノ)", "(╬▔皿▔)╯",
            "ヽ(`Д´)ﾉ", "(#`Д´)", "o(><；)oo", "(ง •̀_•́)ง", "凸(｀0´)凸",
            "(；一_一)", "(¬_¬ )",
        ),
    ),
    (
        "surprise",
        "Surprise/Speechless",
        (
            "(⊙_⊙;)", "Σ(っ °Д °;)っ", "(°ロ°)", "w(ﾟДﾟ)w", "Σ( ° △ °|||)",
            "(⊙o⊙)", "(@_@)", "(O_O;)", "(・_・;)", "(;° ロ°)",
            "┐(￣ヘ￣)┌", "(¬‿¬)",
        ),
    ),
)

# Default Recent symbols (14 items = exact 2x7 grid)
DEFAULT_RECENT_SYMBOLS: tuple[str, ...] = (
    "–", "—", "€", "£", "¥", "©", "×",
    "←", "→", "é", "•", "°", "²", "±",
)

SYMBOL_CATEGORIES: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("recent", "Recent", DEFAULT_RECENT_SYMBOLS),
    (
        "punctuation",
        "General punctuation",
        (
            "§", "–", "—", "…", "•", "·", "†", "‡", "‰", "′", "″", "‹",
            "›", "«", "»", "‘", "’", "“", "”", "¡", "¿", "‽", "※", "¶",
            "©", "®", "™", "°", "℃", "℉", "№", "℗", "¦", "¬", "¯", "´",
        ),
    ),
    (
        "currency",
        "Currency symbols",
        (
            "€", "£", "¥", "$", "¢", "¤", "₹", "₽", "₩", "₪", "₫", "₱",
            "฿", "₴", "₦", "₲", "₵", "₡", "₿", "₺", "₸", "₼", "₾", "ƒ",
        ),
    ),
    (
        "latin",
        "Latin symbols",
        (
            "é", "è", "ê", "ë", "á", "à", "â", "ä", "ã", "å", "æ", "ç",
            "í", "ì", "î", "ï", "ñ", "ó", "ò", "ô", "ö", "õ", "ø", "œ",
            "ú", "ù", "û", "ü", "ý", "ÿ", "ß", "ð", "þ", "É", "Ä", "Ö",
            "Ü", "Ñ", "Ç", "Ø", "Å", "Æ",
        ),
    ),
    (
        "geometric",
        "Geometric symbols",
        (
            "■", "□", "▪", "▫", "▲", "△", "▼", "▽", "◆", "◇", "○", "●",
            "◎", "◉", "◐", "◑", "★", "☆", "✦", "✧", "✓", "✔", "✕", "✖",
            "←", "↑", "→", "↓", "↔", "↕", "↖", "↗", "↘", "↙", "⇐", "⇒",
        ),
    ),
    (
        "math",
        "Math symbols",
        (
            "±", "×", "÷", "≠", "≈", "≡", "≤", "≥", "∞", "√", "∛", "∑",
            "∏", "∫", "∂", "∇", "∆", "∈", "∉", "⊂", "⊃", "∪", "∩", "∅",
            "∀", "∃", "¬", "∧", "∨", "⇒", "⇔", "°", "∠", "⊥", "∥", "∝",
            "¹", "²", "³", "⁴", "½", "⅓", "¼", "¾", "π", "μ", "σ", "Ω",
        ),
    ),
    (
        "supplemental",
        "Supplemental symbols",
        (
            "♠", "♣", "♥", "♦", "♤", "♧", "♡", "♢", "♪", "♫", "♬", "♭",
            "♮", "♯", "☀", "☁", "☂", "☃", "☄", "☎", "☑", "☒", "☮", "☯",
            "☺", "☻", "♀", "♂", "⌘", "⌥", "⇧", "⏎", "⌫", "⎋", "⇥", "␣",
        ),
    ),
    (
        "language",
        "Language symbols",
        (
            "α", "β", "γ", "δ", "ε", "ζ", "η", "θ", "ι", "κ", "λ", "μ",
            "ν", "ξ", "ο", "π", "ρ", "σ", "τ", "υ", "φ", "χ", "ψ", "ω",
            "Α", "Β", "Γ", "Δ", "Θ", "Λ", "Ξ", "Π", "Σ", "Φ", "Ψ", "Ω",
        ),
    ),
)


def symbol_tooltip(ch: str) -> str:
    """Return human-readable Unicode character name for hover tooltips."""
    if not ch:
        return ""
    try:
        if len(ch) == 1:
            return unicodedata.name(ch).title()
        names = [unicodedata.name(c, "") for c in ch if c.strip()]
        return " + ".join(n.title() for n in names if n) or ch
    except ValueError:
        return ch


def search_emojis(query: str) -> list[EmojiEntry]:
    q = query.strip().lower()
    if not q:
        return []
    tokens = q.split()
    exact: list[EmojiEntry] = []
    partial: list[EmojiEntry] = []
    for entry in EMOJI_CATALOG:
        if all(tok in entry.keywords for tok in tokens):
            if entry.name.startswith(q):
                exact.append(entry)
            else:
                partial.append(entry)
    return exact + partial
