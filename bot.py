import discord
from discord.ext import commands
from discord import app_commands
from discord.ui import View, Select, Button, Modal, TextInput
import asyncio
from datetime import datetime
import json
import os
import logging

# ===== CONFIGURATION =====
TOKEN = "MTUxNzUxMTUxNTA2MDY5OTIzNg.GDegdF.-Z8647AND_bMA04ohvGn_-Kz9KOnRj4Dg_GyqU"  # REPLACE THIS WITH YOUR BOT TOKEN!

TICKET_CATEGORIES = {
    "general_support": {
        "name": "🎮 General Support",
        "emoji": "🎮",
        "description": "Get help with general server issues, questions, or technical problems",
        "category_name": "🎫 General Support",
        "color": 0x3498db,
        "support_roles": ["Staff", "Support Team", "Moderator", "Admin"]
    },
    "claim_rewards": {
        "name": "🎁 Claim Rewards",
        "emoji": "🎁",
        "description": "Claim your in-game rewards, vote rewards, or event prizes",
        "category_name": "🎁 Rewards",
        "color": 0xf1c40f,
        "support_roles": ["Staff", "Rewards Team", "Admin"]
    },
    "billing_support": {
        "name": "💳 Billing Support",
        "emoji": "💳",
        "description": "Get help with payments, donations, ranks, and purchase issues",
        "category_name": "💳 Billing",
        "color": 0x2ecc71,
        "support_roles": ["Staff", "Admin", "Owner"]
    },
    "player_report": {
        "name": "🚨 Player Report",
        "emoji": "🚨",
        "description": "Report players for rule breaking, hacking, or inappropriate behavior",
        "category_name": "🚨 Reports",
        "color": 0xe74c3c,
        "support_roles": ["Staff", "Moderator", "Admin"]
    }
}

WELCOME_MESSAGES = {
    "general_support": "Please describe your issue in detail, including any error messages or screenshots if available.",
    "claim_rewards": "Please provide your Minecraft username and details about the reward you're claiming.",
    "billing_support": "Please provide your transaction ID, Minecraft username, and details about your purchase.",
    "player_report": "Please provide the player's username, what they did wrong, and any evidence (screenshots/videos)."
}

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class VoidMCTicketBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        intents.message_content = True
        intents.members = True
        intents.guilds = True
        super().__init__(command_prefix='!', intents=intents, help_command=None)
        self.ticket_data = {}
        self.load_ticket_data()
    
    def load_ticket_data(self):
        if os.path.exists('tickets.json'):
            try:
                with open('tickets.json', 'r') as f:
                    self.ticket_data = json.load(f)
                logger.info(f"Loaded {len(self.ticket_data)} tickets from database")
            except:
                self.ticket_data = {}
    
    def save_ticket_data(self):
        with open('tickets.json', 'w') as f:
            json.dump(self.ticket_data, f, indent=4)
    
    async def setup_hook(self):
        try:
            synced = await self.tree.sync()
            logger.info(f"Synced {len(synced)} command(s)")
            self.add_view(TicketPanelView())
            self.add_view(TicketControlView())
        except Exception as e:
            logger.error(f"Failed to sync commands: {e}")

bot = VoidMCTicketBot()

class TicketPanelView(View):
    def __init__(self):
        super().__init__(timeout=None)
    
    @discord.ui.select(
        placeholder="🎫 Select a ticket category...",
        options=[
            discord.SelectOption(label="General Support", description="Get help with server issues and questions", emoji="🎮", value="general_support"),
            discord.SelectOption(label="Claim Rewards", description="Claim your rewards and event prizes", emoji="🎁", value="claim_rewards"),
            discord.SelectOption(label="Billing Support", description="Get help with payments and purchases", emoji="💳", value="billing_support"),
            discord.SelectOption(label="Player Report", description="Report rule breakers and inappropriate behavior", emoji="🚨", value="player_report")
        ],
        custom_id="ticket_category_select"
    )
    async def select_category(self, interaction: discord.Interaction, select: discord.ui.Select):
        await interaction.response.defer(ephemeral=True)
        category_type = select.values[0]
        category_config = TICKET_CATEGORIES[category_type]
        guild = interaction.guild
        
        existing_tickets = [ch for ch in guild.channels if ch.name.startswith(f"ticket-{interaction.user.name.lower()}") and ch.category and ch.category.name == category_config["category_name"]]
        
        if existing_tickets:
            await interaction.followup.send(f"❌ You already have an open ticket in {category_config['name']}: {existing_tickets[0].mention}", ephemeral=True)
            return
        
        try:
            channel = await self.create_ticket_channel(guild, interaction.user, category_type, category_config)
            await interaction.followup.send(f"✅ Your ticket has been created: {channel.mention}", ephemeral=True)
        except Exception as e:
            logger.error(f"Error creating ticket: {e}")
            await interaction.followup.send("❌ An error occurred while creating your ticket. Please contact an administrator.", ephemeral=True)
    
    async def create_ticket_channel(self, guild, user, category_type, category_config):
        category = discord.utils.get(guild.categories, name=category_config["category_name"])
        if not category:
            category = await guild.create_category(category_config["category_name"])
        
        ticket_channels = [ch for ch in guild.channels if ch.name.startswith("ticket-") and ch.category == category]
        ticket_number = len(ticket_channels) + 1
        channel_name = f"ticket-{user.name.lower()}-{ticket_number:04d}"
        
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(read_messages=False),
            user: discord.PermissionOverwrite(read_messages=True, send_messages=True, attach_files=True, embed_links=True, read_message_history=True),
            guild.me: discord.PermissionOverwrite(read_messages=True, send_messages=True, manage_channels=True, manage_messages=True)
        }
        
        for role_name in category_config["support_roles"]:
            role = discord.utils.get(guild.roles, name=role_name)
            if role:
                overwrites[role] = discord.PermissionOverwrite(read_messages=True, send_messages=True, manage_messages=True, attach_files=True)
        
        channel = await guild.create_text_channel(channel_name, category=category, overwrites=overwrites, topic=f"Ticket by {user.name} | {category_config['name']} | ID: {ticket_number}")
        
        bot.ticket_data[str(channel.id)] = {"user_id": user.id, "user_name": user.name, "category": category_type, "ticket_number": ticket_number, "created_at": datetime.utcnow().isoformat(), "status": "open"}
        bot.save_ticket_data()
        
        await self.send_welcome_embed(channel, user, category_config, ticket_number, category_type)
        return channel
    
    async def send_welcome_embed(self, channel, user, category_config, ticket_number, category_type):
        welcome_msg = WELCOME_MESSAGES.get(category_type, "Please describe your issue in detail.")
        
        embed = discord.Embed(
            title=f"🎫 {category_config['name']} Ticket",
            description=f"# Welcome to VoidMC Support, {user.mention}!\n\n**🎯 Category:** {category_config['emoji']} {category_config['name']}\n**📋 Ticket ID:** #{ticket_number:04d}\n\n### 📝 {welcome_msg}\n\n**⏰ A staff member will assist you shortly.**\n**💡 Tips:**\n• Be patient and respectful\n• Provide as much detail as possible\n• Attach screenshots if relevant\n\n🔒 **Close Ticket:** Use the button below when your issue is resolved.",
            color=category_config['color'],
            timestamp=datetime.utcnow()
        )
        embed.set_footer(text="VoidMC Network • Premium Ticket System", icon_url=user.display_avatar.url)
        embed.add_field(name="🌐 **Server Information**", value="```\nServer IP: play.voidmc.net\nWebsite: www.voidmc.net\nStore: store.voidmc.net\n```", inline=False)
        embed.add_field(name="📊 **Ticket Details**", value=f"**Created by:** {user.mention}\n**Account Created:** <t:{int(user.created_at.timestamp())}:R>\n**Server Joined:** <t:{int(user.joined_at.timestamp())}:R>", inline=False)
        
        control_view = TicketControlView()
        welcome_message = await channel.send(content=f"{user.mention} Welcome! A staff member will be with you shortly.", embed=embed, view=control_view)
        try:
            await welcome_message.pin()
        except:
            pass

class TicketControlView(View):
    def __init__(self):
        super().__init__(timeout=None)
    
    @discord.ui.button(label="Close Ticket", style=discord.ButtonStyle.danger, emoji="🔒", custom_id="close_ticket_button")
    async def close_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        channel = interaction.channel
        if str(channel.id) not in bot.ticket_data:
            await interaction.response.send_message("❌ This is not a ticket channel!", ephemeral=True)
            return
        
        ticket_info = bot.ticket_data[str(channel.id)]
        has_permission = interaction.user.id == ticket_info["user_id"] or interaction.user.guild_permissions.manage_channels
        
        if not has_permission:
            await interaction.response.send_message("❌ You don't have permission to close this ticket!", ephemeral=True)
            return
        
        confirm_view = ConfirmCloseView(channel)
        await interaction.response.send_message("⚠️ Are you sure you want to close this ticket?", view=confirm_view, ephemeral=True)
    
    @discord.ui.button(label="Claim Ticket", style=discord.ButtonStyle.success, emoji="✅", custom_id="claim_ticket_button")
    async def claim_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.user.guild_permissions.manage_channels:
            await interaction.response.send_message("❌ Only staff members can claim tickets!", ephemeral=True)
            return
        
        channel = interaction.channel
        if str(channel.id) in bot.ticket_data:
            bot.ticket_data[str(channel.id)]["claimed_by"] = interaction.user.id
            bot.ticket_data[str(channel.id)]["claimed_at"] = datetime.utcnow().isoformat()
            bot.save_ticket_data()
            
            embed = discord.Embed(title="✅ Ticket Claimed", description=f"**Claimed by:** {interaction.user.mention}\n**Time:** <t:{int(datetime.utcnow().timestamp())}:R>", color=discord.Color.green(), timestamp=datetime.utcnow())
            await interaction.response.send_message(embed=embed)
    
    @discord.ui.button(label="Add User", style=discord.ButtonStyle.primary, emoji="➕", custom_id="add_user_button")
    async def add_user(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.user.guild_permissions.manage_channels:
            await interaction.response.send_message("❌ Only staff members can add users to tickets!", ephemeral=True)
            return
        
        modal = AddUserModal(interaction.channel)
        await interaction.response.send_modal(modal)

class ConfirmCloseView(View):
    def __init__(self, channel):
        super().__init__(timeout=30)
        self.channel = channel
    
    @discord.ui.button(label="Confirm Close", style=discord.ButtonStyle.danger, emoji="🔒")
    async def confirm(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer()
        if str(self.channel.id) in bot.ticket_data:
            del bot.ticket_data[str(self.channel.id)]
            bot.save_ticket_data()
            
            close_embed = discord.Embed(title="🔒 Ticket Closed", description=f"Ticket closed by {interaction.user.mention}", color=discord.Color.red())
            await self.channel.send(embed=close_embed)
            
            await asyncio.sleep(5)
            try:
                await self.channel.delete(reason=f"Ticket closed by {interaction.user.name}")
            except:
                pass
            self.stop()
    
    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.secondary, emoji="❌")
    async def cancel(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message("❌ Ticket close cancelled.", ephemeral=True)
        self.stop()

class AddUserModal(Modal, title="Add User to Ticket"):
    user_input = TextInput(label="User ID or Mention", placeholder="Enter the Discord user ID or @mention", required=True, min_length=2, max_length=100)
    
    def __init__(self, channel):
        super().__init__()
        self.channel = channel
    
    async def on_submit(self, interaction: discord.Interaction):
        try:
            user_input = self.user_input.value.strip()
            user_id = user_input.replace('<@', '').replace('>', '').replace('!', '')
            user = await interaction.guild.fetch_member(int(user_id))
            await self.channel.set_permissions(user, read_messages=True, send_messages=True)
            embed = discord.Embed(title="✅ User Added", description=f"**Added by:** {interaction.user.mention}\n**User:** {user.mention}", color=discord.Color.green(), timestamp=datetime.utcnow())
            await interaction.response.send_message(embed=embed)
        except ValueError:
            await interaction.response.send_message("❌ Invalid User ID or mention!", ephemeral=True)
        except discord.NotFound:
            await interaction.response.send_message("❌ User not found in this server!", ephemeral=True)
        except Exception as e:
            await interaction.response.send_message(f"❌ Error: {str(e)}", ephemeral=True)

@bot.tree.command(name="void-ticket", description="🎫 Send the VoidMC Ticket Panel (Admin only)")
@app_commands.default_permissions(administrator=True)
@app_commands.checks.has_permissions(administrator=True)
async def void_ticket(interaction: discord.Interaction):
    embed = discord.Embed(
        title="🎫 **VoidMC Ticket System**",
        description="## Welcome to VoidMC Support Center!\n\nNeed help? You're in the right place! Select a category below to create a ticket.\n\n```ansi\n▰▰▰▰▰▰▰▰▰▰▰▰▰▰▰▰▰▰▰▰▰▰▰▰▰▰▰▰▰▰▰▰\n    VOIDMC PREMIUM SUPPORT SYSTEM\n▰▰▰▰▰▰▰▰▰▰▰▰▰▰▰▰▰▰▰▰▰▰▰▰▰▰▰▰▰▰▰▰\n```",
        color=0x9b59b6,
        timestamp=datetime.utcnow()
    )
    embed.add_field(name="🎮 **General Support**", value="```diff\n+ Server Issues\n+ Technical Problems\n+ General Questions```", inline=True)
    embed.add_field(name="🎁 **Claim Rewards**", value="```diff\n+ Vote Rewards\n+ Event Prizes\n+ Giveaway Claims```", inline=True)
    embed.add_field(name="\u200b", value="\u200b", inline=False)
    embed.add_field(name="💳 **Billing Support**", value="```diff\n+ Payment Issues\n+ Rank Purchases\n+ Store Problems```", inline=True)
    embed.add_field(name="🚨 **Player Report**", value="```diff\n+ Rule Breakers\n+ Hackers/Cheaters\n+ Inappropriate Behavior```", inline=True)
    embed.add_field(name="📋 **Ticket Information**", value="```yaml\nResponse Time: < 24 hours\nTicket Limit: 1 per category\nRequired Info: Username + Details\n```", inline=False)
    embed.add_field(name="🌐 **Server Links**", value="[Website](https://voidmc.net) • [Store](https://store.voidmc.net) • [Discord](https://discord.gg/voidmc)\n**IP:** `play.voidmc.net`", inline=False)
    embed.set_footer(text="VoidMC Network • 24/7 Support • Premium Experience")
    
    view = TicketPanelView()
    await interaction.channel.send(embed=embed, view=view)
    await interaction.response.send_message("✅ Ticket panel has been created!", ephemeral=True)

@bot.event
async def on_ready():
    logger.info(f'✅ Logged in as {bot.user.name}')
    await bot.change_presence(activity=discord.Activity(type=discord.ActivityType.watching, name="VoidMC Tickets | /void-ticket"), status=discord.Status.online)

@bot.event
async def on_guild_channel_delete(channel):
    if str(channel.id) in bot.ticket_data:
        del bot.ticket_data[str(channel.id)]
        bot.save_ticket_data()

if __name__ == "__main__":
    if TOKEN == "YOUR_BOT_TOKEN_HERE":
        logger.error("❌ Please replace YOUR_BOT_TOKEN_HERE with your actual bot token!")
        exit(1)
    
    logger.info("🚀 Starting VoidMC Ticket Bot...")
    bot.run(TOKEN)
