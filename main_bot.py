import discord
from discord.ext import commands
import asyncio

# ─────────────────────────────────────────────
#  CONFIG — Remplace ces IDs par les tiens
# ─────────────────────────────────────────────
TOKEN = "1"

# IDs des salons
GET_VERIFIED_CHANNEL_ID  = 1487866237403795506   # salon GET VERIFIED (bouton)
VERIF_CMD_CHANNEL_ID     = 1487865638784466974   # salon verification·cmd
VERIF_LOG_CHANNEL_ID     = 1487865647122747422   # salon verification·log
VERIF_STATUS_CHANNEL_ID  = 1487865651904123025  # salon verification·status
VERIF_CHAT_CHANNEL_ID    = 1487865653997076540   # salon verification·chat
VERIF_ON_OFF_CHANNEL_ID  = 1487865643586949350   # salon verif·on·off
SUS_USERS_CHANNEL_ID     = 1487865622527344845   # salon sus·users
CHECKER_CMD_CHANNEL_ID   = 1487865629259337925   # salon checker·cmd
USER_BIO_CHANNEL_ID      = 1487865640722370811   # salon verification·user·bio


# ID du salon vocal GET VERIFIED
TICKET_CATEGORY_ID       = 1487864879321710693   # catégorie où créer les tickets de vérif

GET_VERIFIED_VOICE_ID    = 1487866237403795506   # salon vocal GET VERIFIED (le + en haut)

# ID catégorie vocaux perso (peut être la même que TICKET_CATEGORY_ID)
VOICE_CATEGORY_ID        = 1487864879321710693  # catégorie pour les vocaux personnalisés

# IDs des rôles
ROLE_BOY_ID              = 1487864723096473813   # rôle Boy (vérifié)
ROLE_GIRL_ID             = 1487864722257743932   # rôle Girl (vérifié)
ROLE_UNVERIFIED_ID       = 1487864723839123539   # rôle Non-vérifié (retiré après vérif)
ROLE_AGENT_ID            = 1487864605660151849   # rôle Agent de vérification
ROLE_SUS_ID              = 1487939259104235651   # rôle Sus (bloque la vérif)
ROLE_BOOSTER_ID          = 1487864651504025671   # rôle Sweet Booster


# ── ONE TAP CONFIG ──
ONE_TAP_CHANNEL_ID   = 1487866284594040912   # salon vocal ONE TAP (le +)
ONE_TAP_CATEGORY_ID  = 1487864930513453277   # catégorie pour les vocaux One Tap
PREFIX               = ".v"           # préfixe des commandes One Tap
one_tap_rooms = {}   # owner_id → {channel_id, managers, blacklist, whitelist, locked, hidden}

# ─────────────────────────────────────────────
#  ÉTAT GLOBAL
# ─────────────────────────────────────────────
verification_enabled = True
sus_users    = set()
open_tickets = {}         # member_id → ticket_channel_id
open_voice_channels = {}  # member_id → voice_channel_id

intents = discord.Intents.all()

async def get_prefix(bot, message):
    """Support both + (verif) and .v (one tap)"""
    # Support: ".v name", ".vname", "+vb", etc.
    if message.content.lower().startswith(".v"):
        return [".v ", ".v"]
    return ["+", "+ "]

bot = commands.Bot(command_prefix=get_prefix, intents=intents, help_command=None)


# ══════════════════════════════════════════════
#  BOUTON GET VERIFIED (texte)
# ══════════════════════════════════════════════
class VerifyButton(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="✅ GET VERIFIED", style=discord.ButtonStyle.success, custom_id="get_verified_btn")
    async def get_verified(self, interaction: discord.Interaction, button: discord.ui.Button):
        member = interaction.user
        guild  = interaction.guild
        if member.id in open_tickets and guild.get_channel(open_tickets[member.id]):
            await interaction.response.send_message(f"Tu as déjà un ticket ouvert.", ephemeral=True)
            return
        if not verification_enabled:
            await interaction.response.send_message("❌ Vérification désactivée.", ephemeral=True)
            return
        if member.id in sus_users:
            await interaction.response.send_message("🚫 Tu es marqué sus.", ephemeral=True)
            return
        category = guild.get_channel(TICKET_CATEGORY_ID)
        overwrites = {
            guild.default_role:            discord.PermissionOverwrite(view_channel=False),
            member:                        discord.PermissionOverwrite(view_channel=True, send_messages=True),
            guild.get_role(ROLE_AGENT_ID): discord.PermissionOverwrite(view_channel=True, send_messages=True),
        }
        ch = await guild.create_text_channel(name=f"verif-{member.name}", category=category, overwrites=overwrites)
        open_tickets[member.id] = ch.id
        agent_role = guild.get_role(ROLE_AGENT_ID)
        await ch.send(
            f"👋 Bienvenue {member.mention} !\n{agent_role.mention}\n\n"
            f"Envoie : prénom, âge, qui t'a invité, staff ?, ID : `{member.id}`"
        )
        await interaction.response.send_message(f"✅ Ticket : {ch.mention}", ephemeral=True)
        log_ch = guild.get_channel(VERIF_LOG_CHANNEL_ID)
        if log_ch:
            await log_ch.send(f"📋 Ticket ouvert pour {member.mention} (`{member.id}`)")


# ══════════════════════════════════════════════
#  ON_MEMBER_JOIN → rôle non-vérifié auto
# ══════════════════════════════════════════════
@bot.event
async def on_member_join(member: discord.Member):
    role_unv = member.guild.get_role(ROLE_UNVERIFIED_ID)
    if role_unv:
        await member.add_roles(role_unv, reason="Auto-assigned on join")
    log_ch = member.guild.get_channel(VERIF_LOG_CHANNEL_ID)
    if log_ch:
        await log_ch.send(f"📥 {member.mention} (`{member.id}`) a rejoint. Role non-verifie assigne.")
    try:
        await member.send(f"Bienvenue sur **{member.guild.name}** ! Entre dans le vocal GET VERIFIED pour te faire verifier.")
    except discord.Forbidden:
        pass


# ══════════════════════════════════════════════
#  ON_VOICE_STATE_UPDATE
#  Entre dans vocal → ticket AGENTS ONLY (caché au membre)
#  Quitte vocal    → suppression après 30 secondes
# ══════════════════════════════════════════════
@bot.event
async def on_voice_state_update(member: discord.Member, before: discord.VoiceState, after: discord.VoiceState):

    # ── ENTRE dans GET VERIFIED vocal ──
    if after.channel and after.channel.id == GET_VERIFIED_VOICE_ID:
        guild    = member.guild
        role_unv = guild.get_role(ROLE_UNVERIFIED_ID)

        if role_unv not in member.roles:
            return
        if member.id in open_tickets and guild.get_channel(open_tickets[member.id]):
            return
        if not verification_enabled:
            try:
                await member.send("❌ Verification desactivee.")
            except discord.Forbidden:
                pass
            return
        if member.id in sus_users:
            try:
                await member.send("🚫 Tu es marque sus.")
            except discord.Forbidden:
                pass
            return

        category  = guild.get_channel(TICKET_CATEGORY_ID)
        safe_name = member.display_name.lower().replace(" ", "-")[:50]

        # ← Ticket CACHÉ au membre, visible AGENTS seulement
        overwrites = {
            guild.default_role:                 discord.PermissionOverwrite(view_channel=False),
            member:                             discord.PermissionOverwrite(view_channel=False),
            guild.get_role(ROLE_UNVERIFIED_ID): discord.PermissionOverwrite(view_channel=False),
            guild.get_role(ROLE_AGENT_ID):      discord.PermissionOverwrite(view_channel=True, send_messages=True),
        }

        ticket_ch = await guild.create_text_channel(
            name=f"verif-{safe_name}",
            category=category,
            overwrites=overwrites,
            topic=f"Verification | {member} | ID: {member.id}"
        )
        open_tickets[member.id] = ticket_ch.id

        # ── Création du vocal personnalisé (limit 2 : membre + agent) ──
        voice_category = guild.get_channel(VOICE_CATEGORY_ID)
        voice_overwrites = {
            guild.default_role:                 discord.PermissionOverwrite(view_channel=False, connect=False),
            member:                             discord.PermissionOverwrite(view_channel=True, connect=True, speak=True),
            guild.get_role(ROLE_AGENT_ID):      discord.PermissionOverwrite(view_channel=True, connect=True, speak=True),
            guild.get_role(ROLE_UNVERIFIED_ID): discord.PermissionOverwrite(view_channel=False, connect=False),
        }
        voice_ch = await guild.create_voice_channel(
            name=f"🔴 verif · {member.display_name}",
            category=voice_category,
            overwrites=voice_overwrites,
            user_limit=2  # membre + agent seulement
        )
        open_voice_channels[member.id] = voice_ch.id

        # Déplacer le membre dans son vocal personnalisé
        try:
            await member.move_to(voice_ch)
        except discord.HTTPException:
            pass

        agent_role = guild.get_role(ROLE_AGENT_ID)
        await ticket_ch.send(
            f"🎤 **{member.display_name}** attend dans son vocal personnalisé !\n"
            f"{agent_role.mention} — Rejoint le vocal {voice_ch.mention} pour le vérifier.\n\n"
            f"**Membre :** {member} (`{member.id}`)\n"
            f"`+vb {member.id}` → Boy\n"
            f"`+vg {member.id}` → Girl\n"
            f"`+sus {member.id}` → Sus"
        )
        log_ch = guild.get_channel(VERIF_LOG_CHANNEL_ID)
        if log_ch:
            await log_ch.send(f"🎤 {member.mention} → vocal {voice_ch.mention} + ticket {ticket_ch.mention}")

    # ── QUITTE son vocal personnalisé ──
    if before.channel and before.channel.id in open_voice_channels.values():
        # Vérifie si c'est bien le vocal de ce membre
        if open_voice_channels.get(member.id) == (before.channel.id if before.channel else None):
            ticket_ch = member.guild.get_channel(open_tickets.get(member.id, 0))
            if ticket_ch:
                await ticket_ch.send(
                    f"⚠️ **{member.display_name}** a quitté son vocal.\n"
                    f"Suppression dans **30 secondes** si non vérifié."
                )
            await asyncio.sleep(30)
            if member.id in open_tickets:
                # Supprimer le salon texte
                text_ch = member.guild.get_channel(open_tickets.pop(member.id))
                if text_ch:
                    await text_ch.delete(reason="Membre parti sans verification")
            if member.id in open_voice_channels:
                # Supprimer le vocal personnalisé
                v_ch = member.guild.get_channel(open_voice_channels.pop(member.id))
                if v_ch:
                    await v_ch.delete(reason="Membre parti sans verification")


    # ── ONE TAP: Entre dans ONE TAP vocal ──
    guild = member.guild

    # ── ENTRE dans ONE TAP ──
    if after.channel and after.channel.id == ONE_TAP_CHANNEL_ID:
        # Déjà une room pour ce membre ?
        existing = get_room(member.id)
        if existing:
            ch = guild.get_channel(existing["channel_id"])
            if ch:
                await member.move_to(ch)
                return

        category = guild.get_channel(ONE_TAP_CATEGORY_ID)
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(connect=True, view_channel=True),
            member:             discord.PermissionOverwrite(
                connect=True, view_channel=True, manage_channels=False,
                move_members=True, mute_members=True, deafen_members=True
            ),
        }
        voice_ch = await guild.create_voice_channel(
            name=f"⚡ {member.display_name}",
            category=category,
            overwrites=overwrites
        )
        one_tap_rooms[member.id] = {
            "channel_id": voice_ch.id,
            "managers":   set(),
            "blacklist":  set(),
            "whitelist":  set(),
            "locked":     False,
            "hidden":     False,
        }
        await member.move_to(voice_ch)

        # Envoyer le panel en DM
        await send_panel(guild, member, voice_ch)

    # ── QUITTE un salon One Tap ──
    if before.channel and before.channel.id != ONE_TAP_CHANNEL_ID:
        owner_id, room = find_room_by_channel(before.channel.id)
        if room:
            voice_ch_id = room["channel_id"]
            # Attendre 5 secondes avant de vérifier si vide
            await asyncio.sleep(5)
            # Re-fetch après délai
            fresh_ch = guild.get_channel(voice_ch_id)
            if fresh_ch is None:
                one_tap_rooms.pop(owner_id, None)
                return
            if len(fresh_ch.members) == 0:
                # Salon vide → supprimer
                one_tap_rooms.pop(owner_id, None)
                try:
                    await fresh_ch.delete(reason="One Tap vide")
                except discord.NotFound:
                    pass
            elif owner_id == member.id and len(fresh_ch.members) > 0:
                # Owner parti mais des gens restent → transfer
                new_owner = fresh_ch.members[0]
                one_tap_rooms[new_owner.id] = one_tap_rooms.pop(owner_id)
                await fresh_ch.send(f"👑 **{new_owner.display_name}** est maintenant le propriétaire du salon.")


# ══════════════════════════════════════════════
#  ON_READY
# ══════════════════════════════════════════════
@bot.event
async def on_message(message):
    """Gestion des préfixes .v et +"""
    if message.author.bot:
        return
    # Traiter les commandes normalement
    await bot.process_commands(message)


@bot.event
async def on_ready():
    print(f"✅ Bot connecté : {bot.user}")
    bot.add_view(VerifyButton())
    ch = bot.get_channel(GET_VERIFIED_CHANNEL_ID)
    if ch:
        async for msg in ch.history(limit=5):
            if msg.author == bot.user:
                return
        await ch.send("**🔒 Bienvenue !**\nEntre dans le vocal GET VERIFIED pour te faire vérifier.", view=VerifyButton())


# ══════════════════════════════════════════════
#  HELPERS
# ══════════════════════════════════════════════
async def welcome_verified(member: discord.Member, genre: str):
    ch = member.guild.get_channel(VERIF_CHAT_CHANNEL_ID)
    if ch:
        await ch.send(f"🎉 {member.mention} vérifié(e) **{genre}** ! Bienvenue 🎊")

async def close_ticket(guild: discord.Guild, member: discord.Member):
    # Supprimer le salon texte
    ticket_id = open_tickets.pop(member.id, None)
    if ticket_id:
        ch = guild.get_channel(ticket_id)
        if ch:
            await ch.send("✅ Verification terminee. Suppression dans 5 secondes.")
            await asyncio.sleep(5)
            await ch.delete(reason="Verification terminee")
    # Supprimer le vocal personnalisé
    voice_id = open_voice_channels.pop(member.id, None)
    if voice_id:
        v_ch = guild.get_channel(voice_id)
        if v_ch:
            await v_ch.delete(reason="Verification terminee")

async def log_action(guild: discord.Guild, msg: str):
    ch = guild.get_channel(VERIF_LOG_CHANNEL_ID)
    if ch:
        await ch.send(msg)

async def update_status(guild: discord.Guild):
    ch = guild.get_channel(VERIF_STATUS_CHANNEL_ID)
    if ch:
        await ch.purge(limit=5)
        await ch.send("🟢 **Verification ACTIVE**" if verification_enabled else "🔴 **Verification DESACTIVEE**")


# ══════════════════════════════════════════════
#  CHECKS PARTAGÉS
# ══════════════════════════════════════════════
def is_verif_cmd():
    async def predicate(ctx): return ctx.channel.id == VERIF_CMD_CHANNEL_ID
    return commands.check(predicate)

def has_agent_role():
    async def predicate(ctx): return ctx.guild.get_role(ROLE_AGENT_ID) in ctx.author.roles
    return commands.check(predicate)

def is_sus_channel():
    async def predicate(ctx): return ctx.channel.id == SUS_USERS_CHANNEL_ID
    return commands.check(predicate)

def is_verif_onoff():
    async def predicate(ctx): return ctx.channel.id == VERIF_ON_OFF_CHANNEL_ID
    return commands.check(predicate)

def is_checker_cmd():
    async def predicate(ctx): return ctx.channel.id == CHECKER_CMD_CHANNEL_ID
    return commands.check(predicate)


# ══════════════════════════════════════════════
#  COMMANDES +vb / +vg
# ══════════════════════════════════════════════
@bot.command(name="vb")
@is_verif_cmd()
@has_agent_role()
async def verify_boy(ctx, user_id: int):
    guild  = ctx.guild
    member = guild.get_member(user_id)
    if not member:
        await ctx.send(f"❌ Membre `{user_id}` introuvable."); return
    if member.id in sus_users:
        await ctx.send(f"🚫 Sus ! Fais `+unsus {user_id}` d'abord."); return
    await member.add_roles(guild.get_role(ROLE_BOY_ID))
    role_unv = guild.get_role(ROLE_UNVERIFIED_ID)
    if role_unv: await member.remove_roles(role_unv)
    await ctx.send(f"🎉 {member.mention} verifie **Boy** ✓ par {ctx.author.mention}")
    await close_ticket(guild, member)
    await welcome_verified(member, "Boy")
    await log_action(guild, f"✅ {member} (`{member.id}`) verifie **Boy** par {ctx.author}")


@bot.command(name="vg")
@is_verif_cmd()
@has_agent_role()
async def verify_girl(ctx, user_id: int):
    guild  = ctx.guild
    member = guild.get_member(user_id)
    if not member:
        await ctx.send(f"❌ Membre `{user_id}` introuvable."); return
    if member.id in sus_users:
        await ctx.send(f"🚫 Sus ! Fais `+unsus {user_id}` d'abord."); return
    await member.add_roles(guild.get_role(ROLE_GIRL_ID))
    role_unv = guild.get_role(ROLE_UNVERIFIED_ID)
    if role_unv: await member.remove_roles(role_unv)
    await ctx.send(f"🎉 {member.mention} verifiee **Girl** ✓ par {ctx.author.mention}")
    await close_ticket(guild, member)
    await welcome_verified(member, "Girl")
    await log_action(guild, f"✅ {member} (`{member.id}`) verifiee **Girl** par {ctx.author}")


# ══════════════════════════════════════════════
#  COMMANDES +sus / +unsus
# ══════════════════════════════════════════════
@bot.command(name="sus")
@is_sus_channel()
@has_agent_role()
async def sus_user(ctx, user_id: int):
    guild  = ctx.guild
    member = guild.get_member(user_id)
    if not member:
        await ctx.send(f"❌ Membre `{user_id}` introuvable."); return
    sus_users.add(member.id)
    role_sus = guild.get_role(ROLE_SUS_ID)
    if role_sus: await member.add_roles(role_sus)
    await ctx.send(f"🚨 {member.mention} est **sus**. Verification bloquee.")
    await log_action(guild, f"🚨 {member} (`{member.id}`) sus par {ctx.author}")


@bot.command(name="unsus")
@is_sus_channel()
@has_agent_role()
async def unsus_user(ctx, user_id: int):
    guild  = ctx.guild
    member = guild.get_member(user_id)
    if not member:
        await ctx.send(f"❌ Membre `{user_id}` introuvable."); return
    sus_users.discard(member.id)
    role_sus = guild.get_role(ROLE_SUS_ID)
    if role_sus: await member.remove_roles(role_sus)
    await ctx.send(f"✅ {member.mention} n'est plus sus.")
    await log_action(guild, f"✅ {member} (`{member.id}`) unsus par {ctx.author}")


# ══════════════════════════════════════════════
#  COMMANDES +veron / +veroff
# ══════════════════════════════════════════════
@bot.command(name="veron")
@is_verif_onoff()
@has_agent_role()
async def verif_on(ctx):
    global verification_enabled
    verification_enabled = True
    await ctx.send("✅ Verification **activee**.")
    await update_status(ctx.guild)


@bot.command(name="veroff")
@is_verif_onoff()
@has_agent_role()
async def verif_off(ctx):
    global verification_enabled
    verification_enabled = False
    await ctx.send("🔴 Verification **desactivee**.")
    await update_status(ctx.guild)


# ══════════════════════════════════════════════
#  COMMANDE $fullcheck
# ══════════════════════════════════════════════
@bot.command(name="fullcheck")
@is_checker_cmd()
@has_agent_role()
async def fullcheck(ctx, user_id: int):
    guild  = ctx.guild
    member = guild.get_member(user_id)
    if not member:
        await ctx.send(f"❌ Membre `{user_id}` introuvable."); return
    roles_str = ", ".join([r.mention for r in member.roles if r.name != "@everyone"]) or "Aucun"
    embed = discord.Embed(title=f"🔍 {member.display_name}", color=discord.Color.dark_blue())
    embed.add_field(name="👤 User",        value=f"{member} (`{member.id}`)", inline=False)
    embed.add_field(name="📅 Rejoint",     value=f"<t:{int(member.joined_at.timestamp())}:F>", inline=True)
    embed.add_field(name="🎂 Compte",      value=f"<t:{int(member.created_at.timestamp())}:F>", inline=True)
    embed.add_field(name="🎭 Roles",       value=roles_str, inline=False)
    embed.add_field(name="Boy",            value="✅" if guild.get_role(ROLE_BOY_ID) in member.roles else "❌", inline=True)
    embed.add_field(name="Girl",           value="✅" if guild.get_role(ROLE_GIRL_ID) in member.roles else "❌", inline=True)
    embed.add_field(name="Sus",            value="🚨" if member.id in sus_users else "✅", inline=True)
    embed.set_thumbnail(url=member.display_avatar.url)
    embed.set_footer(text=f"Par {ctx.author}")
    await ctx.send(embed=embed)


# ══════════════════════════════════════════════
#  ERREURS
# ══════════════════════════════════════════════
@bot.event
async def on_command_error(ctx, error):
    if isinstance(error, commands.CheckFailure):
        await ctx.send("❌ Permission refusee ou mauvais salon.", delete_after=5)
    elif isinstance(error, (commands.MissingRequiredArgument, commands.BadArgument)):
        await ctx.send(f"❌ Usage : `{ctx.prefix}{ctx.command.name} <id>`", delete_after=5)

# ══════════════════════════════════════════════
#  ONE TAP SYSTEM
# ══════════════════════════════════════════════






# owner_id → { channel_id, managers: set, blacklist: set, whitelist: set }



# ══════════════════════════════════════════════
#  HELPERS
# ══════════════════════════════════════════════
def get_room(owner_id):
    return one_tap_rooms.get(owner_id)

def find_room_by_channel(channel_id):
    """Retourne (owner_id, room_data) ou (None, None)"""
    for oid, data in one_tap_rooms.items():
        if data["channel_id"] == channel_id:
            return oid, data
    return None, None

def find_owner_in_voice(member: discord.Member):
    """Retourne owner_id si le membre est dans une room One Tap, None sinon"""
    if not member.voice or not member.voice.channel:
        return None
    ch_id = member.voice.channel.id
    owner_id, _ = find_room_by_channel(ch_id)
    if owner_id:
        return owner_id
    return None

async def send_panel(guild: discord.Guild, owner: discord.Member, voice_ch: discord.VoiceChannel):
    """Envoie le panel de contrôle en DM au propriétaire"""
    embed = discord.Embed(
        title="🎮 DARK SIDE One Tap",
        description=f"**PREFIX : `{PREFIX}`**\n\nContrôle ton salon vocal **{voice_ch.name}**",
        color=discord.Color.dark_gray()
    )
    embed.add_field(name="📋 Commandes générales", value=(
        f"`{PREFIX} panel` — Afficher ce panel\n"
        f"`{PREFIX} name <nom>` — Changer le nom\n"
        f"`{PREFIX} limit <nombre>` — Limite d'utilisateurs\n"
        f"`{PREFIX} lock` / `{PREFIX} unlock` — Verrouiller/Déverrouiller\n"
        f"`{PREFIX} hide` / `{PREFIX} unhide` — Cacher/Montrer\n"
        f"`{PREFIX} vcinfo` — Infos du salon"
    ), inline=False)
    embed.add_field(name="👥 Gestion des membres", value=(
        f"`{PREFIX} permit @user` — Autoriser un membre\n"
        f"`{PREFIX} reject @user` — Retirer l'accès\n"
        f"`{PREFIX} invite @user` — Inviter dans le vocal\n"
        f"`{PREFIX} mute @user` — Mute un membre\n"
        f"`{PREFIX} unmute @user` — Unmute un membre\n"
        f"`{PREFIX} kick @user` — Expulser du vocal\n"
        f"`{PREFIX} disconnect-all` — Expulser tout le monde"
    ), inline=False)
    embed.add_field(name="👑 Managers", value=(
        f"`{PREFIX} man add @user` — Ajouter un manager\n"
        f"`{PREFIX} man remove @user` — Retirer un manager\n"
        f"`{PREFIX} man show` — Voir les managers\n"
        f"`{PREFIX} man clear` — Vider la liste"
    ), inline=False)
    embed.add_field(name="🔒 Blacklist / Whitelist", value=(
        f"`{PREFIX} bl @user` — Blacklister\n"
        f"`{PREFIX} wl @user` — Whitelister\n"
        f"`{PREFIX} bl help` — Liste blacklist\n"
        f"`{PREFIX} wl help` — Liste whitelist"
    ), inline=False)
    embed.add_field(name="⚙️ Autres", value=(
        f"`{PREFIX} claim` — Prendre ownership\n"
        f"`{PREFIX} transfer @user` — Transférer ownership\n"
        f"`{PREFIX} owner` — Voir le propriétaire\n"
        f"`{PREFIX} clear <1-99>` — Supprimer messages\n"
        f"`{PREFIX} reset` — Réinitialiser les permissions"
    ), inline=False)
    embed.set_thumbnail(url=guild.icon.url if guild.icon else None)
    embed.set_footer(text=f"Dark Side One Tap | {guild.name}")

    # Envoyer dans le chat du vocal
    if voice_ch:
        try:
            await voice_ch.send(embed=embed)
        except discord.Forbidden:
            pass


# ══════════════════════════════════════════════
#  CHECK : est-ce que l'auteur est owner ou manager ?
# ══════════════════════════════════════════════
def is_room_owner_or_manager():
    async def predicate(ctx):
        if not ctx.author.voice or not ctx.author.voice.channel:
            await ctx.send("❌ Tu n'es pas dans un salon vocal.", delete_after=5)
            return False
        ch_id = ctx.author.voice.channel.id
        owner_id, room = find_room_by_channel(ch_id)
        if not room:
            await ctx.send("❌ Ce salon n'est pas un One Tap.", delete_after=5)
            return False
        if ctx.author.id == owner_id or ctx.author.id in room["managers"]:
            return True
        await ctx.send("❌ Tu n'es pas le propriétaire ou manager de ce salon.", delete_after=5)
        return False
    return commands.check(predicate)

def is_room_owner():
    async def predicate(ctx):
        if not ctx.author.voice or not ctx.author.voice.channel:
            await ctx.send("❌ Tu n'es pas dans un salon vocal.", delete_after=5)
            return False
        ch_id = ctx.author.voice.channel.id
        owner_id, room = find_room_by_channel(ch_id)
        if not room:
            await ctx.send("❌ Ce salon n'est pas un One Tap.", delete_after=5)
            return False
        if ctx.author.id == owner_id:
            return True
        await ctx.send("❌ Seul le propriétaire peut faire ça.", delete_after=5)
        return False
    return commands.check(predicate)



def is_booster():
    async def predicate(ctx):
        role = ctx.guild.get_role(ROLE_BOOSTER_ID)
        if role and role in ctx.author.roles:
            return True
        # Owner/manager also allowed if they have booster
        await ctx.send("❌ Cette commande est réservée aux **Sweet Booster** 💜", delete_after=5)
        return False
    return commands.check(predicate)

# ══════════════════════════════════════════════
#  ÉVÉNEMENTS
# ══════════════════════════════════════════════
# ══════════════════════════════════════════════
#  COMMANDE +ot — Rejoindre son One Tap depuis n'importe où
# ══════════════════════════════════════════════
@bot.command(name="ot")
async def one_tap_goto(ctx):
    """Depuis n'importe quel vocal, crée ou rejoint ton One Tap"""
    member = ctx.author
    guild  = ctx.guild

    if not member.voice or not member.voice.channel:
        await ctx.send("❌ Tu dois être dans un salon vocal pour utiliser `+ot`.", delete_after=5)
        return

    existing = get_room(member.id)
    if existing:
        ch = guild.get_channel(existing["channel_id"])
        if ch:
            await member.move_to(ch)
            await ctx.send(f"✅ **Moved!**\nTu as été déplacé dans ton One Tap : {ch.mention}", delete_after=5)
            return

    # Créer un nouveau One Tap
    category = guild.get_channel(ONE_TAP_CATEGORY_ID)
    overwrites = {
        guild.default_role: discord.PermissionOverwrite(connect=True, view_channel=True),
        member:             discord.PermissionOverwrite(connect=True, view_channel=True, move_members=True, mute_members=True),
    }
    voice_ch = await guild.create_voice_channel(
        name=f"⚡ {member.display_name}",
        category=category,
        overwrites=overwrites
    )
    one_tap_rooms[member.id] = {
        "channel_id": voice_ch.id,
        "managers":   set(),
        "blacklist":  set(),
        "whitelist":  set(),
        "locked":     False,
        "hidden":     False,
    }
    await member.move_to(voice_ch)
    await ctx.send(f"✅ **Moved!**\nTu as été déplacé dans **{voice_ch.name}**.", delete_after=5)
    await send_panel(guild, member, voice_ch)


# ══════════════════════════════════════════════
#  .v panel
# ══════════════════════════════════════════════
@bot.command(name="panel")
@is_room_owner_or_manager()
async def panel(ctx):
    ch_id    = ctx.author.voice.channel.id
    owner_id, room = find_room_by_channel(ch_id)
    voice_ch = ctx.guild.get_channel(room["channel_id"])
    owner    = ctx.guild.get_member(owner_id)
    await send_panel(ctx.guild, owner, voice_ch)
    await ctx.message.delete()


# ══════════════════════════════════════════════
#  .v name <nom>
# ══════════════════════════════════════════════
@bot.command(name="name")
@is_room_owner_or_manager()
async def name_cmd(ctx, *, new_name: str):
    ch_id    = ctx.author.voice.channel.id
    _, room  = find_room_by_channel(ch_id)
    voice_ch = ctx.guild.get_channel(room["channel_id"])
    old_name = voice_ch.name
    await voice_ch.edit(name=new_name)
    await ctx.send(f"✅ Nom changé : **{old_name}** → **{new_name}**", delete_after=5)
    await ctx.message.delete()


# ══════════════════════════════════════════════
#  .v limit <nombre>
# ══════════════════════════════════════════════
@bot.command(name="limit")
@is_room_owner_or_manager()
async def limit_cmd(ctx, number: int):
    if number < 0 or number > 99:
        await ctx.send("❌ Limite entre 0 (illimité) et 99.", delete_after=5)
        return
    ch_id    = ctx.author.voice.channel.id
    _, room  = find_room_by_channel(ch_id)
    voice_ch = ctx.guild.get_channel(room["channel_id"])
    await voice_ch.edit(user_limit=number)
    msg = f"✅ Limite : **{number}**" if number > 0 else "✅ Limite retirée (illimité)"
    await ctx.send(msg, delete_after=5)
    await ctx.message.delete()


# ══════════════════════════════════════════════
#  .v lock / .v unlock
# ══════════════════════════════════════════════
@bot.command(name="lock")
@is_room_owner_or_manager()
async def lock_cmd(ctx):
    ch_id    = ctx.author.voice.channel.id
    _, room  = find_room_by_channel(ch_id)
    voice_ch = ctx.guild.get_channel(room["channel_id"])
    await voice_ch.set_permissions(ctx.guild.default_role, connect=False)
    room["locked"] = True
    await ctx.send("🔒 Salon **verrouillé**.", delete_after=5)
    await ctx.message.delete()


@bot.command(name="unlock")
@is_room_owner_or_manager()
async def unlock_cmd(ctx):
    ch_id    = ctx.author.voice.channel.id
    _, room  = find_room_by_channel(ch_id)
    voice_ch = ctx.guild.get_channel(room["channel_id"])
    await voice_ch.set_permissions(ctx.guild.default_role, connect=True)
    room["locked"] = False
    await ctx.send("🔓 Salon **déverrouillé**.", delete_after=5)
    await ctx.message.delete()


# ══════════════════════════════════════════════
#  .v hide / .v unhide
# ══════════════════════════════════════════════
@bot.command(name="hide")
@is_room_owner_or_manager()
@is_booster()
async def hide_cmd(ctx):
    ch_id    = ctx.author.voice.channel.id
    _, room  = find_room_by_channel(ch_id)
    voice_ch = ctx.guild.get_channel(room["channel_id"])
    await voice_ch.set_permissions(ctx.guild.default_role, view_channel=False)
    room["hidden"] = True
    await ctx.send("👁️ Salon **caché**.", delete_after=5)
    await ctx.message.delete()


@bot.command(name="unhide")
@is_room_owner_or_manager()
@is_booster()
async def unhide_cmd(ctx):
    ch_id    = ctx.author.voice.channel.id
    _, room  = find_room_by_channel(ch_id)
    voice_ch = ctx.guild.get_channel(room["channel_id"])
    await voice_ch.set_permissions(ctx.guild.default_role, view_channel=True)
    room["hidden"] = False
    await ctx.send("👁️ Salon **visible**.", delete_after=5)
    await ctx.message.delete()


# ══════════════════════════════════════════════
#  .v permit @user / .v reject @user
# ══════════════════════════════════════════════
@bot.command(name="permit")
@is_room_owner_or_manager()
async def permit_cmd(ctx, member: discord.Member):
    ch_id    = ctx.author.voice.channel.id
    _, room  = find_room_by_channel(ch_id)
    voice_ch = ctx.guild.get_channel(room["channel_id"])
    await voice_ch.set_permissions(member, connect=True, view_channel=True)
    room["whitelist"].add(member.id)
    room["blacklist"].discard(member.id)
    await ctx.send(f"✅ **{member.display_name}** peut accéder au salon.", delete_after=5)
    await ctx.message.delete()


@bot.command(name="reject")
@is_room_owner_or_manager()
async def reject_cmd(ctx, member: discord.Member):
    ch_id    = ctx.author.voice.channel.id
    _, room  = find_room_by_channel(ch_id)
    voice_ch = ctx.guild.get_channel(room["channel_id"])
    await voice_ch.set_permissions(member, connect=False, view_channel=False)
    room["blacklist"].add(member.id)
    room["whitelist"].discard(member.id)
    # Si le membre est dans le salon → l'expulser
    if member in voice_ch.members:
        await member.move_to(None)
    await ctx.send(f"🚫 **{member.display_name}** n'a plus accès.", delete_after=5)
    await ctx.message.delete()


# ══════════════════════════════════════════════
#  .v invite @user
# ══════════════════════════════════════════════
@bot.command(name="invite")
@is_room_owner_or_manager()
async def invite_cmd(ctx, member: discord.Member):
    ch_id    = ctx.author.voice.channel.id
    _, room  = find_room_by_channel(ch_id)
    voice_ch = ctx.guild.get_channel(room["channel_id"])
    await voice_ch.set_permissions(member, connect=True, view_channel=True)
    try:
        await member.send(f"🎤 **{ctx.author.display_name}** t'invite dans son salon vocal sur **{ctx.guild.name}** !")
    except discord.Forbidden:
        pass
    await ctx.send(f"📨 Invitation envoyée à **{member.display_name}**.", delete_after=5)
    await ctx.message.delete()


# ══════════════════════════════════════════════
#  .v mute @user / .v unmute @user
# ══════════════════════════════════════════════
@bot.command(name="mute")
@is_room_owner_or_manager()
async def mute_cmd(ctx, member: discord.Member):
    ch_id    = ctx.author.voice.channel.id
    _, room  = find_room_by_channel(ch_id)
    voice_ch = ctx.guild.get_channel(room["channel_id"])
    if member not in voice_ch.members:
        await ctx.send(f"❌ **{member.display_name}** n'est pas dans le salon.", delete_after=5)
        return
    await member.edit(mute=True)
    await ctx.send(f"🔇 **{member.display_name}** est mute.", delete_after=5)
    await ctx.message.delete()


@bot.command(name="unmute")
@is_room_owner_or_manager()
async def unmute_cmd(ctx, member: discord.Member):
    ch_id    = ctx.author.voice.channel.id
    _, room  = find_room_by_channel(ch_id)
    voice_ch = ctx.guild.get_channel(room["channel_id"])
    if member not in voice_ch.members:
        await ctx.send(f"❌ **{member.display_name}** n'est pas dans le salon.", delete_after=5)
        return
    await member.edit(mute=False)
    await ctx.send(f"🔊 **{member.display_name}** est unmute.", delete_after=5)
    await ctx.message.delete()


# ══════════════════════════════════════════════
#  .v kick @user (expulse du vocal)
# ══════════════════════════════════════════════
@bot.command(name="kick")
@is_room_owner_or_manager()
async def kick_cmd(ctx, member: discord.Member):
    ch_id    = ctx.author.voice.channel.id
    _, room  = find_room_by_channel(ch_id)
    voice_ch = ctx.guild.get_channel(room["channel_id"])
    if member not in voice_ch.members:
        await ctx.send(f"❌ **{member.display_name}** n'est pas dans le salon.", delete_after=5)
        return
    await member.move_to(None)
    await ctx.send(f"👢 **{member.display_name}** a été expulsé du vocal.", delete_after=5)
    await ctx.message.delete()


# ══════════════════════════════════════════════
#  .v disconnect-all
# ══════════════════════════════════════════════
@bot.command(name="disconnectall", aliases=["disconnect-all"])
@is_room_owner_or_manager()
async def disconnect_all_cmd(ctx):
    ch_id    = ctx.author.voice.channel.id
    _, room  = find_room_by_channel(ch_id)
    voice_ch = ctx.guild.get_channel(room["channel_id"])
    count = 0
    for m in voice_ch.members:
        if m.id != ctx.author.id:
            await m.move_to(None)
            count += 1
    await ctx.send(f"👢 **{count}** membre(s) expulsé(s).", delete_after=5)
    await ctx.message.delete()


# ══════════════════════════════════════════════
#  .v vcinfo
# ══════════════════════════════════════════════
@bot.command(name="vcinfo")
@is_room_owner_or_manager()
async def vcinfo_cmd(ctx):
    ch_id    = ctx.author.voice.channel.id
    owner_id, room = find_room_by_channel(ch_id)
    voice_ch = ctx.guild.get_channel(room["channel_id"])
    owner    = ctx.guild.get_member(owner_id)

    members_list = ", ".join([m.display_name for m in voice_ch.members]) or "Vide"
    managers_list = ", ".join([ctx.guild.get_member(m).display_name for m in room["managers"] if ctx.guild.get_member(m)]) or "Aucun"

    embed = discord.Embed(title=f"📊 Infos — {voice_ch.name}", color=discord.Color.blue())
    embed.add_field(name="👑 Propriétaire", value=owner.mention if owner else "Inconnu", inline=True)
    embed.add_field(name="👥 Membres",      value=f"{len(voice_ch.members)}/{voice_ch.user_limit or '∞'}", inline=True)
    embed.add_field(name="🔒 Verrouillé",   value="Oui" if room["locked"] else "Non", inline=True)
    embed.add_field(name="👁️ Caché",        value="Oui" if room["hidden"] else "Non", inline=True)
    embed.add_field(name="🎤 Dans le salon", value=members_list, inline=False)
    embed.add_field(name="🛡️ Managers",     value=managers_list, inline=False)
    await ctx.send(embed=embed, delete_after=30)
    await ctx.message.delete()


# ══════════════════════════════════════════════
#  .v owner
# ══════════════════════════════════════════════
@bot.command(name="owner")
@is_room_owner_or_manager()
async def owner_cmd(ctx):
    ch_id    = ctx.author.voice.channel.id
    owner_id, _ = find_room_by_channel(ch_id)
    owner    = ctx.guild.get_member(owner_id)
    await ctx.send(f"👑 Propriétaire : **{owner.display_name}**", delete_after=10)
    await ctx.message.delete()


# ══════════════════════════════════════════════
#  .v claim
# ══════════════════════════════════════════════
@bot.command(name="claim")
async def claim_cmd(ctx):
    if not ctx.author.voice or not ctx.author.voice.channel:
        await ctx.send("❌ Tu n'es pas dans un salon vocal.", delete_after=5)
        return
    ch_id = ctx.author.voice.channel.id
    owner_id, room = find_room_by_channel(ch_id)
    if not room:
        await ctx.send("❌ Ce salon n'est pas un One Tap.", delete_after=5)
        return
    if ctx.author.id == owner_id:
        await ctx.send("❌ Tu es déjà le propriétaire.", delete_after=5)
        return
    voice_ch = ctx.guild.get_channel(room["channel_id"])
    owner    = ctx.guild.get_member(owner_id)
    # L'owner est encore dans le salon ?
    if owner and owner in voice_ch.members:
        await ctx.send("❌ Le propriétaire est encore dans le salon.", delete_after=5)
        return
    # Transfer
    one_tap_rooms[ctx.author.id] = one_tap_rooms.pop(owner_id)
    await ctx.send(f"👑 Tu es maintenant propriétaire de **{voice_ch.name}** !", delete_after=10)
    await ctx.message.delete()


# ══════════════════════════════════════════════
#  .v transfer @user
# ══════════════════════════════════════════════
@bot.command(name="transfer")
@is_room_owner()
async def transfer_cmd(ctx, member: discord.Member):
    ch_id    = ctx.author.voice.channel.id
    owner_id, room = find_room_by_channel(ch_id)
    voice_ch = ctx.guild.get_channel(room["channel_id"])
    if member not in voice_ch.members:
        await ctx.send(f"❌ **{member.display_name}** n'est pas dans le salon.", delete_after=5)
        return
    one_tap_rooms[member.id] = one_tap_rooms.pop(owner_id)
    await ctx.send(f"👑 Ownership transféré à **{member.display_name}** !", delete_after=10)
    await ctx.message.delete()


# ══════════════════════════════════════════════
#  .v reset
# ══════════════════════════════════════════════
@bot.command(name="reset")
@is_room_owner()
async def reset_cmd(ctx):
    ch_id    = ctx.author.voice.channel.id
    _, room  = find_room_by_channel(ch_id)
    voice_ch = ctx.guild.get_channel(room["channel_id"])
    # Réinitialiser toutes les permissions custom
    await voice_ch.edit(overwrites={
        ctx.guild.default_role: discord.PermissionOverwrite(connect=True, view_channel=True),
        ctx.author:             discord.PermissionOverwrite(connect=True, view_channel=True, move_members=True),
    })
    room["managers"]  = set()
    room["blacklist"] = set()
    room["whitelist"] = set()
    room["locked"]    = False
    room["hidden"]    = False
    await ctx.send("✅ Permissions **réinitialisées**.", delete_after=5)
    await ctx.message.delete()


# ══════════════════════════════════════════════
#  .v man add/remove/show/clear
# ══════════════════════════════════════════════
@bot.group(name="man")
@is_room_owner()
async def man_group(ctx):
    if ctx.invoked_subcommand is None:
        await ctx.send(f"Usage : `{PREFIX} man add/remove/show/clear`", delete_after=5)

@man_group.command(name="add")
async def man_add(ctx, member: discord.Member):
    ch_id = ctx.author.voice.channel.id
    _, room = find_room_by_channel(ch_id)
    room["managers"].add(member.id)
    await ctx.send(f"✅ **{member.display_name}** ajouté comme manager.", delete_after=5)
    await ctx.message.delete()

@man_group.command(name="remove")
async def man_remove(ctx, member: discord.Member):
    ch_id = ctx.author.voice.channel.id
    _, room = find_room_by_channel(ch_id)
    room["managers"].discard(member.id)
    await ctx.send(f"✅ **{member.display_name}** retiré des managers.", delete_after=5)
    await ctx.message.delete()

@man_group.command(name="show")
async def man_show(ctx):
    ch_id = ctx.author.voice.channel.id
    _, room = find_room_by_channel(ch_id)
    if not room["managers"]:
        await ctx.send("Aucun manager.", delete_after=10)
        return
    names = [ctx.guild.get_member(m).display_name for m in room["managers"] if ctx.guild.get_member(m)]
    await ctx.send(f"🛡️ Managers : {', '.join(names)}", delete_after=10)
    await ctx.message.delete()

@man_group.command(name="clear")
async def man_clear(ctx):
    ch_id = ctx.author.voice.channel.id
    _, room = find_room_by_channel(ch_id)
    room["managers"].clear()
    await ctx.send("✅ Liste managers vidée.", delete_after=5)
    await ctx.message.delete()


# ══════════════════════════════════════════════
#  .v bl @user / .v wl @user
# ══════════════════════════════════════════════
@bot.command(name="bl")
@is_room_owner_or_manager()
async def bl_cmd(ctx, member_or_help: str = "help"):
    ch_id = ctx.author.voice.channel.id
    _, room = find_room_by_channel(ch_id)
    if member_or_help == "help":
        names = [ctx.guild.get_member(m).display_name for m in room["blacklist"] if ctx.guild.get_member(m)]
        await ctx.send(f"🚫 Blacklist : {', '.join(names) if names else 'Vide'}", delete_after=10)
        return
    # Sinon c'est une mention
    member = ctx.message.mentions[0] if ctx.message.mentions else None
    if not member:
        await ctx.send("❌ Mentionne un membre : `.v bl @membre`", delete_after=5)
        return
    voice_ch = ctx.guild.get_channel(room["channel_id"])
    await voice_ch.set_permissions(member, connect=False, view_channel=False)
    if member in voice_ch.members:
        await member.move_to(None)
    room["blacklist"].add(member.id)
    await ctx.send(f"🚫 **{member.display_name}** blacklisté.", delete_after=5)
    await ctx.message.delete()


@bot.command(name="wl")
@is_room_owner_or_manager()
async def wl_cmd(ctx, member_or_help: str = "help"):
    ch_id = ctx.author.voice.channel.id
    _, room = find_room_by_channel(ch_id)
    if member_or_help == "help":
        names = [ctx.guild.get_member(m).display_name for m in room["whitelist"] if ctx.guild.get_member(m)]
        await ctx.send(f"✅ Whitelist : {', '.join(names) if names else 'Vide'}", delete_after=10)
        return
    member = ctx.message.mentions[0] if ctx.message.mentions else None
    if not member:
        await ctx.send("❌ Mentionne un membre : `.v wl @membre`", delete_after=5)
        return
    voice_ch = ctx.guild.get_channel(room["channel_id"])
    await voice_ch.set_permissions(member, connect=True, view_channel=True)
    room["whitelist"].add(member.id)
    room["blacklist"].discard(member.id)
    await ctx.send(f"✅ **{member.display_name}** whitelisté.", delete_after=5)
    await ctx.message.delete()


# ══════════════════════════════════════════════
#  .v clear <nombre>
# ══════════════════════════════════════════════
@bot.command(name="clear")
@is_room_owner_or_manager()
async def clear_cmd(ctx, amount: int = 10):
    if amount < 1 or amount > 99:
        await ctx.send("❌ Entre 1 et 99.", delete_after=5)
        return
    await ctx.channel.purge(limit=amount + 1)
    await ctx.send(f"🗑️ **{amount}** messages supprimés.", delete_after=3)


# ══════════════════════════════════════════════
#  GESTION DES ERREURS
# ══════════════════════════════════════════════
# ══════════════════════════════════════════════
#  LANCEMENT
# ══════════════════════════════════════════════


bot.run("1")