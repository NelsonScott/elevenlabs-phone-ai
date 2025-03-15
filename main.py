import os
import signal
from elevenlabs import ElevenLabs
from elevenlabs.conversational_ai.conversation import Conversation, ConversationInitiationData
from elevenlabs.conversational_ai.default_audio_interface import DefaultAudioInterface

from dotenv import load_dotenv
load_dotenv()

api_key = os.getenv("ELEVENLABS_API_KEY")
agent_id = os.getenv("ELEVENLABS_AGENT_ID") 
client = ElevenLabs(api_key=api_key)

conversation_override = {
    "agent": {
        "prompt": {
            "prompt": "You are a helpful assistant on the phone"
        },
        "first_message": "Hello? How can I help you today?",
    },
}
ConversationInitiationData()
config = ConversationInitiationData(conversation_config_override=conversation_override)

conversation = Conversation(
    client=client,
    agent_id=agent_id,
    config=config,
    requires_auth=True,  # Since you have an API key
    audio_interface=DefaultAudioInterface(),
    callback_agent_response=lambda response: print(f"Agent: {response}"),
    callback_user_transcript=lambda transcript: print(f"User: {transcript}"),
)

# Start the conversation session
print("Starting conversation. Speak into your microphone after you hear the agent's greeting.")
print("Press Ctrl+C to end the conversation.")
conversation.start_session()

# Handle graceful shutdown on Ctrl+C
signal.signal(signal.SIGINT, lambda sig, frame: conversation.end_session())

# Wait for the session to end and retrieve the conversation ID
conversation_id = conversation.wait_for_session_end()
print(f"Conversation ID: {conversation_id}")