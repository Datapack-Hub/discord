import discord
from datetime import datetime, timedelta
import hmac
import hashlib
import variables

def generate_future_timestamp(seconds: int, type: str = "R"):
    future_timestamp = int((datetime.now() + timedelta(seconds=seconds)).timestamp())
    formatted_timestamp = f"<t:{future_timestamp}:{type}>"
    return formatted_timestamp

def reference_message(message: discord.Message, char_limit: int = 100):
    author_name = message.author.name
    sent_at = int(message.created_at.timestamp())
    attachments = message.attachments

    if message.content == "":
        return f'{author_name} (<t:{sent_at}:f>)```\n[empty message] {f"[{len(attachments)} attachments]" if len(attachments) > 0 else ""}```'
    else:
        return f'{author_name} (<t:{sent_at}:f>)```\n{message.content[:char_limit]}{"..." if len(message.content) > char_limit else ""} {f"[{len(attachments)} attachments]" if len(attachments) > 0 else ""}```'

def encrypt_user_id(user_id: int | str) -> str:
    uid = str(user_id)
    sig = hmac.new(
        variables.secret.encode(),
        uid.encode(),
        hashlib.sha256
    ).hexdigest()[:24]
    return f"{uid}.{sig}"