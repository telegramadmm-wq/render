import discord
from discord import app_commands
import sqlite3
import time


TOKEN = "what"

adminfools=False

IGNORE_VOICE_CATEGORY = 1531393750033498124

# =====================
# DATABASE
# =====================

db = sqlite3.connect("database.db")
cursor = db.cursor()

cursor.execute("""
CREATE TABLE IF NOT EXISTS guild_settings (
    guild_id INTEGER PRIMARY KEY,
    modlog_channel INTEGER,
    spam_channel INTEGER
)
""")

# Добавление нового поля, если база старая
try:
    cursor.execute(
        "ALTER TABLE guild_settings ADD COLUMN spam_channel INTEGER"
    )
except sqlite3.OperationalError:
    pass

db.commit()



# =====================
# DISCORD
# =====================

intents = discord.Intents.default()
intents.message_content = True
intents.members = True


class AutoModBot(discord.Client):

    def __init__(self):
        super().__init__(intents=intents)
        self.tree = app_commands.CommandTree(self)


    async def setup_hook(self):
        await self.tree.sync()



bot = AutoModBot()



# =====================
# TRACKERS
# =====================

message_history = {}
warning_cooldown = {}
mention_history = {}
ADMIN_ROLES = {
    1531226410931327126,  # Администратор
    1531316446057992394,
}


# =====================
# READY
# =====================

@bot.event
async def on_ready():

    print(f"✅ Запущен как {bot.user}")



# =====================
# SETUP
# =====================

@bot.tree.command(
    name="setup",
    description="Настройка автомодерации"
)
@app_commands.describe(
    channel_id="ID канала для логов"
)
async def setup(
    interaction: discord.Interaction,
    channel_id: str
):

    channel = interaction.guild.get_channel(
        int(channel_id)
    )

    if channel is None:
        await interaction.response.send_message(
            "❌ Канал не найден.",
            ephemeral=True
        )
        return

    cursor.execute("""
    INSERT INTO guild_settings
    (
        guild_id,
        modlog_channel
    )
    VALUES (?, ?)

    ON CONFLICT(guild_id)

    DO UPDATE SET
    modlog_channel=excluded.modlog_channel
    """,
    (
        interaction.guild.id,
        channel.id
    ))

    db.commit()

    await interaction.response.send_message(
        f"✅ Канал модерации установлен: {channel.mention}",
        ephemeral=True
    )

@bot.tree.command(
    name="setspamroom",
    description="Установить канал, где разрешён флуд"
)
@app_commands.describe(
    channel_id="ID канала для флуда"
)
async def setspamroom(
    interaction: discord.Interaction,
    channel_id: str
):

    channel = interaction.guild.get_channel(
        int(channel_id)
    )

    if channel is None:
        await interaction.response.send_message(
            "❌ Канал не найден.",
            ephemeral=True
        )
        return


    cursor.execute("""
    INSERT INTO guild_settings
    (
        guild_id,
        spam_channel
    )
    VALUES (?, ?)

    ON CONFLICT(guild_id)

    DO UPDATE SET
    spam_channel=excluded.spam_channel
    """,
    (
        interaction.guild.id,
        channel.id
    ))

    db.commit()


    await interaction.response.send_message(
        f"✅ Канал флуда установлен: {channel.mention}",
        ephemeral=True
    )


# =====================
# DETECTORS
# =====================

def check_caps(text):

    letters = [
        x for x in text
        if x.isalpha()
    ]

    if len(letters) < 8:
        return False


    upper = [
        x for x in letters
        if x.isupper()
    ]


    return len(upper) / len(letters) * 100 >= 70




def check_spam(message):

    key = (
        message.guild.id,
        message.author.id
    )

    now = time.time()


    if key not in message_history:
        message_history[key] = []


    message_history[key].append(
        {
            "time": now,
            "content": message.content
        }
    )


    message_history[key] = [
        x for x in message_history[key]
        if now - x["time"] <= 5
    ]


    recent = message_history[key]


    if len(recent) >= 5:
        return "Спам / флуд"


    if len(recent) >= 3:

        texts = [
            x["content"]
            for x in recent[-3:]
        ]

        if len(set(texts)) == 1:
            return "Повтор одинаковых сообщений"


    return None




def check_mentions(message):

    if message.mention_everyone:
        return "Использование everyone / here"


    if len(message.mentions) == 0:
        return None


    key = (
        message.guild.id,
        message.author.id
    )

    now = time.time()


    if key not in mention_history:
        mention_history[key] = []


    for member in message.mentions:

        mention_history[key].append(
            {
                "time": now,
                "id": member.id
            }
        )


    mention_history[key] = [
        x for x in mention_history[key]
        if now - x["time"] <= 600
    ]


    if len(mention_history[key]) > 3:
        return "Слишком много упоминаний пользователей"


    return None



# =====================
# MESSAGE CHECK
# =====================

@bot.event
async def on_message(message):

    if message.author.bot:
        return

    if not message.guild:
        return
        
    if any(role.id in ADMIN_ROLES for role in message.author.roles):
        if adminfools == True:
            return


    # Игнор приватных голосовых каналов в указанной категории
    if isinstance(message.channel, discord.VoiceChannel):

        if message.channel.category_id == IGNORE_VOICE_CATEGORY:

            everyone = message.guild.default_role

            permissions = message.channel.permissions_for(
                everyone
            )

            # Если everyone не имеет доступа к каналу
            if not permissions.view_channel:
                return


    cursor.execute(
        """
        SELECT spam_channel
        FROM guild_settings
        WHERE guild_id=?
        """,
        (
            message.guild.id,
        )
    )

    spam_result = cursor.fetchone()


    if spam_result and spam_result[0] == message.channel.id:
        ignore_spam = True
    else:
        ignore_spam = False



    violations = []


    if not ignore_spam:

        if check_caps(message.content):

            violations.append(
                "Злоупотребление CAPS"
            )


        spam = check_spam(message)

        if spam:

            violations.append(spam)



    mentions = check_mentions(message)

    if mentions:
        violations.append(mentions)



    if not violations:
        return



    violation = "\n".join(
        violations
    )



    cursor.execute(
        """
        SELECT modlog_channel
        FROM guild_settings
        WHERE guild_id=?
        """,
        (
            message.guild.id,
        )
    )


    result = cursor.fetchone()



    if result:

        log_channel = message.guild.get_channel(
            result[0]
        )


        if log_channel:

            embed = discord.Embed(
                title="🚨 Автомодерация",
                description=(
                    f"**Нарушитель:** "
                    f"{message.author.mention}\n\n"

                    f"**Причина:**\n"
                    f"{violation}\n\n"

                    f"**Канал:** "
                    f"{message.channel.mention}\n\n"

                    f"**Сообщение:**\n"
                    f"```\n"
                    f"{message.content}\n"
                    f"```"
                )
            )


            await log_channel.send(
                embed=embed,
                allowed_mentions=discord.AllowedMentions.none()
            )



    key = (
        message.guild.id,
        message.author.id
    )

    now = time.time()


    if (
        key not in warning_cooldown
        or now - warning_cooldown[key] > 10
    ):

        warning_cooldown[key] = now


        warning_text = f"""
📢 Предупреждение | {violation}

Вы получили предупреждение за нарушение:
{violation}

Это мешает комфортному общению участников.

При получении трёх нарушений последует автоматический мут.

Все остальные меры регулируются основными правилами проекта.

Варн выдаётся после проверки модерацией.

Узнать текущие варны и наказания можно введя:
!варны <@{message.author.id}>

Вопросы?
Откройте тикет, мы на связи.
"""


        await message.reply(
            warning_text,
            allowed_mentions=discord.AllowedMentions(
                users=True,
                everyone=False,
                roles=False
            )
        )


# =====================
# START
# =====================

bot.run(TOKEN)