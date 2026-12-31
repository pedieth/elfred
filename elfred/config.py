"""Settings. Nothing here is a secret: credentials live in Sprites connectors."""
import os

PORT = int(os.environ.get("PORT", "8080"))
DATA_DIR = os.environ.get("ELFRED_DATA", os.path.expanduser("~/elfred-data"))
DB_PATH = os.path.join(DATA_DIR, "elfred.db")

# Cloudflare account that owns the Workers AI connector (an id, not a key).
CF_ACCOUNT_ID = os.environ.get("CF_ACCOUNT_ID", "")

# Models on Workers AI, all reached through the Sprites connector.
AGENT_MODEL = os.environ.get("ELFRED_AGENT_MODEL", "@cf/meta/llama-4-scout-17b-16e-instruct")  # tools + vision
WRITER_MODEL = os.environ.get("ELFRED_WRITER_MODEL", "@cf/meta/llama-3.3-70b-instruct-fp8-fast")
EMBED_MODEL = "@cf/baai/bge-small-en-v1.5"
EAR_MODEL = "@cf/openai/whisper-large-v3-turbo"
VOICE_MODEL = "@cf/deepgram/aura-2-en"
VOICE_SPEAKER = os.environ.get("ELFRED_VOICE", "apollo")
KNITTING_MODEL = "@cf/black-forest-labs/flux-1-schnell"

# Box layout (created on first run).
ROOT_NAME = "North Pole Inbox"
LISTS = {"naughty": "Naughty List", "nice": "Nice List", "workshop": "Workshop"}
EMOJI = {"naughty": "\U0001FAA8", "nice": "\U0001F381", "workshop": "\U0001F528"}
REPORTS_NAME = "Elf Reports"
SCROLL_NAME = "Elfred's Scroll.md"
ICS_NAME = "Elfred Reminders.ics"

# Limits that keep a public demo cheap and safe.
MAX_READ_BYTES = 8 * 1024 * 1024
MAX_UPLOAD_BYTES = 3 * 1024 * 1024
UPLOADS_PER_DAY = int(os.environ.get("ELFRED_UPLOADS_PER_DAY", "30"))
ASKS_PER_HOUR = int(os.environ.get("ELFRED_ASKS_PER_HOUR", "40"))
HOOKS_PER_MIN = 20
REPORTS_PER_DAY = 6
FILES_PER_SWEEP = 10
AGENT_MAX_STEPS = 7
SNOWGLOBES_KEPT = 8
AUTO_SWEEP_AGE = 90      # a page view sweeps if the last sweep is older (s)
SWEEP_COOLDOWN = 15      # manual wake button (s)

TEXT_EXT = {"txt", "md", "csv", "json", "eml", "html", "htm", "xml", "ics", "log", "tsv", "yaml", "yml"}
IMAGE_EXT = {"png", "jpg", "jpeg", "webp", "gif", "bmp", "heic"}
AUDIO_EXT = {"mp3", "m4a", "wav", "ogg", "oga", "opus", "webm", "flac", "aac"}
DOC_EXT = {"pdf", "docx"}
UPLOAD_EXT = TEXT_EXT | IMAGE_EXT | AUDIO_EXT | DOC_EXT

PUBLIC_URL = os.environ.get("ELFRED_PUBLIC_URL", "")  # used to register the Box webhook
BOX_WEBHOOK = os.environ.get("ELFRED_BOX_WEBHOOK") == "1"
RECALL_MIN = float(os.environ.get("ELFRED_RECALL_MIN", "0.62"))   # bge-small cosine; unrelated text scores ~0.4-0.55
RELATED_MIN = float(os.environ.get("ELFRED_RELATED_MIN", "0.74"))
