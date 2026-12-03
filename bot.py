import csv
import os
import re
import logging
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    filters,
    ContextTypes,
)

# ==================== НАСТРОЙКИ ====================
TOKEN = os.getenv("BOT_TOKEN")          # Токен берём из переменной окружения
DB_FILE = "bd.csv"

# Логирование
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)


# ==================== РАБОТА С БАЗОЙ ====================
def ensure_db_exists():
    """Создаём файл базы с заголовками, если его ещё нет"""
    if not os.path.exists(DB_FILE):
        with open(DB_FILE, "w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["owner", "nft"])


def load_existing() -> set:
    """Загружаем уже существующие пары (owner, nft)"""
    existing = set()
    if os.path.exists(DB_FILE):
        with open(DB_FILE, "r", encoding="utf-8") as f:
            reader = csv.reader(f)
            next(reader, None)  # пропускаем заголовок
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

    # Поддерживаем разные виды дефисов и пробелов
    match = re.match(r"(@\w+)\s*[-–—]\s*(https?://\S+)", line)
    if match:
        return match.group(1), match.group(2)
    return None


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

    if os.path.getsize(DB_FILE) <= 20:  # только заголовок
        await update.message.reply_text("База пока пустая.")
        return

    # Создаём копию с удобным именем
    with open(DB_FILE, "r", encoding="utf-8") as src, \
         open("baza.csv", "w", encoding="utf-8", newline="") as dst:
        dst.write(src.read())

    await update.message.reply_document(
        document=open("baza.csv", "rb"),
        filename="baza.csv",
        caption="Вся база (owner — nft)"
    )


# ==================== ЗАПУСК ====================
def main():
    if not TOKEN:
        raise ValueError("Переменная окружения BOT_TOKEN не установлена!")

    ensure_db_exists()

    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("baza", baza))
    app.add_handler(MessageHandler(filters.Document.ALL, handle_document))

    logger.info("Бот запущен...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
