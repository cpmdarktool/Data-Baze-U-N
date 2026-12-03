import csv
import os
import re
import logging
import asyncio
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    filters,
    ContextTypes,
)

# ==================== НАСТРОЙКИ ====================
TOKEN = os.getenv("BOT_TOKEN")
DB_FILE = "bd.csv"

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)


# ==================== РАБОТА С БАЗОЙ ====================
def ensure_db_exists():
    if not os.path.exists(DB_FILE):
        with open(DB_FILE, "w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["owner", "nft"])


def load_existing() -> set:
    existing = set()
    if os.path.exists(DB_FILE):
        with open(DB_FILE, "r", encoding="utf-8") as f:
            reader = csv.reader(f)
            next(reader, None)
            for row in reader:
                if len(row) >= 2:
                    existing.add((row[0].strip(), row[1].strip()))
    return existing


def parse_line(line: str) -> tuple[str, str] | None:
    """
    Парсим строку вида:
    @Meeloqq - https://t.me/nft/TamaGadget-428
    """
    line = line.strip()
    if not line or line.startswith("#"):
        return None

    match = re.match(r"(@\w+)\s*[-–—]\s*(https?://\S+)", line)
    if match:
        return match.group(1), match.group(2)
    return None


def camel_to_title(name: str) -> str:
    """
    CamelCase → Title Case с пробелами
    MythMask → Myth Mask
    UFCStrike → U F C Strike
    TamaGadget → Tama Gadget
    """
    return re.sub(r'(?<!^)(?=[A-Z])', ' ', name).strip()


def parse_nft_url(url: str) -> tuple[str, str] | None:
    """
    Из URL https://t.me/nft/TamaGadget-428
    достаём:
      gift_name  = Tama Gadget
      gift_number = 428
    """
    match = re.search(r'/nft/([A-Za-z0-9]+)-(\d+)', url)
    if not match:
        return None
    raw_name = match.group(1)
    number = match.group(2)
    gift_name = camel_to_title(raw_name)
    return gift_name, number


# ==================== ХЕНДЛЕРЫ ====================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Привет!\n\n"
        "Просто кидай мне .txt файлы с владельцами NFT.\n"
        "Формат строк:\n"
        "<code>@username - https://t.me/nft/...</code>\n\n"
        "Команда /baza — скачать всю базу в csv.",
        parse_mode="HTML"
    )


async def handle_document(update: Update, context: ContextTypes.DEFAULT_TYPE):
    document = update.message.document

    if not document.file_name.lower().endswith(".txt"):
        await update.message.reply_text("Нужен файл с расширением .txt")
        return

    try:
        file = await document.get_file()
        content = await file.download_as_bytearray()
        text = content.decode("utf-8", errors="ignore")
    except Exception as e:
        logger.error(f"Ошибка загрузки файла: {e}")
        await update.message.reply_text("Не удалось скачать файл.")
        return

    existing = load_existing()
    new_rows = []
    skipped = 0

    for line in text.splitlines():
        parsed = parse_line(line)
        if not parsed:
            continue
        owner, nft = parsed
        if (owner, nft) in existing:
            skipped += 1
            continue
        existing.add((owner, nft))
        new_rows.append([owner, nft])

    if new_rows:
        with open(DB_FILE, "a", encoding="utf-8", newline="") as f:
            writer = csv.writer(f)
            writer.writerows(new_rows)

    await update.message.reply_text(
        f"✅ Готово!\n"
        f"Добавлено: <b>{len(new_rows)}</b>\n"
        f"Пропущено (уже были): <b>{skipped}</b>",
        parse_mode="HTML"
    )


async def baza(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ensure_db_exists()

    if os.path.getsize(DB_FILE) <= 20:
        await update.message.reply_text("База пока пустая.")
        return

    # Читаем внутреннюю базу и переформатируем
    output_rows = []
    with open(DB_FILE, "r", encoding="utf-8") as f:
        reader = csv.reader(f)
        next(reader, None)  # пропускаем заголовок

        for row in reader:
            if len(row) < 2:
                continue

            owner_raw = row[0].strip()
            nft_url = row[1].strip()

            # username без @
            username = owner_raw.lstrip("@")

            parsed = parse_nft_url(nft_url)
            if not parsed:
                # если не смогли распарсить — пропускаем
                continue

            gift_name, gift_number = parsed

            output_rows.append([
                username,
                gift_name,
                gift_number,
                nft_url,
                "baza"
            ])

    if not output_rows:
        await update.message.reply_text("Не удалось сформировать базу (нет валидных записей).")
        return

    # Пишем финальный файл
    with open("baza.csv", "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["username", "gift_name", "gift_number", "gift_url", "source"])
        writer.writerows(output_rows)

    await update.message.reply_document(
        document=open("baza.csv", "rb"),
        filename="baza.csv",
        caption=f"База готова\n\nВсего NFT в базе: {len(output_rows)}"
    )


# ==================== ЗАПУСК ====================
def main():
    if not TOKEN:
        raise ValueError("Переменная окружения BOT_TOKEN не установлена!")

    ensure_db_exists()

    # Фикс для Python 3.10+ / Render
    try:
        asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

    app = Application.builder().token(TOKEN).build()
