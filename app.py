# app.py (Combined and Improved)
import gradio as gr
import os
import tempfile
import shutil
import math

# --- Imports for Editing/Generation Screens ---
import moviepy.editor as mp
from moviepy.video.fx import all as vfx

# --- Imports from your original script ---
# This assumes 'video_gen.py' is in the same directory.
# If it's not, this will raise an error.
try:
    from video_gen import process_images_and_generate_videos_pipeline
    from video_gen import PROJECT_ID as vg_project_id
except ImportError:
    print("FATAL ERROR: Could not import from 'video_gen.py'. Make sure it's in the same directory.")
    # Create dummy variables to allow the UI to load for demonstration
    vg_project_id = "NOT_FOUND"
    def process_images_and_generate_videos_pipeline(*args, **kwargs):
        return "ERROR: 'video_gen.py' not found. Backend is non-functional.", None

# ==============================================================================
# SECTION 1: BACKEND LOGIC FUNCTIONS
# ==============================================================================

# --- Handler for your original "Apparel" screen ---
def gradio_interface_handler(
    product_images_folder_list,
    global_first_slate_file_obj,
    global_last_slate_file_obj,
    playback_speed: float
):
    if not product_images_folder_list:
        return "Error: No product images provided.", None

    product_image_temp_paths = [f.name for f in product_images_folder_list]
    global_first_slate_path = global_first_slate_file_obj.name if global_first_slate_file_obj else None
    global_last_slate_path = global_last_slate_file_obj.name if global_last_slate_file_obj else None

    if playback_speed <= 0:
        return "Error: Playback speed must be greater than 0.", None

    status_log, generated_final_video_paths = process_images_and_generate_videos_pipeline(
        product_image_temp_paths,
        global_first_slate_path,
        global_last_slate_path,
        playback_speed
    )
    return status_log, generated_final_video_paths

# --- Handlers for "Creative Generator (Veo)" screen ---
def generate_video_with_veo_mock(text_prompt, image_prompt, model_version, include_audio, aspect_ratio):
    print(f"Mock Veo: Received text prompt: '{text_prompt}'")
    print(f"Mock Veo: Using model version: {model_version}")
    aspect_ratio_dims = {"16:9 (Landscape)": (1280, 720), "9:16 (Portrait)": (720, 1280), "1:1 (Square)": (1024, 1024)}
    video_size = (1280, 720)
    if model_version == "veo2":
        video_size = aspect_ratio_dims.get(aspect_ratio, video_size)
    output_dir = tempfile.mkdtemp()
    output_path = os.path.join(output_dir, "veo_mock_output.mp4")
    txt_clip = mp.TextClip(text_prompt, fontsize=70, color='white', size=video_size).set_pos('center').set_duration(5)
    video_clip = txt_clip
    if image_prompt is not None:
        img_clip = mp.ImageClip(image_prompt).set_duration(5).set_fps(24).resize(height=video_size[1], width=video_size[0])
        video_clip = mp.CompositeVideoClip([img_clip.set_pos('center'), txt_clip])
    audio_codec = "aac" if model_version == "veo3" and include_audio else None
    video_clip.write_videofile(output_path, fps=24, codec="libx264", audio_codec=audio_codec, logger=None)
    return output_path

def update_veo_option_visibility(model_choice):
    if model_choice == "veo2": return gr.update(visible=True), gr.update(visible=False)
    elif model_choice == "veo3": return gr.update(visible=False), gr.update(visible=True)

# --- Handlers for "Advanced Video Editor" screen ---
def edit_and_join_videos(files, operations, resolution, aspect_ratio_option):
    if not files: raise gr.Error("Please upload at least one video file.")
    input_paths = [file.name for file in files]
    output_dir = tempfile.mkdtemp()
    output_path = os.path.join(output_dir, "final_video.mp4")

    if "Concatenate Videos" in operations and len(input_paths) > 1:
        print("Pipeline Step 1: Concatenating videos...")
        clips = [mp.VideoFileClip(path) for path in input_paths]
        processed_clip = mp.concatenate_videoclips(clips)
        for c in clips: c.close()
    else:
        processed_clip = mp.VideoFileClip(input_paths[0])

    if "Change Resolution" in operations:
        print(f"Pipeline Step 2: Changing resolution to {resolution}p...")
        processed_clip = processed_clip.fx(vfx.resize, height=int(resolution))

    if "Change Aspect Ratio" in operations:
        print(f"Pipeline Step 3: Changing aspect ratio ({aspect_ratio_option})...")
        w, h = processed_clip.size; ar = w / h
        if aspect_ratio_option == "16:9 to 9:16" and math.isclose(ar, 16/9, rel_tol=0.05):
            processed_clip = processed_clip.fx(vfx.crop, x_center=w/2, width=h*(9/16))
        elif aspect_ratio_option == "9:16 to 16:9" and math.isclose(ar, 9/16, rel_tol=0.05):
            background = mp.ColorClip(size=(h, w), color=(0,0,0), duration=processed_clip.duration)
            processed_clip = mp.CompositeVideoClip([background, processed_clip.set_position("center")])
        else:
            gr.Warning(f"Aspect ratio change skipped: Video was not {aspect_ratio_option.split(' ')[0]}.")

    processed_clip.write_videofile(output_path, codec="libx264", audio_codec="aac", logger=None)
    processed_clip.close()
    return output_path

def update_edit_visibility(operations):
    show_resolution = "Change Resolution" in operations
    show_aspect_ratio = "Change Aspect Ratio" in operations
    return gr.update(visible=show_resolution), gr.update(visible=show_aspect_ratio)


# ==============================================================================
# SECTION 2: GRADIO UI DEFINITION
# ==============================================================================

# --- UI Startup Config ---
startup_warnings = []
if not vg_project_id == "veo-testing":
    startup_warnings.append("WARNING: 'PROJECT_ID' in video_gen.py is not set properly. Some features may be simulated.")

# --- Main App Layout ---
with gr.Blocks(theme=gr.themes.Ocean()) as demo:
    gr.Markdown("# 🎬 Plumpy Video Generation and Editing")

    # --- TAB 1: Apparel Video Generator (Your Original App) ---
    with gr.Tab("Apparel Video Generator"):
        gr.Markdown("### Create Product Videos from Images\nThis tool generates a video by sequencing product images and adding slates. It simulates frame interpolation.")
        if startup_warnings: gr.Markdown("\n\n" + "\n".join(startup_warnings))
        
        with gr.Row():
            with gr.Column(scale=1, variant="panel"):
                product_images_input = gr.File(label="Upload Product Images (select multiple)", file_count="multiple", file_types=['image'])
                global_first_slate_input = gr.File(label="Optional: Global Initial Slate Image", type="filepath", file_types=['image'])
                global_last_slate_input = gr.File(label="Optional: Global Final Slate Image", type="filepath", file_types=['image'])
                playback_speed_input = gr.Number(label="Playback Speed Factor", value=1.0, minimum=0.1, maximum=5.0, step=0.1, info="e.g., 0.5 (slow), 1.0 (normal), 2.0 (fast)")
                generate_button = gr.Button("Generate Apparel Video", variant="primary")
            
            with gr.Column(scale=2):
                status_log_output = gr.Textbox(label="Pipeline Status Log", lines=15, interactive=False, show_copy_button=True)
                video_display_output = gr.Video(label="Final Generated Video")
        
        generate_button.click(
            fn=gradio_interface_handler,
            inputs=[product_images_input, global_first_slate_input, global_last_slate_input, playback_speed_input],
            outputs=[status_log_output, video_display_output]
        )

    # --- TAB 2: Creative Video Generator (Veo) ---
    with gr.Tab("Creative Video Generator (Veo)"):
        gr.Markdown("### Generate Video from Text and Images\nThis screen simulates using Google's Veo model. Select a model version to see its unique options.")
        with gr.Row():
            with gr.Column(scale=1):
                veo_model = gr.Dropdown(["veo2", "veo3"], label="Select Veo Model Version", value="veo2")
                veo_aspect_ratio = gr.Radio(["16:9 (Landscape)", "9:16 (Portrait)", "1:1 (Square)"], label="Aspect Ratio (Veo2 only)", value="16:9 (Landscape)", visible=True)
                veo_audio = gr.Checkbox(label="Include Audio? (Veo3 only)", value=True, visible=False)
                veo_text = gr.Textbox(label="Text Prompt", info="Describe the video you want to create.")
                veo_image = gr.Image(type="filepath", label="Optional Image Prompt")
                veo_generate_btn = gr.Button("Generate Creative Video", variant="primary")
            with gr.Column(scale=2):
                veo_output = gr.Video(label="Generated Video")

        veo_generate_btn.click(fn=generate_video_with_veo_mock, inputs=[veo_text, veo_image, veo_model, veo_audio, veo_aspect_ratio], outputs=veo_output)
        veo_model.change(fn=update_veo_option_visibility, inputs=veo_model, outputs=[veo_aspect_ratio, veo_audio])

    # --- TAB 3: Advanced Video Editor ---
    with gr.Tab("Advanced Video Editor"):
        gr.Markdown("### Edit and Combine Your Videos\nUpload video(s) and select one or more operations to apply. Operations are applied in a fixed order: 1. Concatenate, 2. Resize, 3. Change Aspect Ratio.")
        with gr.Row():
            with gr.Column(scale=1):
                edit_videos_input = gr.File(label="Upload Videos", file_count="multiple", file_types=["video"])
                edit_operation = gr.CheckboxGroup(["Concatenate Videos", "Change Resolution", "Change Aspect Ratio"], label="Select Operation(s)")
                resolution_dd = gr.Dropdown([720, 1080, 2160], label="Select Target Resolution (Height)", value=1080, visible=False)
                aspect_ratio_dd = gr.Dropdown(["16:9 to 9:16", "9:16 to 16:9"], label="Select Aspect Ratio Conversion", value="16:9 to 9:16", visible=False)
                edit_process_btn = gr.Button("Process Videos", variant="primary")
            with gr.Column(scale=2):
                edit_output = gr.Video(label="Final Video")

        edit_process_btn.click(fn=edit_and_join_videos, inputs=[edit_videos_input, edit_operation, resolution_dd, aspect_ratio_dd], outputs=edit_output)
        edit_operation.change(fn=update_edit_visibility, inputs=edit_operation, outputs=[resolution_dd, aspect_ratio_dd])


# ==============================================================================
# SECTION 3: LAUNCH THE APP
# ==============================================================================
if __name__ == "__main__":
    print("Starting Gradio App...")
    print("This app combines the Apparel Video Generator with the Creative Generator and Video Editor.")
    print("Ensure 'video_gen.py' and its dependencies (google-cloud-storage, rembg, etc.) are available.")
    demo.launch(server_name="0.0.0.0", server_port=7860)