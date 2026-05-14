import json
import os
from dotenv import load_dotenv
from openai import OpenAI
from pydantic import ValidationError
import re

from Src.models import RouterOutput
from Src.agents import router_agent, AGENTS_REGISTRY, general_chat_agent
from Src.guardrails import check_input_guardrails, check_output_guardrails
from Src.user_memory import UserMemory, extract_name

load_dotenv()
client = OpenAI()
HISTORY_FILE = "history.json"


def load_history():
    if os.path.exists(HISTORY_FILE):
        with open(HISTORY_FILE, "r", encoding="utf-8") as f:
            print("ברוך שובך (Welcome back!)")
            return json.load(f)
    return []


def save_history(messages):
    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(messages, f, ensure_ascii=False, indent=4)


def analyze_intent(user_input: str) -> RouterOutput | str:
    try:
        response = client.beta.chat.completions.parse(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": router_agent.instructions},
                {"role": "user", "content": user_input}
            ],
            response_format=RouterOutput,
        )
        return response.choices[0].message.parsed
    except ValidationError as e:
        return f"Router Error: Failed to generate valid JSON structure. {e}"


def _primitive_params(parameters):
    """Convert Pydantic Parameters object into primitive dict and sanitize strings."""
    if parameters is None:
        return {}
    try:
        # model_dump returns a dict of present fields
        params = parameters.model_dump(exclude_none=True)
    except Exception:
        # fallback if parameters is already a dict
        params = dict(parameters)

    # sanitize city if present: remove stray punctuation like trailing commas/braces
    if 'city' in params and isinstance(params['city'], str):
        city = params['city'].strip()
        city = re.sub(r"^[\{\[\(\'\"]+", "", city)
        city = re.sub(r"[\}\]\)\'\",]+$", "", city)
        params['city'] = city

    return params


def execute_task(agent, user_input: str, parameters: dict, history: list):
    # Convert parameters to primitives
    params = _primitive_params(parameters)
    print(f"--> [Handoff] Active Agent: {agent.name} | Extracted Params: {params}")

    # We inject the conversation history + the new system prompt + the new user input
    # Clean up the prompt: don't send empty parameters to the general chat
    if agent.name == "General Chat Agent":
        prompt_content = user_input
    else:
        prompt_content = f"Task parameters: {params}\nOriginal Input: {user_input}"

    messages = history + [
        {"role": "system", "content": agent.instructions},
        {"role": "user", "content": prompt_content}
    ]

    # If the agent has tools bound to it, we execute them
    if agent.tools:
        tool_func = agent.tools[0]  # Assuming one primary tool per agent

        try:
            if tool_func.__name__ == 'getWeather':
                # require city
                city = params.get('city')
                if not city:
                    raise ValueError("Missing 'city' parameter for getWeather.")
                tool_result = tool_func(city)
            elif tool_func.__name__ == 'calculateMath':
                expression = params.get('expression')
                if not expression:
                    raise ValueError("Missing 'expression' parameter for calculateMath.")
                tool_result = tool_func(expression)
            elif tool_func.__name__ == 'getExchangeRate':
                currency = params.get('currencyCode')
                if not currency:
                    raise ValueError("Missing 'currencyCode' parameter for getExchangeRate.")
                tool_result = tool_func(currency)
            elif tool_func.__name__ == 'analyzeReview':
                review_text = params.get('reviewText')
                if not review_text:
                    raise ValueError("Missing 'reviewText' parameter for analyzeReview.")
                tool_result = tool_func(review_text)
            else:
                # generic call with params
                tool_result = tool_func(**params)

            print(f"--> [Tool Execution] {tool_func.__name__} returned: {tool_result}")

            # Send the tool result back to the agent to format the final answer
            messages.append({"role": "system", "content": f"Tool Result: {tool_result}. Formulate the final answer."})
        except Exception as e:
            messages.append({"role": "system", "content": f"Tool failed with error: {e}. Inform the user."})

    # Final LLM call to generate the actual text response
    response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=messages
    )

    return response.choices[0].message.content


def main():
    print("AI Orchestrator Online. Type '/reset' to clear memory or '/quit' to exit.")
    history = load_history()
    # initialize persistent user memory
    memory = UserMemory()
    USER_ID = "default"

    while True:
        user_input = input("\nUser: ")

        if user_input.lower() == '/quit':
            break
        if user_input.lower() == '/reset':
            if os.path.exists(HISTORY_FILE):
                os.remove(HISTORY_FILE)
            history = []
            print("History cleared.")
            continue

        # 1. Input Guardrails
        guard_check = check_input_guardrails(user_input)
        if guard_check:
            print(f"Bot: {guard_check}")
            continue

        # Try to extract and persist a name from the user's input
        name = extract_name(user_input)
        if name:
            memory.set_name(name, user_id=USER_ID)
            print(f"Bot: שמרתי את שמך — {name}")
            # continue loop so the name-set confirmation isn't processed by router
            history.append({"role": "user", "content": user_input})
            history.append({"role": "assistant", "content": f"Saved name: {name}"})
            save_history(history)
            continue

        # 2. Routing (Structured Output)
        routing_decision = analyze_intent(user_input)

        # Catch Router JSON validation errors
        if isinstance(routing_decision, str):
            print(f"Bot: {routing_decision}")
            continue

        print(f"--> [Router] Intent: {routing_decision.intent} | Confidence: {routing_decision.confidence}")

        # Inject short memory context for agents (e.g., greeting personalization)
        stored_name = memory.get_name(USER_ID)
        if stored_name:
            user_context = f"User name: {stored_name}."
            # prepend a small system message so agents can use this information
            history = history + [
                {"role": "system", "content": user_context}
            ]

        # 3. Handoff
        # If the intent doesn't match our specific agents, fallback to General Chat
        selected_agent = AGENTS_REGISTRY.get(routing_decision.intent, general_chat_agent)

        # 4. Execution
        final_answer = execute_task(selected_agent, user_input, routing_decision.parameters, history)

        # 5. Output Guardrails
        safe_answer = check_output_guardrails(final_answer)

        print(f"\nBot: {safe_answer}")

        # 6. Save State
        history.append({"role": "user", "content": user_input})
        history.append({"role": "assistant", "content": safe_answer})
        save_history(history)


if __name__ == "__main__":
    main()