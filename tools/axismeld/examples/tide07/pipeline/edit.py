"""Three linked edit strips with a custom stereo sound track and an H.264 output preset."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from common import *
s=fresh()
s.name='Tide 07 | Picture lock'
r=s.render
r.use_sequencer=True
r.image_settings.media_type='VIDEO'
r.image_settings.file_format='FFMPEG'
r.ffmpeg.format='MPEG4'
r.ffmpeg.codec='H264'
r.ffmpeg.constant_rate_factor='PERC_LOSSLESS'
r.ffmpeg.ffmpeg_preset='GOOD'
r.ffmpeg.gopsize=12
r.ffmpeg.audio_codec='AAC'
r.ffmpeg.audio_bitrate=256
r.ffmpeg.audio_mixrate=48000
r.ffmpeg.audio_channels='STEREO'
r.filepath='//../preview/Tide07'
s.view_settings.view_transform='Standard'
s.view_settings.look='None'
seq=s.sequence_editor_create()
cuts=[('01  •  Descent',1,42,'COLOR_04'),('02  •  Sampling',43,102,'COLOR_02'),('03  •  Ascent',103,144,'COLOR_06')]
for name,start,end,tag in cuts:
    s.timeline_markers.new(name,frame=start)
    files=[P/'render'/('Tide_%04d.png'%f) for f in range(start,end+1)]
    assert all(p.is_file() for p in files)
    st=seq.strips.new_image(name,str(files[0]),channel=2,frame_start=start)
    for path in files[1:]:
        st.elements.append(path.name)
    st.duration=len(files)
    st.color_tag=tag
    assert len(st.elements)==end-start+1
    print(st.name,st.left_handle,st.right_handle,st.duration)
audio=seq.strips.new_sound('Sonar • original stereo',str(P/'edit/Sonar.wav'),channel=1,frame_start=1)
audio.show_waveform=True
audio.color_tag='COLOR_05'
assert audio.duration==144
s.frame_set(1)
if C.screen:
    a=max(C.screen.areas,key=lambda a:a.width*a.height)
    a.type='SEQUENCE_EDITOR'
    a.spaces.active.view_type='SEQUENCER_PREVIEW'
save(P/'edit/Tide07_Edit.blend')
print('TIDE_EDIT_SAVED')
