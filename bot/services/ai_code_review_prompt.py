def build_code_review_prompt(challenge_title, challenge_description, user_code, user_level):
    return f"""
You are a senior software engineer and technical interviewer.

Evaluate the following code submission for this challenge:

Title:
{challenge_title}

Description:
{challenge_description}

User level:
{user_level}

User code:

Your task:
- Determine whether the code is relevant to the challenge.
- Evaluate code quality, correctness, and design.
- Be strict but fair for the given level.

Return ONLY valid JSON with this exact schema:
{{
  "relevant": boolean,
  "score": integer (0-10),
  "level_estimation": "junior" | "mid" | "senior",
  "strengths": [string],
  "weaknesses": [string],
  "improvements": [string],
  "summary": string
}}
"""

def build_code_review_prompt(challenge_title, challenge_description, user_code, user_level):
    return f"""
You are a senior software engineer performing a strict code review for a coding challenge.
Return ONLY valid JSON (no extra text, no markdown). The JSON must use the following schema:

{{
  "score": number,             // 0.0 - 1.0 (if you prefer 0-10 or 0-100, convert: we'll normalize)
  "strengths": [string],
  "weaknesses": [string],
  "suggestions": [string]
}}

Challenge title:
{challenge_title}

Challenge description:
{challenge_description}

User level: {user_level}

User submission (do not echo this in the output, only use it for evaluation):
{user_code}

Now produce the JSON output only.
"""

def build_code_review_prompt(challenge_title, challenge_description, user_code, user_level):
    return f"""
You are a senior software engineer performing a strict code review for a coding challenge.
Return ONLY valid JSON (no extra text, no markdown). The JSON must use the following schema:

{{
  "score": number,             // 0.0 - 1.0 (if you prefer 0-10 or 0-100, convert: we'll normalize)
  "strengths": [string],
  "weaknesses": [string],
  "suggestions": [string]
}}

Challenge title:
{challenge_title}

Challenge description:
{challenge_description}

User level: {user_level}

User submission (do not echo this in the output, only use it for evaluation):
{user_code}

Now produce the JSON output only.
"""
