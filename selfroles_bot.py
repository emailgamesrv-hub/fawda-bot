import discord
from discord.ext import commands
import asyncio
import time

# ─────────────────────────────────────────────
#  CONFIG — Remplace ces IDs par les tiens
# ─────────────────────────────────────────────
TOKEN = "1"

SELF_ROLES_CHANNEL_ID = 1488217196864995368  # ← ID du salon self-roles

# ── BANNIÈRES ──
BANNER_MAIN   = "https://media.discordapp.net/attachments/1487866163059757187/1488212905152352378/ChatGPT_Image_30_mars_2026_18_25_17.png?ex=69cbf5c6&is=69caa446&hm=dee83487e62759ef0d610054a244fd3692b338117896ae3379e1f4e825449af0&=&format=webp&quality=lossless&width=1240&height=826"
BANNER_GAMES  = "https://media.discordapp.net/attachments/1487866163059757187/1488212905152352378/ChatGPT_Image_30_mars_2026_18_25_17.png?ex=69cbf5c6&is=69caa446&hm=dee83487e62759ef0d610054a244fd3692b338117896ae3379e1f4e825449af0&=&format=webp&quality=lossless&width=1240&height=826"
BANNER_COLORS = "https://media.discordapp.net/attachments/1487866163059757187/1488212905152352378/ChatGPT_Image_30_mars_2026_18_25_17.png?ex=69cbf5c6&is=69caa446&hm=dee83487e62759ef0d610054a244fd3692b338117896ae3379e1f4e825449af0&=&format=webp&quality=lossless&width=1240&height=826"
BANNER_ABOUT  = "https://media.discordapp.net/attachments/1487866163059757187/1488212905152352378/ChatGPT_Image_30_mars_2026_18_25_17.png?ex=69cbf5c6&is=69caa446&hm=dee83487e62759ef0d610054a244fd3692b338117896ae3379e1f4e825449af0&=&format=webp&quality=lossless&width=1240&height=826"

# ── RÔLES ──
ROLES_ABOUT_YOU = {
    "♂️ Male":   1487864724585451582,
    "♀️ Female": 1487864725470449684,
    "💔 Single": 1487864734916153434,
    "❤️ Taken":  1487864735692226630,
    "🔞 +18":    1487864736555991070,
}

ROLES_COLORS = {
    "💎 Sapphire":  1487864644356935761,
    "🖤 Obsidian":  1487864643644031158,
    "🟠 Citrine":   1487864645896241202,
    "💛 Topaz":     1487864646500225035,
    "💗 Spinel":    1487864647653789929,
    "❤️ Ruby":      1487864648483995688,
    "💜 Amethyst":  1487864650484683024,
    "💚 Emerald":   1487864649750675526,
}

# Nom du jeu → (ID du rôle, commande pour call)
ROLES_GAMES = {
    "⚽ Pes":           (1487864760417652858, "pes"),
    "🔥 Free Fire":     (1487864742621216920, "freefire"),
    "📮 Among Us":      (1487864741262004435, "amongus"),
    "🎮 GTA V":         (1487864744147947691, "gtav"),
    "🔫 Call of Duty":  (1487864745049722920, "cod"),
    "🎯 Valorant":      (1487864751890501743, "valorant"),
    "♟️ Chess":         (1487864757271789708, "chess"),
    "🏃 Stumble Guys":  (1487864747612180602, "stumbleguys"),
    "🗺️ Code Names":   (1487864758060322976, "codenames"),
    "⚔️ Brawlhalla":    (1487864746635169933, "brawlhalla"),
    "🏗️ Fortnite":     (1487864752620437514, "fortnite"),
    "⛏️ Minecraft":     (1487864749176918216, "minecraft"),
}

# Cooldown 30 minutes par utilisateur par jeu
game_call_cooldowns = {}
COOLDOWN_SECONDS = 30 * 60  # 30 minutes

# ─────────────────────────────────────────────
#  SETUP BOT
# ─────────────────────────────────────────────
intents = discord.Intents.all()
bot = commands.Bot(command_prefix="+", intents=intents, help_command=None)


# ══════════════════════════════════════════════
#  DROPDOWNS
# ══════════════════════════════════════════════

class AboutYouSelect(discord.ui.Select):
    def __init__(self):
        options = []
        for name, role_id in ROLES_ABOUT_YOU.items():
            parts = name.split(" ", 1)
            emoji = parts[0]
            label = parts[1] if len(parts) > 1 else name
            options.append(discord.SelectOption(label=label, emoji=emoji, value=str(role_id)))
        super().__init__(
            placeholder="Choose your roles...",
            min_values=0,
            max_values=len(options),
            options=options,
            custom_id="self_role_about_you_v2"   # custom_id unique pour éviter les conflits
        )

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        member       = interaction.user
        guild        = interaction.guild
        selected_ids = {int(v) for v in self.values}
        added, removed = [], []

        for name, role_id in ROLES_ABOUT_YOU.items():
            role = guild.get_role(role_id)
            if not role:
                continue
            if role_id in selected_ids and role not in member.roles:
                await member.add_roles(role)
                added.append(name)
            elif role_id not in selected_ids and role in member.roles:
                await member.remove_roles(role)
                removed.append(name)

        msg = ""
        if added:   msg += f"✅ Ajouté : {', '.join(added)}\n"
        if removed: msg += f"❌ Retiré : {', '.join(removed)}"
        await interaction.followup.send(msg or "Aucun changement.", ephemeral=True)


class ColorsSelect(discord.ui.Select):
    def __init__(self):
        options = []
        for name, role_id in ROLES_COLORS.items():
            parts = name.split(" ", 1)
            emoji = parts[0]
            label = parts[1] if len(parts) > 1 else name
            options.append(discord.SelectOption(label=label, emoji=emoji, value=str(role_id)))
        super().__init__(
            placeholder="Choose your roles...",
            min_values=0,
            max_values=1,
            options=options,
            custom_id="self_role_colors"
        )

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        member = interaction.user
        guild  = interaction.guild

        for _, role_id in ROLES_COLORS.items():
            role = guild.get_role(role_id)
            if role and role in member.roles:
                await member.remove_roles(role)

        if self.values:
            role_id = int(self.values[0])
            role    = guild.get_role(role_id)
            name    = next(n for n, rid in ROLES_COLORS.items() if rid == role_id)
            if role:
                await member.add_roles(role)
                await interaction.followup.send(f"✅ Couleur : **{name}**", ephemeral=True)
                return
        await interaction.followup.send("✅ Couleur retirée.", ephemeral=True)


class GamesSelect(discord.ui.Select):
    def __init__(self):
        options = []
        for name, data in ROLES_GAMES.items():
            parts = name.split(" ", 1)
            emoji = parts[0]
            label = parts[1] if len(parts) > 1 else name
            options.append(discord.SelectOption(label=label, emoji=emoji, value=str(data[0])))
        super().__init__(
            placeholder="Choose your roles...",
            min_values=0,
            max_values=len(options),
            options=options,
            custom_id="self_role_games"
        )

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        member       = interaction.user
        guild        = interaction.guild
        selected_ids = {int(v) for v in self.values}
        added, removed = [], []

        for name, (role_id, _) in ROLES_GAMES.items():
            role = guild.get_role(role_id)
            if not role:
                continue
            if role_id in selected_ids and role not in member.roles:
                await member.add_roles(role)
                added.append(name)
            elif role_id not in selected_ids and role in member.roles:
                await member.remove_roles(role)
                removed.append(name)

        msg = ""
        if added:   msg += f"✅ Ajouté : {', '.join(added)}\n"
        if removed: msg += f"❌ Retiré : {', '.join(removed)}"
        await interaction.followup.send(msg or "Aucun changement.", ephemeral=True)


# ══════════════════════════════════════════════
#  VUES PERSISTANTES
# ══════════════════════════════════════════════

class AboutYouView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(AboutYouSelect())

class ColorsView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(ColorsSelect())

class GamesView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(GamesSelect())


class SelfRolesMainView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Games", emoji="🎮", style=discord.ButtonStyle.secondary, custom_id="sr_games")
    async def games_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        embed = discord.Embed(
            title="🎮 Games Roles",
            description="Select your desired Games roles below:",
            color=discord.Color.dark_gray()
        )
        embed.set_image(url=BANNER_GAMES)
        await interaction.response.send_message(embed=embed, view=GamesView(), ephemeral=True)

    @discord.ui.button(label="Colors", emoji="💎", style=discord.ButtonStyle.secondary, custom_id="sr_colors")
    async def colors_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        embed = discord.Embed(
            title="💎 Colors Roles",
            description="Select your desired Colors roles below:",
            color=discord.Color.dark_gray()
        )
        embed.set_image(url=BANNER_COLORS)
        await interaction.response.send_message(embed=embed, view=ColorsView(), ephemeral=True)

    @discord.ui.button(label="About You", emoji="👤", style=discord.ButtonStyle.secondary, custom_id="sr_about")
    async def about_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        embed = discord.Embed(
            title="👤 About You Roles",
            description="Select your desired About You roles below:",
            color=discord.Color.dark_gray()
        )
        embed.set_image(url=BANNER_ABOUT)
        view = AboutYouView()
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)


# ══════════════════════════════════════════════
#  PANEL AUTO — posté au démarrage si absent
# ══════════════════════════════════════════════

async def ensure_panel_exists():
    await bot.wait_until_ready()
    channel = bot.get_channel(SELF_ROLES_CHANNEL_ID)
    if not channel:
        print(f"❌ Salon self-roles introuvable (ID: {SELF_ROLES_CHANNEL_ID})")
        return

    async for msg in channel.history(limit=20):
        if msg.author == bot.user and msg.embeds:
            if "Choose Your Roles" in (msg.embeds[0].title or ""):
                print("✅ Panel self-roles déjà présent.")
                return

    embed = discord.Embed(
        title="🎭 Choose Your Roles",
        description="Click a category button to select your roles",
        color=discord.Color.dark_gray()
    )
    embed.set_image(url=BANNER_MAIN)
    embed.set_footer(text=channel.guild.name)
    await channel.send(embed=embed, view=SelfRolesMainView())
    print("✅ Panel self-roles posté automatiquement.")


# ══════════════════════════════════════════════
#  COMMANDES CALL — +pes, +valorant, etc.
#  Cooldown 30 minutes par utilisateur
# ══════════════════════════════════════════════

async def call_game(ctx, game_name: str, role_id: int, cmd: str):
    key = (ctx.author.id, cmd)
    now = time.time()

    if key in game_call_cooldowns:
        elapsed   = now - game_call_cooldowns[key]
        remaining = COOLDOWN_SECONDS - elapsed
        if remaining > 0:
            mins = int(remaining // 60)
            secs = int(remaining % 60)
            await ctx.send(
                f"⏳ {ctx.author.mention} attends encore **{mins}m {secs}s** avant de call **{game_name}** !",
                delete_after=10
            )
            await ctx.message.delete()
            return

    role = ctx.guild.get_role(role_id)
    if not role:
        await ctx.send(f"❌ Rôle **{game_name}** introuvable.", delete_after=5)
        return

    game_call_cooldowns[key] = now

    embed = discord.Embed(
        title=f"🎮 {game_name} — LFG !",
        description=(
            f"**{ctx.author.display_name}** invites you to play **{game_name}**!\n\n"
            f"**Game:** {game_name}\n"
            f"**Message:** {ctx.author.mention} is inviting everyone to join!"
        ),
        color=discord.Color.blurple()
    )
    embed.set_footer(text="Game Invite System • ⏳ Prochain call dans 30 minutes")
    await ctx.send(role.mention, embed=embed)
    await ctx.message.delete()


# ── Créer dynamiquement une commande par jeu ──
for _game_name, (_role_id, _cmd) in ROLES_GAMES.items():
    def make_cmd(gname, rid, c):
        async def game_cmd(ctx):
            await call_game(ctx, gname, rid, c)
        game_cmd.__name__ = c
        return game_cmd
    bot.command(name=_cmd)(make_cmd(_game_name, _role_id, _cmd))


# ══════════════════════════════════════════════
#  ÉVÉNEMENTS
# ══════════════════════════════════════════════

@bot.event
async def on_ready():
    print(f"✅ Self-Roles Bot connecté : {bot.user}")
    bot.add_view(SelfRolesMainView())
    bot.add_view(GamesView())
    bot.add_view(ColorsView())
    bot.add_view(AboutYouView())
    bot.loop.create_task(ensure_panel_exists())


@bot.event
async def on_command_error(ctx, error):
    if isinstance(error, commands.MissingPermissions):
        await ctx.send("❌ Permission refusée.", delete_after=5)
    elif isinstance(error, commands.CommandNotFound):
        pass


# ══════════════════════════════════════════════
#  COMMANDE ADMIN — +selfroles (forcer re-post)
# ══════════════════════════════════════════════

@bot.command(name="selfroles")
@commands.has_permissions(administrator=True)
async def post_selfroles(ctx):
    channel = ctx.guild.get_channel(SELF_ROLES_CHANNEL_ID) or ctx.channel
    embed = discord.Embed(
        title="🎭 Choose Your Roles",
        description="Click a category button to select your roles",
        color=discord.Color.dark_gray()
    )
    embed.set_image(url=BANNER_MAIN)
    embed.set_footer(text=ctx.guild.name)
    await channel.send(embed=embed, view=SelfRolesMainView())
    await ctx.message.delete()
    if ctx.channel.id != channel.id:
        await ctx.send(f"✅ Panel posté dans {channel.mention}", delete_after=5)


bot.run("1")
