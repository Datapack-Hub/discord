import discord
import json
from datetime import datetime, timedelta, time
from defs import ROOT_DIR
import os
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.patches as patches
import matplotlib.font_manager as fm
from collections import Counter
from dateutil import rrule
import re
import utils
import variables
from modules.stats.components.views import GetRecapView
from modules.stats.recap_helpers import RECAP_HELPERS

def open_stats(flags: str = "r"):
    os.chdir(ROOT_DIR)
    directory = os.getcwd()
    data_path = os.path.join(directory, "data", "questions.json")
    
    return open(data_path, flags)
    
def format_duration_between(timestamp_start, timestamp_end, include_seconds=False):
    date_time_start = datetime.fromtimestamp(timestamp_start)
    date_time_end = datetime.fromtimestamp(timestamp_end)
    time_difference = date_time_end - date_time_start

    # Calculate days, hours, minutes, and seconds
    days = time_difference.days
    hours, remainder = divmod(time_difference.seconds, 3600)
    minutes, seconds = divmod(remainder, 60)

    # Build the human-readable string
    formatted_duration = ""
    if days > 0:
        formatted_duration += f"{days}d"
    if hours > 0:
        formatted_duration += f"{hours}h"
    if minutes > 0:
        formatted_duration += f"{minutes}m"

    if include_seconds:
        if minutes == 0 and hours == 0 and days == 0:
            formatted_duration += f"{seconds}s"
        elif seconds > 0:
            formatted_duration += f"{seconds}s"

    return formatted_duration if formatted_duration else "0m"

TIMEFRAME_OPTIONS = [
    {"friendly": "Last 7 days", "days": 7},
    {"friendly": "Last 14 days", "days": 14},
    {"friendly": "Last 30 days", "days": 30},
    {"friendly": "Last 90 days", "days": 90},
    {"friendly": "Last 365 days", "days": 365},
    {"friendly": "All Time", "days": 10000}
]

LEADERBOARD_OPTIONS = [
    "Top Helpers (messages)",
    "Top Helpers (threads)",
    "Top Askers",
    "Longest Questions",
    "Shortest Questions",
    "Quickest Responses"
]

DATA_OPTIONS = [
    "Time before response",
    "Total messages",
    "Amount of helpers",
    "Time question was asked"
]

GRAPH_OPTIONS = [
    "Questions Asked"
]
def parse_timeframe(option: str):
    for opt in TIMEFRAME_OPTIONS:
        if option.lower() == opt["friendly"].lower():
            return opt["days"]
    
    return None

def parse_date_range(date_range: str):
    try:
        # Define the date format we're expecting
        date_format = "%d/%m/%Y"
        
        # Check for "since dd/mm/yyyy" format
        if date_range.startswith("since "):
            start_str = date_range.replace("since ", "")
            start_date = datetime.strptime(start_str, date_format)
            end_date = datetime.now()  
        
        # Check for "before dd/mm/yyyy" format
        elif date_range.startswith("before "):
            end_str = date_range.replace("before ", "")
            start_date = datetime(2022, 12, 11)  
            end_date = datetime.strptime(end_str, date_format)
        
        # Check for "dd/mm/yyyy to dd/mm/yyyy" format
        elif " to " in date_range:
            start_str, end_str = date_range.split(" to ")
            start_date = datetime.strptime(start_str, date_format)
            end_date = datetime.strptime(end_str, date_format)
        
        # Check for "last x days" format
        elif date_range.startswith("last "):
            days_str = date_range.replace("last ", "").strip().split()[0]
            days = int(days_str)
            end_date = datetime.now()  
            start_date = end_date - timedelta(days=days)  
        
        # Check for "all time" format
        elif date_range == "all time":
            start_date = datetime(2022, 12, 11) 
            end_date = datetime.now()
            
        else:
            raise ValueError("Invalid format. Expected 'since', 'before', 'last', or 'dd/mm/yyyy to dd/mm/yyyy'.")

        if start_date > end_date:
            start_date, end_date = end_date, start_date
        
        return start_date, end_date

    except ValueError as e:
        raise ValueError(f"Invalid date format: {e}")

class StatsCommand(discord.Cog, name="stats"):
    def __init__(self, bot):
        self.bot = bot
        self._registered = False

    @discord.Cog.listener()
    async def on_ready(self):
        if not self._registered:
            self.bot.add_view(GetRecapView())
            self._registered = True

    @discord.slash_command(name="recap", description="Get your 2026 Helper Recap.")
    async def recap(self, inter: discord.ApplicationContext):
        if inter.author.id in [r["id"] for r in RECAP_HELPERS]:
            token = utils.encrypt_user_id(inter.author.id)
            url = f"https://datapackhub.net/recap/{token}"
            from modules.stats.components.views import RecapView
            
            await inter.response.send_message(
                view=RecapView(url),
                ephemeral=True
            )
        else:
            await inter.response.send_message(
                content="Sorry, we haven't got any data on you helping other people this year, so your recap is empty! If you think this is an error, then let us know.",
                ephemeral=True
            )
        
    stats = discord.SlashCommandGroup(name="stats")
    
    @stats.command(
        name="leaderboard",
        description="Shows leaderboards from help channels (default: past 7 days of helpers)"
    )
    async def cmd_leaderboard(
        self,
        inter: discord.ApplicationContext, 
        timeframe: str = discord.Option(
            description="Accepts: 'last _ days', 'since/before dd/mm/yyyy', 'dd/mm/yyyy to dd/mm/yyyy'",
            default="last 14 days"
        ),
        leaderboard: str = discord.Option(
            description="The leaderboard to show, based on #datapack-help data.",
            default="top helpers (messages)",
            choices=LEADERBOARD_OPTIONS
        )
    ):
        # Defer the response in case it takes forever
        await inter.defer()
        
        # Load Question Data
        qn_data = json.load(open_stats())
        
        # Get all threads made within the timeframe
        timeframe = timeframe.lower()
        daterange = parse_date_range(timeframe)
        if daterange:
            dates = parse_date_range(timeframe)
            threads = [thread for thread in qn_data if (thread["created_at"]["timestamp"] > dates[0].timestamp() and thread["created_at"]["timestamp"] < dates[1].timestamp())]
        else:
            return await inter.respond("Invalid dateframe")
        
        out = ""
        
        if leaderboard.lower() == "top helpers (messages)" or leaderboard.lower() ==  "top helpers (threads)":
            users = []
            
            def update_u_count(user: dict):
                for member in users:
                    if member["id"] == user["id"]:
                        member["data"]["messages"] += user["count"]
                        member["data"]["threads"] += 1
                        return
                
                users.append({"username": user["username"], "id":user["id"], "data":{"messages":user["count"],"threads":1}})
                
            for object in threads:
                for p in object["participants"]:
                    if p["id"] != object["asker"]["id"] and not any(c.isupper() for c in p["username"]):
                        update_u_count(p)
            
            # Sort data
            if leaderboard.lower() == "top helpers (messages)":
                lb = sorted(users, key=lambda d: d["data"]["messages"], reverse=True)
            else:
                lb = sorted(users, key=lambda d: d["data"]["threads"], reverse=True)
            
            # Generate leaderboard
            i = 0
            for user in lb[:20]:
                i += 1
                out += f'{i!s}. **{user["username"]}**: `{user["data"]["messages"]}` messages across `{user["data"]["threads"]}` threads\n'
        elif leaderboard.lower() == "top askers":
            users = []
            
            def update_u_count(asker: dict):
                for member in users:
                    if member["id"] == asker["id"]:
                        member["data"]["threads"] += 1
                        return
                
                users.append({"username": asker["name"], "id":asker["id"], "data":{"threads":1}})
                
            for object in threads:
                update_u_count(object["asker"])
                
            # Sort data
            lb = sorted(users, key=lambda d: d["data"]["threads"], reverse=True)
                
            # Generate leaderboard
            i = 0
            for user in lb[:20]:
                i += 1
                out += f'{i!s}. **{user["username"]}**: `{user["data"]["threads"]}` questions asked\n'    
        elif leaderboard.lower() == "longest questions" or leaderboard.lower() == "shortest questions":
            # Sort data
            lb = sorted(threads, key=lambda d: d["total_messages"], reverse=True if leaderboard.lower() == "longest questions" else False)
            
            # Generate leaderboard
            i = 0
            for thread in lb[:20]:
                i += 1
                out += f'{i!s}. **{thread["name"]}** asked by {thread["asker"]["name"]}: `{thread["total_messages"]}` total messages\n'
        elif leaderboard.lower() == "quickest responses":
            new_threads = []
            
            for thread in threads:
                if not thread["first_answer"]["author"]["id"] == thread["asker"]["id"]:
                    thread["time"] = thread["first_answer"]["when"]["timestamp"] - thread["created_at"]["timestamp"]
                    print(thread["time"])
                    new_threads.append(thread)
                    
            new_threads = [thread for thread in new_threads if thread["time"] > 0]
                
            # Sort leaderboard
            lb = sorted(new_threads, key=lambda d: d["time"], reverse=True if leaderboard.lower() == "longest questions" else False)
            
            # Generate leaderboard
            i = 0
            for thread in lb[:20]:
                i += 1
                out += f'{i!s}. **{format_duration_between(thread["created_at"]["timestamp"], thread["first_answer"]["when"]["timestamp"],include_seconds=True)}** in the question `{thread["name"]}` (answered by {thread["first_answer"]["author"]["name"]})\n'       
        else:
            return await inter.respond(f"{leaderboard.lower()} is an invalid leaderboard type.")
            
        out_embed = discord.Embed(
            title=f"Leaderboard for {leaderboard.lower()}",
            description=f"Timeframe: `{timeframe.lower()}`\n" + out + "-# Updates in real-time. Only includes data from closed and archived threads in #datapack-help. Excludes bots.",
            colour=discord.Colour.orange()
        )
        
        await inter.respond(embed=out_embed)
    
    @stats.command(
        name="average",
        description="Shows averages of various data from help channels"
    )
    async def cmd_averages(
        self,
        inter: discord.ApplicationContext, 
        stat: str = discord.Option(
            description="The statistic to average",
            choices=DATA_OPTIONS
        ),
        timeframe: str = discord.Option(
            description="Accepts: 'last _ days', 'since/before dd/mm/yyyy', 'dd/mm/yyyy to dd/mm/yyyy'",
            default="last 14 days",
        )
    ):
        # Defer the response in case it takes forever
        await inter.defer()
        
        # Load Question Data
        qn_data = json.load(open_stats())
        
        # Get all threads made within the timeframe
        timeframe = timeframe.lower()
        daterange = parse_date_range(timeframe)
        if daterange:
            dates = parse_date_range(timeframe)
            threads = [thread for thread in qn_data if (thread["created_at"]["timestamp"] > dates[0].timestamp() and thread["created_at"]["timestamp"] < dates[1].timestamp())]
        else:
            return await inter.respond("Invalid dateframe")
        
        stat = stat.lower()
        
        if stat == "time before response":
            avg = []

            for question in threads:
                avg.append(question["first_answer"]["when"]["timestamp"] - question["created_at"]["timestamp"])
                
            out = format_duration_between(0, sum(avg) / len(avg), True)
        elif stat == "total messages":
            avg = []

            for question in threads:
                avg.append(question["total_messages"])
                
            out = int(sum(avg) / len(avg))
        elif stat == "amount of helpers":
            avg = []

            for question in threads:
                avg.append(len([helper for helper in question["participants"] if helper["id"] != question["asker"]["id"]]))
                
            out = int(sum(avg) / len(avg))
        elif stat == "time question was asked":
            # TODO: make this return as a discord timestamp of today
            avg = []

            timestamps = [qn["created_at"]["timestamp"] for qn in threads]
            times_of_day = [datetime.fromtimestamp(ts).time() for ts in timestamps]
            times_in_seconds = [time.hour * 3600 + time.minute * 60 + time.second for time in times_of_day]
            avg_seconds = np.mean(times_in_seconds)
            avg_time_of_day = timedelta(seconds=avg_seconds)
            today = datetime.today()
            average_timestamp_today = datetime.combine(today, (datetime.min + avg_time_of_day).time())
            average_posix_timestamp = int(average_timestamp_today.timestamp())
                
            out = f"<t:{average_posix_timestamp}:t>"
        else:
            await inter.respond("Invalid statistic")
            
        out_embed = discord.Embed(
            description=f"The average for `{stat}` during the timeframe `{timeframe}` is **{out}**.\n\n-# Updates in real-time. Only includes data from closed and archived threads in #datapack-help. Excludes bots.",
            color=discord.Colour.orange()
        )
        
        await inter.respond(embed=out_embed)
        
    @stats.command(
        name="graph",
        description="Shows a graph of various data from help channels"
    )
    async def cmd_graph(
        self,
        inter: discord.ApplicationContext, 
        timeframe: str = discord.Option(
            description="Accepts: 'last _ days', 'since/before dd/mm/yyyy', 'dd/mm/yyyy to dd/mm/yyyy'",
            default="last 14 days",
        )
    ):
        # Defer the response in case it takes forever
        await inter.defer()
        
        # Load Question Data
        qn_data = json.load(open_stats())
        
        # Get timeframe
        timeframe = timeframe.lower()
        daterange = parse_date_range(timeframe)
        if daterange:
            start_timestamp, end_timestamp = parse_date_range(timeframe)
            start_timestamp = int(start_timestamp.timestamp())
            end_timestamp = int(end_timestamp.timestamp())
        else:
            return await inter.respond("Invalid dateframe")
        
        filtered_questions = [q for q in qn_data if start_timestamp <= q['created_at']['timestamp'] <= end_timestamp]

        date_range_days = (end_timestamp - start_timestamp) // (24 * 60 * 60)

        # Round timestamp
        def round_to_day(timestamp):
            return datetime.fromtimestamp(timestamp).replace(hour=0, minute=0, second=0, microsecond=0)

        # Adjust start date to the beginning of the week/month/year
        def adjust_start_date(start_timestamp, frequency):
            start_date = round_to_day(start_timestamp)
            if frequency == 'W':
                start_date = start_date - timedelta(days=start_date.weekday())
            elif frequency == 'M':
                start_date = start_date.replace(day=1)
            elif frequency == 'Y':
                start_date = start_date.replace(month=1, day=1)
            return start_date

        if date_range_days <= 29:
            frequency = 'D'
            start_date = adjust_start_date(start_timestamp, frequency)
            dates = [round_to_day(q['created_at']['timestamp']).strftime('%b %d') for q in filtered_questions]
            date_labels = [(start_date + timedelta(days=i)).strftime('%b %d') for i in range(date_range_days + 1)]

        elif date_range_days <= 120:
            frequency = 'W'
            start_date = adjust_start_date(start_timestamp, frequency)
            dates = [round_to_day(q['created_at']['timestamp']).strftime('W%W %Y') for q in filtered_questions]
            week_start_dates = list(rrule.rrule(rrule.WEEKLY, dtstart=start_date, until=round_to_day(end_timestamp)))
            date_labels = [d.strftime('W%W %Y') for d in week_start_dates]

        elif date_range_days <= 600:
            frequency = 'M'
            start_date = adjust_start_date(start_timestamp, frequency)
            dates = [round_to_day(q['created_at']['timestamp']).strftime('%b %y') for q in filtered_questions]
            month_start_dates = list(rrule.rrule(rrule.MONTHLY, dtstart=start_date, until=round_to_day(end_timestamp)))
            date_labels = [d.strftime('%b %y') for d in month_start_dates]

        else:
            frequency = 'Y'
            start_date = adjust_start_date(start_timestamp, frequency)
            dates = [round_to_day(q['created_at']['timestamp']).strftime('%Y') for q in filtered_questions]
            year_start_dates = list(rrule.rrule(rrule.YEARLY, dtstart=start_date, until=round_to_day(end_timestamp)))
            date_labels = [d.strftime('%Y') for d in year_start_dates]

        # Count how many questions were asked in each period
        question_counts = Counter(dates)

        # Prepare data for plotting (if the date isn't in the counter, assume count is 0)
        counts = [question_counts.get(label, 0) for label in date_labels]
        
        # Graph prep
        font_prop = fm.FontProperties(fname=os.path.join(ROOT_DIR,"static","fonts","Lexend.ttf"))
        bold_font_prop = fm.FontProperties(fname=os.path.join(ROOT_DIR,"static","fonts","Lexend-Bold.ttf"))

        # Plotting the graph
        plt.figure(figsize=(10, 5), facecolor='#202020')
        ax = plt.gca()
        ax.set_facecolor('#202020')
        
        ax.spines['top'].set_edgecolor("#444444")
        ax.spines['left'].set_edgecolor("#444444")
        ax.spines['right'].set_edgecolor("#444444")
        ax.spines['bottom'].set_edgecolor("#444444")
        
        plt.tick_params(axis='x', colors='#444444')
        plt.tick_params(axis='y', colors='#444444')
        
        bars = plt.bar(date_labels, counts, color='#FF0081')
        
        for bar in bars:
            height = bar.get_height()
            ax.text(
                bar.get_x() + bar.get_width() / 2,
                height,
                f'{height}',
                ha='center',
                va='bottom',
                fontsize=10,
                color='white'
            )
        
        plt.xlabel('Date', fontproperties=font_prop, color="#BBBBBB")
        plt.ylabel('Number of Questions', fontproperties=font_prop, color="#BBBBBB")
        plt.title('Number of Questions Asked Over Time', fontproperties=bold_font_prop, color="#FFFFFF")
        plt.xticks(rotation=45, fontproperties=font_prop, color="#AAAAAA")
        plt.yticks(fontproperties=font_prop, color="#AAAAAA")
        plt.tight_layout()
        
        plt.savefig(os.path.join(ROOT_DIR,"out.png"))
        
        await inter.respond(file=discord.File(os.path.join(ROOT_DIR,"out.png")))
    
    user = discord.SlashCommandGroup("user",parent=stats)
    
    @user.command(name="breakdown")
    async def cmd_breakdown(
        self,
        inter: discord.ApplicationContext,
        user: discord.Member = discord.Option(
            description="The user to view stats for"
        ),
        timeframe: str = discord.Option(
            description="Accepts: 'last _ days', 'since/before dd/mm/yyyy', 'dd/mm/yyyy to dd/mm/yyyy', 'all time'",
            default="all time"
        )
    ):
        # Defer the response in case it takes forever
        await inter.defer()
        
        # Load Question Data
        qn_data = json.load(open_stats())
        
        # Get all threads made within the timeframe
        timeframe = timeframe.lower()
        daterange = parse_date_range(timeframe)
        if daterange:
            dates = parse_date_range(timeframe)
            threads = [thread for thread in qn_data if (thread["created_at"]["timestamp"] > dates[0].timestamp() and thread["created_at"]["timestamp"] < dates[1].timestamp())]
        else:
            return await inter.respond("Invalid dateframe")
        
        out_embed = discord.Embed(
            color=discord.Colour.orange(),
            title=f"Stats breakdown for {user.global_name}",
            description=f"This is the breakdown of stats for the user `{user.global_name}` during the timeframe `{timeframe}`, only including data from archived threads in #datapack-help."
        )
        
        out_embed.add_field("Threads helped in",sum(1 for obj in threads if any(p['id'] == user.id for p in obj['participants']) and obj["asker"]["id"] != user.id))
        out_embed.add_field("Help messages sent",sum(
            p["count"]
            for obj in threads
            for p in obj['participants']
            if p['id'] == user.id and obj["asker"]["id"] != user.id
        ))
        out_embed.add_field("Questions asked",sum(1 for obj in threads if obj["asker"]["id"] == user.id))
        
        await inter.edit_original_response(embed=out_embed)