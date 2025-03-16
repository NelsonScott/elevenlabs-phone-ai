import os
import asyncio
import websockets
import json
import base64
from flask import Flask, request
from twilio.twiml.voice_response import VoiceResponse, Connect
from twilio.rest import Client
from elevenlabs import ElevenLabs
from elevenlabs.conversational_ai.conversation import Conversation, ConversationInitiationData

from dotenv import load_dotenv
load_dotenv()

api_key = os.getenv("ELEVENLABS_API_KEY")
agent_id = os.getenv("ELEVENLABS_AGENT_ID")
twilio_account_sid = os.getenv("TWILIO_ACCOUNT_SID")
twilio_auth_token = os.getenv("TWILIO_AUTH_TOKEN")
twilio_phone_number = os.getenv("TWILIO_PHONE_NUMBER")

phone_number_to_call = os.getenv("PHONE_NUMBER_TO_CALL")

elevenlabs_client = ElevenLabs(api_key=api_key)
twilio_client = Client(twilio_account_sid, twilio_auth_token)

FLASK_WEB_HOST = os.getenv("FLASK_WEB_HOST")
WEBSOCKETS_HOST = os.getenv("WEBSOCKETS_HOST")
# Flask app for Twilio webhooks
app = Flask(__name__)

class TwilioAudioInterface:
    def __init__(self):
        self.input_queue = asyncio.Queue()
        self.output_queue = asyncio.Queue()
        self.is_recording = False
        self.is_playing = False
        self.input_callback = None
        
    def start_recording(self):
        self.is_recording = True
        
    def stop_recording(self):
        self.is_recording = False
        
    def start_playing(self):
        self.is_playing = True
        
    def stop_playing(self):
        self.is_playing = False
        
    def start(self, input_callback):
        """Start the audio interface with the given input callback"""
        self.input_callback = input_callback
        self.start_recording()
        self.start_playing()
        return True
        
    def stop(self):
        """Stop the audio interface"""
        self.stop_recording()
        self.stop_playing()
        self.input_callback = None
        return True
        
    def output(self, audio):
        """Output audio from ElevenLabs to be sent to Twilio"""
        return self.write(audio)
        
    def interrupt(self):
        """Interruption signal to stop any audio output"""
        # Clear the output queue
        while not self.output_queue.empty():
            try:
                self.output_queue.get_nowait()
            except asyncio.QueueEmpty:
                break
        
    async def add_audio_chunk(self, chunk):
        """Add audio chunk from Twilio to the input queue"""
        if self.is_recording:
            await self.input_queue.put(chunk)
            # Call ElevenLabs callback if it exists
            if self.input_callback:
                self.input_callback(chunk)
            
    async def get_audio_chunk(self):
        """Get audio chunk to send to Twilio"""
        if self.is_playing and not self.output_queue.empty():
            return await self.output_queue.get()
        return None
        
    # Methods that ElevenLabs expects
    def read(self, chunk_size):
        """Read audio data from the input queue (coming from Twilio)"""
        if self.input_queue.empty():
            return bytes(chunk_size)  # Return silence if no data
        try:
            return self.input_queue.get_nowait()
        except asyncio.QueueEmpty:
            return bytes(chunk_size)  # Return silence if queue is empty
            
    def write(self, data):
        """Write audio data to the output queue (going to Twilio)"""
        try:
            self.output_queue.put_nowait(data)
            return len(data)
        except asyncio.QueueFull:
            return 0
# Store active connections
connections = {}

async def handle_websocket(websocket):
    """Handle WebSocket connection from Twilio Media Streams"""
    # print(f"New connection established: {path}")
    
    path = websocket.path if hasattr(websocket, 'path') else ''
    print(f"New WebSocket connection established on path: {path}")
    print(f"WebSocket request headers: {websocket.request_headers if hasattr(websocket, 'request_headers') else 'No headers'}")

    #TODO: not sure if working right/need this. May be over engineering for now
    stream_sid = path.split('/')[-1] if path else 'unknown'
    connections[stream_sid] = websocket
    
    # Get or create the audio interface for this call
    audio_interface = TwilioAudioInterface()
    audio_interface.start_recording()
    audio_interface.start_playing()
    
    # Start ElevenLabs conversation
    conversation = await start_elevenlabs_conversation(audio_interface, stream_sid)
    
    try:
        print(f"Waiting for messages from Twilio for stream {stream_sid}...")
        async for message in websocket:
            data = json.loads(message)
            if data.get("event") == "start":
                stream_sid = data["streamSid"]
                print(f"Stream started with SID from Twilio: {stream_sid}")

            elif data["event"] == "media":
                # Decode the media from Twilio
                media = data["media"]
                chunk = base64.b64decode(media["payload"])
                
                # Send to ElevenLabs via the audio interface
                await audio_interface.add_audio_chunk(chunk)
                
                # Check for response from ElevenLabs
                response_chunk = await audio_interface.get_audio_chunk()
                if response_chunk:
                    print(f"Sending response audio chunk of size: {len(response_chunk)} bytes")
                    # Send response back to Twilio
                    await websocket.send(json.dumps({
                        "event": "media",
                        "streamSid": stream_sid,
                        "media": {
                            "payload": base64.b64encode(response_chunk).decode('utf-8')
                        }
                    }))
            
            elif data["event"] == "stop":
                print(f"Call ended for stream: {stream_sid}")
                # Clean up
                await end_elevenlabs_conversation(conversation)
                break
    except websockets.exceptions.ConnectionClosedError as e:
        print(f"WebSocket connection closed with error: {e}")
    except websockets.exceptions.ConnectionClosed as e:
        print(f"WebSocket connection closed: {e}")
    except Exception as e:
        print(f"Unexpected error in WebSocket handler: {e}")
    finally:
        # Clean up
        if stream_sid in connections:
            del connections[stream_sid]
        audio_interface.stop_recording()
        audio_interface.stop_playing()

async def start_elevenlabs_conversation(audio_interface, stream_sid):
    """Start the ElevenLabs conversation with our custom audio interface"""
    conversation_override = {
        "agent": {
            "prompt": {
                "prompt": "You are a helpful ai assistant."
            },
            "first_message": "Hello? This is your AI assistant calling. How can I help you today?",
        },
        "asr":{ # This may not be needed- changed agent input settings in UI console
            "user_input_audio_format": "ulaw_8000",
        }
    }
    
    config = ConversationInitiationData(
        conversation_config_override=conversation_override,
    )
    
    # Create and start the conversation
    conversation = Conversation(
        client=elevenlabs_client,
        agent_id=agent_id,
        config=config,
        requires_auth=True,
        audio_interface=audio_interface,
        callback_agent_response=lambda response: print(f"Agent ({stream_sid}): {response}"),
        callback_user_transcript=lambda transcript: print(f"User ({stream_sid}): {transcript}"),
    )
    
    conversation.start_session()
    return conversation

async def end_elevenlabs_conversation(conversation):
    """End the ElevenLabs conversation"""
    if conversation:
        conversation.end_session()

@app.route("/voice", methods=['POST'])
def voice():
    """Handle incoming/outgoing voice calls"""
    print("Voice endpoint called with:")
    print(f"Request method: {request.method}")
    print(f"Request headers: {dict(request.headers)}")
    print(f"Request data: {request.data}")

    # Create TwiML response
    resp = VoiceResponse()
    #TODO: remove
    resp.say("Hello, this is a test message before connecting to the AI assistant.")

    connect = Connect()
    #TODO: does this need /stream at end
    connect.stream(name="stream", url=f"wss://{WEBSOCKETS_HOST}/stream", track="inbound_track")
    resp.append(connect)
    # Log the generated TwiML
    twiml_response = str(resp)
    print(f"Generated TwiML: {twiml_response}")
    
    return twiml_response

@app.route("/make-call", methods=['POST'])
def make_call():
    """Endpoint to initiate an outbound call"""
    # The webhook URL that Twilio will call
    webhook_url = f"https://{FLASK_WEB_HOST}/voice"
    
    # Make the call
    call = twilio_client.calls.create(
        to=phone_number_to_call,
        from_=twilio_phone_number,
        url=webhook_url,
        timeout=30
    )
    
    return {"status": "success", "call_sid": call.sid}

async def start_websocket_server():
    """Start the WebSocket server for Twilio Media Streams"""
    # Start WebSocket server
    async with websockets.serve(handle_websocket, "localhost", 8081, ping_interval=None):
        print("WebSocket server started on ws://localhost:8081")
        await asyncio.Future()  # Run forever

if __name__ == "__main__":
    # Start Flask app in a separate thread
    from threading import Thread
    
    def run_flask():
        app.run(host="0.0.0.0", port=5003, debug=True, use_reloader=False)
    
    flask_thread = Thread(target=run_flask)
    flask_thread.daemon = True
    flask_thread.start()
    
    print("Flask server started on http://localhost:5003")
    print("To make this accessible to Twilio, use ngrok: ngrok http 5003")
    print("Don't forget to also expose the WebSocket server: ngrok http 8081")
    
    # Start WebSocket server in the main thread
    asyncio.run(start_websocket_server())