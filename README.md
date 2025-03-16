# AI Phone Agent: Let Claude Answer Your Calls

Integrate Twilio's telephony platform with ElevenLabs' AI voice agents, enabling AI-powered phone calls. Use ElevenLabs (powered by Claude or other LLMs) to handle calls on your behalf!

## Features

- Outbound calling using Twilio
- Real-time conversation with ElevenLabs AI agents
- Bidirectional audio streaming via WebSockets
- Custom audio interface for handling different formats
- Let Claude handle your calls without you needing to pick up the phone

## Prerequisites

- Twilio account with a phone number
- ElevenLabs account with an AI agent
- Python 3.7+
- Ngrok account

## Setup

1. Clone this repository
2. Install dependencies using pipenv:
   ```bash
   pipenv install
   ```
3. Copy `.env.example` to `.env` and add your credentials
4. Configure your ElevenLabs agent for "ulaw_8000" audio format
5. Set up Ngrok tunnels using the provided configuration
6. Update the host constants in the code with your Ngrok URLs

## Usage

1. Start the application:
   ```bash
   pipenv run python main.py
   ```
2. Make a test call:
   ```bash
   # Use your flask endpoint
   curl -X POST https://your-flask-ngrok-url.ngrok-free.app/make-call
   ```

## Limitations & Future Work

- Currently does not support touch-tone input (the number buttons on your phone)
- Does not yet support inbound calls (only outbound)
- Future versions will include both of these features

## License

MIT