# video_processing.py
import os
import tempfile
import shutil
import subprocess
import moviepy.editor as mp
from moviepy.editor import VideoFileClip
from google.cloud import speech
from google.cloud import storage


def _download_if_gcs(source_path, temp_dir):
    """Helper function to download a GCS file and return its local path."""
    if source_path.startswith("gs://"):
        storage_client = storage.Client()
        bucket_name, blob_name = source_path.replace("gs://", "").split("/", 1)
        bucket = storage_client.bucket(bucket_name)
        source_blob = bucket.blob(blob_name)
        
        local_path = os.path.join(temp_dir, os.path.basename(blob_name))
        source_blob.download_to_filename(local_path)
        return local_path
    return source_path # It's already a local path

# ==============================================================================
# SECTION 1: AUDIO TRANSCRIPTION FUNCTIONS
# =============================================================================


def run_transcription_pipeline(source_path: str, bucket_name: str, folder_path: str) -> tuple[str | None, str | None]:
    """
    A unified pipeline that handles both local file paths and GCS URIs.

    Args:
        source_path (str): The path to the local audio file OR the GCS URI.
        bucket_name (str): The GCS bucket name for processing.
        folder_path (str): The GCS folder path to store the final transcript.
    Returns:
        A tuple containing (transcript_text, error_message).
    """
    is_gcs_uri = source_path.startswith("gs://")
    temp_dir = tempfile.mkdtemp()
    print(f"📁 Created temporary directory: {temp_dir}")
    
    transcript_gcs_folder = folder_path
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
        return None, "ERROR: `ffmpeg` not found. Please install ffmpeg on your system."
    except subprocess.CalledProcessError as e:
        return None, f"ERROR: ffmpeg failed to convert the file.\nffmpeg stderr: {e.stderr}"
    except Exception as e:
        return None, f"ERROR: An error occurred during the pipeline: {e}"
    finally:
        print(f"🗑️ Cleaning up temporary directory: {temp_dir}")
        shutil.rmtree(temp_dir)
        
    return full_transcript, None


def extract_and_upload_last_frame(source_path: str, bucket_name: str, output_gcs_folder: str):
    """
    Handles the pipeline for extracting the last frame from a video using ffmpeg.

    Returns:
        A tuple containing (image_bytes, gcs_image_path, error_message).
    """
    is_gcs_uri = source_path.startswith("gs://")
    temp_dir = tempfile.mkdtemp()

    try:
        local_video_path = ""
        original_filename = ""
        storage_client = storage.Client()

        if is_gcs_uri:
            bucket_name_from_uri, blob_name = source_path.replace("gs://", "").split("/", 1)
            bucket = storage_client.bucket(bucket_name_from_uri)
            source_blob = bucket.blob(blob_name)
            original_filename = os.path.basename(blob_name)
            local_video_path = os.path.join(temp_dir, original_filename)
            source_blob.download_to_filename(local_video_path)
        else:
            local_video_path = source_path
            original_filename = os.path.basename(local_video_path)

        image_filename = os.path.splitext(original_filename)[0] + "_last_frame.jpg"
        local_image_path = os.path.join(temp_dir, image_filename)

        # Use ffmpeg to extract the last frame. This is more robust than moviepy.
        command = [
            'ffmpeg', '-v', 'error', '-sseof', '-1', '-i', local_video_path,
            '-update', '1', '-q:v', '2', '-vframes', '1', local_image_path
        ]
        result = subprocess.run(command, capture_output=True, text=True)

        if result.returncode != 0:
            # If seeking from the end fails, try extracting the first frame as a fallback.
            command_fallback = [
                'ffmpeg', '-v', 'error', '-i', local_video_path,
                '-vframes', '1', '-q:v', '2', local_image_path
            ]
            result = subprocess.run(command_fallback, capture_output=True, text=True)
            if result.returncode != 0:
                # If both attempts fail, raise an error with ffmpeg's output.
                raise Exception(f"ffmpeg failed to extract a frame. Stderr: {result.stderr}")

        bucket = storage_client.bucket(bucket_name)
        image_blob_path = os.path.join(output_gcs_folder, image_filename)
        blob = bucket.blob(image_blob_path)
        blob.upload_from_filename(local_image_path)
        gcs_image_path = f"gs://{bucket_name}/{image_blob_path}"

        # Read the image into memory to return it, then the temp dir can be cleaned up.
        with open(local_image_path, 'rb') as f:
            image_bytes = f.read()

        return image_bytes, gcs_image_path, None
    except FileNotFoundError:
        return None, None, "ERROR: `ffmpeg` not found. Please ensure it is installed and in your system's PATH."
    except Exception as e:
        return None, None, f"ERROR: An error occurred: {e}"
    finally:
        # Clean up the entire temporary directory and its contents.
        shutil.rmtree(temp_dir)


def replace_video_audio(video_source: str, audio_source: str, bucket_name: str, output_gcs_folder: str):
    """
    Replaces the audio of a video, uploads the result to GCS, and returns the
    video content as bytes for display.
    """
    temp_dir = tempfile.mkdtemp()
    try:
        # Download both files if they are GCS URIs
        local_video_path = _download_if_gcs(video_source, temp_dir)
        local_audio_path = _download_if_gcs(audio_source, temp_dir)

        # Perform the audio replacement with MoviePy
        print("Replacing audio...")
        video_clip = mp.VideoFileClip(local_video_path)
        new_audio_clip = mp.AudioFileClip(local_audio_path)
        final_clip = video_clip.set_audio(new_audio_clip)
        final_clip.duration = video_clip.duration

        # Write the final video to a local temporary file
        output_filename = "audio_replaced_" + os.path.basename(local_video_path)
        local_output_path = os.path.join(temp_dir, output_filename)
        final_clip.write_videofile(local_output_path, codec="libx264", audio_codec="aac")
        
        video_clip.close()
        new_audio_clip.close()
        final_clip.close()

        # Upload the final video to GCS
        print(f"Uploading final video to GCS folder '{output_gcs_folder}'...")
        storage_client = storage.Client()
        bucket = storage_client.bucket(bucket_name)
        final_blob_path = os.path.join(output_gcs_folder, output_filename)
        blob = bucket.blob(final_blob_path)
        blob.upload_from_filename(local_output_path)
        gcs_output_path = f"gs://{bucket_name}/{final_blob_path}"

        # Read the final video into memory as bytes before the temp dir is deleted.
        with open(local_output_path, 'rb') as f:
            video_bytes = f.read()

        return video_bytes, gcs_output_path, None
    except Exception as e:
        return None, None, f"ERROR: An error occurred: {e}"
    finally:
        shutil.rmtree(temp_dir)