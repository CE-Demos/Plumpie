import os
import subprocess
import tempfile
import shutil
from google.cloud import speech
from google.cloud import storage

def transcription_pipeline(source_gcs_uri: str, wav_gcs_folder: str, txt_gcs_folder: str):
    """
    Runs a full pipeline to download, convert, transcribe, and upload results.

    Args:
        source_gcs_uri (str): The GCS URI of the source audio file.
        wav_gcs_folder (str): The folder within the GCS bucket to upload the intermediate WAV file.
        txt_gcs_folder (str): The folder within the GCS bucket to upload the final TXT transcript.
    """
    # Create a temporary local directory for processing
    temp_dir = tempfile.mkdtemp()
    print(f"📁 Created temporary directory: {temp_dir}")

    try:
        # --- 1. Download source audio from GCS ---
        print(f"⬇️ Step 1: Downloading {source_gcs_uri}...")
        storage_client = storage.Client()
        
        # Parse the GCS URI to get bucket name and file path
        if not source_gcs_uri.startswith("gs://"):
            raise ValueError("Invalid GCS URI. It must start with 'gs://'")
        bucket_name, blob_name = source_gcs_uri.replace("gs://", "").split("/", 1)
        
        bucket = storage_client.bucket(bucket_name)
        source_blob = bucket.blob(blob_name)
        
        original_filename = os.path.basename(blob_name)
        local_audio_path = os.path.join(temp_dir, original_filename)
        source_blob.download_to_filename(local_audio_path)
        print(f"   Downloaded to {local_audio_path}")

        # --- 2. Convert audio to WAV locally ---
        print("⚙️ Step 2: Converting to WAV format...")
        wav_filename = os.path.splitext(original_filename)[0] + ".wav"
        local_wav_path = os.path.join(temp_dir, wav_filename)
        
        command = ['ffmpeg', '-i', local_audio_path, '-ar', '16000', '-ac', '1', local_wav_path]
        subprocess.run(command, check=True, capture_output=True)
        print(f"   Converted to {local_wav_path}")

        # --- 3. Upload converted WAV file to GCS ---
        print(f"⬆️ Step 3: Uploading {wav_filename} to GCS folder '{wav_gcs_folder}'...")
        wav_blob_path = os.path.join(wav_gcs_folder, wav_filename)
        wav_blob = bucket.blob(wav_blob_path)
        wav_blob.upload_from_filename(local_wav_path)
        wav_gcs_uri = f"gs://{bucket_name}/{wav_blob_path}"
        print(f"   Uploaded to {wav_gcs_uri}")

        # --- 4. Transcribe the WAV file ---
        print("🎙️ Step 4: Transcribing audio...")
        speech_client = speech.SpeechClient()
        audio = speech.RecognitionAudio(uri=wav_gcs_uri)
        config = speech.RecognitionConfig(
            encoding=speech.RecognitionConfig.AudioEncoding.LINEAR16,
            sample_rate_hertz=16000,
            language_code="en-US",
            enable_automatic_punctuation=True,
        )
        
        operation = speech_client.long_running_recognize(config=config, audio=audio)
        response = operation.result(timeout=300)
        
        transcript = "".join(result.alternatives[0].transcript + "\n" for result in response.results)
        print("   Transcription successful.")

        # --- 5. Save transcript to a local .txt file ---
        print("📝 Step 5: Saving transcript to local .txt file...")
        txt_filename = os.path.splitext(original_filename)[0] + ".txt"
        local_txt_path = os.path.join(temp_dir, txt_filename)
        
        with open(local_txt_path, 'w') as f:
            f.write(transcript)
        print(f"   Saved to {local_txt_path}")

        # --- 6. Upload .txt transcript to GCS ---
        print(f"⬆️ Step 6: Uploading {txt_filename} to GCS folder '{txt_gcs_folder}'...")
        txt_blob_path = os.path.join(txt_gcs_folder, txt_filename)
        txt_blob = bucket.blob(txt_blob_path)
        txt_blob.upload_from_filename(local_txt_path)
        print(f"   Uploaded to gs://{bucket_name}/{txt_blob_path}")

        print("\n✅ Pipeline completed successfully!")

    except FileNotFoundError:
        print("❌ ERROR: `ffmpeg` not found. Please install ffmpeg on your system.")
    except Exception as e:
        print(f"❌ An error occurred during the pipeline: {e}")
    finally:
        # --- 7. Clean up local temporary files ---
        print(f"🗑️ Cleaning up temporary directory: {temp_dir}")
        shutil.rmtree(temp_dir)


# --- Example Usage ---
if __name__ == "__main__":
    # --- ⚙️  Configuration ---
    # 1. The FULL GCS URI of the source audio file.
    SOURCE_GCS_URI = "gs://veo_exps_prod/CRED_exps/audios-to-transcribe/credit_score_audio.mp3"
    
    # 2. The destination folder in the SAME bucket for the converted WAV file.
    WAV_OUTPUT_FOLDER = "CRED_exps/converted-wavs"

    # 3. The destination folder in the SAME bucket for the final text transcript.
    TXT_OUTPUT_FOLDER = "CRED_exps/transcripts"
    
    # Run the full pipeline
    transcription_pipeline(SOURCE_GCS_URI, WAV_OUTPUT_FOLDER, TXT_OUTPUT_FOLDER)