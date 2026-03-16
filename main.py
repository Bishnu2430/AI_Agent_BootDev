import os
import argparse
from dotenv import load_dotenv
from google import genai
from google.genai import types
from prompts import system_prompt
from call_function import available_functions, call_function
import time
from google.genai.errors import ClientError

# Load environment variables
load_dotenv()

api_key = os.environ.get("GEMINI_API_KEY")

if api_key is None:
    raise RuntimeError("GEMINI_API_KEY not found. Please add it to your .env file.")

# Argument parser
parser = argparse.ArgumentParser(description="Chatbot")
parser.add_argument("user_prompt", type=str, help="User prompt")
parser.add_argument("--verbose", action="store_true", help="Enable verbose output")
args = parser.parse_args()

# Create Gemini client
client = genai.Client(api_key=api_key)

# Conversation messages
messages = [types.Content(role="user", parts=[types.Part(text=args.user_prompt)])]

for _ in range(20):
    response = None
    last_client_error = None

    for attempt in range(5):
        try:
            response = client.models.generate_content(
                model="gemini-2.5-flash",
                contents=messages,
                config=types.GenerateContentConfig(
                    tools=[available_functions],
                    system_instruction=system_prompt,
                    temperature=0,
                ),
            )
            break
        except ClientError as e:
            last_client_error = e
            if "429" in str(e):
                time.sleep(5)
            else:
                raise

    if response is None:
        raise RuntimeError(
            "Failed to get response from Gemini API after retries"
            + (f": {last_client_error}" if last_client_error else "")
        )

    if args.verbose and response.usage_metadata is not None:
        print(f"User prompt: {args.user_prompt}")
        print(f"Prompt tokens: {response.usage_metadata.prompt_token_count}")
        print(f"Response tokens: {response.usage_metadata.candidates_token_count}")

    candidates = response.candidates or []
    for candidate in candidates:
        if candidate.content is not None:
            messages.append(candidate.content)

    function_calls = response.function_calls or []

    if not function_calls:
        if response.text:
            print(response.text)
        else:
            print("Final response was empty.")
        break

    function_results = []
    for function_call in function_calls:
        function_call_result = call_function(function_call, args.verbose)

        if not function_call_result.parts:
            raise RuntimeError("Function call returned no parts")

        part = function_call_result.parts[0]

        if part.function_response is None:
            raise RuntimeError("Function response missing")

        if part.function_response.response is None:
            raise RuntimeError("Function response missing data")

        function_results.append(part)

        if args.verbose:
            print(f"-> {function_call_result.parts[0].function_response.response}")

    messages.append(types.Content(role="user", parts=function_results))
else:
    print("Reached maximum iterations without a final response.")
    raise SystemExit(1)