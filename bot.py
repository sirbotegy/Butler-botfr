import os
import asyncio
import discord
from discord import app_commands
from discord.ext import commands

TOKEN = os.environ["DISCORD_TOKEN"]
STAFF_ROLE_ID = int(os.environ.get("STAFF_ROLE_ID", "0"))          # role that can see tickets
TICKET_CATEGORY_ID = int(os.environ.get("TICKET_CATEGORY_ID", "0"))  # optional channel category
STREAM_TEXT = os.environ.get("STREAM_TEXT", "your-server-name")
STREAM_URL = os.environ.get("STREAM_URL", "https://twitch.tv/yourchannel")  # must be a twitch/youtube link

CATEGORIES = ["Purchase", "Technical Support", "Billing", "Other"]


def is_staff(member: discord.Member) -> bool:
    return member.guild_permissions.manage_channels or any(r.id == STAFF_ROLE_ID for r in member.roles)


class TicketModal(discord.ui.Modal):
    summary = discord.ui.TextInput(
        label="What do you need help with?",
        placeholder="Brief summary...",
        max_length=100,
    )
    details = discord.ui.TextInput(
        label="Details",
        style=discord.TextStyle.paragraph,
        placeholder="Describe your issue. If you want to buy, include your payment method.",
        max_length=1000,
    )

    def __init__(self, category: str):
        super().__init__(title="Open a support ticket")
        self.category = category

    async def on_submit(self, interaction: discord.Interaction):
        guild, user = interaction.guild, interaction.user

        for ch in guild.text_channels:
            if ch.topic and ch.topic.startswith(f"ticket:{user.id}"):
                return await interaction.response.send_message(
                    f"You already have an open ticket: {ch.mention}", ephemeral=True
                )

        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            user: discord.PermissionOverwrite(view_channel=True, send_messages=True, attach_files=True),
            guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, manage_channels=True),
        }
        staff = guild.get_role(STAFF_ROLE_ID)
        if staff:
            overwrites[staff] = discord.PermissionOverwrite(view_channel=True, send_messages=True, attach_files=True)

        parent = guild.get_channel(TICKET_CATEGORY_ID) if TICKET_CATEGORY_ID else None
        channel = await guild.create_text_channel(
            f"ticket-{user.name}"[:90],
            overwrites=overwrites,
            category=parent,
            topic=f"ticket:{user.id} | {self.category}",
        )

        embed = discord.Embed(title=self.summary.value, description=self.details.value, color=0x5865F2)
        embed.add_field(name="Category", value=self.category)
        embed.add_field(name="Opened by", value=user.mention)
        embed.set_footer(text="Attach screenshots or logs in this channel.")

        ping = staff.mention if staff else ""
        await channel.send(content=f"{user.mention} {ping}", embed=embed, view=CloseView())
        await interaction.response.send_message(f"Ticket created: {channel.mention}", ephemeral=True)


class CategorySelect(discord.ui.Select):
    def __init__(self):
        super().__init__(
            placeholder="Make a selection",
            options=[discord.SelectOption(label=c) for c in CATEGORIES],
        )

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.send_modal(TicketModal(self.values[0]))


class CategoryView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=120)
        self.add_item(CategorySelect())


class PanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Open a ticket", style=discord.ButtonStyle.blurple, custom_id="ticket:open")
    async def open_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message("What kind of ticket is this?", view=CategoryView(), ephemeral=True)


class CloseView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Close ticket", style=discord.ButtonStyle.red, custom_id="ticket:close")
    async def close(self, interaction: discord.Interaction, button: discord.ui.Button):
        topic = interaction.channel.topic or ""
        is_owner = topic.startswith(f"ticket:{interaction.user.id}")
        if not (is_owner or is_staff(interaction.user)):
            return await interaction.response.send_message("You can't close this ticket.", ephemeral=True)
        await interaction.response.send_message("Closing in 5 seconds...")
        await asyncio.sleep(5)
        await interaction.channel.delete()


class TicketBot(commands.Bot):
    def __init__(self):
        super().__init__(command_prefix="!", intents=discord.Intents.default())

    async def setup_hook(self):
        self.add_view(PanelView())
        self.add_view(CloseView())
        await self.tree.sync()

    async def on_ready(self):
        await self.change_presence(activity=discord.Streaming(name=STREAM_TEXT, url=STREAM_URL))
        print(f"Logged in as {self.user}")


bot = TicketBot()


@bot.tree.command(name="ticketpanel", description="Post the support ticket panel here")
@app_commands.default_permissions(administrator=True)
@app_commands.guild_only()
async def ticketpanel(interaction: discord.Interaction):
    embed = discord.Embed(
        title="Support",
        description="Press the button below to open a support ticket.",
        color=0x5865F2,
    )
    await interaction.channel.send(embed=embed, view=PanelView())
    await interaction.response.send_message("Panel posted.", ephemeral=True)


bot.run(TOKEN)
