"""Work out which channel permissions a lockdown changes, and how to put them back."""
import discord

FLAGS = ("send_messages", "send_messages_in_threads", "create_public_threads",
         "create_private_threads", "add_reactions", "connect")


def is_staff(role):
    perms = role.permissions
    return perms.administrator or perms.manage_messages or perms.moderate_members


def is_public(channel):
    """Members can see it. Staff-only channels are left alone."""
    everyone = channel.guild.default_role
    if channel.permissions_for(everyone).view_channel:
        return True
    return any(isinstance(target, discord.Role) and not is_staff(target) and overwrite.view_channel
               for target, overwrite in channel.overwrites.items())


def plan_lock(channel):
    """(new overwrites, changes to undo later)."""
    guild, me = channel.guild, channel.guild.me
    flags = [flag for flag in FLAGS if getattr(me.guild_permissions, flag)]
    overwrites = dict(channel.overwrites)
    wanted = {guild.default_role: False, me: True}  # the bot must still be able to post
    for target, overwrite in overwrites.items():
        if not isinstance(target, discord.Role) or target == guild.default_role or target.managed:
            continue
        # A role that is allowed to talk here would get around the @everyone block.
        if not is_staff(target) and (overwrite.send_messages or overwrite.connect):
            wanted[target] = False
    for role in guild.roles:
        if is_staff(role) and not role.managed and not role.permissions.administrator:
            wanted[role] = True  # staff keep talking

    changes = []
    for target, value in wanted.items():
        existed = target in overwrites
        overwrite = discord.PermissionOverwrite.from_pair(*(overwrites.get(target) or discord.PermissionOverwrite()).pair())
        before = {flag: getattr(overwrite, flag) for flag in flags}
        if all(old == value for old in before.values()):
            continue
        overwrite.update(**{flag: value for flag in flags})
        overwrites[target] = overwrite
        changes.append({"id": target.id, "existed": existed, "before": before})
    return overwrites, changes


def plan_unlock(channel, changes):
    """Restore only what the lockdown set, so other edits made meanwhile survive."""
    overwrites = dict(channel.overwrites)
    for change in changes:
        target = channel.guild.get_role(change["id"]) or channel.guild.get_member(change["id"])
        if target is None:  # the role was deleted
            continue
        overwrite = discord.PermissionOverwrite.from_pair(*(overwrites.get(target) or discord.PermissionOverwrite()).pair())
        overwrite.update(**change["before"])
        if overwrite.is_empty() and not change["existed"]:
            overwrites.pop(target, None)
        else:
            overwrites[target] = overwrite
    return overwrites
