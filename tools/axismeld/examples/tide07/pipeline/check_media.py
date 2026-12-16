"""Decode and compare every finished frame against its original PNG (Pillow, FFmpeg)."""
from pathlib import Path
from PIL import Image,ImageStat,ImageChops
import subprocess,json,hashlib,wave,array,math,sys
P=Path(__file__).resolve().parents[1]
movie=P/'preview/Tide07.mp4'
def probe():
    return json.loads(subprocess.check_output(['ffprobe','-v','error','-count_frames','-show_streams','-of','json',str(movie)]))
streams=probe()['streams']
v,=[s for s in streams if s['codec_type']=='video']
a,=[s for s in streams if s['codec_type']=='audio']
wh=(1280,720)
assert (v['width'],v['height'])==wh and v['r_frame_rate']=='24/1'
assert int(v['nb_read_frames'])==144 and v['codec_name']=='h264'
assert a['channels']==2 and a['codec_name']=='aac'
for s in (v,a):assert abs(float(s['duration'])-6)<.05
files=sorted((P/'render').glob('Tide_*.png'))
assert [f.name for f in files]==['Tide_%04d.png'%f for f in range(1,145)]
errors=[]
seen=set()
def decode(*args):
    return ['ffmpeg','-v','error','-xerror','-i',str(movie),*args,'pipe:1']
with subprocess.Popen(decode('-an','-f','rawvideo','-pix_fmt','rgb24'),stdout=subprocess.PIPE) as proc:
    for f in files:
        src=Image.open(f).convert('RGB')
        assert src.size==wh
        frame=proc.stdout.read(wh[0]*wh[1]*3)
        assert len(frame)==wh[0]*wh[1]*3
        seen.add(hashlib.sha256(frame).digest())
        encoded=Image.frombytes('RGB',wh,frame)
        assert ImageStat.Stat(encoded.convert('L')).stddev[0]>15
        mae=sum(ImageStat.Stat(ImageChops.difference(src,encoded)).mean)/3
        errors.append(round(mae,4))
    assert proc.stdout.read()==b'' and proc.wait()==0
assert len(seen)==144
print('maxMeanPixelError',max(errors),'frame',1+errors.index(max(errors)))
assert max(errors)<6
sound=array.array('h',subprocess.check_output(decode('-vn','-ac','2','-ar','48000','-f','s16le')))
if sys.byteorder=='big':sound.byteswap()
rms=math.sqrt(sum(x*x for x in sound)/len(sound))
assert 100<rms and max(map(abs,sound))<32767
with wave.open(str(P/'edit/Sonar.wav')) as wav:
    ref=array.array('h',wav.readframes(wav.getnframes()))
assert len(ref)==576000 and len(sound)>=len(ref)-2048
corr=sum(x*y for x,y in zip(sound,ref))/math.sqrt(sum(x*x for x in ref)*sum(x*x for x in sound))
print('audio',len(sound),round(rms,1),max(map(abs,sound)),corr)
assert corr>.95
data={'video':v['codec_name'],'resolution':wh,'frames':len(seen),'fps':24,'seconds':6,
      'audio':a['codec_name'],'channels':2,'audioCorrelation':corr,'peak16':max(map(abs,sound)),
      'meanAbsoluteRgbErrorByFrame':errors,'sha256':hashlib.sha256(movie.read_bytes()).hexdigest()}
(P/'reports/movie.json').write_text(json.dumps(data,indent=2),encoding='utf8')
print('TIDE_MEDIA_PASS')
