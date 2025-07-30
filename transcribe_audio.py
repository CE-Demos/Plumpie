from google.cloud import speech

def transcribe_gcs_audio(gcs_uri: str, language_code: str = "en-US") -> str:
    """
    Transcribes a long audio file from Google Cloud Storage.

    Args:
        gcs_uri (str): The GCS URI of the audio file to transcribe. 
                       (e.g., "gs://your-bucket-name/your-audio-file.mp3")
        language_code (str): The language of the audio. (e.g., "en-US")

    Returns:
        str: The full transcribed text.
    """
    print(f"Starting transcription for audio at: {gcs_uri}")

    # 1. Instantiate a client
    client = speech.SpeechClient()

    # 2. Define the audio source
    audio = speech.RecognitionAudio(uri=gcs_uri)

    # 3. Configure the recognition request
    # For a list of supported languages, see:
    # https://cloud.google.com/speech-to-text/docs/languages
    config = speech.RecognitionConfig(
        # encoding can often be omitted if the file has a standard header
        # encoding=speech.RecognitionConfig.AudioEncoding.MP3,
        language_code=language_code,
        enable_automatic_punctuation=True, # Adds punctuation automatically
    )

    # 4. Start the long-running recognition job
    operation = client.long_running_recognize(config=config, audio=audio)

    print("Waiting for the transcription operation to complete...")
    # The operation.result() call will block until the job is done.
    # You can adjust the timeout as needed (in seconds).
    response = operation.result(timeout=180)

    # 5. Process and assemble the final transcript
    full_transcript = ""
    for result in response.results:
        # The first alternative is the most likely transcription.
        full_transcript += result.alternatives[0].transcript + "\n"
    
    return full_transcript

# --- Example Usage ---
if __name__ == "__main__":
    # IMPORTANT: Replace this with the GCS URI of your audio file.
    GCS_AUDIO_PATH = "gs://your-bucket-name/your-audio-file.mp3"
    
    try:
        transcribed_text = transcribe_gcs_audio(GCS_AUDIO_PATH)
        
        if transcribed_text:
            print("\n--- ✅ Transcription Complete ---")
            print(transcribed_text)
        else:
            print("No transcription result received. The audio might be silent or in an unsupported format.")

    except Exception as e:
        print(f"❌ An error occurred: {e}")