def format_feedback_message(feedback: dict) -> str:
    msg = "🧠 **بازخورد منتور**\n\n"
    msg += f"⭐️ امتیاز: {feedback['score']}/10\n"
    msg += f"📊 سطح تخمینی: {feedback['level_estimation']}\n\n"

    if feedback["strengths"]:
        msg += "✅ نقاط قوت:\n"
        for s in feedback["strengths"]:
            msg += f"• {s}\n"
        msg += "\n"

    if feedback["weaknesses"]:
        msg += "⚠️ نقاط ضعف:\n"
        for w in feedback["weaknesses"]:
            msg += f"• {w}\n"
        msg += "\n"

    if feedback["improvements"]:
        msg += "🚀 پیشنهاد بهبود:\n"
        for i in feedback["improvements"]:
            msg += f"• {i}\n"
        msg += "\n"

    msg += f"📝 جمع‌بندی:\n{feedback['summary']}"

    return msg
