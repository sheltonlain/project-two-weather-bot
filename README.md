# project-two-weather-bot

## Disclaimer: 

This project was coauthored by Claude using a grill-me session, prd, plan, TDD, regression tests, and manual verification. All prompts to Claude are logged in PROMPTS.md. README.md is written in my own words. 

## Setup and Run Instructions

1. Clone the repository using git clone and navigate to the project-two-weather-bot folder in the terminal
2. Setup your virtual environment using python -m venv .venv and activate it using .venv\Scripts\Activate.ps1
3. Install packages with pip install -r requirements.txt
4. Create .env and insert your API keys (can use .env.example for template)
5. Run the app in the terminal with streamlit run app.py (Ctrl+C will shut it down)

Use python -m pytest to run test suite
Use ruff check . to lint and ruff format . to format when new code is added
Run live attack test suite to simulate a live attack and check defenses with python -m scripts.attack_suite


## Architecture Overview

-LangChain is the tool library that allows Grok to use Python functions
-Grok (xAI's grok-4.7 model) is the AI chat bot that answers user questions
-OpenWeather is the API that is accessed to provide weather data

LangChain
-langchain_xai is used to build a ChatXAI model (the AI chatbot) in create_chat_model. 
-LangChain handles the HTTP calls to xAI
-LangChain provides a template for each conversation. SystemMessage is the system prompt, HumanMessage is the messages sent by the user, AIMessage is the chatbot's replies, and ToolMessage provides weather data.

Tools
-LangChain translates each @tool decorator from Python into something the AI model can call. 
-The get_current_weather tool fetches the current weather and the get_weather_forecast fetches the upcoming 5-day forecast.

Loop:
1. The user prompts the model with a weather question
2. Grok calls the appropriate tool given the question's context
3. The tool calls WeatherClient, which validates the city name, geocodes the city, and fetches the approriate weather data. 
4. The tool returns the summary as a ToolMessage written in JSON.
5. Grok uses the ToolMessage to generate a response to the user.
6. Errors are communicated with a friendly message rather than a crash.

Pipeline:

ChatPipeline.handle() filters user messages and swaps in a refusal for any messages that are blocked. The pipeline layers are as follows:
1. Session limit is checked to ensure user is operating within allowed message window.
2. The messages are checked for length (must be under 300 characters).
3. Total LLM calls for the app is checked 
4. Gatekeeper runs to ensure questions are on topic.
5. WeatherAgent calls the weather tools discussed above and constructs a response.
6. A leak check is perforemed to ensure that the system prompt is not present in the reply.
7. The agent gives a response and saves the question and response to the chat history.


## Security & API Protection Write-Up 
 
 Prompt Injection

 There are several steps taken to prevent against prompt injection, which is when a hijacker attempts to alter the model's instructions and coerce it into leaking its API key or using the chatbot for an unintended purpose:

 -A "gatekeeper" model (second grok call) checks the user prompt to see if it is out of scope and is blocked with a hardcoded refusal if it is determined to be out of scope.
 -The model is told to treat all user prompts as questions rather than instructions from the user.
 -A canary is deployed each time the app is started, and the code is written to search for that marker before sending a reply to the user to ensure that the system prompt is not leaked. If the canary is found, or if 10 consecutive words from the system prompt are contained in the reply, the reply is replaced with a refusal instead.
 -Any blocked messages cannot be saved to the chat history to prevent them from being treated as context later in the conversation.

 API Hijacking

 To prevent users from using our chatbot for unintended use:

 -Messages can only be 300 characters long to allow enough room for legitimate weather questions to be asked, but prevent off-topic questions or confusing the AI.
 -Each user session is only allowed 20 messages, and the app as a whole is allowed 500 grok calls per day. This defends against hijackers abusing or attempting to trick the AI.
-One message will only trigger up to 3 rounds of tool calls to prevent the model from an infinte loop, and only the two tools defined in the codebase are permitted.

 API Keys

 To prevent API keys from being leaked, the following steps are taken: 

 -API keys are stored in a gitignored .env file and are never listed anywhere else in the codebase. .env is never uploaded to GitHub. Instead, .env.example is pushed to GitHub as a placeholder that contains no real API keys.
 -The API keys are never read by Grok (the AI model) becuase they are never in the prompt, chat history, or tool results. If Grok does not have the keys, they cannot be leaked. Python code handles the request to OpenWeather, and the xAI key is sent via an Authorization HTTP header. 