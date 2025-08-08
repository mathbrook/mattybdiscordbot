import discord
from discord.ext import tasks, commands
import requests
import os
import logging
import random
import asyncio
import colorlog
from mattybdiscordbot import config
from mattybdiscordbot.ollama_client import ollama_client
from mattybdiscordbot.lastfm_handler import lastfm_handler
from mattybdiscordbot.live_log_buffer import live_log_buffer
from mattybdiscordbot.memory import memory_manager

# Configure colored logging
color_formatter = colorlog.ColoredFormatter(
    "🤖 %(log_color)s%(asctime)s [%(levelname)s] %(filename)s:%(lineno)d: %(message)s",
    log_colors={
        "DEBUG": "cyan",
        "INFO": "green",
        "WARNING": "yellow",
        "ERROR": "red",
        "CRITICAL": "bold_red",
    },
)

# Set up console handler with color formatter
console_handler = logging.StreamHandler()
console_handler.setFormatter(color_formatter)

# Configure root logging with both console and buffer handlers
logging.basicConfig(
    level=logging.DEBUG,
    handlers=[console_handler, live_log_buffer]
)

# Set the same formatter for the live log buffer
live_log_buffer.setFormatter(color_formatter)

# Create logger for this bot
logger = logging.getLogger("mattybdiscordbot")

# Reduce discord.py logging verbosity
discord_logger = logging.getLogger("discord")
discord_logger.setLevel(logging.WARNING)

# Reduce gateway spam
gateway_logger = logging.getLogger("discord.gateway")
gateway_logger.setLevel(logging.WARNING)

# Reduce client logging
client_logger = logging.getLogger("discord.client")
client_logger.setLevel(logging.WARNING)

# Reduce HTTP logging from various libraries
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
logging.getLogger("urllib3").setLevel(logging.WARNING)
logging.getLogger("requests").setLevel(logging.WARNING)

# Reduce Last.fm library logging
logging.getLogger("pylast").setLevel(logging.WARNING)

logger.info("Bot is starting up...")

# Validate configuration on startup
config.validate_config()

# Check that avatar directory exists
avatar_dir = config.get_avatar_directory()
if not os.path.exists(avatar_dir):
    logger.error(f"Avatar directory does not exist: {avatar_dir}")
    logger.error("Please create the avatar directory before starting the bot")
    exit(1)
else:
    logger.info(f"Avatar directory found: {avatar_dir}")
    # Check if directory has any image files
    image_files = [f for f in os.listdir(avatar_dir) if f.lower().endswith(('.png', '.jpg', '.jpeg', '.gif'))]
    logger.info(f"Found {len(image_files)} image files in avatar directory")

def get_channel_by_criteria(guild):
    # Get a list of all text channels
    text_channels = [
        channel
        for channel in guild.channels
        if isinstance(channel, discord.TextChannel)
    ]

    # Sort by alphabetical order (or numerical order if using channel IDs)
    sorted_channels = sorted(
        text_channels, key=lambda ch: ch.name
    )  # By name (alphabetical)
    # sorted_channels = sorted(text_channels, key=lambda ch: ch.id)  # By ID (numerical)

    return sorted_channels[0] if sorted_channels else None

marriages = {}

description = """An example bot to showcase the discord.ext.commands extension
module.

There are a number of utility commands being showcased here."""

intents = discord.Intents.default()
intents.members = True
intents.message_content = True
logger.debug("Bot intents configured")

class MathbrookBot(commands.Bot):
    def __init__(self):
        super().__init__(command_prefix="?", description=description, intents=intents)
        self.last_listened = ""
        self.pfp_filename = ""
        self.keywords = config.DISCORD_KEYWORDS
        self.ollama_ready = False
        self.broadcasting_enabled = config.LASTFM_BROADCASTING_DEFAULT
        logger.info(f"Last.fm broadcasting initialized: {'enabled' if self.broadcasting_enabled else 'disabled'}")

    async def setup_hook(self):
        """Called when the bot is starting up."""
        logger.info("Setting up bot...")
        
        # Check Ollama connection
        if config.OLLAMA_ENABLED:
            logger.info("Checking Ollama connection...")
            if await ollama_client.check_connection():
                if await ollama_client.check_model():
                    self.ollama_ready = True
                    logger.info("Ollama is ready for AI responses")
                else:
                    logger.warning("Ollama model not available, AI responses disabled")
            else:
                logger.warning("Ollama connection failed, AI responses disabled")
        
        # Start memory digest loop if enabled
        if config.MEMORY_ENABLED and not self.memory_digest_loop.is_running():
            self.memory_digest_loop.start()

    @tasks.loop(seconds=config.MEMORY_DIGEST_INTERVAL)
    async def memory_digest_loop(self):
        """Smart digest loop that only processes active channels with rate limiting."""
        if not config.MEMORY_ENABLED or not config.MEMORY_FACTS_ENABLED:
            return
        
        try:
            # Get recently active channels instead of processing ALL channels
            active_channels = memory_manager.get_recently_active_channels(hours=1)
            
            if not active_channels:
                logger.debug("🧠 [DIGEST] No active channels to process")
                return
            
            # Limit to 3 channels per digest cycle to avoid overwhelming the LLM
            channels_to_process = active_channels[:3]
            logger.info(f"🧠 [DIGEST] Processing {len(channels_to_process)} active channels")
            
            for channel_id in channels_to_process:
                try:
                    # Get the channel object
                    channel = None
                    for guild in self.guilds:
                        channel = guild.get_channel(int(channel_id))
                        if channel:
                            break
                    
                    if not channel:
                        logger.debug(f"🧠 [DIGEST] Could not find channel {channel_id}")
                        continue
                    
                    # Get recent unique users from this channel
                    recent_messages = memory_manager.get_recent_messages(channel_id, config.MEMORY_SHORT_WINDOW * 2)
                    unique_users = list(set(uid for uid, _ in recent_messages))
                    
                    # Limit to 2 users per channel to avoid rate limits
                    users_to_process = unique_users[:2]
                    
                    logger.info(f"🧠 [DIGEST] Processing {len(users_to_process)} users from channel {channel.name}")
                    
                    for user_id in users_to_process:
                        try:
                            await memory_manager.digest_user_from_messages(
                                user_id=user_id,
                                channel_id=channel_id,
                            )
                            # Small delay between users to be nice to the LLM
                            await asyncio.sleep(2)
                        except Exception as e:
                            logger.debug(f"🧠 [DIGEST] Skip user {user_id} in channel {channel_id}: {e}")
                    
                    # Delay between channels
                    await asyncio.sleep(5)
                    
                except Exception as e:
                    logger.debug(f"🧠 [DIGEST] Skip channel {channel_id}: {e}")
        
        except Exception as e:
            logger.error(f"🧠 [DIGEST] Memory digest loop failed: {e}")

bot = MathbrookBot()

@bot.event
async def on_ready():
    logger.info(f"Logged in as {bot.user} (ID: {bot.user.id})")
    
    listening_announcement.start()
    change_profile_picture.start()

@bot.command()
async def add(ctx, left: int, right: int):
    """Adds two numbers together."""
    embed = discord.Embed(
        title="Addition", description="added two numbers!", color=0xFFFFFF
    )
    embed.add_field(name="result", value=(left + right))
    await ctx.send(embed=embed)


@bot.command()
async def joined(ctx, member: discord.Member):
    """Says when a member joined."""
    await ctx.send(f"{member.name} joined {discord.utils.format_dt(member.joined_at)}")


@bot.command()
async def np(ctx: discord.TextChannel):
    """Returns what mathbrook is currently listening to on lastfm"""
    msg, embed = lastfm_handler.create_listening_embed()
    await ctx.send(content=msg, embed=embed)


@bot.command()
async def broadcast(ctx, action: str = "status"):
    """Control Last.fm music broadcasting. Usage: ?broadcast [on/off/status]"""
    if not config.LASTFM_ENABLED:
        await ctx.reply("Last.fm integration is disabled.")
        return
    
    if action == "status":
        status = "enabled" if bot.broadcasting_enabled else "disabled"
        embed = discord.Embed(
            title="🎵 Last.fm Broadcasting Status",
            description=f"Broadcasting is currently **{status}**",
            color=0x00FF00 if bot.broadcasting_enabled else 0xFF0000
        )
        embed.add_field(
            name="Interval", 
            value=f"{config.LASTFM_ANNOUNCEMENT_INTERVAL} seconds",
            inline=True
        )
        embed.add_field(
            name="User", 
            value=config.LASTFM_USERNAME,
            inline=True
        )
        await ctx.send(embed=embed)
        return
    
    if action.lower() in ["on", "enable", "start"]:
        if bot.broadcasting_enabled:
            await ctx.reply("🎵 Broadcasting is already enabled!")
        else:
            bot.broadcasting_enabled = True
            logger.info(f"Last.fm broadcasting enabled by {ctx.author}")
            embed = discord.Embed(
                title="🎵 Broadcasting Enabled",
                description="Last.fm music announcements are now enabled!",
                color=0x00FF00
            )
            await ctx.send(embed=embed)
    
    elif action.lower() in ["off", "disable", "stop"]:
        if not bot.broadcasting_enabled:
            await ctx.reply("🎵 Broadcasting is already disabled!")
        else:
            bot.broadcasting_enabled = False
            logger.info(f"Last.fm broadcasting disabled by {ctx.author}")
            embed = discord.Embed(
                title="🔇 Broadcasting Disabled",
                description="Last.fm music announcements are now disabled.",
                color=0xFF0000
            )
            await ctx.send(embed=embed)
    
    else:
        embed = discord.Embed(
            title="❓ Invalid Option",
            description="Usage: `?broadcast [on/off/status]`\n\n"
                       "• `?broadcast on` - Enable broadcasting\n"
                       "• `?broadcast off` - Disable broadcasting\n"
                       "• `?broadcast status` - Show current status",
            color=0xFFFF00
        )
        await ctx.send(embed=embed)


@tasks.loop(seconds=config.LASTFM_ANNOUNCEMENT_INTERVAL)
async def listening_announcement():
    """Automatically announce new songs being played."""
    if not config.LASTFM_ENABLED or not bot.broadcasting_enabled:
        return
        
    channel = bot.get_channel(int(config.DISCORD_TEST_CHANNEL_ID))
    if channel is None:
        logger.warning("Could not find test channel for music announcements")
        return
        
    msg, embed = lastfm_handler.create_listening_embed()
    logger.debug(f"Auto song check: {msg}")
    logger.debug(f"Bot last listened: {bot.last_listened}")
    
    if lastfm_handler.should_announce(bot.last_listened, msg):
        logger.info(f"New song detected, announcing: {msg}")
        bot.last_listened = msg
        await channel.send(content=msg, embed=embed)
    else:
        logger.debug("Same song still playing, not announcing")

def embed_avatar(ctx: discord.TextChannel, member: discord.Member = None):
    member = member or ctx.author  # Default to the command invoker if no member is mentioned

    # Create an embed
    embed = discord.Embed(
        title=f"{member.display_name}'s Avatar",
        color=discord.Color.blue()
    )
    embed.set_image(url=member.avatar.url)
    embed.set_footer(text=f"Requested by {ctx.author.display_name}", icon_url=ctx.author.avatar.url)
    return embed

@bot.command()
async def pretty(ctx):
    """Says who the prettiest user in the discord server is."""
    if ctx.author.id == int(config.DISCORD_PRETTIEST_USER_ID):
        await ctx.send("you are the prettiest user in the discord server :3")
    else:
        await ctx.send("stinkypascal is the prettiest user in the discord server :3")

@bot.command()
async def user_avatar(ctx, member: discord.Member = None):
    """Sends an embed with a user's avatar."""
    embed = embed_avatar(ctx=ctx, member=member)
    # Send the embed
    await ctx.send(embed=embed)

@bot.command()
async def bot_avatar(ctx):
    embed = embed_avatar(ctx=ctx, member=bot.user)
    embed.set_footer(text=f"{embed.footer.text}, filename: {bot.pfp_filename[:10]}...", icon_url=embed.footer.icon_url)
    await ctx.send(embed=embed)

@bot.command()
async def changeavatar(ctx, url=None):
    """Make the bot change its avatar, optionally using a URL."""
    image = await changepfp(url)
    await ctx.send(content="Changed pfp!")

async def changepfp(url=None):
    """Change the bot's profile picture to a random image or from a URL."""
    if url:
        # Handle the URL case
        try:
            response = requests.get(url)
            response.raise_for_status()  # Raise an error for HTTP issues

            image_data = response.content

            # Try updating the bot's profile picture
            await bot.user.edit(avatar=image_data)
            logger.info("Profile picture updated successfully from URL")
        except requests.exceptions.RequestException as e:
            logger.error(f"Failed to fetch image from URL: {e}")
        except discord.HTTPException as e:
            logger.error(f"Failed to update profile picture: {e}")
    else:
        # Handle the random selection from directory case
        image_directory = config.get_avatar_directory()

        # List all files in the directory
        image_files = [f for f in os.listdir(image_directory) if f.lower().endswith(('.png', '.jpg', '.jpeg', '.gif'))]

        if not image_files:
            logger.warning("No valid image files found in the specified directory")
            return

        # Choose a random image file
        random_image = random.choice(image_files)
        image_path = os.path.join(image_directory, random_image)

        # Read the selected image file
        with open(image_path, "rb") as image_file:
            image_data = image_file.read()

        # Try updating the bot's profile picture
        try:
            await bot.user.edit(avatar=image_data)
            logger.info(f"Profile picture updated to {random_image}")
            bot.pfp_filename = random_image 
        except discord.HTTPException as e:
            logger.error(f"Failed to update profile picture: {e}")

@tasks.loop(minutes=60)
async def change_profile_picture():
    await changepfp()

@bot.event
async def on_command_error(ctx, error):
    if isinstance(error, commands.CommandNotFound):
        await ctx.send(f"Oops! The command `{ctx.invoked_with}` doesn't exist. Type `{bot.command_prefix}help` to see available commands.")
    else:
        # Handle other errors (optional)
        logger.error(f"Command error: {error}")

@bot.event
async def on_message(message):
    # Ignore messages sent by the bot itself
    if message.author == bot.user:
        return

    # Record message for memory
    try:
        memory_manager.record_message(
            channel_id=str(message.channel.id),
            user_id=str(message.author.id),
            content=message.content or "",
        )
    except Exception as e:
        logger.debug(f"Memory record failed: {e}")

    # Process commands first
    await bot.process_commands(message)

    # AI response logic
    if bot.ollama_ready and not message.content.startswith('?'):
        should_respond = False
        use_case = "chat"
        
        # Check if bot is mentioned
        if bot.user in message.mentions:
            should_respond = True
            use_case = "mention"
            logger.debug(f"Bot mentioned by {message.author}")
        # Random chance to respond to any message
        elif random.random() < config.OLLAMA_TRIGGER_CHANCE:
            should_respond = True
            use_case = "chat"
            logger.debug(f"Random AI trigger for {message.author}")
        # Check for keywords
        elif any(keyword.lower() in message.content.lower() for keyword in bot.keywords):
            should_respond = True
            use_case = "chat"
            logger.debug(f"Keyword detected in message from {message.author}")
        
        if should_respond:
            async with message.channel.typing():
                response = None
                if use_case == "mention":
                    # Use the same memory-based approach as ?chat for consistent personality
                    session_id = f"discord_{message.channel.id}"
                    response = await ollama_client.ask_with_memory(
                        prompt=message.content,
                        session_id=session_id,
                        use_case="mention"
                    )
                else:
                    response = await ollama_client.ask(
                        prompt=message.content,
                        use_case="chat"
                    )

                if response:
                    # Split long responses if needed (Discord limit is 2000 characters)
                    if len(response) > 2000:
                        chunks = [response[i:i+1900] for i in range(0, len(response), 1900)]
                        for chunk in chunks:
                            await message.reply(chunk)
                    else:
                        await message.reply(response)
                    
                    logger.info(f"AI response sent to {message.author}: {response[:50]}{'...' if len(response) > 50 else ''}")
                else:
                    logger.warning("Failed to generate AI response")

    # Original keyword response logic (keep existing behavior)
    for keyword in bot.keywords:
        if keyword in message.content.lower():
            # Send a response mentioning the keyword
            await message.channel.send(f"Hey {message.author.mention}, I see you mentioned '{keyword}'!")
            break  # Stop after the first matching keyword

@bot.command()
async def marry(ctx, user: discord.Member):
    """Command to marry another user."""
    author = ctx.author

    # Check if the author is already married
    if author.id in marriages:
        await ctx.send(f"Sorry, {author.mention}, you're already married to {marriages[author.id].mention}!")
        return

    # Check if the user is already married
    if user.id in marriages:
        await ctx.send(f"Sorry, {user.mention} is already married to {marriages[user.id].mention}!")
        return

    # Marry the users
    marriages[author.id] = user
    marriages[user.id] = author

    await ctx.send(f"🎉 {author.mention} and {user.mention} are now married! Congratulations! 💍")

@bot.command()
async def divorce(ctx):
    """Command to divorce your current partner."""
    author = ctx.author

    # Check if the author is married
    if author.id not in marriages:
        await ctx.send(f"Sorry, {author.mention}, you're not married!")
        return

    # Perform the divorce
    partner = marriages[author.id]
    del marriages[author.id]
    del marriages[partner.id]

    await ctx.send(f"💔 {author.mention} and {partner.mention} are now divorced.")

@bot.command()
async def married(ctx):
    """Command to check who you're married to."""
    author = ctx.author

    # Check if the author is married
    if author.id in marriages:
        partner = marriages[author.id]
        await ctx.send(f"{author.mention}, you're married to {partner.mention}! 💖")
    else:
        await ctx.send(f"{author.mention}, you're not married yet!")

@bot.command()
async def ask(ctx, *, question):
    """Ask the AI a direct question."""
    if not bot.ollama_ready:
        await ctx.reply("AI responses are currently unavailable.")
        return
    
    async with ctx.typing():
        response = await ollama_client.ask_with_appendix(
            prompt=question,
            appendix="You are being asked a direct question in Discord. Be helpful but maintain your chaotic personality. Keep responses under 400 words.",
            use_case="ask"
        )
        
        if response:
            if len(response) > 2000:
                chunks = [response[i:i+1900] for i in range(0, len(response), 1900)]
                for chunk in chunks:
                    await ctx.reply(chunk)
            else:
                await ctx.reply(response)
        else:
            await ctx.reply("Sorry, I couldn't generate a response right now.")

@bot.command()
async def model(ctx):
    """Show current AI model information."""
    if bot.ollama_ready:
        await ctx.reply(f"AI is enabled using model: `{config.OLLAMA_MODEL}`\nTrigger chance: {config.OLLAMA_TRIGGER_CHANCE:.1%}")
    else:
        await ctx.reply("AI responses are currently disabled.")

@bot.command()
async def logs(ctx, minutes: int = 10):
    """Show recent log activity summary."""
    summary = live_log_buffer.get_log_summary(minutes=minutes)
    
    embed = discord.Embed(
        title=f"📋 Bot Log Summary ({minutes} minutes)",
        color=0x00FF00 if summary['levels'].get('ERROR', 0) == 0 else 0xFF0000
    )
    
    # Add level counts
    levels_text = "\n".join([f"{level}: {count}" for level, count in summary['levels'].items()])
    if levels_text:
        embed.add_field(name="📊 Log Levels", value=f"```{levels_text}```", inline=True)
    
    # Add recent errors
    if summary['recent_errors']:
        errors_text = "\n".join([f"{err['time']}: {err['message']}" for err in summary['recent_errors']])
        embed.add_field(name="❌ Recent Errors", value=f"```{errors_text[:1000]}```", inline=False)
    
    # Add recent warnings  
    if summary['recent_warnings']:
        warnings_text = "\n".join([f"{warn['time']}: {warn['message']}" for warn in summary['recent_warnings']])
        embed.add_field(name="⚠️ Recent Warnings", value=f"```{warnings_text[:1000]}```", inline=False)
    
    embed.add_field(name="📈 Total Entries", value=str(summary['total_entries']), inline=True)
    
    await ctx.send(embed=embed)

@bot.command() 
async def debug(ctx, *, query):
    """Ask AI to analyze recent logs and debug issues."""
    if not bot.ollama_ready:
        await ctx.reply("AI responses are currently unavailable.")
        return
    
    # Get recent logs (last 15 minutes, more comprehensive for debugging)
    logs = live_log_buffer.get_recent_logs(minutes=15, limit=50)
    
    # Format logs for AI analysis
    log_text = "\n".join([
        f"[{log['timestamp'].strftime('%H:%M:%S')}] {log['level']} - {log['logger']}: {log['message']}"
        for log in logs[-30:]  # Last 30 entries
    ])
    
    # Create debugging appendix
    debug_appendix = f"""You are now operating in DEBUG MODE. You have access to recent Discord bot logs.

RECENT LOGS:
```
{log_text}
```

Instructions for debug mode:
- Analyze the logs for errors, patterns, and issues
- Provide technical insights and solutions
- Be more analytical and less chaotic than usual
- Focus on helping solve the user's specific query
- Suggest concrete fixes or explanations"""

    async with ctx.typing():
        response = await ollama_client.ask_with_appendix(
            prompt=f"User query about logs: {query}",
            appendix=debug_appendix,
            use_case="debug"
        )
        
        if response:
            if len(response) > 2000:
                chunks = [response[i:i+1900] for i in range(0, len(response), 1900)]
                for chunk in chunks:
                    await ctx.reply(chunk)
            else:
                await ctx.reply(response)
        else:
            await ctx.reply("Sorry, I couldn't analyze the logs right now.")

@bot.command()
async def introspect(ctx):
    """Ask AI to provide self-analysis based on recent activity."""
    if not bot.ollama_ready:
        await ctx.reply("AI responses are currently unavailable.")
        return
    
    # Get comprehensive log summary
    summary = live_log_buffer.get_log_summary(minutes=30)
    recent_logs = live_log_buffer.get_recent_logs(minutes=30, limit=20)
    
    # Format data for introspection
    bot_status = f"""
SELF-ANALYSIS DATA (Last 30 minutes):
- Total log entries: {summary['total_entries']}
- Errors: {summary['levels'].get('ERROR', 0)}
- Warnings: {summary['levels'].get('WARNING', 0)}  
- Info messages: {summary['levels'].get('INFO', 0)}

Recent Activity:
{chr(10).join([f"[{log['timestamp'].strftime('%H:%M:%S')}] {log['message']}" for log in recent_logs[-10:]])}

Current Bot State:
- Ollama AI: {'Ready' if bot.ollama_ready else 'Disabled'}
- Last.fm Broadcasting: {'Enabled' if bot.broadcasting_enabled else 'Disabled'}
- Last Listened: {bot.last_listened[:100] if bot.last_listened else 'None'}
"""
    
    introspection_appendix = f"""You are now in INTROSPECTION MODE. You have access to data about your own recent activity and behavior.

{bot_status}

Instructions for introspection mode:
- Provide self-analysis of your recent behavior and performance
- Be self-aware but maintain some personality
- Identify any issues or patterns in your activity
- Suggest improvements or optimizations
- Balance analytical thinking with your chaotic nature
- Be honest about your current state"""

    async with ctx.typing():
        response = await ollama_client.ask_with_appendix(
            prompt="Analyze yourself and provide a self-assessment of your recent activity, performance, and current state.",
            appendix=introspection_appendix,
            use_case="introspect"
        )
        
        if response:
            if len(response) > 2000:
                chunks = [response[i:i+1900] for i in range(0, len(response), 1900)]
                for chunk in chunks:
                    await ctx.reply(chunk)
            else:
                await ctx.reply(response)
        else:
            await ctx.reply("I'm having trouble introspecting right now.")

@bot.command()
async def inspect_emoji(ctx, emoji: discord.Emoji):
    """Command to post an expanded image of a given server emoji."""
    # Extract the emoji URL
    emoji_url = emoji.url

    # Create an embed to display the emoji
    embed = discord.Embed(
        title=f"Emoji: {emoji.name}",
        description=f"ID: `{emoji.id}`\nAnimated: {'Yes' if emoji.animated else 'No'}",
        color=discord.Color.blue()
    )
    embed.set_image(url=emoji_url)
    embed.set_footer(text="Here is the expanded version of the emoji!")

    # Send the embed to the channel
    await ctx.send(embed=embed)

@bot.command()
async def memory(ctx, action: str = "status", target_user: discord.Member = None):
    """Memory management commands. Usage: ?memory [status/facts/cleanup/digest] [@user]"""
    if not config.MEMORY_ENABLED:
        await ctx.reply("Memory system is disabled.")
        return
    
    if action == "status":
        # Show memory system status
        try:
            total_messages = memory_manager.conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
            total_facts = memory_manager.conn.execute("SELECT COUNT(*) FROM user_facts").fetchone()[0]
            active_channels = len(memory_manager.get_recently_active_channels(hours=24))
            
            embed = discord.Embed(
                title="🧠 Memory System Status",
                color=0x00FF00,
                description="Current memory system statistics"
            )
            embed.add_field(name="📝 Total Messages", value=str(total_messages), inline=True)
            embed.add_field(name="🎯 User Facts", value=str(total_facts), inline=True)
            embed.add_field(name="📊 Active Channels (24h)", value=str(active_channels), inline=True)
            embed.add_field(name="⚙️ Settings", 
                          value=f"Window: {config.MEMORY_SHORT_WINDOW}\nTop facts: {config.MEMORY_USER_TOP_K}\nDigest interval: {config.MEMORY_DIGEST_INTERVAL}s", 
                          inline=False)
            
            await ctx.send(embed=embed)
        except Exception as e:
            await ctx.reply(f"Error getting memory status: {e}")
    
    elif action == "facts":
        # Show facts about a user
        user = target_user or ctx.author
        facts = memory_manager.get_user_facts(str(user.id), 10)
        
        if not facts:
            await ctx.reply(f"No stored facts about {user.display_name}")
            return
        
        embed = discord.Embed(
            title=f"🧠 Known Facts: {user.display_name}",
            description="\n".join([f"• {fact}" for fact in facts]),
            color=0x0099FF
        )
        embed.set_thumbnail(url=user.display_avatar.url)
        await ctx.send(embed=embed)
    
    elif action == "cleanup":
        # Clean up old messages
        count = await memory_manager.cleanup_old_messages(days_to_keep=30)
        await ctx.reply(f"🧹 Cleaned up {count} old messages")
    
    elif action == "digest":
        # Manually trigger digest for current channel
        if not target_user:
            await ctx.reply("Please specify a user to digest: `?memory digest @user`")
            return
        
        await ctx.reply(f"🧠 Analyzing messages from {target_user.display_name}...")
        
        try:
            await memory_manager.digest_user_from_messages(
                user_id=str(target_user.id),
                channel_id=str(ctx.channel.id)
            )
            await ctx.reply(f"✅ Digest completed for {target_user.display_name}")
        except Exception as e:
            await ctx.reply(f"❌ Digest failed: {e}")
    
    else:
        embed = discord.Embed(
            title="❓ Memory Commands",
            description="Available memory management commands:",
            color=0xFFFF00
        )
        embed.add_field(name="?memory status", value="Show system statistics", inline=False)
        embed.add_field(name="?memory facts [@user]", value="Show facts about a user", inline=False)
        embed.add_field(name="?memory cleanup", value="Clean old messages", inline=False)
        embed.add_field(name="?memory digest @user", value="Manually analyze user", inline=False)
        await ctx.send(embed=embed)

@bot.command()
async def chat(ctx, *, message):
    """Start a conversation with persistent memory using LangChain."""
    if not bot.ollama_ready:
        await ctx.reply("AI responses are currently unavailable.")
        return
    
    async with ctx.typing():
        # Use channel ID as session for persistent conversation
        session_id = f"discord_{ctx.channel.id}"
        
        response = await ollama_client.ask_with_memory(
            prompt=message,
            session_id=session_id,
            use_case="chat"
        )
        
        if response:
            if len(response) > 2000:
                chunks = [response[i:i+1900] for i in range(0, len(response), 1900)]
                for chunk in chunks:
                    await ctx.reply(chunk)
            else:
                await ctx.reply(response)
        else:
            await ctx.reply("Sorry, I couldn't generate a response right now.")

@bot.command()
async def forget(ctx):
    """Clear the bot's conversation memory for this channel."""
    if not bot.ollama_ready:
        await ctx.reply("AI responses are currently unavailable.")
        return
    
    session_id = f"discord_{ctx.channel.id}"
    ollama_client.clear_memory(session_id)
    
    embed = discord.Embed(
        title="🧠 Memory Cleared",
        description=f"I've forgotten our conversation history in {ctx.channel.mention}",
        color=0x00FF00
    )
    await ctx.send(embed=embed)

@bot.command()
async def memory_stats(ctx):
    """Show LangChain conversation memory statistics for this channel."""
    if not bot.ollama_ready:
        await ctx.reply("AI responses are currently unavailable.")
        return
    
    session_id = f"discord_{ctx.channel.id}"
    stats = ollama_client.get_memory_summary(session_id)
    
    embed = discord.Embed(
        title="🧠 LangChain Memory Statistics",
        description=f"Conversation memory for {ctx.channel.mention}",
        color=0x0099FF
    )
    embed.add_field(name="📝 Messages", value=str(stats["messages"]), inline=True)
    embed.add_field(name="🔢 Est. Tokens", value=str(stats["tokens_estimate"]), inline=True)
    embed.add_field(name="💾 Session ID", value=f"`{session_id}`", inline=False)
    
    if stats["last_message"]:
        embed.add_field(name="💬 Last Message", value=f"```{stats['last_message']}```", inline=False)
    
    await ctx.send(embed=embed)

@bot.command()
async def langchain_info(ctx):
    """Show information about the LangChain integration."""
    embed = discord.Embed(
        title="🦜⛓️ LangChain Integration",
        description="Advanced AI capabilities powered by LangChain",
        color=0x00FF00
    )
    
    embed.add_field(
        name="🤖 Chat Model", 
        value=f"`{config.OLLAMA_MODEL}`\nHost: `{config.OLLAMA_HOST}`", 
        inline=True
    )
    embed.add_field(
        name="📊 Embeddings Model", 
        value=f"`{config.MEMORY_EMBEDDING_MODEL}`", 
        inline=True
    )
    embed.add_field(
        name="🧠 Memory Features",
        value="• Persistent conversation memory\n• Semantic fact deduplication\n• Advanced prompt templates\n• Session management",
        inline=False
    )
    embed.add_field(
        name="🆕 New Commands",
        value="`?chat <message>` - Chat with memory\n`?forget` - Clear channel memory\n`?memory_stats` - View memory stats",
        inline=False
    )
    
    embed.set_footer(text="Powered by LangChain + Ollama")
    await ctx.send(embed=embed)

def main():
    """Main entry point for the bot."""
    logger.info("Starting the Discord bot...")
    bot.run(config.DISCORD_BOT_TOKEN)

if __name__ == "__main__":
    main()
