from app.trackers.booster import BoosterCampaign


def render_booster(campaign: BoosterCampaign) -> str:
    if not campaign.live_verified:
        raise ValueError("Only verified live Booster campaigns may be displayed")
    lines = [
        "🟢 Active 𝗕𝗢𝗢𝗦𝗧𝗘𝗥",
        "",
        "━━━━━━━━━━━━━━━━━━━",
        "",
        f"📛 Name: {campaign.name}",
        f"💰 𝗥𝗲𝘄𝗮𝗿𝗱 𝗣𝗼𝗼𝗹: {campaign.reward_pool or 'N/A'}",
        f"🎯 𝗔𝗹𝗽𝗵𝗮 𝗣𝗼𝗶𝗻𝘁𝘀: {campaign.alpha_points or 'N/A'}",
        f"💵 Cost: {campaign.cost or 'N/A'}",
        "",
        "📋 𝗧𝗔𝗦𝗞𝗦:",
        "",
    ]
    lines.extend(campaign.tasks)
    for group in campaign.reward_groups:
        lines += ["", f"💎 𝗥𝗲𝘄𝗮𝗿𝗱 𝗱𝗲𝘁𝗮𝗶𝗹𝘀 ({', '.join(group.task_names)})", ""]
        lines.append(f"🎟 Slots: {group.slots if group.slots is not None else 'N/A'}")
        reward = group.reward_per_slot
        lines.append(
            f"🎁 Reward: {reward} {group.reward_currency}"
            if reward is not None
            else f"🎁 Reward: N/A {group.reward_currency}"
        )
        lines += ["", "🧮 Calculation:", "Reward pool for this task ÷ slots = reward per slot"]
    lines += [
        "",
        f"⏳ End Time: {campaign.ends_utc or 'N/A'}",
        "",
        f"🚀 Open Booster: {campaign.url or 'N/A'}",
    ]
    return "\n".join(lines)
