# streamlit app.py
import streamlit as st
import os
import tempfile
# from pipeline import run_transcription_pipeline, 
from media_processing import run_transcription_pipeline, extract_and_upload_last_frame # Import the backend logic

# --- Configuration ---
# IMPORTANT: Replace with the name of a GCS bucket you can write to.
GCS_BUCKET_NAME = "veo_exps_prod" 
TRANSCRIPT_OUTPUT_FOLDER = "CRED_exps/transcripts"
FRAME_OUTPUT_FOLDER = "CRED_exps/last-frames"

# --- Streamlit UI Definition ---
# st.set_page_config(layout="wide")
# st.title("🎙️ Audio Transcription Tool")
# st.markdown("This tool uses Google's Speech-to-Text API to transcribe audio files. You can either upload a local file or provide a GCS URI.")

# # --- Input Selection ---
# input_method = st.radio(
#     "Choose your input method:",
#     ("Upload a Local File", "Use GCS URI"),
#     horizontal=True
# )

# # --- UI based on selection ---
# uploaded_file = None
# gcs_uri = ""

# if input_method == "Upload a Local File":
#     uploaded_file = st.file_uploader(
#         "Choose an audio file...", 
#         type=['mp3', 'wav', 'm4a', 'flac']
#     )
# else:
#     gcs_uri = st.text_input(
#         "Enter the GCS URI of your audio file:",
#         placeholder="gs://your-bucket/your-audio.mp3"
#     )

# # --- Transcription Button and Output ---
# if st.button("Transcribe Audio", type="primary"):
#     source_to_process = None
    
#     if uploaded_file:
#         # Save the uploaded file to a temporary location so our pipeline can use it
#         with tempfile.NamedTemporaryFile(delete=False, suffix=f"_{uploaded_file.name}") as tmp_file:
#             tmp_file.write(uploaded_file.getvalue())
#             source_to_process = tmp_file.name
            
#     elif gcs_uri:
#         if gcs_uri.startswith("gs://"):
#             source_to_process = gcs_uri
#         else:
#             st.error("Invalid GCS URI. It must start with 'gs://'")
#     else:
#         st.warning("Please upload a file or enter a GCS URI.")

#     if source_to_process:
#         with st.spinner("Transcription in progress... This may take a few minutes for long audio files."):
#             result_text = run_transcription_pipeline(source_to_process, GCS_BUCKET_NAME)
            
#             # If the source was a temporary local file, clean it up
#             if not source_to_process.startswith("gs://") and os.path.exists(source_to_process):
#                 os.remove(source_to_process)
        
#         st.subheader("Transcription Result:")
#         st.text_area(label="---", value=result_text, height=400)


# # app.py
# import streamlit as st
# import os
# import tempfile
# from media_processing import render_timeline, run_transcription_pipeline

# # --- Page Configuration ---
# st.set_page_config(layout="wide", page_title="Media Suite")
# st.title("🎬 All-in-One Media Suite")

# # --- Initialize Session State for Video Editor ---
# if 'media_bin' not in st.session_state: st.session_state.media_bin = []
# if 'timeline' not in st.session_state: st.session_state.timeline = []
# if 'selected_clip_index' not in st.session_state: st.session_state.selected_clip_index = None

# # --- UI TABS ---
# editor_tab, transcriber_tab = st.tabs(["Video Editor", "Audio Transcription"])


# # ==============================================================================
# # TAB 1: VIDEO EDITOR
# # ==============================================================================
# with editor_tab:
#     st.header("Premiere Pro Style Video Editor")
    
#     # --- Sidebar for Video Editor ---
#     with st.sidebar:
#         st.header("Media Bin")
#         uploaded_files = st.file_uploader(
#             "Upload your video clips",
#             accept_multiple_files=True,
#             type=['mp4', 'mov', 'avi'],
#             key="video_uploader"
#         )
#         if uploaded_files:
#             for uploaded_file in uploaded_files:
#                 if not any(d['name'] == uploaded_file.name for d in st.session_state.media_bin):
#                     temp_dir = tempfile.gettempdir()
#                     path = os.path.join(temp_dir, uploaded_file.name)
#                     with open(path, "wb") as f: f.write(uploaded_file.getbuffer())
#                     st.session_state.media_bin.append({'name': uploaded_file.name, 'path': path})

#         if st.session_state.media_bin:
#             st.subheader("Your Clips")
#             for i, media_file in enumerate(st.session_state.media_bin):
#                 st.write(media_file['name'])
#                 if st.button(f"Add to Timeline", key=f"add_{i}"):
#                     st.session_state.timeline.append({'name': media_file['name'], 'path': media_file['path'], 'trim_start': 0.0, 'trim_end': 0.0, 'effects': {}})
#                     st.rerun()

#         st.header("Effects Control Panel")
#         if st.session_state.selected_clip_index is not None:
#             idx = st.session_state.selected_clip_index
#             clip_data = st.session_state.timeline[idx]
#             st.subheader(f"Editing: {clip_data['name']}")
#             start_time = st.number_input("Trim Start (s)", value=clip_data['trim_start'], key=f"start_{idx}")
#             end_time = st.number_input("Trim End (s) - 0 for full duration", value=clip_data['trim_end'], key=f"end_{idx}")
#             fade_in = st.slider("Fade In (s)", 0.0, 5.0, clip_data['effects'].get('fade_in', 0.0), key=f"fin_{idx}")
#             fade_out = st.slider("Fade Out (s)", 0.0, 5.0, clip_data['effects'].get('fade_out', 0.0), key=f"fout_{idx}")
#             grayscale = st.checkbox("Grayscale", value=clip_data['effects'].get('grayscale', False), key=f"gray_{idx}")
#             if st.button("Apply Changes", key=f"apply_{idx}"):
#                 st.session_state.timeline[idx]['trim_start'] = start_time
#                 st.session_state.timeline[idx]['trim_end'] = end_time
#                 st.session_state.timeline[idx]['effects'] = {'fade_in': fade_in, 'fade_out': fade_out, 'grayscale': grayscale}
#                 st.session_state.selected_clip_index = None
#                 st.rerun()
#         else:
#             st.info("Select a clip from the timeline to edit it.")

#     # --- Main Area for Video Editor ---
#     col1, col2 = st.columns([3, 2])
#     with col1:
#         st.subheader("Program Monitor")
#         title_text = st.text_input("Add a Title Overlay to the Final Video")
#         if st.button("Render Video", type="primary"):
#             with st.spinner("Rendering video... This may take a while."):
#                 final_video_path = render_timeline(st.session_state.timeline, title_text)
#                 if final_video_path: st.session_state.rendered_video_path = final_video_path
#                 else: st.warning("Timeline is empty. Nothing to render.")
        
#         if 'rendered_video_path' in st.session_state and st.session_state.rendered_video_path:
#              st.video(st.session_state.rendered_video_path)
#     with col2:
#         st.subheader("Timeline")
#         if not st.session_state.timeline:
#             st.info("Your timeline is empty. Add clips from the Media Bin.")
#         for i, clip_data in enumerate(st.session_state.timeline):
#             with st.container(border=True):
#                 st.write(f"**{i+1}: {clip_data['name']}**")
#                 c1, c2, c3 = st.columns(3)
#                 if c1.button("Edit", key=f"edit_{i}"): st.session_state.selected_clip_index = i; st.rerun()
#                 if c2.button("▲", key=f"up_{i}", help="Move Up", disabled=(i==0)): st.session_state.timeline.insert(i-1, st.session_state.timeline.pop(i)); st.rerun()
#                 if c3.button("🗑️", key=f"rm_{i}", help="Remove"): st.session_state.timeline.pop(i); st.session_state.selected_clip_index = None; st.rerun()

# # ==============================================================================
# # TAB 2: AUDIO TRANSCRIPTION
# # ==============================================================================
# with transcriber_tab:
#     st.header("Audio Transcription Tool")
#     st.markdown("Transcribe audio files using Google's Speech-to-Text API.")

#     # --- Configuration for Transcription ---
#     GCS_BUCKET_NAME = st.text_input("Enter Your GCS Bucket Name for Processing", help="A bucket you have write permissions for.")
    
#     input_method = st.radio("Choose Input Method", ("Upload a Local File", "Use GCS URI"), horizontal=True, key="transcribe_input")

#     source_path = ""
#     if input_method == "Upload a Local File":
#         uploaded_file = st.file_uploader("Choose an audio file...", type=['mp3', 'wav', 'm4a', 'flac'], key="audio_uploader")
#         if uploaded_file:
#             # Save to a temp file to get a stable path
#             with tempfile.NamedTemporaryFile(delete=False, suffix=f"_{uploaded_file.name}") as tmp_file:
#                 tmp_file.write(uploaded_file.getvalue())
#                 source_path = tmp_file.name
#     else:
#         source_path = st.text_input("Enter the GCS URI", placeholder="gs://your-bucket/your-audio.mp3")

#     if st.button("Transcribe Audio", type="primary", key="transcribe_btn"):
#         if not GCS_BUCKET_NAME:
#             st.error("Please enter your GCS Bucket Name.")
#         elif not source_path:
#             st.warning("Please upload a file or enter a GCS URI.")
#         else:
#             with st.spinner("Transcription in progress... This may take a few minutes."):
#                 result_text = run_transcription_pipeline(source_path, GCS_BUCKET_NAME)
#             st.subheader("Transcription Result:")
#             st.text_area(label="---", value=result_text, height=400)
            
#             # Clean up the temporary local file if it was created
#             if input_method == "Upload a Local File" and os.path.exists(source_path):
#                 os.remove(source_path)


st.set_page_config(layout="wide")
st.title("🎬 Media Processing Suite")

# --- UI TABS ---
tab1, tab2 = st.tabs(["Audio Transcription", "Last Frame Extractor"])

# --- TAB 1: AUDIO TRANSCRIPTION ---
with tab1:
    st.header("🎙️ Audio Transcription Tool")
    st.markdown("This tool uses Google's Speech-to-Text API to transcribe audio files. The final transcript will be saved to your GCS bucket.")
    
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
                result_text = run_transcription_pipeline(transcribe_source, GCS_BUCKET_NAME)
                st.subheader("Transcription Result:")
                st.text_area(label="---", value=result_text, height=400)
            if not transcribe_source.startswith("gs://") and os.path.exists(transcribe_source):
                os.remove(transcribe_source)

# --- TAB 2: LAST FRAME EXTRACTOR ---
with tab2:
    st.header("🖼️ Last Frame Extractor")
    st.markdown("Upload a video or provide a GCS URI to extract its final frame. The resulting image will be saved to your GCS bucket.")

    frame_input_method = st.radio("Choose Input Method", ("Upload a Local File", "Use GCS URI"), horizontal=True, key="frame_input")
    
    frame_source = None
    if frame_input_method == "Upload a Local File":
        frame_uploaded_file = st.file_uploader("Choose a video file...", type=['mp4', 'mov', 'avi'], key="video_uploader")
        if frame_uploaded_file:
            with tempfile.NamedTemporaryFile(delete=False, suffix=f"_{frame_uploaded_file.name}") as tmp_file:
                tmp_file.write(frame_uploaded_file.getvalue())
                frame_source = tmp_file.name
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