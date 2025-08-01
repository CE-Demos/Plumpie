import os
import vertexai
from vertexai.generative_models import GenerativeModel
import moviepy.editor as mp
import json
import requests
import time
from typing import Dict, List, Optional, Union
import google.auth
from google.cloud import storage
import subprocess
from moviepy.video.fx import all as vfx

# --- Imports for New Gemini TTS ---
import uuid
import struct
import mimetypes
from google import genai
from google.genai import types

# --- ⚙️ Configuration ---
PROJECT_ID = "veo-testing"  # @param {type:"string"}
LOCATION = "us-central1"             # @param {type:"string"}
VEO_OUTPUT_GCS_BUCKET = "veo_exps_prod" # Bucket where Veo will save videos
OUTPUT_DIR = "CRED_exps/generated_clips"       # Local folder to save the final videos

# ==============================================================================
# SECTION 1: VEO API CLIENT (No Changes)
# ==============================================================================
class VeoApiClient:
    # ... (VeoApiClient class from previous code remains unchanged)
    def __init__(self, project_id: str, location: str = "us-central1"):
        """
        Initialize the Veo2 API client.

        Args:
            project_id: Your Google Cloud project ID
            location: API location (default: us-central1)
        """
        self.project_id = project_id
        self.location = location
        self.model_id = None #Will be selected during generation
        self.base_url = f"https://{location}-aiplatform.googleapis.com/v1"


    def _get_access_token(self) -> str:
        """
        Get Google Cloud access token using the google-auth library.
        
        This method uses Application Default Credentials to automatically
        find credentials and is the recommended approach.
        
        Returns:
            str: Access token
        """
        # This is the core of the ADC strategy. It finds credentials automatically.
        credentials, project_id = google.auth.default(
            scopes=['https://www.googleapis.com/auth/cloud-platform']
        )
        
        # Create a transport request object to refresh the credentials.
        auth_req = google.auth.transport.requests.Request()
        
        # Refresh the credentials to ensure the token is valid.
        credentials.refresh(auth_req)
        
        # Return the access token.
        return credentials.token
    
    def generate_video(self, prompt: str, storage_uri: str, model: str = "veo-3.0-generate-preview", input_image: Optional[Dict] = None) -> dict:

        self.model_id = model
        url = f"{self.base_url}/projects/{self.project_id}/locations/{self.location}/publishers/google/models/{self.model_id}:predictLongRunning"
        headers = {
                "Authorization": f"Bearer {self._get_access_token()}", 
                "Content-Type": "application/json; charset=utf-8"
            }
        # Base instance with the text prompt
        instance = {
            "prompt": prompt,
        }
        
        # Add the image to the instance if it's provided
        if input_image:
            instance["image"] = input_image
            
        # Construct the full request body
        request_body = {
            "instances": [instance], 
                "parameters": {
                    "aspectRatio": "16:9", 
                    "durationSeconds": 8,
                    "storageUri": storage_uri
                
            }}
        response = requests.post(url, headers=headers, json=request_body)
        response.raise_for_status()
        return response.json()
    

    def poll_operation(self, operation_id: str) -> Dict:
        """
        Poll the status of a video generation operation.
        
        Args:
            operation_id: The operation ID from the generate_video response
            
        Returns:
            Dict: Operation status and results if complete
        """
        url = f"{self.base_url}/projects/{self.project_id}/locations/{self.location}/publishers/google/models/{self.model_id}:fetchPredictOperation"
        
        operation_name = f"projects/{self.project_id}/locations/{self.location}/publishers/google/models/{self.model_id}/operations/{operation_id}"
        request_body = {
            "operationName": operation_name
        }
        
        headers = {
            "Authorization": f"Bearer {self._get_access_token()}",
            "Content-Type": "application/json; charset=utf-8"
        }
        
        response = requests.post(url, headers=headers, json=request_body)
        return response.json()
    
    def wait_for_operation(self, operation_id: str, poll_interval: int = 10, max_attempts: int = 30) -> Dict:
        """
        Wait for a video generation operation to complete.
        
        Args:
            operation_id: The operation ID from the generate_video response
            poll_interval: Seconds to wait between polling attempts
            max_attempts: Maximum number of polling attempts
            
        Returns:
            Dict: Operation results once complete
            
        Raises:
            TimeoutError: If operation doesn't complete within the allowed attempts
        """
        for attempt in range(max_attempts):
            response = self.poll_operation(operation_id)
            
            if response.get("done", False):
                return response
            
            print(f"Operation still in progress. Waiting {poll_interval} seconds...")
            time.sleep(poll_interval)
        
        raise TimeoutError(f"Operation did not complete after {max_attempts} polling attempts")

# ==============================================================================
# SECTION 2: GEMINI TTS HELPER FUNCTIONS (From Your Reference)
# ==============================================================================
def parse_audio_mime_type(mime_type: str) -> dict[str, int | None]:
    """Parses bits per sample and rate from an audio MIME type string."""
    bits_per_sample = 16; rate = 24000
    parts = mime_type.split(";")
    for param in parts:
        param = param.strip()
        if param.lower().startswith("rate="):
            try: rate = int(param.split("=", 1)[1])
            except (ValueError, IndexError): pass
        elif param.startswith("audio/L"):
            try: bits_per_sample = int(param.split("L", 1)[1])
            except (ValueError, IndexError): pass
    return {"bits_per_sample": bits_per_sample, "rate": rate}

def convert_to_wav(audio_data: bytes, mime_type: str) -> bytes:
    """Generates a WAV file header for the given raw audio data."""
    params = parse_audio_mime_type(mime_type); bits_per_sample = params["bits_per_sample"]; sample_rate = params["rate"]
    num_channels = 1; data_size = len(audio_data); bytes_per_sample = bits_per_sample // 8
    block_align = num_channels * bytes_per_sample; byte_rate = sample_rate * block_align
    chunk_size = 36 + data_size
    header = struct.pack("<4sI4s4sIHHIIHH4sI", b"RIFF", chunk_size, b"WAVE", b"fmt ", 16, 1, num_channels, sample_rate, byte_rate, block_align, bits_per_sample, b"data", data_size)
    return header + audio_data

def save_binary_file(file_name, data):
    f = open(file_name, "wb")
    f.write(data)
    f.close()
    print(f"File saved to to: {file_name}")
    return file_name

def upload_audio_to_gcs(file_paths, storage_uri):
    """
    Uploads the generated audio files to Google Cloud Storage.

    Args:
        file_paths: List of local file paths of the audio files to upload.
        storage_uri: GCS URI where the files should be stored
                     (e.g., "gs://your-bucket/generated_voiceovers/").
    Returns:
        List of GCS URIs of the uploaded files.
    """
    try:
        from google.cloud import storage
    except ImportError:
        print("Error: Google Cloud Storage SDK not found. Install it using: pip install google-cloud-storage")
        return []

    if not storage_uri.startswith("gs://") or not storage_uri.endswith("/"):
        print("Invalid storage URI. It should start with 'gs://' and end with a '/' (e.g., 'gs://your-bucket/generated_voiceovers/')")
        return []

    bucket_name, folder_path = storage_uri[5:].split("/", 1)
    client = storage.Client()
    bucket = client.bucket(bucket_name)
    uploaded_uris = []

    
    if not os.path.exists(file_paths):
        print(f"Error: File not found: {file_paths}")
        
    blob = bucket.blob(f"{folder_path}{os.path.basename(file_paths)}")
    blob.upload_from_filename(file_paths)
    uploaded_uris.append(f"gs://{bucket_name}/{blob.name}")
    print(f"Uploaded {file_paths} to {uploaded_uris[-1]}")

    return uploaded_uris


# ==============================================================================
# SECTION 3: PIPELINE FUNCTIONS
# ==============================================================================

# --- Initialize Google Cloud Clients ---
vertexai.init(project=PROJECT_ID, location=LOCATION)
gemini_pro_model = GenerativeModel("gemini-2.5-pro")
storage_client = storage.Client()
veo_client = VeoApiClient(project_id=PROJECT_ID, location=LOCATION)


def segment_dialogue(full_dialogue: str) -> list:
    """
    ## CORRECTED FUNCTION ##
    Uses Gemini to break a long dialogue into 8-second segments.
    This version has robust parsing to handle conversational text and varied JSON structures.
    """
    print("1. Segmenting dialogue with Gemini...")
    
    prompt = f"""
    You are a script editor. Your task is to break the following long dialogue into smaller segments.
    Each segment should be a natural chunk of speech that would take approximately 7-8 seconds to say at a normal, clear pace.
    Return the output ONLY as a valid JSON list of strings. Do not include any other text, explanation, or markdown formatting.

    Here is the dialogue:
    ---
    {full_dialogue}
    ---
    """
    
    response = gemini_pro_model.generate_content(prompt)
    raw_text = response.text
    
    try:
        start_index = raw_text.find('[')
        end_index = raw_text.rfind(']')
        
        if start_index == -1 or end_index == -1:
            raise ValueError("Could not find a JSON list in the response.")
            
        json_text = raw_text[start_index : end_index + 1]
        parsed_json = json.loads(json_text)
        
        segments = []
        if isinstance(parsed_json, list) and parsed_json:
            if isinstance(parsed_json[0], str):
                segments = parsed_json
            elif isinstance(parsed_json[0], dict):
                for item in parsed_json:
                    segments.append(item.get('segment', ''))
        
        if not segments:
            raise ValueError("Parsed JSON was empty or in an unexpected format.")

        print(f"   Successfully segmented into {len(segments)} parts.")
        return segments
        
    except (json.JSONDecodeError, ValueError) as e:
        print(f"   ERROR: Failed to parse Gemini's response: {e}")
        print(f"   Raw response: {raw_text}")
        return []

def generate_tts_audio(text_segment: str, audio_styling_prompt: str, output_path: str) -> str:
    """
    ## MODIFIED FUNCTION ##
    Uses the google-genai library and then uses FFmpeg to correctly encode the raw
    audio data into a valid MP3 file that MoviePy can read.
    """
    print(f"2. Generating Gemini TTS audio for: '{text_segment[:30]}...'")
    if not os.environ.get("GEMINI_API_KEY"):
        raise ValueError("GEMINI_API_KEY environment variable not set.")

    model = "gemini-2.5-pro-preview-tts"

    client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY"))
    full_prompt = f"Audio Generation Guidelines: {audio_styling_prompt}\n\nScript to read:\n{text_segment}"
    contents = [types.Content(role="user", parts=[types.Part.from_text(text=full_prompt)])]
    generate_content_config = types.GenerateContentConfig(
        response_modalities=["audio"],
        speech_config=types.SpeechConfig(
            multi_speaker_voice_config=types.MultiSpeakerVoiceConfig(
                speaker_voice_configs=[
                    types.SpeakerVoiceConfig(speaker="Speaker 1", voice_config=types.VoiceConfig(prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name="Zephyr"))),
                    types.SpeakerVoiceConfig(speaker="Speaker 2", voice_config=types.VoiceConfig(prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name="Puck"))),
                ]
            )))

    final_audio_file_name = None
    api_error_message = ""
    file_index = 0
    print(model)
    for chunk in client.models.generate_content_stream(
        model=model,
        contents=contents,
        config=generate_content_config,
    ):
        if (
            chunk.candidates is None
            or chunk.candidates[0].content is None
            or chunk.candidates[0].content.parts is None
        ):
            continue
        if chunk.candidates[0].content.parts[0].inline_data and \
                chunk.candidates[0].content.parts[0].inline_data.data:
            file_name = f"temp_audio_{uuid.uuid4().hex}"  # Use a more robust naming scheme
            file_index += 1
            inline_data = chunk.candidates[0].content.parts[0].inline_data
            data_buffer = inline_data.data
            file_extension = mimetypes.guess_extension(inline_data.mime_type)
            if file_extension is None:
                file_extension = ".wav"
                data_buffer = convert_to_wav(inline_data.data, inline_data.mime_type)
            final_audio_file_name = save_binary_file(f"{output_path}{file_name}{file_extension}", data_buffer)


        else:
            # If we get a text chunk, it's likely an error message from the API.
            if chunk.text:
                api_error_message += chunk.text

    if not final_audio_file_name:
        error_details = "The API did not return any audio data."
        if api_error_message:
            error_details += f" The following message was received: '{api_error_message.strip()}'"
        raise RuntimeError(f"Failed to generate audio file for segment: '{text_segment}'\nDetails: {error_details}")

    return final_audio_file_name


def generate_veo_video(dialogue_segment: str, character_prompt: str, character_image_gcs_uri: Optional[str], output_gcs_uri: str, local_download_path: str):
    # This function remains the same
    veo_prompt = f"{character_prompt}, speaking the line: '{dialogue_segment}'"
    print(f"3. Starting Veo generation with prompt: '{veo_prompt[:60]}...'")
    
    # Prepare the image payload for the API call
    input_image_payload = None
    if character_image_gcs_uri:
        # Guess the MIME type from the file extension
        mime_type, _ = mimetypes.guess_type(character_image_gcs_uri)
        if mime_type:
            print(f"   Using character image from GCS: {character_image_gcs_uri}")
            input_image_payload = {
                "gcsUri": character_image_gcs_uri,
                "mimeType": mime_type
            }
        else:
            print(f"   WARNING: Could not determine MIME type for image URI. Skipping image.")

    # Start the generation job, passing the image payload
    start_response = veo_client.generate_video(
        prompt=veo_prompt,
        storage_uri=output_gcs_uri,
        input_image=input_image_payload
    )
    operation_name = start_response.get("name", "")
    if not operation_name:
        print("could not fetch operation name")
        return

    print(f"   Veo job started. Operation Name: {operation_name}")
    operation_id = operation_name.split("/")[-1]
    max_attempts = 30
    poll_interval = 10

    for attempt in range(max_attempts):
                    
        final_response = veo_client.poll_operation(operation_id)
        
        if final_response.get("done", False):
            break
        
        if attempt < max_attempts - 1:
            print(f"Still processing... Waiting {poll_interval} seconds")
            time.sleep(poll_interval)
        else:
            print("⚠️ Operation timeout - The video generation is still in progress but we've stopped waiting")
            print(f"You can check the status later with operation ID: {operation_id}")
                    

    try:            
        generated_gcs_uri = final_response['response']['videos'][0]['gcsUri']
        print(f"   Veo video generated at: {generated_gcs_uri}")
        bucket_name, blob_name = generated_gcs_uri.replace("gs://", "").split("/", 1)
        bucket = storage_client.bucket(bucket_name)
        blob = bucket.blob(blob_name)
        blob.download_to_filename(local_download_path)
        print("   Download complete.")
    except (KeyError, IndexError):
        print(f"   ERROR: Could not find GCS URI in the final operation response.\n   Full response: {final_response}")

def replace_video_audio(video_path: str, audio_path: str, output_path: str):
    # This function remains the same
    print("4. Replacing video audio...")
    video_clip = mp.VideoFileClip(video_path) 
    new_audio_clip = mp.AudioFileClip(audio_path)
    # Check if the video is longer than the new audio
    if video_clip.duration > new_audio_clip.duration:
        print(f"   Video ({video_clip.duration:.2f}s) is longer than audio ({new_audio_clip.duration:.2f}s). Speeding up video.")
        # Calculate the required speed factor
        speed_factor = video_clip.duration / new_audio_clip.duration
        # Apply the speed effect to the video track
        final_video_track = video_clip.fx(vfx.speedx, speed_factor)
    else:
        # If audio is longer, trim it to match the video
        new_audio_clip = new_audio_clip.set_duration(video_clip.duration)
        final_video_track = video_clip

    # Set the new audio on the (potentially sped-up) video track
    final_clip = final_video_track.set_audio(new_audio_clip)
    
    # --- END NEW LOGIC ---

    final_clip.write_videofile(output_path, codec="libx264", audio_codec="aac", logger=None)
    
    # It's good practice to close all clips
    video_clip.close()
    new_audio_clip.close()
    if 'final_video_track' in locals():
        final_video_track.close()
    final_clip.close()
    print(f"   Audio replaced video saved to {output_path}")

def dialogue_to_video_pipeline(full_dialogue: str, character_description: str, audio_styling_description: str, character_image_gcs_uri: Optional[str] = None):
    """The main pipeline orchestrator."""
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    dialogue_segments = segment_dialogue(full_dialogue)
    if not dialogue_segments:
        print("Pipeline stopped.")
        return

    final_clips = []

    for i, segment_data in enumerate(dialogue_segments):
        print(f"\n--- Processing Segment {i+1}/{len(dialogue_segments)} ---")
        
        # Handle cases where Gemini returns a list of strings or a list of dicts
        segment_text = ""
        if isinstance(segment_data, str):
            segment_text = segment_data
        elif isinstance(segment_data, dict):
            # If it's a dict, find the first string value and use that as the text
            segment_text = next((v for v in segment_data.values() if isinstance(v, str)), "")

        if not segment_text:
            print(f"   ERROR: Could not extract valid text from segment: {segment_data}")
            continue

        base_filename = f"segment_{i+1}"
        tts_audio_path = os.path.join(OUTPUT_DIR, f"{base_filename}")
        veo_local_path = os.path.join(OUTPUT_DIR, f"{base_filename}_veo.mp4")
        final_video_path = os.path.join(OUTPUT_DIR, f"{base_filename}_final.mp4")
        veo_output_uri = f"gs://{VEO_OUTPUT_GCS_BUCKET}/veo_generated_videos/{base_filename}/"
        
        audio_file_name = generate_tts_audio(segment_text, audio_styling_description, tts_audio_path)
        generate_veo_video(segment_text, character_description, character_image_gcs_uri, veo_output_uri, veo_local_path)
        replace_video_audio(veo_local_path, audio_file_name, final_video_path)
        final_clips.append(final_video_path)

    # Concatenate all clips into one final video
    if final_clips:
        print("\nConcatenating final clips...")
        
        # Load all video clips
        video_clips = [mp.VideoFileClip(clip) for clip in final_clips]
        
        # Concatenate the video clips
        final_video = mp.concatenate_videoclips(video_clips, method="compose")
        
        # Define the final output path
        final_output_path = os.path.join(OUTPUT_DIR, "final_output.mp4")
        
        # Write the final video file
        final_video.write_videofile(final_output_path, codec="libx264", audio_codec="aac", logger=None)
        print(f"✅ Full pipeline completed! Final video saved to {final_output_path}")


# --- Example Usage ---
if __name__ == "__main__":
    long_dialogue_script = """
    Your current credit score is an impressive 796. Indicating a strong credit profile. Notably, you have a green payment history with no missed payments in the last 12 months which is a significant positive. Additionally, you maintain a good mix of credit types, including both secured and unsecured loans. Which further enhances your credit worthiness. However, there are a few areas that could be impacting, your score negatively. Mostly you have a high current balance on personal loans. With a combined total of 1663203, rupees across multiple active personal loans, which exceeds the 1500000 rupees threshold is could raise concerns for lenders regarding your debt management. For the more, you have multiple active personal loans, three in total, which can also be viewed unfavorably as it may indicate. Over-leveraged to improve your credit score. It is crucial to continue making timely payments as you have been doing and consider strategies to reduce your personal loan balances paying down. These loans will not only lower your current balance but also improve
    Overall credit, utilization ratio. Additionally, if possible, consolidating your loans, or refinancing to lower interest rates could help manage your dad more effectively, keep up the excellent payment Behavior as it is the most impactful factor in maintaining and improving your credit score.
    """
    character = "A professional and confident male, speaking directly to the camera"
    # New prompt to guide the style of the generated voices
    audio_styling = "Speaker 1 has an energetic manly, and enthusiastic Indian male masculine voice. Keep the audio 8 secs long"

    CHARACTER_IMAGE_GCS_URI = "gs://veo_exps_prod/CRED_exps/character_images/indian_male.jpg" 
    
    dialogue_to_video_pipeline(long_dialogue_script, character, audio_styling, CHARACTER_IMAGE_GCS_URI)