# pipeline.py
import os
import subprocess
import tempfile
import shutil
from google.cloud import speech
from google.cloud import storage

def run_transcription_pipeline(source_path: str, bucket_name: str) -> str:
    """
    A unified pipeline that handles both local file paths and GCS URIs.

    Args:
        source_path (str): The path to the local audio file OR the GCS URI.
        bucket_name (str): The GCS bucket name for processing.

    Returns:
        str: The full transcribed text.
    """
    is_gcs_uri = source_path.startswith("gs://")
    temp_dir = tempfile.mkdtemp()
    print(f"📁 Created temporary directory: {temp_dir}")
    
    transcript_gcs_folder = "CRED_exps/transcripts"
    local_audio_path = ""
    original_filename = ""
    full_transcript = ""

    try:
        if is_gcs_uri:
            # If input is a GCS URI, download it first
            print(f"⬇️ Downloading from GCS: {source_path}...")
            storage_client = storage.Client()
            bucket_name_from_uri, blob_name = source_path.replace("gs://", "").split("/", 1)
            bucket = storage_client.bucket(bucket_name_from_uri)
            source_blob = bucket.blob(blob_name)
            original_filename = os.path.basename(blob_name)
            local_audio_path = os.path.join(temp_dir, original_filename)
            source_blob.download_to_filename(local_audio_path)
        else:
            # If input is a local file path
            local_audio_path = source_path
            original_filename = os.path.basename(local_audio_path)

        # --- Shared Workflow Starts Here ---
        
        # 1. Convert audio to a standard WAV format
        print("⚙️ Converting to WAV format...")
        wav_filename = os.path.splitext(original_filename)[0] + ".wav"
        local_wav_path = os.path.join(temp_dir, wav_filename)
        command = ['ffmpeg', '-i', local_audio_path, '-ar', '16000', '-ac', '1', local_wav_path]
        subprocess.run(command, check=True, capture_output=True, text=True)
        print(f"   Successfully converted to {local_wav_path}")

        # 2. Upload the WAV file to GCS for processing
        print(f"⬆️ Uploading {wav_filename} to GCS bucket '{bucket_name}'...")
        storage_client = storage.Client()
        bucket = storage_client.bucket(bucket_name)
        # Place converted files in a 'processed-wavs' folder for organization
        wav_blob_path = f"CRED_exps/processed-wavs/{wav_filename}"
        blob = bucket.blob(wav_blob_path)
        blob.upload_from_filename(local_wav_path)
        gcs_uri = f"gs://{bucket_name}/{wav_blob_path}"
        print(f"   File uploaded to {gcs_uri}")

        # 3. Transcribe the WAV file
        print("🎙️ Transcribing audio...")
        speech_client = speech.SpeechClient()
        audio = speech.RecognitionAudio(uri=gcs_uri)
        config = speech.RecognitionConfig(
            encoding=speech.RecognitionConfig.AudioEncoding.LINEAR16,
            sample_rate_hertz=16000,
            language_code="en-US",
            enable_automatic_punctuation=True,
        )
        operation = speech_client.long_running_recognize(config=config, audio=audio)
        response = operation.result(timeout=300)
        full_transcript = "".join(result.alternatives[0].transcript + "\n" for result in response.results)
        print("   Transcription successful.")

        # 4. Save transcript to a local .txt file
        if full_transcript:
            print("📝 Saving transcript to local .txt file...")
            txt_filename = os.path.splitext(original_filename)[0] + ".txt"
            local_txt_path = os.path.join(temp_dir, txt_filename)
            
            with open(local_txt_path, 'w') as f:
                f.write(full_transcript)
            print(f"   Saved to {local_txt_path}")

            # 5. Upload .txt transcript to GCS
            print(f"⬆️ Uploading {txt_filename} to GCS folder '{transcript_gcs_folder}'...")
            txt_blob_path = os.path.join(transcript_gcs_folder, txt_filename)
            txt_blob = bucket.blob(txt_blob_path)
            txt_blob.upload_from_filename(local_txt_path)
            print(f"   Uploaded to gs://{bucket_name}/{txt_blob_path}")

    except FileNotFoundError:
        return "ERROR: `ffmpeg` not found. Please install ffmpeg on your system."
    except subprocess.CalledProcessError as e:
        return f"ERROR: ffmpeg failed to convert the file.\nffmpeg stderr: {e.stderr}"
    except Exception as e:
        return f"ERROR: An error occurred during the pipeline: {e}"
    finally:
        print(f"🗑️ Cleaning up temporary directory: {temp_dir}")
        shutil.rmtree(temp_dir)
        
    return full_transcript