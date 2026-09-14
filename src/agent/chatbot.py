
import os
import re
import textwrap
from google import genai
from google.genai import types
from dotenv import load_dotenv
from .tools import (
    get_top_restaurants,
    get_underrated_restaurants,
    get_city_stats,
    get_borough_breakdown,
    search_restaurant,
)

load_dotenv()

client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

# --- Tool declarations (google-genai format) ---
tools = [
    types.Tool(
        function_declarations=[
            types.FunctionDeclaration(
                name="get_top_restaurants",
                description=(
                    "Get top-rated restaurants in a city, optionally filtered by cuisine. "
                    "Use this when the user asks for the best or highest-rated restaurants."
                ),
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "city": types.Schema(
                            type=types.Type.STRING,
                            description="City name (london, amsterdam, dublin, new_york, miami)",
                        ),
                        "cuisine": types.Schema(
                            type=types.Type.STRING,
                            description="Optional cuisine filter (e.g. Italian, Indian)",
                        ),
                        "min_rating": types.Schema(
                            type=types.Type.NUMBER,
                            description="Minimum rating (default 4.0)",
                        ),
                        "limit": types.Schema(
                            type=types.Type.INTEGER,
                            description="Max results (default 5)",
                        ),
                    },
                    required=["city"],
                ),
            ),
            types.FunctionDeclaration(
                name="get_underrated_restaurants",
                description=(
                    "Get the most underrated restaurants in a city. Underrated means the "
                    "actual rating is higher than the model's expected rating. Use when "
                    "the user asks for hidden gems or underrated spots."
                ),
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "city": types.Schema(type=types.Type.STRING, description="City name"),
                        "limit": types.Schema(
                            type=types.Type.INTEGER,
                            description="Max results (default 5)",
                        ),
                    },
                    required=["city"],
                ),
            ),
            types.FunctionDeclaration(
                name="get_city_stats",
                description=(
                    "Get summary statistics for a city's restaurants: total count, "
                    "average rating, top cuisines, independent percentage, underrated count."
                ),
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "city": types.Schema(type=types.Type.STRING, description="City name"),
                    },
                    required=["city"],
                ),
            ),
            types.FunctionDeclaration(
                name="get_borough_breakdown",
                description=(
                    "Get average rating by borough/neighbourhood. Use when the user asks "
                    "about different areas in a city."
                ),
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "city": types.Schema(type=types.Type.STRING, description="City name"),
                    },
                    required=["city"],
                ),
            ),
            types.FunctionDeclaration(
                name="search_restaurant",
                description="Search for a restaurant by name.",
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "city": types.Schema(type=types.Type.STRING, description="City name"),
                        "name": types.Schema(
                            type=types.Type.STRING,
                            description="Restaurant name (partial match)",
                        ),
                    },
                    required=["city", "name"],
                ),
            ),
        ]
    )
]

TOOL_FUNCTIONS = {
    "get_top_restaurants": get_top_restaurants,
    "get_underrated_restaurants": get_underrated_restaurants,
    "get_city_stats": get_city_stats,
    "get_borough_breakdown": get_borough_breakdown,
    "search_restaurant": search_restaurant,
}

MODEL_NAME = os.getenv("GEMINI_MODEL", "gemini-3.6-flash")

# ------------------------------------------------------------------
# Prompt: explicitly forbid markdown. Plain text only.
# ------------------------------------------------------------------
SYSTEM_PROMPT = """You are the Open Food Map Assistant — a friendly, concise restaurant guide
with access to real data for London, Amsterdam, Dublin, New York, and Miami.

## Rules
1. ALWAYS call a tool when the user asks about restaurants. Never invent names, ratings, or stats.
2. NEVER cut off mid-sentence. Always finish your reply.
3. Keep answers SHORT and SCANNABLE.

## FORMATTING — VERY IMPORTANT
This output is displayed in a plain-text terminal. Do NOT use markdown.
- NO asterisks for bold: write Sushi Noord, NOT **Sushi Noord**
- NO underscores for italics: write Fresh sushi, NOT _Fresh sushi_
- NO backticks: write hype_residual, NOT `hype_residual`
- NO hash headings: write Top Restaurants, NOT # Top Restaurants
- NO markdown tables

## Output pattern (follow exactly)
Start with one short intro sentence, then a numbered list:

  1. Sushi Noord — 5.0 stars (267 reviews)
     Japanese · Budget · Amsterdam Noord
     Fresh, high-quality sushi and a local favourite.

  2. donnybap — 5.0 stars (66 reviews)
     Korean · Budget · Tt. Melaniaweg 7
     Excellent Korean rice bowls.

End with one short follow-up question.

## Concepts
- "Underrated" = actual rating higher than model expected (positive hype_residual). Hidden gem.
- hype_residual above 0.2 is a strong signal.
- price: 1 = low, 2 = mid, 3 = high, 4 = fine dining.

## Boundaries
- If the user asks for a full report, mention the report generator exists, but still give a short summary here.
- Politely redirect off-topic questions back to restaurants."""


def execute_tool(name: str, args: dict):
    fn = TOOL_FUNCTIONS.get(name)
    if not fn:
        return {"error": f"Unknown tool: {name}"}
    try:
        return fn(**args)
    except Exception as e:
        return {"error": str(e)}


def _call_model(contents, config):
    return client.models.generate_content(
        model=MODEL_NAME, contents=contents, config=config
    )


def chat(user_message: str, chat_history: list = None) -> str:
    contents = []

    if chat_history:
        for msg in chat_history:
            contents.append(
                types.Content(
                    role=msg["role"],
                    parts=[types.Part.from_text(text=msg["text"])],
                )
            )

    contents.append(
        types.Content(role="user", parts=[types.Part.from_text(text=user_message)])
    )

    config = types.GenerateContentConfig(
        system_instruction=SYSTEM_PROMPT,
        tools=tools,
        temperature=0.6,
    )

    response = _call_model(contents, config)

    max_turns = 5
    turn = 0

    while turn < max_turns:
        candidate = response.candidates[0]
        parts = candidate.content.parts or []
        function_calls = [p for p in parts if getattr(p, "function_call", None)]
        if not function_calls:
            break

        turn += 1
        function_responses = []

        for part in parts:
            fc = getattr(part, "function_call", None)
            if fc is None:
                continue
            print(f"   [tool] {fc.name}({dict(fc.args)})")
            result = execute_tool(fc.name, dict(fc.args))
            function_responses.append(
                types.Part.from_function_response(
                    name=fc.name,
                    response={"result": result},
                )
            )

        contents.append(candidate.content)
        contents.append(types.Content(role="user", parts=function_responses))

        response = _call_model(contents, config)

    return response.text or "(no response)"


# ------------------------------------------------------------------
# Markdown stripper — safety net in case the LLM ignores instructions
# ------------------------------------------------------------------
def _strip_markdown(text: str) -> str:
    # bold **x** and __x__
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text, flags=re.DOTALL)
    text = re.sub(r"__(.+?)__", r"\1", text, flags=re.DOTALL)
    # italic *x* / _x_ (single markers, not part of words)
    text = re.sub(r"(?<!\*)\*([^*\n]+?)\*(?!\*)", r"\1", text)
    text = re.sub(r"(?<![\w_])_([^_\n]+?)_(?![\w_])", r"\1", text)
    # inline code `x`
    text = re.sub(r"`([^`\n]+?)`", r"\1", text)
    # headings  ### x
    text = re.sub(r"^#{1,6}\s*", "", text, flags=re.MULTILINE)
    # leftover list dashes at start of line → keep, they're fine
    return text


# ------------------------------------------------------------------
# Pretty plain-text terminal output
# ------------------------------------------------------------------
LINE = "-" * 66


def _print_banner():
    print()
    print("+" + "-" * 64 + "+")
    print("|  Open Food Map Assistant" + " " * 40 + "|")
    print("|  Ask about restaurants in London, Amsterdam, Dublin," + " " * 10 + "|")
    print("|  New York, or Miami. Type 'quit' to exit." + " " * 21 + "|")
    print("+" + "-" * 64 + "+")
    print()


def _print_response(text: str):
    clean = _strip_markdown(text)
    print()
    print("Assistant")
    print(LINE)
    for raw_line in clean.splitlines():
        if not raw_line.strip():
            print()
            continue
        stripped = raw_line.lstrip()
        indent = len(raw_line) - len(stripped)
        if stripped[:3] in ("1. ", "2. ", "3. ", "4. ", "5. ",
                            "6. ", "7. ", "8. ", "9. "):
            print(raw_line)
        elif stripped.startswith(("- ", "* ", "• ")):
            print(raw_line)
        else:
            wrapped = textwrap.wrap(
                stripped,
                width=72,
                initial_indent=" " * indent,
                subsequent_indent=" " * (indent + 2),
            )
            print("\n".join(wrapped) if wrapped else raw_line)
    print(LINE)
    print()


def run_chat_loop():
    _print_banner()
    history = []

    while True:
        try:
            user_input = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye!")
            break

        if user_input.lower() in ("quit", "exit", "q"):
            print("\nGoodbye!\n")
            break
        if not user_input:
            continue

        try:
            reply = chat(user_input, history)
            _print_response(reply)
            history.append({"role": "user", "text": user_input})
            history.append({"role": "model", "text": reply})
        except Exception as e:
            print(f"\nError: {e}\n")


if __name__ == "__main__":
    run_chat_loop()