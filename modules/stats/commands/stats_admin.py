import discord, json, asyncio
import variables
import utils
import utils.log as Log
from modules.stats.components.views import GetRecapView, RecapView
from modules.stats.recap_helpers import RECAP_HELPERS

def format_duration_between(date_time_start, date_time_end):
    time_difference = date_time_end - date_time_start

    # Calculate days, hours, and minutes
    days = time_difference.days
    hours, remainder = divmod(time_difference.seconds, 3600)
    minutes, _ = divmod(remainder, 60)

    # Build the human-readable string
    formatted_duration = ""
    if days > 0:
        formatted_duration += f"{days}d"
    if hours > 0:
        formatted_duration += f"{hours}h"
    if minutes > 0:
        formatted_duration += f"{minutes}m"

    return formatted_duration if formatted_duration else "0m"

class StatsAdminCommand(discord.Cog):
    def __init__(self, bot):
        self.bot = bot
        
    stad = discord.SlashCommandGroup(name="stats-admin")

    @stad.command(name="send-recap", description="Send the message with the button to generate 2026 Helper Recap page.")
    async def send_recap(self, inter: discord.ApplicationContext):
        await inter.channel.send(
            view=GetRecapView()
        )
        await inter.response.send_message("done!",ephemeral=True)

    @stad.command(name="apply-recap-role", description="Apply the Helper 2026 role to anyone who helped in 2026")
    async def recap_role(self, inter: discord.ApplicationContext, role: discord.Role):
        await inter.response.defer()
        successes = 0
        for h in RECAP_HELPERS:
            user = inter.guild.get_member(h["id"])
            if user:
                if not role in user.roles:
                    await user.add_roles(role)
                    successes += 1
        await inter.followup.send(content=f"Added role to {successes} people (out of {len(RECAP_HELPERS)})")

    @stad.command(name="get-recap", description="Get the recap link for any user")
    async def recap_role(self, inter: discord.ApplicationContext, member: discord.Member):
        if member.id in [r["id"] for r in RECAP_HELPERS]:
            token = utils.encrypt_user_id(member.id)
            url = f"https://datapackhub.net/recap/{token}"
            from modules.stats.components.views import RecapView
            
            await inter.response.send_message(
                view=RecapView(url),
                ephemeral=True
            )
        else:
            await inter.response.send_message(
                content="Sorry, we haven't got any data on this user helping other people this year.",
                ephemeral=True
            )
    
    @stad.command(description="Refreshes all stats. Only run this if you know what you're doing!")
    async def stats(inter: discord.ApplicationContext, channel: discord.ForumChannel):
        await inter.defer()
        data = []
        if channel.type.value == 15:
            i = 0
            threads = [thread async for thread in channel.archived_threads(limit=None)]
            
            print(f"{len(threads)!s} threads found.")

            semaphore = asyncio.Semaphore(6) 

            async def process_thread(thread: discord.Thread, idx):
                async with semaphore:
                    print(f"{idx!s}: Processing thread '{thread.name}'...")
                    try:
                        messages = [msg async for msg in thread.history(limit=None, oldest_first=True) if not msg.author.bot]
                        if len(messages) == 0:
                            print("This thread has no messages. Skipping.")
                            return None

                        first_answer = next(
                            (message for message in messages if not message.author.bot and message.author.id != thread.owner_id),
                            messages[0]
                        )

                        this = {
                            "name": thread.name,
                            "id": thread.id,
                            "tags": [tag.name for tag in thread.applied_tags],
                            "first_answer": {
                                "when": {
                                    "friendly": first_answer.created_at.strftime("%H:%M | %d/%m/%Y"),
                                    "timestamp": thread.created_at.timestamp()
                                },
                                "author": {
                                    "id": first_answer.author.id,
                                    "name": getattr(first_answer.author, "global_name", first_answer.author.name)
                                }
                            },
                            "asker": {
                                "id": thread.owner_id if thread.owner_id else 0,
                                "name": thread.owner.name if thread.owner else "???"
                            },
                            "duration": {
                                "friendly": format_duration_between(thread.created_at, thread.archive_timestamp),
                                "seconds": abs((thread.created_at - thread.archive_timestamp).total_seconds()),
                                "minutes": abs((thread.created_at - thread.archive_timestamp).total_seconds() / 60)
                            },
                            "created_at": {
                                "friendly": thread.created_at.strftime("%H:%M | %d/%m/%Y"),
                                "timestamp": thread.created_at.timestamp()
                            },
                            "archived_at": {
                                "friendly": thread.archive_timestamp.strftime("%H:%M | %d/%m/%Y"),
                                "timestamp": thread.archive_timestamp.timestamp()
                            },
                            "total_messages": len(messages)
                        }

                        # Count messages per person
                        participants = {}
                        for message in messages:
                            author = message.author
                            if author.id not in participants:
                                participants[author.id] = {
                                    "username": author.name,
                                    "id": author.id,
                                    "count": 1
                                }
                            else:
                                participants[author.id]["count"] += 1

                        this["participants"] = list(participants.values())
                    except Exception as e:
                        print("ERROR: " + " ".join(map(str, e.args)))
                        return None

                    print(f"{idx!s}: Finished processing thread '{thread.name}'.")
                    return this

            results = await asyncio.gather(
                *(process_thread(thread, idx + 1) for idx, thread in enumerate(threads))
            )
            data.extend([r for r in results if r is not None])

            # Write questions data
            with open(variables.stats_location, "w") as f:
                json.dump(sorted(data, key=lambda d: d["total_messages"], reverse=True), f, indent=3)
            print("Saved Channel Data")

        # Process User Data
        users = {}
        for obj in data:
            print(obj["name"])
            for p in obj["participants"]:
                if p["id"] not in users:
                    users[p["id"]] = {
                        "username": p["username"],
                        "id": p["id"],
                        "data": {"messages": p["count"], "threads": 1}
                    }
                else:
                    users[p["id"]]["data"]["messages"] += p["count"]
                    users[p["id"]]["data"]["threads"] += 1

        users_list = sorted(users.values(), key=lambda d: d["data"]["messages"], reverse=True)
        with open("data/users.json", "w") as f:
            json.dump(users_list, f, indent=3)
        print("Saved User Data")
    
    @stad.command(name="update",description="force-update recently missed questions")
    async def cmd_update(self, inter: discord.ApplicationContext):
        channel: discord.ForumChannel = self.bot.get_channel(variables.help_channels[0])
        await inter.defer()
        
        with open(variables.stats_location,"r") as fp:
            data = json.load(fp)
            
        i=0
        
        async for thread in channel.archived_threads(limit=50):
            # Exclude threads which have already been processed
            if any(item["id"] == thread.id for item in data): continue
            
            i += 1
            
            try:
                messages = [msg async for msg in thread.history(limit=None, oldest_first=True) if not msg.author.bot]
                if len(messages) == 0:
                    print("This thread has no messages. Skipping.")
                    return None

                first_answer = next(
                    (message for message in messages if not message.author.bot and message.author.id != thread.owner_id),
                    messages[0]
                )

                this = {
                    "name": thread.name,
                    "id": thread.id,
                    "tags": [tag.name for tag in thread.applied_tags],
                    "first_answer": {
                        "when": {
                            "friendly": first_answer.created_at.strftime("%H:%M | %d/%m/%Y"),
                            "timestamp": thread.created_at.timestamp()
                        },
                        "author": {
                            "id": first_answer.author.id,
                            "name": getattr(first_answer.author, "global_name", first_answer.author.name)
                        }
                    },
                    "asker": {
                        "id": thread.owner_id if thread.owner_id else 0,
                        "name": thread.owner.name if thread.owner else "???"
                    },
                    "duration": {
                        "friendly": format_duration_between(thread.created_at, thread.archive_timestamp),
                        "seconds": abs((thread.created_at - thread.archive_timestamp).total_seconds()),
                        "minutes": abs((thread.created_at - thread.archive_timestamp).total_seconds() / 60)
                    },
                    "created_at": {
                        "friendly": thread.created_at.strftime("%H:%M | %d/%m/%Y"),
                        "timestamp": thread.created_at.timestamp()
                    },
                    "archived_at": {
                        "friendly": thread.archive_timestamp.strftime("%H:%M | %d/%m/%Y"),
                        "timestamp": thread.archive_timestamp.timestamp()
                    },
                    "total_messages": len(messages)
                }
                
                # Count messages per person
                participants = {}
                for message in messages:
                    author = message.author
                    if author.id not in participants:
                        participants[author.id] = {
                            "username": author.name,
                            "id": author.id,
                            "count": 1
                        }
                    else:
                        participants[author.id]["count"] += 1

                this["participants"] = list(participants.values())
                
            except Exception as err:
                Log.error(f"couldn't force update thread {thread.id}: {' '.join(err.args)}")
                
            else:
                data.append(this)
        
        with open(variables.stats_location,"w") as fp:
            json.dump(sorted(data, key=lambda d: d["total_messages"], reverse=True), fp)
        
        return await inter.respond(f"Force-updated {i} of the past 50 questions. If that number is more than 0, please contact Silabear.")
