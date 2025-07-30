# app.py
import streamlit as st
import os
import tempfile
from media_processing import run_transcription_pipeline, extract_and_upload_last_frame, replace_video_audio

# --- ⚙️ Configuration ---
GCS_BUCKET_NAME = "veo_exps_prod"
TRANSCRIPT_OUTPUT_FOLDER = "CRED_exps/transcripts"
FRAME_OUTPUT_FOLDER = "CRED_exps/last-frames"
REPLACED_AUDIO_FOLDER = "CRED_exps/audio-replaced-videos"


# --- Reusable UI Widget ---
def source_input_widget(media_type: str, file_types: list, key_prefix: str):
    """Creates a reusable widget for selecting a local file or GCS URI."""
    source_path = None
    input_method = st.radio(
        f"Choose {media_type} source:",
        ("Upload Local File", "Use GCS URI"),
        horizontal=True,
        key=f"{key_prefix}_input_method"
    )
    if input_method == "Upload Local File":
        uploaded_file = st.file_uploader(
            f"Choose a local {media_type} file...",
            type=file_types,
            key=f"{key_prefix}_uploader"
        )
        if uploaded_file:
            # Save to a temp file to get a stable path for processing
            with tempfile.NamedTemporaryFile(delete=False, suffix=f"_{uploaded_file.name}") as tmp_file:
                tmp_file.write(uploaded_file.getvalue())
                source_path = tmp_file.name
    else:
        gcs_uri = st.text_input(
            f"Enter the GCS URI for the {media_type}:",
            placeholder=f"gs://your-bucket/your-{media_type}.mp4",
            key=f"{key_prefix}_gcs_uri"
        )
        if gcs_uri and gcs_uri.startswith("gs://"):
            source_path = gcs_uri
    return source_path

# --- Streamlit UI Definition ---
st.set_page_config(layout="wide")
st.title("🎬 Media Processing Suite")

# --- UI TABS ---
tab1, tab2, tab3 = st.tabs(["Audio Transcription", "Last Frame Extractor", "Audio Replacement"])

# --- TAB 1: AUDIO TRANSCRIPTION ---
with tab1:
    st.header("🎙️ Audio Transcription Tool")
    st.markdown("This tool uses Google's Speech-to-Text API. The final transcript will be saved to your GCS bucket.")
    
    transcribe_input_method = st.radio("Choose Input Method", ("Upload a Local File", "Use GCS URI"), horizontal=True, key="transcribe_input")

    transcribe_source = None
    if transcribe_input_method == "Upload a Local File":
        transcribe_uploaded_file = st.file_uploader("Choose an audio file...", type=['mp3', 'wav', 'm4a', 'flac'], key="audio_uploader")
        if transcribe_uploaded_file:
            with tempfile.NamedTemporaryFile(delete=False, suffix=f"_{transcribe_uploaded_file.name}") as tmp_file:
                tmp_file.write(transcribe_uploaded_file.getvalue())
                transcribe_source = tmp_file.name
    else:
        transcribe_gcs_uri = st.text_input("Enter the GCS URI of your audio file:", placeholder="gs://your-bucket/your-audio.mp3", key="audio_gcs")
        if transcribe_gcs_uri:
            transcribe_source = transcribe_gcs_uri
            
    if st.button("Transcribe Audio", type="primary", key="transcribe_btn"):
        if not transcribe_source:
            st.warning("Please upload a file or enter a GCS URI.")
        else:
            with st.spinner("Transcription in progress... This may take a few minutes."):
                result_text, error = run_transcription_pipeline(transcribe_source, GCS_BUCKET_NAME, TRANSCRIPT_OUTPUT_FOLDER)
            
            if error:
                st.error(error)
            elif result_text is not None:
                st.subheader("Transcription Result:")
                st.text_area(label="The following text has also been saved to your GCS bucket.", value=result_text, height=400, key="transcript_output")
            
            if not transcribe_source.startswith("gs://") and os.path.exists(transcribe_source):
                os.remove(transcribe_source)

# --- TAB 2: LAST FRAME EXTRACTOR ---
with tab2:
    st.header("🖼️ Last Frame Extractor")
    st.markdown("Upload a video or provide a GCS URI to extract its final frame. The image will be saved to your GCS bucket.")

    frame_input_method = st.radio("Choose Input Method", ("Upload a Local File", "Use GCS URI"), horizontal=True, key="frame_input")
    
    frame_source = None
    if frame_input_method == "Upload a Local File":
        frame_uploaded_file = st.file_uploader("Choose a video file...", type=['mp4', 'mov', 'avi'], key="video_uploader")
        if frame_uploaded_file:
            temp_dir = tempfile.gettempdir()
            temp_path = os.path.join(temp_dir, frame_uploaded_file.name)

            with open(temp_path, "wb") as f:
                f.write(frame_uploaded_file.getvalue())
                
            frame_source = temp_path
    else:
        frame_gcs_uri = st.text_input("Enter the GCS URI of your video file:", placeholder="gs://your-bucket/your-video.mp4", key="video_gcs")
        if frame_gcs_uri:
            frame_source = frame_gcs_uri
            
    if st.button("Get Last Frame", type="primary", key="frame_btn"):
        if not frame_source:
            st.warning("Please upload a video file or enter a GCS URI.")
        else:
            with st.spinner("Processing video and extracting frame..."):
                frame_bytes, gcs_frame_path, error = extract_and_upload_last_frame(frame_source, GCS_BUCKET_NAME, FRAME_OUTPUT_FOLDER)
            
            if error:
                st.error(error)
            elif frame_bytes and gcs_frame_path:
                st.success(f"Frame successfully uploaded to: {gcs_frame_path}")
                st.image(frame_bytes, caption="Extracted Last Frame")
            
            if not frame_source.startswith("gs://") and os.path.exists(frame_source):
                os.remove(frame_source)

# --- TAB 3: AUDIO REPLACEMENT ---
with tab3:
    st.header("🎼 Audio Replacement Tool")
    st.markdown("Replace the audio track of a video with a new one.")
    
    col1, col2 = st.columns(2)
    with col1:
        st.subheader("1. Provide the Video")
        video_source_path = source_input_widget("video", ['mp4', 'mov'], "video_replace")

    with col2:
        st.subheader("2. Provide the New Audio")
        audio_source_path = source_input_widget("audio", ['mp3', 'wav'], "audio_replace")

    if st.button("Replace Audio", type="primary", key="replace_audio_btn", use_container_width=True):
        if not video_source_path or not audio_source_path:
            st.warning("Please provide both a video and an audio source.")
        else:
            with st.spinner("Replacing audio and uploading... This may take a while."):
                video_bytes, gcs_vid, error = replace_video_audio(video_source_path, audio_source_path, GCS_BUCKET_NAME, REPLACED_AUDIO_FOLDER)

            if error: st.error(error)
            elif video_bytes and gcs_vid:
                st.success(f"Final video uploaded to: {gcs_vid}")
                st.subheader("Preview of Final Video")
                st.video(video_bytes)

            # Clean up temporary local files
            if video_source_path and not video_source_path.startswith("gs://") and os.path.exists(video_source_path):
                os.remove(video_source_path)
            if audio_source_path and not audio_source_path.startswith("gs://") and os.path.exists(audio_source_path):
                os.remove(audio_source_path)